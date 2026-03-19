"""on_call_start tool firing and RAG pre-warming."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

from ..config.schema import ToolConfig
from .tool_executor import ToolExecutor

logger = logging.getLogger(__name__)


class PrefetchEngine:
    """
    Fires on_call_start tools in dependency order when a call connects.
    Results are injected into agent context before the agent speaks.
    These tools are invisible to the LLM — not in tool schemas.

    Also pre-warms the RAG cache when a scenario is matched.
    """

    def __init__(self, executor: ToolExecutor, on_call_start_tools: List[ToolConfig]):
        self._executor = executor
        self._on_call_start_tools = on_call_start_tools

    async def run_on_call_start(
        self, caller_context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Fire all on_call_start tools in dependency order.
        Returns a merged context dict with all injected values.
        """
        if not self._on_call_start_tools:
            return {}

        # Build execution order respecting depends_on chains
        ordered = _topological_sort(self._on_call_start_tools)

        accumulated_context: Dict[str, Any] = dict(caller_context)
        results: Dict[str, Any] = {}

        # Execute in levels (each level can run in parallel)
        for level in ordered:
            tasks = []
            for tool in level:
                # Merge caller context + accumulated results into args
                args = {**accumulated_context}
                tasks.append((tool, self._executor.execute(tool.name, args)))

            level_results = await asyncio.gather(
                *[task for _, task in tasks], return_exceptions=True
            )

            for (tool, _), result in zip(tasks, level_results):
                if isinstance(result, Exception):
                    logger.warning(f"on_call_start tool '{tool.name}' failed: {result}")
                    result = {}
                results[tool.name] = result

                # Inject response_mapping values into accumulated context
                if tool.injects_context and isinstance(result, dict):
                    for mapped_key, json_path in tool.response_mapping.items():
                        # Simple extraction: use the mapped key directly
                        from .tool_executor import _jsonpath_extract
                        value = _jsonpath_extract(result, json_path)
                        if value is not None:
                            accumulated_context[mapped_key] = value

        logger.info(
            f"on_call_start: fired {len(self._on_call_start_tools)} tools, "
            f"injected {len(accumulated_context)} context keys"
        )
        return accumulated_context

    async def prewarm_scenario_docs(
        self,
        scenario_supporting_docs: List[str],
        policy_store,
    ) -> None:
        """
        Pre-fetch supporting docs for a matched scenario.
        Results are cached in the policy_store LRU cache.
        Runs as a background task — doesn't block the agent.
        """
        for doc_name in scenario_supporting_docs:
            asyncio.create_task(
                self._fetch_doc(doc_name, policy_store)
            )

    @staticmethod
    async def _fetch_doc(doc_name: str, policy_store) -> None:
        try:
            policy_store.search(doc_name, namespace="supporting_docs", top_k=3)
            logger.debug(f"Pre-warmed doc: {doc_name}")
        except Exception as exc:
            logger.debug(f"Pre-warm failed for {doc_name}: {exc}")


def _topological_sort(tools: List[ToolConfig]) -> List[List[ToolConfig]]:
    """
    Return tools grouped into levels.
    Level 0 = no dependencies, level 1 = depends on level 0, etc.
    Tools within a level can run in parallel.
    """
    tool_map = {t.name: t for t in tools}
    in_degree: Dict[str, int] = {t.name: 0 for t in tools}
    dependents: Dict[str, List[str]] = {t.name: [] for t in tools}

    for tool in tools:
        if tool.depends_on and tool.depends_on in tool_map:
            in_degree[tool.name] += 1
            dependents[tool.depends_on].append(tool.name)

    levels: List[List[ToolConfig]] = []
    ready = [t for t in tools if in_degree[t.name] == 0]

    while ready:
        levels.append(ready)
        next_ready = []
        for tool in ready:
            for dep_name in dependents[tool.name]:
                in_degree[dep_name] -= 1
                if in_degree[dep_name] == 0:
                    next_ready.append(tool_map[dep_name])
        ready = next_ready

    # If there are remaining tools (circular deps), append them as a final level
    remaining = [t for t in tools if in_degree[t.name] > 0]
    if remaining:
        logger.warning(f"Circular dependency in on_call_start tools: {[t.name for t in remaining]}")
        levels.append(remaining)

    return levels
