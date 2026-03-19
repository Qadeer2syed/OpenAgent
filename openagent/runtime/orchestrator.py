"""Parallel voice pipeline — STT + LLM + TTS connected by async queues.

Three stages run concurrently:
  Audio in → [STT] → stt_queue → [AgentLoop] → tts_queue → [TTS] → Audio out

Sentence boundary detection: punctuation + space-after lookahead + 5-word minimum.
Shutdown: shared asyncio.Event + gather(return_exceptions=False) + explicit cancellation.
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from enum import Enum
from typing import Callable, List, Optional

logger = logging.getLogger(__name__)


def _strip_markdown(text: str) -> str:
    """Remove markdown formatting so TTS doesn't speak symbols aloud."""
    # Bold/italic: ***x***, **x**, *x*, __x__, _x_
    text = re.sub(r'\*{1,3}(.+?)\*{1,3}', r'\1', text, flags=re.DOTALL)
    text = re.sub(r'_{1,2}(.+?)_{1,2}', r'\1', text, flags=re.DOTALL)
    # Inline code
    text = re.sub(r'`(.+?)`', r'\1', text)
    # Links: [label](url) → label
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
    # Headers: # Heading → Heading
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    # List bullets: - item or * item → item
    text = re.sub(r'^\s*[-*]\s+', '', text, flags=re.MULTILINE)
    return text.strip()


class CallState(Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"


class VoiceOrchestrator:
    """
    Parallel voice pipeline. Three async stages connected by queues:

        Audio → [STT] → stt_queue → [AgentLoop/LLM] → tts_queue → [TTS] → Audio out

    The key insight: stages run concurrently, not sequentially.
    - STT streams partial transcripts while listening
    - LLM starts generating as soon as STT emits a final transcript
    - TTS starts speaking as soon as LLM emits the first sentence
    - If user interrupts (VAD detects speech during SPEAKING), TTS cancels immediately

    Sentence boundary detection prevents false splits on $12.50, e.g., Dr. Smith:
    - Requires punctuation (. ? !) followed by a space (not end of abbreviation)
    - Requires minimum 5 words before splitting
    """

    def __init__(
        self,
        stt_provider,
        llm_provider,
        tts_provider,
        agent_loop,
        logger_instance,
        config,
        prefetch_engine=None,
    ):
        self.stt = stt_provider
        self.llm = llm_provider
        self.tts = tts_provider
        self.agent_loop = agent_loop
        self.obs_logger = logger_instance
        self.config = config
        self.prefetch_engine = prefetch_engine

        self.stt_queue: asyncio.Queue = asyncio.Queue()
        self.tts_queue: asyncio.Queue = asyncio.Queue()

        self.state = CallState.IDLE
        self.call_id: Optional[str] = None
        self.messages: List[dict] = []
        self._tts_task: Optional[asyncio.Task] = None
        self._clear_audio: Optional[Callable] = None
        self._turn_interrupted: bool = False
        self._shutdown: asyncio.Event = asyncio.Event()

    async def handle_call(
        self,
        audio_stream,
        send_audio: Callable[[bytes], None],
        clear_audio: Optional[Callable] = None,
    ) -> None:
        """
        Main entry point. Runs for the duration of one call.

        audio_stream: async iterator yielding raw audio bytes from the client
        send_audio: callback to send synthesized audio bytes back to the client
        """
        self.call_id = str(uuid.uuid4())
        self._shutdown.clear()
        self.messages = []
        self.state = CallState.IDLE
        self._clear_audio = clear_audio
        self.obs_logger.start_call(self.call_id)
        logger.info("[CALL] Started call_id=%s", self.call_id)

        greeting = getattr(getattr(self.config, "personality", None), "greeting", None)

        # Run on_call_start tools (e.g. identify_customer) and inject context.
        # The context is injected as a user→assistant exchange so Anthropic sees
        # alternating roles. We use the greeting as the assistant's reply so the
        # LLM's message history starts: user(context) → assistant(greeting) → user(...)
        if self.prefetch_engine:
            try:
                prefetch_context = await self.prefetch_engine.run_on_call_start({})
                if prefetch_context:
                    context_fields = "\n".join(
                        f"  <{k}>{v}</{k}>" for k, v in prefetch_context.items()
                    )
                    self.messages.append({
                        "role": "user",
                        "content": (
                            f"<customer_context>\n{context_fields}\n</customer_context>\n"
                            "Call connected. Use the customer_id above when calling tools."
                        ),
                    })
                    # Use the greeting as the assistant's first turn so there are
                    # no consecutive same-role messages.
                    self.messages.append({
                        "role": "assistant",
                        "content": greeting or "[Context received. Ready to assist.]",
                    })
                    logger.debug("Prefetch context injected: %s", prefetch_context)
            except Exception as exc:
                logger.warning("Prefetch failed: %s", exc)

        # If no prefetch ran, we still need the greeting in history so the LLM
        # knows it already introduced itself. Wrap with a dummy call-start turn.
        if not self.messages and greeting:
            self.messages.append({"role": "user", "content": "[Call connected]"})
            self.messages.append({"role": "assistant", "content": greeting})

        stt_task = asyncio.create_task(self._stt_stage(audio_stream))
        llm_task = asyncio.create_task(self._llm_stage())
        tts_task = asyncio.create_task(self._tts_stage(send_audio))

        # Send greeting to TTS immediately (before waiting for user to speak)
        if greeting:
            self.tts_queue.put_nowait(greeting)
            self.tts_queue.put_nowait("__END_TURN__")
            logger.info("[CALL] Greeting queued: %r", greeting)
        else:
            logger.warning("[CALL] No greeting configured")

        try:
            await asyncio.gather(stt_task, llm_task, tts_task, return_exceptions=False)
        except Exception as exc:
            logger.error(f"VoiceOrchestrator: pipeline error in call {self.call_id}: {exc}")
        finally:
            self._shutdown.set()
            for task in (stt_task, llm_task, tts_task):
                if not task.done():
                    task.cancel()
            # Wait for cancellations to complete
            await asyncio.gather(stt_task, llm_task, tts_task, return_exceptions=True)
            call_record = self.obs_logger.end_call()
            if call_record.get("score_pending") and self.obs_logger.llm_judge_enabled:
                async def _delayed_judge(rec=call_record):
                    await asyncio.sleep(30)
                    await self.obs_logger.dispatch_llm_judge(
                        call_id=rec["id"],
                        transcript=rec.get("transcript", []),
                        escalation_score=rec.get("escalation_score", 1.0),
                        llm_provider=self.llm,
                    )
                asyncio.create_task(_delayed_judge())

    async def _stt_stage(self, audio_stream) -> None:
        """
        Stage 1: Audio → Text.
        Feeds audio chunks to STT, puts final transcripts on stt_queue.
        Handles user interruptions: if user speaks during SPEAKING, cancel TTS.
        """
        def _cancel_tts_for_barge_in() -> None:
            """Cancel in-flight TTS and flush Twilio's audio buffer.

            Two cases:
            - Task still running: cancel it; _tts_stage CancelledError handler sends clear
              AFTER the provider stops (prevents a chunk arriving after clear).
            - Task already done: Deepgram sent all chunks ahead of real-time but Twilio is
              still playing them; safe to send clear immediately since nothing more is coming.
            In both cases _turn_interrupted is set so _tts_stage discards remaining sentences.
            """
            self.state = CallState.INTERRUPTED
            self._turn_interrupted = True
            task_still_running = self._tts_task and not self._tts_task.done()
            if task_still_running:
                self._tts_task.cancel()
                # _tts_stage will await clear after CancelledError
            else:
                # Nothing more being sent — clear is safe to fire now
                if self._clear_audio:
                    asyncio.create_task(self._clear_audio())
            self.tts.cancel()

        def on_partial(text: str) -> None:
            # Fire barge-in as soon as speech is detected — don't wait for final.
            # A partial with any real content means the user is speaking now.
            if self.state == CallState.SPEAKING and text.strip():
                logger.info("[PIPELINE] Barge-in detected (partial) — cancelling TTS")
                _cancel_tts_for_barge_in()

        def on_final(text: str) -> None:
            if not text.strip():
                return

            if self.state == CallState.SPEAKING:
                # Partial didn't fire (e.g. very short utterance) — cancel now.
                logger.info("[PIPELINE] User interrupted during SPEAKING — cancelling TTS")
                _cancel_tts_for_barge_in()

            self.state = CallState.LISTENING
            logger.info("[PIPELINE] STT final → queuing for LLM: %r", text)
            self.obs_logger.log_stt_final(text)
            self.stt_queue.put_nowait(text)

        logger.info("[STT STAGE] Starting STT provider")
        await self.stt.start(on_partial=on_partial, on_final=on_final)
        logger.info("[STT STAGE] STT provider started, streaming audio")

        chunk_count = 0
        async for chunk in audio_stream:
            if self._shutdown.is_set():
                break
            await self.stt.send_audio(chunk)
            chunk_count += 1
            if chunk_count % 50 == 0:
                logger.debug("[STT STAGE] Sent %d audio chunks to STT", chunk_count)

        logger.info("[STT STAGE] Audio stream ended (%d total chunks) — stopping STT", chunk_count)
        await self.stt.stop()
        self.stt_queue.put_nowait(None)  # signal end of input

    async def _llm_stage(self) -> None:
        """
        Stage 2: Text → Response sentences.

        Runs agent_loop as a background Task so stt_queue stays monitored
        during tool execution. Mid-turn customer input triggers a lightweight
        classifier call (also a Task, non-blocking) that decides whether to
        hold, respond, or signal cancellation.
        """
        from .mid_turn_classifier import MidTurnClassifier, summarise_action_trace

        classifier = MidTurnClassifier(self.llm)
        pending_turns: List[str] = []

        while not self._shutdown.is_set():
            # Drain pending mid-turn inputs before waiting for new STT input
            if pending_turns:
                user_text = pending_turns.pop(0)
                logger.info("[LLM STAGE] Processing pending mid-turn input: %r", user_text)
            else:
                try:
                    user_text = await asyncio.wait_for(self.stt_queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

            if user_text is None:
                logger.info("[LLM STAGE] Audio stream ended — shutting down LLM stage")
                self.tts_queue.put_nowait(None)
                break

            # Drain any consecutively-queued finals (zero added latency — only
            # consumes items already in the queue). Joins STT splits like:
            # "Hi, can you" + "check my last order?" → "Hi, can you check my last order?"
            while True:
                try:
                    extra = self.stt_queue.get_nowait()
                    if extra is None:
                        logger.info("[LLM STAGE] Audio stream ended — shutting down LLM stage")
                        self.tts_queue.put_nowait(None)
                        return
                    user_text = user_text + " " + extra
                    logger.info("[LLM STAGE] Joined STT continuation: %r → full: %r", extra, user_text)
                except asyncio.QueueEmpty:
                    break

            self.state = CallState.THINKING
            logger.info("[LLM STAGE] Received transcript, calling LLM: %r", user_text)
            self.messages.append({"role": "user", "content": user_text})

            sentence_buffer: List[str] = []
            first_sentence_sent = False

            def on_token(token: str) -> None:
                nonlocal first_sentence_sent
                sentence_buffer.append(token)
                text_so_far = "".join(sentence_buffer)
                split_pos = _find_sentence_split(text_so_far)
                if split_pos > 0:
                    sentence = text_so_far[:split_pos].strip()
                    remainder = text_so_far[split_pos:]
                    sentence_buffer.clear()
                    if remainder:
                        sentence_buffer.append(remainder)
                    if sentence:
                        logger.info("[LLM STAGE] Sentence → TTS: %r", sentence)
                        self.tts_queue.put_nowait(sentence)
                        if not first_sentence_sent:
                            self.obs_logger.log_first_word()
                            first_sentence_sent = True

            async def on_filler(tool_name: str) -> None:
                nonlocal first_sentence_sent
                # Flush any buffered acknowledgment text immediately so it plays
                # while the tool executes, not after it returns.
                buffered = "".join(sentence_buffer).strip()
                if buffered:
                    sentence_buffer.clear()
                    logger.info("[LLM STAGE] Tool call %r — flushing pre-tool buffer to TTS: %r", tool_name, buffered)
                    self.tts_queue.put_nowait(buffered)
                    if not first_sentence_sent:
                        self.obs_logger.log_first_word()
                        first_sentence_sent = True
                elif not first_sentence_sent:
                    # LLM generated nothing before the tool call — last-resort fallback
                    logger.info("[LLM STAGE] Tool call %r — no text buffered, queuing fallback filler", tool_name)
                    self.tts_queue.put_nowait("One moment.")
                else:
                    logger.info("[LLM STAGE] Tool call %r — LLM already spoke, skipping filler", tool_name)

            # ── Mid-turn state ────────────────────────────────────────────────
            cancel_flag = False
            cancel_text = ""
            mid_turn_inputs: List[str] = []
            in_flight_classifiers: List[tuple] = []  # (asyncio.Task, str)

            def _handle_classifier_result(result: dict) -> None:
                nonlocal cancel_flag, cancel_text
                action = result.get("action", "hold")
                text = result.get("text", "")
                if action == "hold":
                    # Ambient/impatient input ("you there?") — silently keep processing.
                    logger.info("[LLM STAGE] Mid-turn: hold — no verbal response needed")
                elif action == "respond":
                    logger.info("[LLM STAGE] Mid-turn: respond — %r", text)
                    if text:
                        self.tts_queue.put_nowait(text)
                        self.tts_queue.put_nowait("__END_TURN__")
                elif action == "cancel":
                    logger.info("[LLM STAGE] Mid-turn: cancel signal received")
                    cancel_flag = True
                    cancel_text = result.get("mid_turn_text", "")

            # ── Launch agent_loop as background Task ──────────────────────────
            logger.info("[LLM STAGE] AgentLoop starting")
            agent_task = asyncio.create_task(
                self.agent_loop.run(
                    messages=self.messages,
                    on_token=on_token,
                    on_filler=on_filler,
                )
            )

            # ── Monitor stt_queue while agent_task runs ───────────────────────
            while not agent_task.done():
                # Poll completed classifiers (non-blocking)
                for clf_task, clf_text in list(in_flight_classifiers):
                    if clf_task.done():
                        in_flight_classifiers.remove((clf_task, clf_text))
                        try:
                            clf_result = clf_task.result()
                        except Exception:
                            clf_result = {"action": "hold", "text": ""}
                        clf_result["mid_turn_text"] = clf_text
                        _handle_classifier_result(clf_result)

                try:
                    interim = await asyncio.wait_for(self.stt_queue.get(), timeout=0.3)
                except asyncio.TimeoutError:
                    continue

                if interim is None:
                    logger.info("[LLM STAGE] Stream ended during tool call — cancelling agent task")
                    agent_task.cancel()
                    self.tts_queue.put_nowait(None)
                    return

                logger.info("[LLM STAGE] Mid-turn input during tool call: %r", interim)
                mid_turn_inputs.append(interim)
                ctx_snapshot = list(self.messages)[-2:]
                clf_task = asyncio.create_task(classifier.classify(interim, ctx_snapshot))
                in_flight_classifiers.append((clf_task, interim))

            # Drain any classifiers still in flight
            for clf_task, clf_text in in_flight_classifiers:
                try:
                    clf_result = await clf_task
                except Exception:
                    clf_result = {"action": "hold", "text": ""}
                clf_result["mid_turn_text"] = clf_text
                _handle_classifier_result(clf_result)

            # ── Await agent_task result ───────────────────────────────────────
            try:
                response_text, action_trace = await agent_task
                logger.info("[LLM STAGE] AgentLoop finished, response length=%d chars", len(response_text))
            except asyncio.CancelledError:
                return
            except Exception as exc:
                logger.error("[LLM STAGE] AgentLoop error: %s", exc, exc_info=True)
                response_text = "I'm sorry, I encountered an issue. Please hold while I connect you with a team member."
                action_trace = []

            # ── Cancel + relevance check ──────────────────────────────────────
            if cancel_flag and action_trace:
                result_summary = summarise_action_trace(action_trace)
                relevant = await classifier.check_relevance(user_text, cancel_text, result_summary)
                if not relevant:
                    logger.info("[LLM STAGE] Cancel: tool result irrelevant — stripping from history")
                    _strip_tool_turns_from_messages(self.messages)
                else:
                    logger.info("[LLM STAGE] Cancel: tool result still relevant — keeping in context")

            # Flush remaining text in sentence buffer
            remaining = "".join(sentence_buffer).strip()
            if remaining:
                logger.info("[LLM STAGE] Flushing remaining buffer to TTS: %r", remaining)
                self.tts_queue.put_nowait(remaining)

            self.messages.append({"role": "assistant", "content": response_text})
            self.obs_logger.log_agent_response(response_text)

            logger.info("[LLM STAGE] Turn complete")
            self.tts_queue.put_nowait("__END_TURN__")

            # Queue mid-turn inputs as pending turns for immediate processing
            if mid_turn_inputs:
                logger.info("[LLM STAGE] Queuing %d mid-turn input(s) as pending turns", len(mid_turn_inputs))
                pending_turns.extend(mid_turn_inputs)

    async def _tts_stage(self, send_audio: Callable[[bytes], None]) -> None:
        """
        Stage 3: Text sentences → Audio.
        Pulls sentences from tts_queue and speaks them immediately.
        Each sentence is sent to TTS as soon as it arrives — no waiting for the full response.

        On barge-in: _turn_interrupted is set immediately (works whether or not the TTS
        task is still running). If the task was running, clear is sent here after
        CancelledError. If the task was already done, clear was sent by _cancel_tts_for_barge_in.
        Either way, remaining sentences for this turn are discarded until __END_TURN__.
        """
        while not self._shutdown.is_set():
            try:
                sentence = await asyncio.wait_for(self.tts_queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                continue

            if sentence is None:
                logger.info("[TTS STAGE] Received shutdown signal — exiting")
                break
            if sentence == "__END_TURN__":
                self._turn_interrupted = False
                logger.info("[TTS STAGE] Turn ended — state → IDLE")
                self.state = CallState.IDLE
                continue

            if self._turn_interrupted:
                logger.info("[TTS STAGE] Discarding sentence (turn interrupted): %r", sentence)
                continue

            self.state = CallState.SPEAKING
            sentence = _strip_markdown(sentence)
            logger.info("[TTS STAGE] Speaking: %r", sentence)
            self._tts_task = asyncio.create_task(
                self.tts.speak(sentence, on_audio=send_audio)
            )
            try:
                await self._tts_task
                logger.info("[TTS STAGE] Finished speaking sentence")
            except asyncio.CancelledError:
                self.state = CallState.LISTENING
                logger.info("[TTS STAGE] TTS cancelled — clearing Twilio buffer and discarding rest of turn")
                if self._clear_audio:
                    try:
                        await self._clear_audio()
                    except Exception as exc:
                        logger.warning("[TTS STAGE] send_clear failed: %s", exc)
            except Exception as exc:
                logger.error("[TTS STAGE] TTS error: %s", exc, exc_info=True)


def _find_sentence_split(text: str) -> int:
    """
    Scan the accumulated token buffer for the rightmost valid sentence split.
    Returns the position *after* the boundary whitespace (i.e. where the next
    sentence starts), or 0 if no valid split is found yet.

    Valid split: punctuation (.!?) followed by whitespace, with >= 5 words before it.
    Guards: digit before '.' is not a boundary (e.g. $12.50).

    This is scan-based rather than tail-based so it works regardless of how the
    LLM tokenizer groups the space — e.g. "Aria." + " How" is caught correctly.
    """
    # Check punctuation + whitespace boundaries (leftmost first for earliest flush)
    for match in re.finditer(r'[.!?]\s', text):
        end = match.end()
        pre = text[:end]
        if len(pre.split()) < 3:
            continue
        # Guard: digit before '.' → decimal number, not sentence end
        dot_pos = match.start()
        if text[dot_pos] == "." and dot_pos > 0 and text[dot_pos - 1].isdigit():
            continue
        return end  # return first (leftmost) valid split for earliest TTS delivery

    # Punctuation directly followed by a capital letter (LLM omits the space).
    # e.g. "right now.Your order" — no space, but clearly a new sentence.
    for match in re.finditer(r'[.!?](?=[A-Z])', text):
        split_pos = match.end()  # capital letter starts the next sentence
        pre = text[:split_pos]
        if len(pre.split()) < 3:
            continue
        dot_pos = match.start()
        if text[dot_pos] == "." and dot_pos > 0 and text[dot_pos - 1].isdigit():
            continue
        return split_pos

    # Newline also counts as a boundary
    for match in re.finditer(r'\n', text):
        end = match.end()
        if len(text[:end].split()) >= 5:
            return end

    return 0


def _strip_tool_turns_from_messages(messages: list) -> None:
    """
    Remove tool_use (assistant) turns and their paired tool_result (user) turns.
    Called after a cancel+irrelevant signal to discard stale tool data.
    Handles both Anthropic SDK content block objects and plain dicts.
    Multi-step tool chains (multiple pairs) are all removed.
    No-op if no tool pairs are found.

    The assistant tool_use turn is always removed. The following user turn is removed
    only if it contains tool_result blocks (paired removal). If the tool_use has no
    following turn or the following turn is not a tool_result, only the assistant turn
    is removed.
    """
    to_remove: set[int] = set()
    for i, msg in enumerate(messages):
        if (
            msg["role"] == "assistant"
            and isinstance(msg.get("content"), list)
            and any(
                getattr(b, "type", None) == "tool_use"
                or (isinstance(b, dict) and b.get("type") == "tool_use")
                for b in msg["content"]
            )
        ):
            to_remove.add(i)
            if i + 1 < len(messages):
                next_msg = messages[i + 1]
                if (
                    next_msg["role"] == "user"
                    and isinstance(next_msg.get("content"), list)
                    and any(
                        (isinstance(b, dict) and b.get("type") == "tool_result")
                        or getattr(b, "type", None) == "tool_result"
                        for b in next_msg["content"]
                    )
                ):
                    to_remove.add(i + 1)  # paired tool_result user turn
    for i in sorted(to_remove, reverse=True):
        messages.pop(i)
