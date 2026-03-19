"""Tool executor — shared httpx client, error handling, retry, parallel tool calls."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from ..config.schema import ToolConfig
from ..ingestion.policy_store import PolicyStore
from .rule_engine import RuleEngine

logger = logging.getLogger(__name__)


class ToolExecutor:
    """
    Executes tool calls by making HTTP requests to the configured APIs.
    Built-in tools (check_policy, check_rule, escalate_to_human) are handled internally.

    Uses a shared AsyncClient for connection pooling — avoids per-call TCP/TLS handshake.
    Single retry on 429/503 with 1-second backoff.
    """

    def __init__(
        self,
        tools: List[ToolConfig],
        policy_store: PolicyStore,
        rule_engine: RuleEngine,
        call_logger=None,
        project_root: Optional[Path] = None,
    ):
        self._tools: Dict[str, ToolConfig] = {t.name: t for t in tools}
        self._policy_store = policy_store
        self._rule_engine = rule_engine
        self._call_logger = call_logger
        self._project_root: Path = project_root or Path.cwd()

        # Shared client — connection pooling avoids per-request TCP handshake
        self._client = httpx.AsyncClient(
            timeout=10.0,
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
            ),
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def execute(self, tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a single tool call. Returns a structured result dict."""
        start_time = time.perf_counter()

        result = await self._dispatch(tool_name, args)

        elapsed_ms = round((time.perf_counter() - start_time) * 1000)
        if self._call_logger:
            self._call_logger.log_tool_call(tool_name, args, result, elapsed_ms)

        return result

    async def execute_parallel(
        self, tool_calls: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        Execute multiple tool calls, parallelizing where there are no depends_on chains.

        Tools with depends_on are executed after their dependency resolves.
        Independent tools fire simultaneously with asyncio.gather().
        """
        # Build dependency graph
        pending = list(tool_calls)
        completed: Dict[str, Any] = {}  # tool_name → result
        ordered_results: List[Dict[str, Any]] = []

        while pending:
            # Find all tools whose dependencies are satisfied
            ready = []
            still_pending = []
            for call in pending:
                tool_cfg = self._tools.get(call["name"])
                dep = tool_cfg.depends_on if tool_cfg else None
                if dep is None or dep in completed:
                    ready.append(call)
                else:
                    still_pending.append(call)

            if not ready:
                # Circular dependency or missing dependency — execute remaining sequentially
                for call in still_pending:
                    result = await self.execute(call["name"], call.get("args", {}))
                    completed[call["name"]] = result
                    ordered_results.append({"call": call, "result": result})
                break

            # Execute ready tools in parallel
            tasks = [
                self.execute(call["name"], call.get("args", {}))
                for call in ready
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            for call, result in zip(ready, results):
                if isinstance(result, Exception):
                    result = {"error": True, "status": None, "message": str(result)}
                completed[call["name"]] = result
                ordered_results.append({"call": call, "result": result})

            pending = still_pending

        return ordered_results

    async def _dispatch(self, tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        # ── Built-in tools ──────────────────────────────────────────────────

        if tool_name == "check_policy":
            query = args.get("query", "")
            namespace = args.get("namespace", "policies")
            top_k = args.get("top_k", 5)
            excerpts = self._policy_store.search(query, namespace=namespace, top_k=top_k)
            return {"policy_excerpts": excerpts}

        if tool_name == "check_rule":
            rule_name = args.get("rule_name", "")
            facts = args.get("facts", {})
            return self._rule_engine.evaluate(rule_name, facts)

        if tool_name == "escalate_to_human":
            return {
                "escalated": True,
                "reason": args.get("reason", ""),
                "priority": args.get("priority", "normal"),
            }

        if tool_name == "initiate_secondary_call":
            # Handled by CallManager — return placeholder here
            return {
                "secondary_call_initiated": True,
                "target": args.get("target", ""),
                "query": args.get("query", ""),
            }

        # ── Configured tools ─────────────────────────────────────────────────

        tool = self._tools.get(tool_name)
        if tool is None:
            return {"error": True, "status": None, "message": f"Unknown tool: {tool_name}"}

        # Mock mode
        if tool.type == "mock" or tool.trigger == "mock":
            return self._load_mock(tool, args)

        if not tool.endpoint:
            return {"error": True, "status": None, "message": f"Tool {tool_name} has no endpoint configured"}

        return await self._http_execute(tool, args)

    async def _http_execute(self, tool: ToolConfig, args: Dict[str, Any]) -> Dict[str, Any]:
        """Make the real HTTP request with one retry on 429/503."""
        try:
            url = self._build_url(tool.endpoint, args)
        except KeyError as exc:
            return {"error": True, "status": None, "message": f"Missing URL parameter: {exc}"}

        headers = self._build_auth_headers(tool)

        last_exc = None
        for attempt in range(2):  # 0 = first try, 1 = single retry
            try:
                if tool.method == "GET":
                    resp = await self._client.get(url, headers=headers)
                elif tool.method == "POST":
                    resp = await self._client.post(url, headers=headers, json=args)
                elif tool.method == "PUT":
                    resp = await self._client.put(url, headers=headers, json=args)
                elif tool.method == "PATCH":
                    resp = await self._client.patch(url, headers=headers, json=args)
                elif tool.method == "DELETE":
                    resp = await self._client.delete(url, headers=headers)
                else:
                    return {"error": True, "status": None, "message": f"Unsupported method: {tool.method}"}

                resp.raise_for_status()

            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                if attempt == 0 and status in (429, 503):
                    await asyncio.sleep(1.0)
                    continue
                return {
                    "error": True,
                    "status": status,
                    "message": f"HTTP {status}: {exc.response.text[:200]}",
                }
            except httpx.RequestError as exc:
                if attempt == 0:
                    await asyncio.sleep(0.5)
                    continue
                return {"error": True, "status": None, "message": f"Request failed: {exc}"}
            else:
                break

        try:
            raw = resp.json()
        except Exception:
            raw = {"body": resp.text}

        # Apply response mapping if configured
        if tool.response_mapping:
            return self._apply_response_mapping(raw, tool.response_mapping)
        return raw

    @staticmethod
    def _build_url(endpoint: str, args: Dict[str, Any]) -> str:
        """Substitute {param} placeholders in endpoint URL."""
        return endpoint.format(**args)

    @staticmethod
    def _build_auth_headers(tool: ToolConfig) -> Dict[str, str]:
        headers: Dict[str, str] = {}
        if tool.auth == "bearer_token" and tool.auth_token:
            headers["Authorization"] = f"Bearer {tool.auth_token}"
        return headers

    @staticmethod
    def _apply_response_mapping(raw: Any, mapping: Dict[str, str]) -> Dict[str, Any]:
        """Apply JSONPath-lite response mappings ($.key or $.key[*].field)."""
        result: Dict[str, Any] = {}
        for field_name, path in mapping.items():
            try:
                value = _jsonpath_extract(raw, path)
            except Exception:
                value = None
            result[field_name] = value
        return result

    def _load_mock(self, tool: ToolConfig, args: Dict[str, Any]) -> Dict[str, Any]:
        """Load mock data from file. Path is resolved relative to project root."""
        mock_file = tool.mock_data_file
        if not mock_file:
            return {"mock": True, "args": args}
        mock_path = Path(mock_file)
        if not mock_path.is_absolute():
            mock_path = self._project_root / mock_path
        if not mock_path.exists():
            return {"error": True, "status": None, "message": f"Mock file not found: {mock_path}"}
        try:
            data = json.loads(mock_path.read_text())
            return data if isinstance(data, dict) else {"data": data}
        except Exception as exc:
            return {"error": True, "status": None, "message": str(exc)}


def _jsonpath_extract(data: Any, path: str) -> Any:
    """Very lightweight JSONPath extraction supporting:
    $.key, $.key.subkey, $.key[*].field
    """
    if not path.startswith("$"):
        return None
    parts = path.lstrip("$").lstrip(".").split(".")
    current = data
    for part in parts:
        if not part:
            continue
        if part.endswith("[*]"):
            key = part[:-3]
            current = current.get(key, []) if isinstance(current, dict) else []
        elif isinstance(current, list):
            current = [item.get(part) if isinstance(item, dict) else None for item in current]
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current
