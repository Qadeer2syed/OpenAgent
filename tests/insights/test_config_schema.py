"""Tests for InsightsConfig schema."""
from openagent.config.schema import AgentConfig, InsightsConfig


def test_insights_config_defaults():
    cfg = InsightsConfig()
    assert cfg.enabled is True
    assert cfg.interval_minutes == 30
    assert cfg.window_days == 7
    assert cfg.target_kpi == "deflection_rate"
    assert cfg.min_cluster_size == 5
    assert cfg.num_clusters == 20
    assert cfg.fingerprint_model == "claude-haiku-4-5-20251001"


def test_agent_config_has_insights_field():
    cfg = AgentConfig(name="test-agent")
    assert hasattr(cfg, "insights")
    assert isinstance(cfg.insights, InsightsConfig)


def test_insights_config_overrides():
    cfg = InsightsConfig(
        enabled=False,
        interval_minutes=60,
        target_kpi="escalation_rate",
        min_cluster_size=10,
    )
    assert cfg.enabled is False
    assert cfg.interval_minutes == 60
    assert cfg.target_kpi == "escalation_rate"
    assert cfg.min_cluster_size == 10


def test_target_kpi_valid_values():
    for kpi in ("deflection_rate", "resolution_rate", "escalation_rate", "csat"):
        cfg = InsightsConfig(target_kpi=kpi)
        assert cfg.target_kpi == kpi
