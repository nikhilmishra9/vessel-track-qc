"""Deduplication logic for clean rows."""

from __future__ import annotations

from typing import Any
from vtqc.clean.log import CleaningLogger
from vtqc.models import CleanRow


def deduplicate_exact_rows(
    rows: list[CleanRow], logger: CleaningLogger
) -> list[CleanRow]:
    """Remove exact duplicate points (same voyage, timestamp, lat, lon), keeping the first."""
    seen: set[tuple[str, Any, float, float]] = set()
    deduped: list[CleanRow] = []

    for r in rows:
        if not r.is_valid or r.ts is None or r.lat is None or r.lon is None:
            deduped.append(r)
            continue

        # Round lat/lon to 6 decimals for key comparison
        key = (r.voyage_id, r.ts, round(r.lat, 6), round(r.lon, 6))
        if key in seen:
            logger.log(
                r.source_row,
                "row",
                f"voyage={r.voyage_id}, ts={r.ts}, lat={r.lat}, lon={r.lon}",
                "dropped",
                "exact_duplicate_removed",
            )
            continue

        seen.add(key)
        deduped.append(r)

    return deduped
