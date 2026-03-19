"""Tests for Recommender: draft config changes per classification type."""
import asyncio
import json
import pytest
from openagent.insights.recommender import Recommender

FAKE_INSIGHT = {
    "problem_description": "No item-level refund path.",
    "recommended_fix": "Add a partial item refund policy.",
}
FAKE_CLASSIFICATION = {
    "type": "knowledge_gap",
    "explanation": "No policy covers partial refunds.",
    "affected_file": None,
}
FAKE_CONFIG = {
    "policies": {"refund-policy.md": "# Refund Policy\nFull order refunds only."},
    "scenarios": {},
    "rules": {},
}


def make_llm(response_text="# New Policy\n\nContent here."):
    class FakeLLM:
        async def call(self, system, messages, tools):
            return (response_text, [], None)
    return FakeLLM()


def test_knowledge_gap_creates_new_file(tmp_path):
    rec = Recommender(llm_provider=make_llm(), config_root=tmp_path)
    result = asyncio.get_event_loop().run_until_complete(
        rec.draft(FAKE_INSIGHT, FAKE_CLASSIFICATION, FAKE_CONFIG)
    )
    assert result["action"] == "create"
    assert result["draft"]["is_new_file"] is True
    assert result["draft"]["original_content"] is None
    assert result["file_path"].startswith("config/policies/")
    assert result["draft"]["content"] == "# New Policy\n\nContent here."


def test_policy_modification_edits_existing_file(tmp_path):
    classification = {
        "type": "policy_modification",
        "explanation": "Policy too restrictive.",
        "affected_file": "refund-policy.md",
    }
    rec = Recommender(llm_provider=make_llm("# Updated Policy\n\nNew content."), config_root=tmp_path)
    result = asyncio.get_event_loop().run_until_complete(
        rec.draft(FAKE_INSIGHT, classification, FAKE_CONFIG)
    )
    assert result["action"] == "edit"
    assert result["draft"]["is_new_file"] is False
    assert result["draft"]["original_content"] == "# Refund Policy\nFull order refunds only."
    assert result["file_path"] == "config/policies/refund-policy.md"


def test_rule_error_targets_rules_dir(tmp_path):
    classification = {
        "type": "rule_error",
        "explanation": "Rule wrong.",
        "affected_file": "shipping-rules.json",
    }
    config = {
        "policies": {},
        "scenarios": {},
        "rules": {"shipping-rules.json": json.dumps({"rules": []})},
    }
    rec = Recommender(llm_provider=make_llm('{"rules": []}'), config_root=tmp_path)
    result = asyncio.get_event_loop().run_until_complete(
        rec.draft(FAKE_INSIGHT, classification, config)
    )
    assert result["file_path"] == "config/rules/shipping-rules.json"
    assert result["action"] == "edit"


def test_model_failure_returns_none_draft(tmp_path):
    classification = {
        "type": "model_failure",
        "explanation": "Agent error.",
        "affected_file": None,
    }
    rec = Recommender(llm_provider=make_llm(), config_root=tmp_path)
    result = asyncio.get_event_loop().run_until_complete(
        rec.draft(FAKE_INSIGHT, classification, FAKE_CONFIG)
    )
    assert result["file_path"] is None
    assert result["action"] is None
    assert result["draft"] is None


def test_workflow_gap_targets_scenarios_dir(tmp_path):
    classification = {
        "type": "workflow_gap",
        "explanation": "Missing retry step.",
        "affected_file": None,
    }
    rec = Recommender(llm_provider=make_llm("name: upload\ntrigger: upload"), config_root=tmp_path)
    result = asyncio.get_event_loop().run_until_complete(
        rec.draft(FAKE_INSIGHT, classification, FAKE_CONFIG)
    )
    assert result["file_path"].startswith("config/scenarios/")
    assert result["action"] == "create"
