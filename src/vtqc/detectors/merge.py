"""Merge overlapping and adjacent detector hits into candidate windows."""

from __future__ import annotations

from typing import Any, Sequence
from vtqc.config import DetectConfig
from vtqc.models import CandidateWindow, DetectorHit, TrackPoint


def merge_hits_into_windows(
    voyage_id: str,
    hits: Sequence[DetectorHit],
    points: Sequence[TrackPoint],
    config: DetectConfig,
) -> list[CandidateWindow]:
    """Merge detector hits within merge_gap_points and pad with context points."""
    if not hits or not points:
        return []

    # Sort hits by start_idx
    sorted_hits = sorted(hits, key=lambda h: (h.start_idx, h.end_idx))
    clusters: list[list[DetectorHit]] = [[sorted_hits[0]]]

    for h in sorted_hits[1:]:
        curr_cluster = clusters[-1]
        cluster_end = max(item.end_idx for item in curr_cluster)
        if h.start_idx <= cluster_end + config.merge_gap_points:
            curr_cluster.append(h)
        else:
            clusters.append([h])

    windows: list[CandidateWindow] = []
    n = len(points)

    for idx, cluster in enumerate(clusters):
        min_idx = min(item.start_idx for item in cluster)
        max_idx = max(item.end_idx for item in cluster)

        # Pad context
        pad_start = max(0, min_idx - config.context_pad_points)
        pad_end = min(n - 1, max_idx + config.context_pad_points)

        detectors_fired = sorted(list({item.detector for item in cluster}))
        combined_evidence: dict[str, Any] = {}
        for item in cluster:
            combined_evidence[item.detector] = item.evidence

        window_pts = points[pad_start : pad_end + 1]
        w_id = f"W-{voyage_id}-{idx + 1:03d}"

        windows.append(
            CandidateWindow(
                window_id=w_id,
                voyage_id=voyage_id,
                start_idx=min_idx,
                end_idx=max_idx,
                start_ts=points[min_idx].ts,
                end_ts=points[max_idx].ts,
                point_ids=[p.point_id for p in window_pts],
                source_rows=[p.source_row for p in window_pts],
                detectors_fired=detectors_fired,
                evidence=combined_evidence,
            )
        )

    return windows
