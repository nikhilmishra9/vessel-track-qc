"""Voyage ID normalisation and blank inference."""

from __future__ import annotations

import re
from typing import Any
from vtqc.clean.log import CleaningLogger

VOYAGE_PATTERN = re.compile(r"^VY[ -]?(\d{4})[ -]?(\d{1,5})$", re.IGNORECASE)


def normalise_voyage_id(
    raw_val: Any, source_row: int, logger: CleaningLogger
) -> str | None:
    """Normalise voyage identifier to canonical VY-YYYY-NNNN format."""
    if raw_val is None:
        return None

    raw_str = str(raw_val).strip()
    if not raw_str:
        return None

    m = VOYAGE_PATTERN.match(raw_str)
    if m:
        year, seq = m.groups()
        canonical = f"VY-{year}-{int(seq):04d}"
        if canonical != raw_str:
            logger.log(source_row, "voyage", raw_str, canonical, "voyage_regex_normalise")
        return canonical

    upper_val = raw_str.upper()
    if upper_val != raw_str:
        logger.log(source_row, "voyage", raw_str, upper_val, "voyage_uppercase")
    return upper_val


def infer_blank_voyages(
    rows: list[dict[str, Any]], logger: CleaningLogger
) -> None:
    """Infer blank voyage IDs when both previous and next neighbours match."""
    n = len(rows)
    for i in range(n):
        if rows[i]["voyage_id"] is None:
            prev_id = rows[i - 1]["voyage_id"] if i > 0 else None
            next_id = rows[i + 1]["voyage_id"] if i + 1 < n else None

            if prev_id and next_id and prev_id == next_id:
                rows[i]["voyage_id"] = prev_id
                logger.log(
                    rows[i]["source_row"],
                    "voyage",
                    None,
                    prev_id,
                    "voyage_neighbour_inferred",
                )
