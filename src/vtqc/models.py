"""Core data models and type definitions for vtqc."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field


class MotionState(str, Enum):
    STATIONARY = "stationary"
    MANOEUVRING = "manoeuvring"
    UNDERWAY = "underway"


class QualityTag(str, Enum):
    ORIGINAL = "original"
    NORMALISED = "normalised"
    CORRECTED = "corrected"
    INTERPOLATED = "interpolated"


class AnomalyType(str, Enum):
    POSITION_JUMP = "position_jump"
    FROZEN_GPS = "frozen_gps"
    SWAPPED_COORDS = "swapped_coords"
    GAP = "gap"
    NOISE = "noise"
    LOW_PRECISION = "low_precision"
    LAND_POSITION = "land_position"
    REPLAYED_BLOCK = "replayed_block"
    OSCILLATION = "oscillation"
    CIRCULAR_TRACK = "circular_track"
    TIMESTAMP_SHIFT = "timestamp_shift"
    CONFLICTING_DUPLICATE = "conflicting_duplicate"
    PLAUSIBLE_BEHAVIOUR = "plausible_behaviour"
    UNKNOWN = "unknown"


class RecommendedAction(str, Enum):
    DROP_POINTS = "drop_points"
    INTERPOLATE = "interpolate"
    SWAP_BACK = "swap_back"
    SHIFT_TIME = "shift_time"
    ANNOTATE_GAP = "annotate_gap"
    REVIEW = "review"
    IGNORE = "ignore"


class RawRow(BaseModel):
    source_row: int
    raw_timestamp: Any = None
    raw_latitude: Any = None
    raw_longitude: Any = None
    raw_voyage: Any = None


class CleanRow(BaseModel):
    source_row: int
    voyage_id: str
    ts: datetime | None = None
    lat: float | None = None
    lon: float | None = None
    quality: QualityTag = QualityTag.ORIGINAL
    is_valid: bool = True
    precision_decimals: int | None = None
    notes: list[str] = Field(default_factory=list)


class TrackPoint(BaseModel):
    point_id: int
    source_row: int
    ts: datetime
    lat: float
    lon: float
    quality: QualityTag = QualityTag.ORIGINAL
    dt_s: float = 0.0
    step_m: float = 0.0
    implied_speed_kn: float = 0.0
    bearing_deg: float = 0.0
    bearing_change_deg: float = 0.0
    motion_state: MotionState = MotionState.UNDERWAY


class DetectorHit(BaseModel):
    detector: str
    voyage: str
    start_idx: int
    end_idx: int
    severity: float = 1.0
    evidence: dict[str, Any] = Field(default_factory=dict)


class CandidateWindow(BaseModel):
    window_id: str
    voyage_id: str
    start_idx: int
    end_idx: int
    start_ts: datetime
    end_ts: datetime
    point_ids: list[int]
    source_rows: list[int]
    detectors_fired: list[str]
    evidence: dict[str, Any] = Field(default_factory=dict)
    points_context: list[dict[str, Any]] = Field(default_factory=list)


class LLMVerdict(BaseModel):
    is_anomaly: bool
    type: AnomalyType
    affected_point_indices: list[int] = Field(default_factory=list)
    confidence: float
    reason: str
    recommended_action: RecommendedAction
    evidence: list[dict[str, Any]] = Field(default_factory=list)


class AnomalyRecord(BaseModel):
    anomaly_id: str
    voyage_id: str
    window: dict[str, Any]
    is_anomaly: bool
    type: AnomalyType
    affected_point_indices: list[int]
    confidence: float
    reason: str
    recommended_action: RecommendedAction
    evidence: dict[str, Any]
    detectors_fired: list[str]
    source_rows: list[int]
    verification: dict[str, Any]
    decision: dict[str, Any]
    llm: dict[str, Any]
