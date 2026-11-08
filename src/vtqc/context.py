"""Stage 5: Context builder for LLM triage."""

from __future__ import annotations

from typing import Any, Sequence
import numpy as np
from vtqc.geo import is_on_land
from vtqc.models import CandidateWindow, TrackPoint

DECOY_REMINDERS = [
    "Anchorage swing: low speed (<0.5 kn), small radius, random walk while stationary",
    "Holding loop: continuous circular pattern waiting for berth, normal cruise speed",
    "Fog / traffic slowdown: gradual deceleration along shipping route",
    "Drifting: unpowered drift near pilot station",
    "Pilot turns: sharp course changes approaching ports",
]


def build_window_context(
    window: CandidateWindow,
    all_voyage_points: Sequence[TrackPoint],
    max_context_points: int = 40,
) -> dict[str, Any]:
    """Build a compact, token-efficient JSON context for a candidate window."""
    # Find points inside and around window
    pts_in_window = [p for p in all_voyage_points if p.point_id in window.point_ids]
    if not pts_in_window:
        pts_in_window = list(all_voyage_points[window.start_idx : window.end_idx + 1])

    t0 = pts_in_window[0].ts

    # Downsample if context points exceed max_context_points while preserving affected boundary
    if len(pts_in_window) > max_context_points:
        step = len(pts_in_window) / max_context_points
        sampled_indices = {int(i * step) for i in range(max_context_points)}
        sampled_indices.add(0)
        sampled_indices.add(len(pts_in_window) - 1)
        # Also ensure affected start and end indices are retained
        for p in pts_in_window:
            if p.point_id in (window.start_idx, window.end_idx):
                sampled_indices.add(pts_in_window.index(p))
        pts_in_window = [pts_in_window[i] for i in sorted(sampled_indices) if i < len(pts_in_window)]

    points_summary = []
    for p in pts_in_window:
        points_summary.append({
            "point_id": p.point_id,
            "t_offset_s": int((p.ts - t0).total_seconds()),
            "lat": round(p.lat, 6),
            "lon": round(p.lon, 6),
            "step_m": round(p.step_m, 1),
            "implied_speed_kn": round(p.implied_speed_kn, 2),
            "bearing_deg": round(p.bearing_deg, 1),
            "bearing_change_deg": round(p.bearing_change_deg, 1),
            "motion_state": p.motion_state.value,
        })

    # Voyage level metrics
    speeds = [p.implied_speed_kn for p in all_voyage_points if p.implied_speed_kn > 0]
    median_speed = float(np.median(speeds)) if speeds else 0.0
    p95_speed = float(np.percentile(speeds, 95)) if speeds else 0.0

    # Land presence check on window points
    any_on_land = any(is_on_land(p.lat, p.lon) for p in pts_in_window)

    return {
        "voyage_id": window.voyage_id,
        "window_id": window.window_id,
        "time_range": {
            "start": window.start_ts.isoformat(),
            "end": window.end_ts.isoformat(),
        },
        "point_count": len(pts_in_window),
        "detectors_fired": window.detectors_fired,
        "detector_evidence": window.evidence,
        "voyage_metrics": {
            "median_speed_kn": round(median_speed, 2),
            "p95_speed_kn": round(p95_speed, 2),
        },
        "geography": {
            "any_points_on_land": any_on_land,
        },
        "plausible_behaviour_reminders": DECOY_REMINDERS,
        "points": points_summary,
    }
