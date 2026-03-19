"""Tests for Classifier: root cause type determination."""
import asyncio
import json
import pytest
from openagent.insights.classifier import Classifier

FAKE_CONFIG = {
    "policies": {"refund-policy.md": "# Refund Policy"},
    "scenarios": {},
    "rules": {},
}

FAKE_INSIGHT = {
    "problem_description": "No item-level refund path.",
    "what_went_wrong": "Agent defaulted to full-order flow.",
    "missing_element": "Item-level refund policy",
    "recommended_fix": "Create a new policy for partial item refunds.",
}


def make_llm(response: dict):
    class FakeLLM:
        async def call(self, system, messages, tools):
            return (json.dumps(response), [], None)
    return FakeLLM()


def test_classifier_returns_type_and_explanation():
    llm = make_llm({
        "type": "knowledge_gap",
        "explanation": "No policy covers partial refunds.",
        "affected_file": None,
    })
    classifier = Classifier(llm_provider=llm)
    result = asyncio.get_event_loop().run_until_complete(
        classifier.classify(FAKE_INSIGHT, FAKE_CONFIG)
    )
    assert result["type"] == "knowledge_gap"
    assert "explanation" in result


def test_classifier_returns_affected_file_for_edit():
    llm = make_llm({
        "type": "policy_modification",
        "explanation": "Refund policy is too restrictive.",
        "affected_file": "refund-policy.md",
    })
    classifier = Classifier(llm_provider=llm)
    result = asyncio.get_event_loop().run_until_complete(
        classifier.classify(FAKE_INSIGHT, FAKE_CONFIG)
    )
    assert result["affected_file"] == "refund-policy.md"


def test_classifier_includes_config_in_prompt():
    prompts = []

    class CapturingLLM:
        async def call(self, system, messages, tools):
            prompts.append(messages[0]["content"])
            return (json.dumps({"type": "knowledge_gap", "explanation": "x",
                                "affected_file": None}), [], None)

    classifier = Classifier(llm_provider=CapturingLLM())
    asyncio.get_event_loop().run_until_complete(
        classifier.classify(FAKE_INSIGHT, FAKE_CONFIG)
    )
    assert "refund-policy.md" in prompts[0]
    assert "No item-level refund path" in prompts[0]


def test_classifier_model_failure_type():
    llm = make_llm({
        "type": "model_failure",
        "explanation": "Agent had correct config but made an error.",
        "affected_file": None,
    })
    classifier = Classifier(llm_provider=llm)
    result = asyncio.get_event_loop().run_until_complete(
        classifier.classify(FAKE_INSIGHT, FAKE_CONFIG)
    )
    assert result["type"] == "model_failure"
    assert result["affected_file"] is None
