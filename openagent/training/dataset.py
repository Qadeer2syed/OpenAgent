"""Format scored call transcripts into SFT training data.

Training format: ChatML with tool calls and results interleaved.

Data sources:
1. Local calls — scored calls with score >= min_score
2. Cloud calls — distillation: high-scored cloud calls as positive SFT

Filters:
- Skips records with score_pending=True (judge not yet resolved)
- Skips records without a final score

All qualifying calls are treated equally — no clustering or balancing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import List, Optional


def build_training_dataset(
    calls_dir: str = "data/calls",
    cloud_calls_dir: Optional[str] = None,
    min_score: float = 0.8,
    system_prompt: str = "",
) -> List[dict]:
    """
    Load scored call transcripts and format them for SFT.

    Each example is the full conversation in ChatML format, including
    tool calls and tool results. The model must learn the complete
    interaction pattern — when to call tools, with what arguments,
    how to reason about results, and how to respond.

    Without tool calls in the training data, the model would talk
    but never act — generating "Let me check that" without emitting
    tool_use blocks.

    Uses calls with score >= min_score and score_pending=False.
    Cloud calls are included as distillation signal (positive SFT only).

    # TODO (post-MVP): switch to a generator + score index file to avoid loading
    # all call files into memory. Fine for <50k calls; revisit at scale.
    """
    local_calls = _load_qualifying_calls(calls_dir, min_score)

    cloud_calls = []
    if cloud_calls_dir:
        cloud_calls = _load_qualifying_calls(cloud_calls_dir, min_score)

    all_calls = local_calls + cloud_calls

    examples = []
    for call in all_calls:
        text = _format_call_as_chatml(call, system_prompt)
        if text:
            examples.append({"text": text})

    return examples


def _load_qualifying_calls(calls_dir: str, min_score: float) -> List[dict]:
    """
    Load call records that meet quality criteria:
    - score_pending must be False (judge has resolved)
    - score must be >= min_score
    """
    calls_path = Path(calls_dir)
    if not calls_path.exists():
        return []

    qualifying = []
    for call_file in sorted(calls_path.glob("*.json")):
        try:
            call = json.loads(call_file.read_text(encoding="utf-8"))
        except Exception:
            continue

        # Skip if judge hasn't finished scoring
        if call.get("score_pending", False):
            continue

        # Skip if no final score or below threshold
        score = call.get("score")
        if score is None or score < min_score:
            continue

        qualifying.append(call)

    return qualifying


def _format_call_as_chatml(call: dict, system_prompt: str) -> str:
    """Format a call record as a ChatML conversation string."""
    text = f"<|im_start|>system\n{system_prompt}<|im_end|>\n"

    # Build tool calls index: step_number → [actions]
    tool_calls_by_step: dict = {}
    for action in call.get("action_trace", []):
        step = action.get("step", 0)
        if step not in tool_calls_by_step:
            tool_calls_by_step[step] = []
        tool_calls_by_step[step].append(action)

    assistant_turn_idx = 0
    for turn in call.get("transcript", []):
        role = turn.get("role", "")
        content = turn.get("content", "")

        if role == "user":
            if isinstance(content, str):
                text += f"<|im_start|>user\n{content}<|im_end|>\n"
        elif role == "assistant":
            assistant_turn_idx += 1

            # Emit tool calls that occurred during this assistant turn
            if assistant_turn_idx in tool_calls_by_step:
                actions = tool_calls_by_step[assistant_turn_idx]
                for action in actions:
                    tool_call_json = json.dumps({
                        "name": action["tool"],
                        "arguments": action.get("args", {}),
                    })
                    text += (
                        f"<|im_start|>assistant\n"
                        f"<tool_use>\n{tool_call_json}\n</tool_use>"
                        f"<|im_end|>\n"
                    )
                    result_json = json.dumps(action.get("result", {}))
                    text += f"<|im_start|>tool\n{result_json}<|im_end|>\n"

            # Emit the final spoken response
            if isinstance(content, str) and content.strip():
                text += f"<|im_start|>assistant\n{content}<|im_end|>\n"

    return text
