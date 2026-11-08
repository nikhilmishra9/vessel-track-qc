"""Mock LLM client answering deterministically from detector type."""

from __future__ import annotations

from typing import Any
from vtqc.models import AnomalyType, LLMVerdict, RecommendedAction

DETECTOR_TO_VERDICT: dict[str, tuple[AnomalyType, RecommendedAction, str]] = {
    "D01_position_jump": (AnomalyType.POSITION_JUMP, RecommendedAction.DROP_POINTS, "Exceeds maximum speed threshold."),
    "D02_frozen_gps": (AnomalyType.FROZEN_GPS, RecommendedAction.DROP_POINTS, "Coordinates completely frozen while underway."),
    "D03_swapped_coords": (AnomalyType.SWAPPED_COORDS, RecommendedAction.SWAP_BACK, "Latitude and longitude swapped."),
    "D04_gap": (AnomalyType.GAP, RecommendedAction.ANNOTATE_GAP, "Temporal gap in transmission."),
    "D05_noise": (AnomalyType.NOISE, RecommendedAction.DROP_POINTS, "High-frequency GPS noise burst."),
    "D06_low_precision": (AnomalyType.LOW_PRECISION, RecommendedAction.REVIEW, "Low coordinate precision observed."),
    "D07_land_position": (AnomalyType.LAND_POSITION, RecommendedAction.DROP_POINTS, "Track displaced onto land."),
    "D08_replayed_block": (AnomalyType.REPLAYED_BLOCK, RecommendedAction.DROP_POINTS, "Duplicate replayed block from earlier track."),
    "D09_oscillation": (AnomalyType.OSCILLATION, RecommendedAction.DROP_POINTS, "High frequency back-and-forth oscillation."),
    "D10_circular_track": (AnomalyType.CIRCULAR_TRACK, RecommendedAction.DROP_POINTS, "Circular spoofing pattern detected."),
    "D11_timestamp_shift": (AnomalyType.TIMESTAMP_SHIFT, RecommendedAction.SHIFT_TIME, "Timestamp shifted or regression observed."),
    "D12_conflicting_duplicate": (AnomalyType.CONFLICTING_DUPLICATE, RecommendedAction.DROP_POINTS, "Same timestamp with conflicting positions."),
    "D13_kinematic_limits": (AnomalyType.POSITION_JUMP, RecommendedAction.DROP_POINTS, "Kinematic turn rate / acceleration exceeded."),
}


class MockLLMClient:
    """Mock LLM provider for tests and rules-only baseline."""

    def __init__(self, model: str = "mock-model") -> None:
        self.model = model

    def triage_window(
        self,
        window_summary: dict[str, Any],
        system_prompt: str,
    ) -> tuple[LLMVerdict, dict[str, Any]]:
        fired = window_summary.get("detectors_fired", [])
        primary = fired[0] if fired else "unknown"

        if primary in DETECTOR_TO_VERDICT:
            a_type, action, reason = DETECTOR_TO_VERDICT[primary]
            verdict = LLMVerdict(
                is_anomaly=True,
                type=a_type,
                affected_point_indices=window_summary.get("point_ids", [])[:1],
                confidence=0.95,
                reason=reason,
                recommended_action=action,
                evidence=[{"metric": "detector", "value": primary}],
            )
        else:
            verdict = LLMVerdict(
                is_anomaly=False,
                type=AnomalyType.PLAUSIBLE_BEHAVIOUR,
                affected_point_indices=[],
                confidence=0.8,
                reason="Track characteristics conform to normal maritime behaviour.",
                recommended_action=RecommendedAction.IGNORE,
                evidence=[],
            )

        metadata = {
            "model": self.model,
            "cached": False,
            "input_tokens": 150,
            "output_tokens": 50,
        }
        return verdict, metadata
