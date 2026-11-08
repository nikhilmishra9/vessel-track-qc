"""Unit tests for Stage 7 verification and hard-rule override."""

from datetime import datetime, timezone
from vtqc.config import DetectConfig, LLMConfig
from vtqc.models import (
    AnomalyType,
    CandidateWindow,
    LLMVerdict,
    RecommendedAction,
    TrackPoint,
)
from vtqc.verify import verify_verdict


def test_verify_hard_speed_override() -> None:
    det_cfg = DetectConfig(hard_speed_kn=60.0)
    llm_cfg = LLMConfig(confidence_floor=0.6)

    t0 = datetime(2025, 2, 14, 12, 0, 0, tzinfo=timezone.utc)
    points = [
        TrackPoint(point_id=1, source_row=2, ts=t0, lat=52.0, lon=4.0, implied_speed_kn=150.0)  # > 60 kn
    ]
    window = CandidateWindow(
        window_id="W-1",
        voyage_id="VY-1",
        start_idx=1,
        end_idx=1,
        start_ts=t0,
        end_ts=t0,
        point_ids=[1],
        source_rows=[2],
        detectors_fired=["D01_position_jump"],
    )
    # LLM mistakenly claims this is plausible behaviour
    verdict = LLMVerdict(
        is_anomaly=False,
        type=AnomalyType.PLAUSIBLE_BEHAVIOUR,
        affected_point_indices=[],
        confidence=0.9,
        reason="Looks like normal turning manoeuvre.",
        recommended_action=RecommendedAction.IGNORE,
    )

    status, decision = verify_verdict(verdict, window, points, det_cfg, llm_cfg)
    assert status["status"] == "overridden"
    assert decision["applied_action"] == "review"
    assert decision["overridden_by"] == "hard_rule_speed"
