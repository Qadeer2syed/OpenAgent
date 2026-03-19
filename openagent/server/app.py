"""FastAPI server — WebSocket for voice, REST for chat.

Initializes all components from config and wires them together.
"""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from .api import router as api_router
from .config_api import config_router
from .pulse_api import pulse_router
from .insights_api import insights_router
from .ws_handler import handle_voice_websocket
from .twilio_handler import handle_twilio_websocket

logger = logging.getLogger(__name__)


def create_app(
    config_dir: Optional[Path] = None,
    project_root: Optional[Path] = None,
    mode: str = "both",
) -> FastAPI:
    """
    Create and configure the FastAPI application.

    mode: "voice", "chat", or "both"
    """
    app = FastAPI(
        title="OpenAgent",
        description="Enterprise voice agent framework",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router, prefix="/api")
    app.include_router(config_router, prefix="/api/config")
    app.include_router(pulse_router, prefix="/api/pulse")
    app.include_router(insights_router, prefix="/api/insights")

    @app.on_event("startup")
    async def startup():
        await _initialize_app(app, config_dir, project_root, mode)

    @app.on_event("shutdown")
    async def shutdown():
        await _shutdown_app(app)

    if mode in ("voice", "both"):
        @app.websocket("/ws/voice")
        async def voice_websocket(ws: WebSocket):
            await ws.accept()
            try:
                await handle_voice_websocket(ws, app.state.call_manager)
            except WebSocketDisconnect:
                logger.info("WebSocket client disconnected")
            except Exception as exc:
                logger.error(f"WebSocket error: {exc}")

        @app.websocket("/ws/twilio")
        async def twilio_websocket(ws: WebSocket):
            """Twilio Media Streams WebSocket endpoint."""
            await ws.accept()
            try:
                await handle_twilio_websocket(ws, app.state.call_manager)
            except WebSocketDisconnect:
                logger.info("Twilio WebSocket disconnected")
            except Exception as exc:
                logger.error(f"Twilio WebSocket error: {exc}")

    return app


async def _initialize_app(
    app: FastAPI,
    config_dir: Optional[Path],
    project_root: Optional[Path],
    mode: str,
) -> None:
    """Initialize all framework components."""
    from ..config.loader import load_full_config
    from ..config.prompt_compiler import compile_system_prompt
    from ..config.version_manager import VersionManager
    from ..ingestion.policy_store import PolicyStore
    from ..ingestion.registry import DocumentRegistry
    from ..observability.logger import CallLogger
    from ..providers.registry import get_llm_provider, get_stt_provider, get_tts_provider
    from ..runtime.tool_schema_gen import generate_tool_schemas
    from ..runtime.tool_executor import ToolExecutor
    from ..runtime.rule_engine import RuleEngine
    from ..runtime.agent_loop import AgentLoop
    from ..runtime.context_manager import ContextManager
    from ..runtime.scenario_router import ScenarioRouter
    from ..runtime.prefetch import PrefetchEngine
    from ..runtime.orchestrator import VoiceOrchestrator
    from ..runtime.call_manager import CallManager
    from ..runtime.chat_handler import ChatHandler

    root = project_root or Path.cwd()
    cfg_dir = config_dir or (root / "config")

    logger.info(f"Loading config from {cfg_dir}")

    # Load config — use live snapshot if available
    version_mgr = VersionManager(cfg_dir)
    live_config_dir = version_mgr.get_live_config_dir()

    full_config = load_full_config(live_config_dir, root)
    agent_config = full_config["agent"]
    tools_config = full_config["tools"]
    scenarios = full_config["scenarios"]
    rules = full_config["rules"]

    # Policy store + registry
    policy_store = PolicyStore(persist_dir=str(root / "data" / "chroma"))
    registry = DocumentRegistry(registry_path=str(root / "data" / "registry.json"))

    # Providers
    llm_cfg = agent_config.llm.model_dump()
    llm_provider = get_llm_provider(llm_cfg)

    # Tools
    tool_schemas = generate_tool_schemas(tools_config.tools)
    logger.info("Tools exposed to LLM (%d): %s", len(tool_schemas), [s["name"] for s in tool_schemas])
    rule_engine = RuleEngine(rules)
    call_logger = CallLogger(config=agent_config)
    tool_executor = ToolExecutor(
        tools=tools_config.tools,
        policy_store=policy_store,
        rule_engine=rule_engine,
        call_logger=call_logger,
        project_root=root,
    )

    # System prompt
    system_prompt = compile_system_prompt(agent_config)
    logger.info("System prompt compiled (%d chars):\n%s", len(system_prompt), system_prompt)

    # Context manager
    context_mgr = ContextManager(
        llm_provider=llm_provider,
        max_tokens=agent_config.context.max_tokens,
        warning_threshold=agent_config.context.warning_threshold,
        critical_threshold=agent_config.context.critical_threshold,
    )

    # Agent loop
    agent_loop = AgentLoop(
        llm_provider=llm_provider,
        tool_executor=tool_executor,
        system_prompt=system_prompt,
        tool_schemas=tool_schemas,
        config=agent_config,
        context_manager=context_mgr,
    )

    # Scenario router
    scenario_router = ScenarioRouter(
        scenarios=scenarios,
        llm_provider=llm_provider,
        fallback_behavior=agent_config.scenarios.fallback_behavior,
    )

    # on_call_start tools
    on_call_start_tools = [
        t for t in tools_config.tools if t.trigger == "on_call_start"
    ]
    prefetch_engine = PrefetchEngine(tool_executor, on_call_start_tools)

    # Chat handler
    chat_handler = ChatHandler(agent_loop, call_logger, agent_config, llm_provider=llm_provider)

    # Voice pipeline (only if voice mode)
    call_manager = None
    if mode in ("voice", "both") and agent_config.channels.voice:
        stt_cfg = agent_config.voice.stt.model_dump()
        tts_cfg = agent_config.voice.tts.model_dump()
        stt_provider = get_stt_provider(stt_cfg)
        tts_provider = get_tts_provider(tts_cfg)

        def orchestrator_factory(caller_context: Dict[str, Any]):
            logger_instance = CallLogger(config=agent_config)
            return VoiceOrchestrator(
                stt_provider=stt_provider,
                llm_provider=llm_provider,
                tts_provider=tts_provider,
                agent_loop=agent_loop,
                logger_instance=logger_instance,
                config=agent_config,
                prefetch_engine=prefetch_engine,
            )

        call_manager = CallManager(orchestrator_factory=orchestrator_factory)

    # Store in app state
    app.state.pulse_agents = {}
    app.state.agent_name = agent_config.name
    app.state.agent_config = agent_config
    app.state.llm_provider = llm_provider
    app.state.policy_store = policy_store
    app.state.registry = registry
    app.state.tool_executor = tool_executor
    app.state.agent_loop = agent_loop
    app.state.chat_handler = chat_handler
    app.state.call_manager = call_manager
    app.state.version_manager = version_mgr
    app.state.live_version = version_mgr.get_live_version()
    app.state.active_sessions = 0

    # Insights pipeline concurrency guard
    app.state._pipeline_running = False

    # Start insights watcher if enabled
    insights_cfg = agent_config.insights
    if insights_cfg.enabled:
        from ..insights.pipeline import InsightsPipeline
        from ..insights.store import InsightsStore
        from ..insights.watcher import InsightsWatcher

        insights_store = InsightsStore(data_dir=str(root / "data" / "insights"))
        insights_pipeline = InsightsPipeline(
            llm_provider=llm_provider,
            store=insights_store,
            calls_dir=str(root / "data" / "calls"),
            config_dir=str(cfg_dir),
            target_kpi=insights_cfg.target_kpi,
            min_cluster_size=insights_cfg.min_cluster_size,
            num_clusters=insights_cfg.num_clusters,
            window_days=insights_cfg.window_days,
        )
        watcher = InsightsWatcher(
            pipeline=insights_pipeline,
            store=insights_store,
            interval_seconds=insights_cfg.interval_minutes * 60,
            enabled=True,
        )
        app.state._insights_watcher = watcher
        app.state._insights_task = asyncio.create_task(watcher._loop())
        logger.info("Insights watcher started (interval: %d min)", insights_cfg.interval_minutes)

    logger.info(f"Agent '{agent_config.name}' initialized (mode: {mode})")


async def _shutdown_app(app: FastAPI) -> None:
    """Clean up resources on shutdown."""
    executor = getattr(app.state, "tool_executor", None)
    if executor:
        await executor.close()
    task = getattr(app.state, "_insights_task", None)
    if task and not task.done():
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    logger.info("Agent server shut down")
