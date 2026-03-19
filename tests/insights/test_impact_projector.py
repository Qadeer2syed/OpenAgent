"""Tests for impact_projector KPI delta math."""
import pytest
from openagent.insights.impact_projector import project


# ── Basic formula ─────────────────────────────────────────────────────────────

def test_knowledge_gap_projection():
    result = project(
        cluster_size=67,
        total_friction_calls=847,
        baseline_kpi_rate=0.72,
        classification_type="knowledge_gap",
        target_kpi="deflection_rate",
        historical_calibration=None,
    )
    # friction_share = 67/847 ≈ 0.0791
    # max_delta = 0.0791 * (1 - 0.72) = 0.0791 * 0.28 ≈ 0.02215
    # projected = 0.02215 * 0.80 (knowledge_gap confidence) * 1.0 (no calibration)
    assert result["delta"] == pytest.approx(0.02215 * 0.80, abs=0.001)
    assert result["historically_calibrated"] is False
    assert result["kpi"] == "deflection_rate"
    assert result["confidence"] == 0.80


def test_rule_error_has_highest_confidence():
    result = project(
        cluster_size=30,
        total_friction_calls=300,
        baseline_kpi_rate=0.70,
        classification_type="rule_error",
        target_kpi="deflection_rate",
        historical_calibration=None,
    )
    # friction_share = 0.10; max_delta = 0.10 * 0.30 = 0.030
    # projected = 0.030 * 0.90
    assert result["delta"] == pytest.approx(0.030 * 0.90, abs=0.001)
    assert result["confidence"] == 0.90


def test_historical_calibration_applied():
    result = project(
        cluster_size=100,
        total_friction_calls=1000,
        baseline_kpi_rate=0.50,
        classification_type="policy_modification",
        target_kpi="deflection_rate",
        historical_calibration=0.75,
    )
    # friction_share = 0.10; max_delta = 0.10 * 0.50 = 0.05
    # projected = 0.05 * 0.65 * 0.75
    assert result["delta"] == pytest.approx(0.05 * 0.65 * 0.75, abs=0.001)
    assert result["historically_calibrated"] is True


# ── Edge cases ────────────────────────────────────────────────────────────────

def test_zero_friction_calls_returns_zero_delta():
    result = project(
        cluster_size=0,
        total_friction_calls=0,
        baseline_kpi_rate=0.72,
        classification_type="knowledge_gap",
        target_kpi="deflection_rate",
        historical_calibration=None,
    )
    assert result["delta"] == 0.0


def test_zero_baseline_kpi_rate():
    result = project(
        cluster_size=50,
        total_friction_calls=500,
        baseline_kpi_rate=0.0,
        classification_type="knowledge_gap",
        target_kpi="deflection_rate",
        historical_calibration=None,
    )
    # max_delta = 0.10 * 1.0 = 0.10
    assert result["delta"] == pytest.approx(0.10 * 0.80, abs=0.001)


def test_none_calibration_treated_as_1_0():
    r1 = project(50, 500, 0.70, "knowledge_gap", "deflection_rate", None)
    r2 = project(50, 500, 0.70, "knowledge_gap", "deflection_rate", 1.0)
    assert r1["delta"] == pytest.approx(r2["delta"], abs=0.0001)
    assert r1["historically_calibrated"] is False
    assert r2["historically_calibrated"] is True


# ── Escalation rate sign convention ──────────────────────────────────────────

def test_escalation_rate_delta_is_negative():
    result = project(
        cluster_size=50,
        total_friction_calls=500,
        baseline_kpi_rate=0.14,
        classification_type="knowledge_gap",
        target_kpi="escalation_rate",
        historical_calibration=None,
    )
    # lower escalation_rate is better → projected_delta is negative
    assert result["delta"] < 0
    assert result["delta_pct"].startswith("-")


def test_escalation_rate_formula():
    result = project(
        cluster_size=100,
        total_friction_calls=1000,
        baseline_kpi_rate=0.20,
        classification_type="rule_error",
        target_kpi="escalation_rate",
        historical_calibration=None,
    )
    # friction_share = 0.10; max_delta = 0.10 * 0.20 = 0.020
    # projected = -(0.020 * 0.90)
    assert result["delta"] == pytest.approx(-(0.020 * 0.90), abs=0.001)


# ── delta_pct formatting ──────────────────────────────────────────────────────

def test_delta_pct_formatted_as_positive():
    result = project(50, 500, 0.70, "knowledge_gap", "deflection_rate", None)
    assert result["delta_pct"].startswith("+")
    assert "%" in result["delta_pct"]


def test_delta_pct_formatted_as_negative_for_escalation_rate():
    result = project(50, 500, 0.14, "knowledge_gap", "escalation_rate", None)
    assert result["delta_pct"].startswith("-")
