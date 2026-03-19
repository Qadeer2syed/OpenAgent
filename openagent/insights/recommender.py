"""Recommender — drafts config changes per classification type."""
from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_DIR_MAP = {
    "knowledge_gap": "config/policies",
    "policy_modification": "config/policies",
    "workflow_gap": "config/scenarios",
    "rule_error": "config/rules",
}

_EXT_MAP = {
    "knowledge_gap": ".md",
    "policy_modification": ".md",
    "workflow_gap": ".yaml",
    "rule_error": ".json",
}

_PROMPTS = {
    "knowledge_gap": (
        "Write a new {ext} policy file for this situation.\n"
        "Problem: {problem}\nFix: {fix}\n"
        "{style_ref}"
        "Output ONLY the complete file content, no preamble."
    ),
    "policy_modification": (
        "Rewrite the following policy file to fix this problem.\n"
        "Problem: {problem}\nFix: {fix}\n"
        "Current content:\n{original}\n"
        "Output ONLY the complete updated file content."
    ),
    "workflow_gap": (
        "Write a scenario YAML file for this situation.\n"
        "Problem: {problem}\nFix: {fix}\n"
        "{style_ref}"
        "Output ONLY the complete YAML content."
    ),
    "rule_error": (
        "Fix the following rule JSON file.\n"
        "Problem: {problem}\nFix: {fix}\n"
        "Current content:\n{original}\n"
        "Output ONLY the corrected JSON."
    ),
}


class Recommender:
    def __init__(self, llm_provider: Any, config_root: Optional[Path] = None):
        self._llm = llm_provider
        self._config_root = Path(config_root) if config_root else Path.cwd()

    async def draft(
        self,
        insight: Dict[str, Any],
        classification: Dict[str, Any],
        current_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        rec_type = classification["type"]

        if rec_type == "model_failure":
            return {"file_path": None, "action": None, "draft": None}

        affected_file = classification.get("affected_file")
        is_edit = affected_file is not None
        action = "edit" if is_edit else "create"
        target_dir = _DIR_MAP[rec_type]
        ext = _EXT_MAP[rec_type]

        # Get original content for edits
        original_content: Optional[str] = None
        if is_edit:
            original_content = _get_file_content(rec_type, affected_file, current_config)
            file_path = f"{target_dir}/{affected_file}"
        else:
            slug = _slugify(insight.get("problem_description", "recommendation"))
            file_path = f"{target_dir}/{slug}{ext}"

        # Build prompt
        style_ref = _get_style_ref(rec_type, current_config) if not is_edit else ""
        prompt = _PROMPTS[rec_type].format(
            ext=ext.lstrip("."),
            problem=insight.get("problem_description", ""),
            fix=insight.get("recommended_fix", ""),
            original=original_content or "",
            style_ref=style_ref,
        )
        messages = [{"role": "user", "content": prompt}]
        response = await self._llm.call(
            system="You are an AI agent configuration writer.",
            messages=messages,
            tools=[],
        )
        content = response[0] if isinstance(response, tuple) else str(response)

        return {
            "file_path": file_path,
            "action": action,
            "draft": {
                "content": content,
                "is_new_file": not is_edit,
                "original_content": original_content,
            },
        }


def _get_file_content(
    rec_type: str, filename: str, current_config: Dict[str, Any]
) -> Optional[str]:
    key_map = {
        "policy_modification": "policies",
        "workflow_gap": "scenarios",
        "rule_error": "rules",
    }
    section_key = key_map.get(rec_type, "policies")
    return current_config.get(section_key, {}).get(filename)


def _get_style_ref(rec_type: str, current_config: Dict[str, Any]) -> str:
    key_map = {
        "knowledge_gap": "policies",
        "workflow_gap": "scenarios",
    }
    section_key = key_map.get(rec_type, "policies")
    files = current_config.get(section_key, {})
    if not files:
        return ""
    example_name, example_content = next(iter(files.items()))
    return f"Style reference (existing file {example_name}):\n{str(example_content)[:500]}\n\n"


def _slugify(text: str) -> str:
    slug = text.lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug[:60] or "recommendation"
