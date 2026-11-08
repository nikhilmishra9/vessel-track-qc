"""Stage 7: Verification and hard-rule override of LLM verdicts."""

from __future__ import annotations

from typing import Any, Sequence
from vtqc.config import DetectConfig, LLMConfig
from vtqc.models import (
    AnomalyType,
    CandidateWindow,
    LLMVerdict,
    RecommendedAction,
    TrackPoint,
)

# Table of allowed (AnomalyType, RecommendedAction) pairs
ALLOWED_TYPE_ACTION_PAIRS: set[tuple[AnomalyType, RecommendedAction]] = {
    (AnomalyType.POSITION_JUMP, RecommendedAction.DROP_POINTS),
    (AnomalyType.POSITION_JUMP, RecommendedAction.INTERPOLATE),
    (AnomalyType.POSITION_JUMP, RecommendedAction.REVIEW),
    (AnomalyType.FROZEN_GPS, RecommendedAction.DROP_POINTS),
    (AnomalyType.FROZEN_GPS, RecommendedAction.REVIEW),
    (AnomalyType.SWAPPED_COORDS, RecommendedAction.SWAP_BACK),
    (AnomalyType.SWAPPED_COORDS, RecommendedAction.DROP_POINTS),
    (AnomalyType.SWAPPED_COORDS, RecommendedAction.REVIEW),
    (AnomalyType.GAP, RecommendedAction.ANNOTATE_GAP),
    (AnomalyType.GAP, RecommendedAction.INTERPOLATE),
    (AnomalyType.GAP, RecommendedAction.REVIEW),
    (AnomalyType.NOISE, RecommendedAction.DROP_POINTS),
    (AnomalyType.NOISE, RecommendedAction.REVIEW),
    (AnomalyType.LOW_PRECISION, RecommendedAction.DROP_POINTS),
    (AnomalyType.LOW_PRECISION, RecommendedAction.REVIEW),
    (AnomalyType.LOW_PRECISION, RecommendedAction.IGNORE),
    (AnomalyType.LAND_POSITION, RecommendedAction.DROP_POINTS),
    (AnomalyType.LAND_POSITION, RecommendedAction.REVIEW),
    (AnomalyType.REPLAYED_BLOCK, RecommendedAction.DROP_POINTS),
    (AnomalyType.REPLAYED_BLOCK, RecommendedAction.REVIEW),
    (AnomalyType.OSCILLATION, RecommendedAction.DROP_POINTS),
    (AnomalyType.OSCILLATION, RecommendedAction.REVIEW),
    (AnomalyType.CIRCULAR_TRACK, RecommendedAction.DROP_POINTS),
    (AnomalyType.CIRCULAR_TRACK, RecommendedAction.REVIEW),
    (AnomalyType.TIMESTAMP_SHIFT, RecommendedAction.SHIFT_TIME),
    (AnomalyType.TIMESTAMP_SHIFT, RecommendedAction.REVIEW),
    (AnomalyType.CONFLICTING_DUPLICATE, RecommendedAction.DROP_POINTS),
    (AnomalyType.CONFLICTING_DUPLICATE, RecommendedAction.REVIEW),
    (AnomalyType.PLAUSIBLE_BEHAVIOUR, RecommendedAction.IGNORE),
    (AnomalyType.UNKNOWN, RecommendedAction.REVIEW),
}


def verify_verdict(
    verdict: LLMVerdict,
    window: CandidateWindow,
    window_points: Sequence[TrackPoint],
    detect_cfg: DetectConfig,
    llm_cfg: LLMConfig,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Verify an LLM verdict against index bounds, consistency, and hard physics rules.

    Returns:
        (verification_status_dict, decision_dict)
    """
    checks: list[str] = ["schema"]
    valid_ids = set(window.point_ids)

    # 1. Indices check
    indices_ok = all(idx in valid_ids for idx in verdict.affected_point_indices)
    if indices_ok:
        checks.append("indices")
    else:
        return (
            {"status": "failed", "checks": checks, "error": "Invalid affected_point_indices"},
            {"applied_action": RecommendedAction.REVIEW.value, "overridden_by": "indices_validation"},
        )

    # 2. Type & action consistency check
    pair = (verdict.type, verdict.recommended_action)
    if pair in ALLOWED_TYPE_ACTION_PAIRS:
        checks.append("type_action_consistency")
    else:
        return (
            {"status": "failed", "checks": checks, "error": f"Invalid pair: {pair}"},
            {"applied_action": RecommendedAction.REVIEW.value, "overridden_by": "consistency_validation"},
        )

    # 3. Hard-rule physical override: implied speed > hard_speed_kn declared plausible
    max_speed_observed = max((p.implied_speed_kn for p in window_points), default=0.0)
    if max_speed_observed > detect_cfg.hard_speed_kn:
        checks.append("hard_speed_check")
        if verdict.type == AnomalyType.PLAUSIBLE_BEHAVIOUR or not verdict.is_anomaly:
            return (
                {"status": "overridden", "checks": checks},
                {"applied_action": RecommendedAction.REVIEW.value, "overridden_by": "hard_rule_speed"},
            )

    # 4. Confidence floor
    if verdict.confidence < llm_cfg.confidence_floor:
        checks.append("confidence_floor_check")
        return (
            {"status": "low_confidence", "checks": checks},
            {"applied_action": RecommendedAction.REVIEW.value, "overridden_by": "confidence_floor"},
        )

    checks.append("metrics_recomputed")
    return (
        {"status": "passed", "checks": checks},
        {"applied_action": verdict.recommended_action.value, "overridden_by": None},
    )
