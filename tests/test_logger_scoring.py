"""Tests for CallLogger composite scoring.

Covers: model_used field at start_call, escalation score computation,
partial score at end_call, judge-disabled path, and async judge callback.
"""

import asyncio
import json
from pathlib import Path

import pytest
from openagent.observability.logger import CallLogger


def make_logger(tmp_path=None, llm_judge_enabled=True):
    if tmp_path:
        return CallLogger(
            config=None,
            calls_dir=str(tmp_path / "calls"),
            logs_dir=str(tmp_path / "logs"),
            llm_judge_enabled=llm_judge_enabled,
        )
    return CallLogger(config=None, calls_dir="/tmp/oa_test_calls", logs_dir="/tmp/oa_test_logs",
                      llm_judge_enabled=llm_judge_enabled)


# ── model_used field at start_call ────────────────────────────────────────────

def test_start_call_writes_model_used(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-001", model_used="local")
    assert lg._current_call["model_used"] == "local"


def test_start_call_defaults_model_used_to_none(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-002")
    assert lg._current_call["model_used"] is None


def test_start_call_sets_scoring_state(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-003", model_used="cloud")
    call = lg._current_call
    assert call["score_pending"] is True
    assert call["escalation_score"] is None
    assert call["llm_judge_score"] is None
    assert call["score"] is None


# ── Escalation score ──────────────────────────────────────────────────────────

def test_no_escalation_scores_1_0(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-010", model_used="cloud")
    lg.log_agent_response("Your order is on its way.")
    record = lg.end_call()
    assert record["escalation_score"] == 1.0


def test_incorrect_escalation_scores_0_0(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-011", model_used="cloud")
    lg.log_tool_call("escalate_to_human", {"reason": "I give up"}, {}, 100)
    record = lg.end_call()
    assert record["escalation_score"] == 0.0


def test_correct_escalation_scores_0_85(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-012", model_used="cloud")
    lg.log_tool_call("escalate_to_human", {"reason": "customer requested human agent"}, {}, 50)
    record = lg.end_call()
    assert record["escalation_score"] == 0.85


# ── Partial score while judge pending ─────────────────────────────────────────

def test_end_call_partial_score_is_30_pct_of_escalation(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-020", model_used="local")
    lg.log_agent_response("Refund processed.")
    record = lg.end_call()
    # no escalation → esc_score=1.0 → partial score = 0.30 * 1.0
    assert abs(record["score"] - 0.30) < 0.01
    assert record["score_pending"] is True


def test_end_call_writes_file_to_disk(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-021", model_used="cloud")
    lg.end_call()
    assert (tmp_path / "calls" / "c-021.json").exists()


def test_end_call_appends_to_jsonl(tmp_path):
    lg = make_logger(tmp_path)
    lg.start_call("c-022")
    lg.end_call()
    lg.start_call("c-023")
    lg.end_call()
    lines = (tmp_path / "logs" / "calls.jsonl").read_text().strip().splitlines()
    assert len(lines) == 2


# ── Judge disabled path ───────────────────────────────────────────────────────

def test_judge_disabled_sets_score_pending_false(tmp_path):
    lg = make_logger(tmp_path, llm_judge_enabled=False)
    lg.start_call("c-030", model_used="local")
    lg.log_agent_response("I can process that return.")
    record = lg.end_call()
    assert record["score_pending"] is False


def test_judge_disabled_score_equals_escalation_score(tmp_path):
    lg = make_logger(tmp_path, llm_judge_enabled=False)
    lg.start_call("c-031")
    lg.log_agent_response("All done.")
    record = lg.end_call()
    # no escalation → esc_score=1.0; judge disabled → score = 1.0
    assert record["score"] == record["escalation_score"]
    assert record["score"] == 1.0


# ── Async judge callback ──────────────────────────────────────────────────────

def test_judge_callback_updates_record_and_clears_pending(tmp_path):
    calls_dir = tmp_path / "calls"
    logs_dir = tmp_path / "logs"
    calls_dir.mkdir()
    logs_dir.mkdir()

    lg = CallLogger(config=None, calls_dir=str(calls_dir), logs_dir=str(logs_dir))
    lg.start_call("c-judge-01", model_used="local")
    lg.log_agent_response("Your refund is processed.")
    record = lg.end_call()
    assert record["score_pending"] is True

    class FakeLLM:
        async def call(self, system, messages, tools):
            return ("0.92", [], None)

    asyncio.get_event_loop().run_until_complete(
        lg.dispatch_llm_judge(
            call_id="c-judge-01",
            transcript=record["transcript"],
            escalation_score=record["escalation_score"],
            llm_provider=FakeLLM(),
        )
    )

    updated = json.loads((calls_dir / "c-judge-01.json").read_text())
    assert updated["score_pending"] is False
    assert updated["llm_judge_score"] == pytest.approx(0.92, abs=0.01)
    # final = 0.30 * 1.0 + 0.70 * 0.92 = 0.944
    assert abs(updated["score"] - 0.944) < 0.01


def test_judge_callback_falls_back_on_failure(tmp_path):
    calls_dir = tmp_path / "calls"
    logs_dir = tmp_path / "logs"
    calls_dir.mkdir()
    logs_dir.mkdir()

    lg = CallLogger(config=None, calls_dir=str(calls_dir), logs_dir=str(logs_dir))
    lg.start_call("c-judge-02")
    record = lg.end_call()
    esc_score = record["escalation_score"]

    class BrokenLLM:
        async def call(self, system, messages, tools):
            raise RuntimeError("LLM unavailable")

    asyncio.get_event_loop().run_until_complete(
        lg.dispatch_llm_judge(
            call_id="c-judge-02",
            transcript=[],
            escalation_score=esc_score,
            llm_provider=BrokenLLM(),
        )
    )

    updated = json.loads((calls_dir / "c-judge-02.json").read_text())
    assert updated["score_pending"] is False
    assert updated["llm_judge_score"] is None
    assert updated["score"] == esc_score  # fallback to escalation score


def test_judge_appends_delta_to_jsonl(tmp_path):
    calls_dir = tmp_path / "calls"
    logs_dir = tmp_path / "logs"
    calls_dir.mkdir()
    logs_dir.mkdir()

    lg = CallLogger(config=None, calls_dir=str(calls_dir), logs_dir=str(logs_dir))
    lg.start_call("c-judge-03")
    record = lg.end_call()

    class FakeLLM:
        async def call(self, system, messages, tools):
            return ("0.80", [], None)

    asyncio.get_event_loop().run_until_complete(
        lg.dispatch_llm_judge(
            call_id="c-judge-03",
            transcript=[],
            escalation_score=record["escalation_score"],
            llm_provider=FakeLLM(),
        )
    )

    lines = (logs_dir / "calls.jsonl").read_text().strip().splitlines()
    assert len(lines) == 2  # original + delta
    delta = json.loads(lines[1])
    assert delta["_update"] is True
    assert delta["id"] == "c-judge-03"
    assert delta["score_pending"] is False
