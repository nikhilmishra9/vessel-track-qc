"""Stage 8: Action resolution and trusted track generation."""

from __future__ import annotations

from typing import Any, Sequence
from vtqc.config import ResolveConfig
from vtqc.models import (
    AnomalyRecord,
    CleanRow,
    QualityTag,
    RecommendedAction,
    TrackPoint,
)


def resolve_actions(
    points: Sequence[TrackPoint],
    anomalies: Sequence[AnomalyRecord],
    resolve_cfg: ResolveConfig,
) -> list[dict[str, Any]]:
    """Apply verified anomaly actions to points and produce trusted clean dataset."""
    points_to_drop: set[int] = set()
    points_to_swap: set[int] = set()

    for anom in anomalies:
        action = anom.decision.get("applied_action")
        affected = anom.affected_point_indices

        if action == RecommendedAction.DROP_POINTS.value:
            points_to_drop.update(affected)
        elif action == RecommendedAction.SWAP_BACK.value:
            points_to_swap.update(affected)
        elif action == RecommendedAction.REVIEW.value and resolve_cfg.review_policy == "exclude":
            points_to_drop.update(affected)

    trusted_points: list[dict[str, Any]] = []

    for p in points:
        if p.point_id in points_to_drop:
            continue

        lat, lon = p.lat, p.lon
        quality = p.quality

        if p.point_id in points_to_swap:
            lat, lon = lon, lat
            quality = QualityTag.CORRECTED

        trusted_points.append({
            "ts": p.ts.isoformat(),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "source_row": p.source_row,
            "quality": quality.value,
        })

    return trusted_points
