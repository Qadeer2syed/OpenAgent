"""Intent classification → scenario load.

Scenarios are loaded deterministically from YAML — NOT embedded.
Classification uses the LLM to match user intent to scenario triggers.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from ..config.schema import ScenarioConfig

logger = logging.getLogger(__name__)


class ScenarioRouter:
    """
    Classifies user intent and loads the matching scenario flow.

    Scenarios are loaded from config/scenarios/*.yaml at startup.
    Classification sends the user's first message + scenario triggers to the LLM.
    If no scenario matches, falls back per agent.yaml scenarios.fallback_behavior.
    """

    def __init__(
        self,
        scenarios: List[ScenarioConfig],
        llm_provider,
        fallback_behavior: str = "freeform",
    ):
        self._scenarios = scenarios
        self._llm = llm_provider
        self._fallback_behavior = fallback_behavior

    async def classify(self, user_text: str) -> Optional[ScenarioConfig]:
        """
        Classify user intent and return the matching scenario, or None if no match.

        Uses the LLM with a structured prompt to compare the user's message
        against scenario trigger descriptions.
        """
        if not self._scenarios:
            return None

        triggers_text = "\n".join(
            f"{i+1}. {s.name}: {s.trigger}"
            for i, s in enumerate(self._scenarios)
        )

        prompt = (
            f"A customer support agent received this message:\n"
            f'"{user_text}"\n\n'
            f"Available conversation flows:\n{triggers_text}\n\n"
            f"Which flow number matches the customer's intent? "
            f"Reply with ONLY the number (1-{len(self._scenarios)}), "
            f"or 0 if none match."
        )

        try:
            response = await self._llm.generate(prompt, max_tokens=10, temperature=0.0)
            choice = int(response.strip().split()[0])
        except (ValueError, IndexError):
            logger.debug(f"ScenarioRouter: could not parse LLM response, returning None")
            return None

        if choice == 0 or choice > len(self._scenarios):
            return None

        matched = self._scenarios[choice - 1]
        logger.info(f"ScenarioRouter: matched scenario '{matched.name}' for intent: {user_text[:50]}")
        return matched

    def should_escalate_on_no_match(self) -> bool:
        return self._fallback_behavior == "escalate"

    def get_all_scenarios(self) -> List[ScenarioConfig]:
        return list(self._scenarios)
