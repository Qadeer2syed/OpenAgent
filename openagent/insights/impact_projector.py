"""KPI delta projection for insights recommendations."""
from __future__ import annotations

from typing import Any, Dict, Optional

# How reliably a fix of each type resolves the problem
_TYPE_CONFIDENCE = {
    "knowledge_gap": 0.80,
    "policy_modification": 0.65,
    "workflow_gap": 0.70,
    "rule_error": 0.90,
    "model_failure": 0.0,
}

_LOWER_IS_BETTER = {"escalation_rate"}


def project(
    cluster_size: int,
    total_friction_calls: int,
    baseline_kpi_rate: float,
    classification_type: str,
    target_kpi: str,
    historical_calibration: Optional[float],
) -> Dict[str, Any]:
    """
    Compute projected KPI delta for a cluster recommendation.

    Returns dict with: kpi, delta, delta_pct, confidence, historically_calibrated.
    """
    if total_friction_calls == 0 or cluster_size == 0:
        return _result(target_kpi, 0.0, 0.0, historical_calibration is not None)

    type_confidence = _TYPE_CONFIDENCE.get(classification_type, 0.65)
    calibration = historical_calibration if historical_calibration is not None else 1.0
    friction_share = cluster_size / total_friction_calls

    if target_kpi in _LOWER_IS_BETTER:
        # Lower escalation_rate is better: project a reduction
        max_delta = friction_share * baseline_kpi_rate
        raw = max_delta * type_confidence * calibration
        delta = -round(raw, 5)
    else:
        max_delta = friction_share * (1.0 - baseline_kpi_rate)
        delta = round(max_delta * type_confidence * calibration, 5)

    return _result(
        kpi=target_kpi,
        delta=delta,
        type_confidence=type_confidence,
        historically_calibrated=historical_calibration is not None,
    )


def _result(
    kpi: str,
    delta: float,
    type_confidence: float,
    historically_calibrated: bool,
) -> Dict[str, Any]:
    sign = "+" if delta >= 0 else ""
    delta_pct = f"{sign}{delta * 100:.1f}%"
    return {
        "kpi": kpi,
        "delta": delta,
        "delta_pct": delta_pct,
        "confidence": type_confidence,
        "historically_calibrated": historically_calibrated,
    }
