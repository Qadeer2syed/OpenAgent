"""Config loader — parses and validates agent.yaml, tools.yaml, scenarios, rules.

${ENV_VAR} substitution is applied to all string values via python-dotenv.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from dotenv import load_dotenv

from .schema import (
    AgentConfig,
    RuleFile,
    ScenarioConfig,
    ToolConfig,
    ToolsConfig,
)

_ENV_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _load_dotenv(project_root: Optional[Path] = None) -> None:
    """Load .env from the project root (or cwd). Must be called before substitution."""
    root = project_root or Path.cwd()
    env_path = root / ".env"
    if env_path.exists():
        load_dotenv(dotenv_path=env_path, override=False)


def _substitute_env_vars(value: Any) -> Any:
    """Recursively substitute ${ENV_VAR} placeholders in strings."""
    if isinstance(value, str):
        def replace(match: re.Match) -> str:
            var_name = match.group(1)
            result = os.environ.get(var_name, match.group(0))
            return result
        return _ENV_VAR_PATTERN.sub(replace, value)
    if isinstance(value, dict):
        return {k: _substitute_env_vars(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute_env_vars(item) for item in value]
    return value


def _read_yaml(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    return _substitute_env_vars(data or {})


def _read_json(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    return _substitute_env_vars(data)


def load_agent_config(config_dir: Path, project_root: Optional[Path] = None) -> AgentConfig:
    """Load and validate agent.yaml from config_dir."""
    _load_dotenv(project_root)
    agent_yaml = config_dir / "agent.yaml"
    if not agent_yaml.exists():
        raise FileNotFoundError(f"agent.yaml not found at {agent_yaml}")
    data = _read_yaml(agent_yaml)
    return AgentConfig.model_validate(data)


def load_tools_config(config_dir: Path, project_root: Optional[Path] = None) -> ToolsConfig:
    """Load and validate tools.yaml from config_dir."""
    _load_dotenv(project_root)
    tools_yaml = config_dir / "tools.yaml"
    if not tools_yaml.exists():
        return ToolsConfig(tools=[])
    data = _read_yaml(tools_yaml)
    return ToolsConfig.model_validate(data)


def load_scenarios(config_dir: Path) -> List[ScenarioConfig]:
    """Load all *.yaml files from config_dir/scenarios/."""
    scenarios_dir = config_dir / "scenarios"
    if not scenarios_dir.exists():
        return []
    scenarios = []
    for yaml_file in sorted(scenarios_dir.glob("*.yaml")):
        data = _read_yaml(yaml_file)
        try:
            scenario = ScenarioConfig.model_validate(data)
            scenarios.append(scenario)
        except Exception as exc:
            raise ValueError(f"Invalid scenario file {yaml_file}: {exc}") from exc
    return scenarios


def load_rules(config_dir: Path) -> Dict[str, RuleFile]:
    """Load all *.json files from config_dir/rules/. Returns dict keyed by rule name."""
    rules_dir = config_dir / "rules"
    if not rules_dir.exists():
        return {}
    rules: Dict[str, RuleFile] = {}
    for json_file in sorted(rules_dir.glob("*.json")):
        data = _read_json(json_file)
        try:
            rule_file = RuleFile.model_validate(data)
            rules[rule_file.name] = rule_file
        except Exception as exc:
            raise ValueError(f"Invalid rule file {json_file}: {exc}") from exc
    return rules


def load_full_config(
    config_dir: Optional[Path] = None,
    project_root: Optional[Path] = None,
) -> Dict[str, Any]:
    """Load all config components. Returns a dict with agent, tools, scenarios, rules."""
    root = project_root or Path.cwd()
    cfg_dir = config_dir or (root / "config")

    agent = load_agent_config(cfg_dir, root)
    tools = load_tools_config(cfg_dir, root)
    scenarios = load_scenarios(cfg_dir)
    rules = load_rules(cfg_dir)

    return {
        "agent": agent,
        "tools": tools,
        "scenarios": scenarios,
        "rules": rules,
        "config_dir": cfg_dir,
        "project_root": root,
    }


def update_agent_config(config_dir: Path, updates: Dict[str, Any]) -> None:
    """Merge updates into agent.yaml (for auto_promote path)."""
    agent_yaml = config_dir / "agent.yaml"
    data = _read_yaml(agent_yaml)
    _deep_merge(data, updates)
    with open(agent_yaml, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)


def _deep_merge(base: dict, updates: dict) -> None:
    for key, value in updates.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value
