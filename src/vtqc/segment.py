"""Stage 3: Temporal segmentation, dynamics computation, and motion state classification."""

from __future__ import annotations

from typing import Any, Sequence
import numpy as np
from vtqc.config import SegmentConfig
from vtqc.geo import (
    MS_TO_KN,
    bearing_difference_deg,
    haversine_m,
    initial_bearing_deg,
)
from vtqc.models import CleanRow, MotionState, TrackPoint


def compute_track_dynamics(
    clean_rows: Sequence[CleanRow], config: SegmentConfig
) -> list[TrackPoint]:
    """Compute time delta, distance, implied speed, bearing, and motion state."""
    # Filter for valid rows only
    valid_rows = [
        r for r in clean_rows
        if r.is_valid and r.ts is not None and r.lat is not None and r.lon is not None
    ]
    if not valid_rows:
        return []

    # Ensure points are sorted by timestamp
    sorted_rows = sorted(valid_rows, key=lambda r: r.ts)  # type: ignore[arg-type,return-value]
    points: list[TrackPoint] = []
    prev_bearing = 0.0

    for i, r in enumerate(sorted_rows):
        if i == 0:
            p = TrackPoint(
                point_id=i,
                source_row=r.source_row,
                ts=r.ts,
                lat=r.lat,
                lon=r.lon,
                quality=r.quality,
                dt_s=0.0,
                step_m=0.0,
                implied_speed_kn=0.0,
                bearing_deg=0.0,
                bearing_change_deg=0.0,
                motion_state=MotionState.UNDERWAY,
            )
            points.append(p)
            continue

        prev = points[i - 1]
        dt = (r.ts - prev.ts).total_seconds()
        dist_m = haversine_m(prev.lat, prev.lon, r.lat, r.lon)
        speed_kn = (dist_m / dt * MS_TO_KN) if dt > 0 else 0.0
        bearing = initial_bearing_deg(prev.lat, prev.lon, r.lat, r.lon) if dist_m > 1.0 else prev_bearing
        b_change = bearing_difference_deg(prev_bearing, bearing) if i > 1 else 0.0
        prev_bearing = bearing

        # Motion state classification with hysteresis
        if speed_kn < config.stationary_kn:
            state = MotionState.STATIONARY
        elif speed_kn < config.manoeuvring_kn:
            state = MotionState.MANOEUVRING
        else:
            state = MotionState.UNDERWAY

        p = TrackPoint(
            point_id=i,
            source_row=r.source_row,
            ts=r.ts,
            lat=r.lat,
            lon=r.lon,
            quality=r.quality,
            dt_s=dt,
            step_m=dist_m,
            implied_speed_kn=speed_kn,
            bearing_deg=bearing,
            bearing_change_deg=b_change,
            motion_state=state,
        )
        points.append(p)

    return points


def identify_gap_segments(
    points: Sequence[TrackPoint], config: SegmentConfig
) -> list[dict[str, Any]]:
    """Segment track when interval exceeds gap_factor * median_dt and min_gap_s."""
    if len(points) < 2:
        return [{"segment_id": 1, "start_idx": 0, "end_idx": len(points) - 1, "reason": "single"}]

    dts = [p.dt_s for p in points[1:] if p.dt_s > 0]
    median_dt = float(np.median(dts)) if dts else 15.0
    gap_thresh = max(config.gap_factor * median_dt, config.min_gap_s)

    segments: list[dict[str, Any]] = []
    seg_start = 0

    for i in range(1, len(points)):
        if points[i].dt_s > gap_thresh:
            segments.append({
                "segment_id": len(segments) + 1,
                "start_idx": seg_start,
                "end_idx": i - 1,
                "start_ts": points[seg_start].ts.isoformat(),
                "end_ts": points[i - 1].ts.isoformat(),
                "reason_split": "time_gap",
            })
            seg_start = i

    segments.append({
        "segment_id": len(segments) + 1,
        "start_idx": seg_start,
        "end_idx": len(points) - 1,
        "start_ts": points[seg_start].ts.isoformat(),
        "end_ts": points[-1].ts.isoformat(),
        "reason_split": "end_of_track",
    })

    return segments
