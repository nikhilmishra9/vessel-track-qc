"""Unit tests for deterministic detectors."""

from datetime import datetime, timezone
from vtqc.config import DetectConfig
from vtqc.detectors.frozen import FrozenPositionDetector
from vtqc.detectors.gap import TimeGapDetector
from vtqc.detectors.speed import ImpossibleSpeedDetector
from vtqc.models import MotionState, TrackPoint


def test_speed_jump_detector() -> None:
    cfg = DetectConfig(max_speed_kn=30.0)
    det = ImpossibleSpeedDetector(cfg)

    t0 = datetime(2025, 2, 14, 12, 0, 0, tzinfo=timezone.utc)
    p0 = TrackPoint(point_id=0, source_row=2, ts=t0, lat=52.0, lon=4.0, implied_speed_kn=10.0)
    p1 = TrackPoint(point_id=1, source_row=3, ts=t0, lat=53.0, lon=4.0, implied_speed_kn=120.0)  # Impossible speed

    hits = det.detect("VY-2025-0101", [p0, p1])
    assert len(hits) == 1
    assert hits[0].detector == "D01_position_jump"


def test_frozen_position_detector() -> None:
    cfg = DetectConfig(frozen_min_points=3, frozen_min_minutes=1.0, frozen_min_speed_kn=2.0)
    det = FrozenPositionDetector(cfg)

    t0 = datetime(2025, 2, 14, 12, 0, 0, tzinfo=timezone.utc)
    points = [
        TrackPoint(point_id=0, source_row=2, ts=t0, lat=52.0, lon=4.0, implied_speed_kn=12.0),
        TrackPoint(point_id=1, source_row=3, ts=datetime.fromtimestamp(t0.timestamp() + 30, tz=timezone.utc), lat=52.1, lon=4.0, implied_speed_kn=12.0),
        TrackPoint(point_id=2, source_row=4, ts=datetime.fromtimestamp(t0.timestamp() + 60, tz=timezone.utc), lat=52.1, lon=4.0, implied_speed_kn=0.0),
        TrackPoint(point_id=3, source_row=5, ts=datetime.fromtimestamp(t0.timestamp() + 90, tz=timezone.utc), lat=52.1, lon=4.0, implied_speed_kn=0.0),
        TrackPoint(point_id=4, source_row=6, ts=datetime.fromtimestamp(t0.timestamp() + 120, tz=timezone.utc), lat=52.1, lon=4.0, implied_speed_kn=0.0),
        TrackPoint(point_id=5, source_row=7, ts=datetime.fromtimestamp(t0.timestamp() + 150, tz=timezone.utc), lat=52.2, lon=4.0, implied_speed_kn=10.0),
    ]

    hits = det.detect("VY-2025-0101", points)
    assert len(hits) == 1
    assert hits[0].detector == "D02_frozen_gps"


def test_gap_detector() -> None:
    cfg = DetectConfig(gap_factor=5.0, min_gap_s=120.0)
    det = TimeGapDetector(cfg)

    t0 = datetime(2025, 2, 14, 12, 0, 0, tzinfo=timezone.utc)
    points = [
        TrackPoint(point_id=0, source_row=2, ts=t0, lat=52.0, lon=4.0, dt_s=30.0),
        TrackPoint(point_id=1, source_row=3, ts=datetime.fromtimestamp(t0.timestamp() + 30, tz=timezone.utc), lat=52.1, lon=4.0, dt_s=30.0),
        TrackPoint(point_id=2, source_row=4, ts=datetime.fromtimestamp(t0.timestamp() + 3600, tz=timezone.utc), lat=52.2, lon=4.0, dt_s=3570.0),  # Gap
    ]

    hits = det.detect("VY-2025-0101", points)
    assert len(hits) == 1
    assert hits[0].detector == "D04_gap"
