"""Tests for training dataset building.

Covers: score_pending filter, min_score filter, cloud distillation,
and ChatML format output.
"""

import json
from pathlib import Path

import pytest
from openagent.training.dataset import build_training_dataset, _load_qualifying_calls


def write_call(directory: Path, call_id: str, score: float, score_pending: bool = False,
               model_used: str = "local"):
    """Helper: write a minimal call record to disk."""
    directory.mkdir(parents=True, exist_ok=True)
    record = {
        "id": call_id,
        "score": score,
        "score_pending": score_pending,
        "model_used": model_used,
        "transcript": [
            {"role": "user", "content": "I need help with my bill."},
            {"role": "assistant", "content": "I can help with that."},
        ],
        "action_trace": [],
        "tools_used": [],
    }
    (directory / f"{call_id}.json").write_text(json.dumps(record), encoding="utf-8")


# ── score_pending filter ──────────────────────────────────────────────────────

def test_skips_calls_with_score_pending_true(tmp_path):
    calls_dir = tmp_path / "calls"
    write_call(calls_dir, "c-001", score=0.9, score_pending=True)
    write_call(calls_dir, "c-002", score=0.9, score_pending=False)

    examples = build_training_dataset(calls_dir=str(calls_dir), min_score=0.8)
    assert len(examples) == 1  # only c-002


def test_all_pending_returns_empty(tmp_path):
    calls_dir = tmp_path / "calls"
    for i in range(5):
        write_call(calls_dir, f"c-{i}", score=0.95, score_pending=True)

    examples = build_training_dataset(calls_dir=str(calls_dir), min_score=0.8)
    assert examples == []


# ── min_score filter ──────────────────────────────────────────────────────────

def test_skips_calls_below_min_score(tmp_path):
    calls_dir = tmp_path / "calls"
    write_call(calls_dir, "c-high", score=0.9, score_pending=False)
    write_call(calls_dir, "c-low", score=0.5, score_pending=False)

    examples = build_training_dataset(calls_dir=str(calls_dir), min_score=0.8)
    assert len(examples) == 1


def test_none_score_is_excluded(tmp_path):
    calls_dir = tmp_path / "calls"
    calls_dir.mkdir(parents=True, exist_ok=True)
    record = {"id": "c-none", "score": None, "score_pending": False,
              "model_used": "local", "transcript": [], "action_trace": [], "tools_used": []}
    (calls_dir / "c-none.json").write_text(json.dumps(record), encoding="utf-8")

    examples = build_training_dataset(calls_dir=str(calls_dir), min_score=0.8)
    assert examples == []


def test_nonexistent_calls_dir_returns_empty():
    examples = build_training_dataset(calls_dir="/tmp/does_not_exist_oa_test", min_score=0.8)
    assert examples == []


# ── Cloud distillation ────────────────────────────────────────────────────────

def test_cloud_calls_included_when_cloud_dir_provided(tmp_path):
    local_dir = tmp_path / "calls"
    cloud_dir = tmp_path / "cloud_calls"
    write_call(local_dir, "local-001", score=0.9, score_pending=False, model_used="local")
    write_call(cloud_dir, "cloud-001", score=0.9, score_pending=False, model_used="cloud")

    examples = build_training_dataset(
        calls_dir=str(local_dir),
        cloud_calls_dir=str(cloud_dir),
        min_score=0.8,
    )
    assert len(examples) == 2


def test_cloud_calls_below_min_score_excluded(tmp_path):
    local_dir = tmp_path / "calls"
    cloud_dir = tmp_path / "cloud_calls"
    write_call(local_dir, "local-001", score=0.9, score_pending=False, model_used="local")
    write_call(cloud_dir, "cloud-bad", score=0.4, score_pending=False, model_used="cloud")

    examples = build_training_dataset(
        calls_dir=str(local_dir),
        cloud_calls_dir=str(cloud_dir),
        min_score=0.8,
    )
    assert len(examples) == 1


def test_cloud_pending_calls_excluded(tmp_path):
    local_dir = tmp_path / "calls"
    cloud_dir = tmp_path / "cloud_calls"
    write_call(cloud_dir, "cloud-pending", score=0.9, score_pending=True, model_used="cloud")

    examples = build_training_dataset(
        calls_dir=str(local_dir),
        cloud_calls_dir=str(cloud_dir),
        min_score=0.8,
    )
    assert examples == []


# ── ChatML format ─────────────────────────────────────────────────────────────

def test_output_contains_chatml_tokens(tmp_path):
    calls_dir = tmp_path / "calls"
    write_call(calls_dir, "c-fmt", score=0.9, score_pending=False)

    examples = build_training_dataset(calls_dir=str(calls_dir), min_score=0.8,
                                       system_prompt="You are a support agent.")
    assert len(examples) == 1
    text = examples[0]["text"]
    assert "<|im_start|>system" in text
    assert "<|im_start|>user" in text
    assert "<|im_start|>assistant" in text
    assert "<|im_end|>" in text


def test_output_includes_system_prompt(tmp_path):
    calls_dir = tmp_path / "calls"
    write_call(calls_dir, "c-sys", score=0.9, score_pending=False)

    examples = build_training_dataset(calls_dir=str(calls_dir), min_score=0.8,
                                       system_prompt="Custom prompt here.")
    assert "Custom prompt here." in examples[0]["text"]
