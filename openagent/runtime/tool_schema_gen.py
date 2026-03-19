"""tools.yaml → LLM tool schemas.

Only on_demand and builtin tools are exposed to the LLM.
on_call_start tools are invisible to the LLM — they fire automatically.
"""

from __future__ import annotations

from typing import Any, Dict, List

from ..config.schema import ToolConfig


def generate_tool_schemas(tools: List[ToolConfig]) -> List[Dict[str, Any]]:
    """
    Convert ToolConfig list into the format Claude/OpenAI expects.

    on_call_start tools are excluded — they run before the agent speaks
    and their results are injected into context, not surfaced as tool options.
    """
    schemas = []

    for tool in tools:
        # Only expose on_demand and builtin tools to the LLM
        trigger = tool.trigger or "on_demand"
        tool_type = tool.type or ""
        if trigger == "on_call_start" or tool_type == "mock":
            continue

        schema: Dict[str, Any] = {
            "name": tool.name,
            "description": tool.description,
            "input_schema": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        }

        for param_name, param_def in tool.parameters.items():
            prop: Dict[str, Any] = {"type": param_def.type}
            if param_def.description:
                prop["description"] = param_def.description
            if param_def.enum:
                prop["enum"] = param_def.enum
            schema["input_schema"]["properties"][param_name] = prop
            if param_def.required:
                schema["input_schema"]["required"].append(param_name)

        schemas.append(schema)

    # Always add built-in check_policy tool
    schemas.append({
        "name": "check_policy",
        "description": (
            "Search the company's policy documents for information relevant to the current issue. "
            "Use this when you need to verify a business rule, check eligibility, or find "
            "specific policy details."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "What policy information you need, e.g. 'return policy for electronics after 30 days'",
                }
            },
            "required": ["query"],
        },
    })

    # Always add built-in check_rule tool
    schemas.append({
        "name": "check_rule",
        "description": (
            "Evaluate a structured business rule deterministically. "
            "Use when you need to check eligibility, pricing rules, or any "
            "exact business logic defined in the rules configuration."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "rule_name": {
                    "type": "string",
                    "description": "The name of the rule file to evaluate (e.g. 'refund_eligibility')",
                },
                "facts": {
                    "type": "object",
                    "description": "Key-value pairs to evaluate against the rule conditions",
                },
            },
            "required": ["rule_name", "facts"],
        },
    })

    return schemas


def schemas_to_openai_format(schemas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Convert generic schema format to OpenAI function calling format."""
    return [
        {
            "type": "function",
            "function": {
                "name": s["name"],
                "description": s.get("description", ""),
                "parameters": s.get("input_schema", {"type": "object", "properties": {}}),
            },
        }
        for s in schemas
    ]
