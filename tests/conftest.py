"""Pytest test configuration and shared fixtures."""

from datetime import datetime, timezone
import pytest
from vtqc.config import VTQCConfig
from vtqc.models import CleanRow, QualityTag, TrackPoint


@pytest.fixture
def default_config() -> VTQCConfig:
    return VTQCConfig()


@pytest.fixture
def sample_track_points() -> list[TrackPoint]:
    """Provide a minimal straight line sample track."""
    t0 = datetime(2025, 2, 14, 5, 0, 0, tzinfo=timezone.utc)
    points = []
    for i in range(10):
        points.append(
            TrackPoint(
                point_id=i,
                source_row=i + 2,
                ts=datetime.fromtimestamp(t0.timestamp() + i * 30, tz=timezone.utc),
                lat=52.0 + i * 0.001,
                lon=3.6 + i * 0.001,
                quality=QualityTag.ORIGINAL,
                dt_s=30.0 if i > 0 else 0.0,
                step_m=130.0 if i > 0 else 0.0,
                implied_speed_kn=8.5 if i > 0 else 0.0,
                bearing_deg=45.0,
                bearing_change_deg=0.0,
            )
        )
    return points
