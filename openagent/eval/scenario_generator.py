"""Auto-generate eval scenarios from policy documents."""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


async def generate_scenarios(
    policy_store,
    llm_provider,
    num_scenarios: int = 50,
) -> List[Dict[str, Any]]:
    """
    Reads policy docs and auto-generates test scenarios.
    Each scenario tests a specific policy rule.

    This automates what Giga's Atlas does manually.
    """
    all_chunks = policy_store.get_all_chunks(namespace="policies")
    if not all_chunks:
        logger.warning("No policy chunks found — cannot generate scenarios")
        return []

    # Cap for context window
    policy_text = "\n---\n".join(all_chunks[:50])

    prompt = f"""Given these company policies:

{policy_text}

Generate {num_scenarios} customer support call scenarios.
Each scenario should test a specific policy rule.

For each scenario, provide:
1. A category (refund, cancellation, order_status, complaint, escalation)
2. Difficulty level (easy, medium, hard)
3. 1-3 customer messages that set up the scenario
4. The expected agent actions (which tools should be called)
5. The correct outcome (what should happen)
6. Any edge cases being tested

Return ONLY a valid JSON array matching this exact structure, nothing else:
[{{
    "id": "S-001",
    "category": "refund",
    "difficulty": "easy",
    "conversation": [{{"role": "user", "content": "..."}}],
    "expected_actions": ["lookup_order", "check_refund_eligibility"],
    "correct_outcome": "full_refund",
    "edge_case": "within 30-day window"
}}]"""

    try:
        response = await llm_provider.generate(prompt, max_tokens=4000)
        # Extract JSON array from response
        response = response.strip()
        if response.startswith("```"):
            lines = response.split("\n")
            response = "\n".join(
                line for line in lines if not line.startswith("```")
            )
        scenarios = json.loads(response)
        if not isinstance(scenarios, list):
            raise ValueError("Response is not a JSON array")
        logger.info(f"Generated {len(scenarios)} scenarios")
        return scenarios
    except json.JSONDecodeError as exc:
        logger.error(f"Failed to parse generated scenarios JSON: {exc}")
        return []
    except Exception as exc:
        logger.error(f"Scenario generation failed: {exc}")
        return []


def save_scenarios(
    scenarios: List[Dict[str, Any]],
    output_path: str = "eval/scenarios.json",
) -> None:
    """Save generated scenarios to JSON file."""
    from pathlib import Path
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(scenarios, indent=2), encoding="utf-8")
    logger.info(f"Saved {len(scenarios)} scenarios to {output_path}")
