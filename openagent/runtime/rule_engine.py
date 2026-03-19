"""JSON rule evaluation — deterministic, no embedding, exact key-based lookup."""

from __future__ import annotations

import operator
import re
from typing import Any, Dict, List, Optional

from ..config.schema import RuleFile


class RuleEngine:
    """
    Evaluates JSON business rules deterministically.

    Rules are loaded once at startup from config/rules/*.json.
    Evaluation is pure Python — no vector search, no semantic fuzziness.
    Critical for regulated industries where business rules must be applied exactly.
    """

    def __init__(self, rules: Dict[str, RuleFile]):
        self._rules: Dict[str, RuleFile] = rules

    def evaluate(self, rule_name: str, facts: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluate a rule against provided facts.

        Returns the matched rule's result dict, or the default if no rule matches.
        If the rule_name is not found, returns an error dict.
        """
        rule_file = self._rules.get(rule_name)
        if rule_file is None:
            return {
                "error": True,
                "message": f"Rule '{rule_name}' not found. Available rules: {list(self._rules.keys())}",
            }

        for rule_entry in rule_file.rules:
            if self._matches(rule_entry.condition, facts):
                return {"matched": True, "rule": rule_name, **rule_entry.result}

        # No rule matched — return default
        default = rule_file.default
        return {"matched": False, "rule": rule_name, **default}

    @staticmethod
    def _matches(condition: Dict[str, Any], facts: Dict[str, Any]) -> bool:
        """Check if all conditions in a rule entry match the provided facts."""
        for key, condition_value in condition.items():
            fact_value = facts.get(key)
            if fact_value is None:
                return False

            if not _evaluate_condition(fact_value, str(condition_value)):
                return False
        return True


_COMPARISON_RE = re.compile(r"^(<=|>=|<|>|!=|=)(.+)$")


def _evaluate_condition(fact_value: Any, condition_str: str) -> bool:
    """
    Evaluate a single condition string against a fact value.

    Supports:
    - Exact match: "electronics" matches "electronics"
    - Comparisons: "<=30", ">30", ">=0", "<100", "!=active"
    - Numeric comparisons when both sides are numeric
    """
    condition_str = condition_str.strip()

    match = _COMPARISON_RE.match(condition_str)
    if match:
        op_str, rhs_str = match.group(1), match.group(2).strip()
        return _compare(fact_value, op_str, rhs_str)

    # Exact match (case-insensitive for strings)
    if isinstance(fact_value, str):
        return fact_value.lower() == condition_str.lower()
    return str(fact_value) == condition_str


def _compare(lhs: Any, op_str: str, rhs_str: str) -> bool:
    """Numeric or string comparison."""
    ops = {
        "<=": operator.le,
        ">=": operator.ge,
        "<": operator.lt,
        ">": operator.gt,
        "!=": operator.ne,
        "=": operator.eq,
    }
    op_fn = ops.get(op_str)
    if op_fn is None:
        return False

    # Try numeric comparison
    try:
        lhs_num = float(lhs)
        rhs_num = float(rhs_str)
        return op_fn(lhs_num, rhs_num)
    except (ValueError, TypeError):
        pass

    # Fall back to string comparison
    return op_fn(str(lhs).lower(), rhs_str.lower())
