"""Stage 2: Data cleaning and normalisation pipeline."""

from __future__ import annotations

from typing import Any
from vtqc.clean.coords import parse_coordinate
from vtqc.clean.dedupe import deduplicate_exact_rows
from vtqc.clean.log import CleaningLogger
from vtqc.clean.timestamps import parse_timestamp
from vtqc.clean.voyage import infer_blank_voyages, normalise_voyage_id
from vtqc.config import VTQCConfig
from vtqc.models import CleanRow, QualityTag, RawRow


def clean_raw_rows(
    raw_rows: list[RawRow],
    config: VTQCConfig,
    logger: CleaningLogger,
) -> list[CleanRow]:
    """Clean, parse and normalise raw rows into typed CleanRow objects."""
    # 1. First pass: voyage IDs and raw structure
    interim: list[dict[str, Any]] = []
    for r in raw_rows:
        v_id = normalise_voyage_id(r.raw_voyage, r.source_row, logger)
        interim.append({"source_row": r.source_row, "voyage_id": v_id, "raw": r})

    if config.clean.infer_blank_voyage:
        infer_blank_voyages(interim, logger)

    cleaned_rows: list[CleanRow] = []

    # Infer dayfirst if auto
    dayfirst = False
    if config.input.dayfirst == "true":
        dayfirst = True

    for item in interim:
        s_row = item["source_row"]
        v_id = item["voyage_id"] or "UNKNOWN"
        r = item["raw"]

        ts = parse_timestamp(
            r.raw_timestamp,
            s_row,
            logger,
            assume_timezone=config.input.assume_timezone,
            dayfirst=dayfirst,
        )

        lat, p_lat, lat_valid = parse_coordinate(
            r.raw_latitude,
            is_latitude=True,
            source_row=s_row,
            logger=logger,
            sentinels=config.clean.sentinel_values,
        )

        lon, p_lon, lon_valid = parse_coordinate(
            r.raw_longitude,
            is_latitude=False,
            source_row=s_row,
            logger=logger,
            sentinels=config.clean.sentinel_values,
        )

        precision = max(filter(None, [p_lat, p_lon]), default=None)
        is_valid = bool(
            ts is not None
            and lat_valid
            and lon_valid
            and lat is not None
            and lon is not None
            and (lat, lon) != (0.0, 0.0)
        )

        cleaned_rows.append(
            CleanRow(
                source_row=s_row,
                voyage_id=v_id,
                ts=ts,
                lat=round(lat, 6) if lat is not None else None,
                lon=round(lon, 6) if lon is not None else None,
                quality=QualityTag.ORIGINAL,
                is_valid=is_valid,
                precision_decimals=precision,
            )
        )

    # Deduplicate exact rows
    deduped = deduplicate_exact_rows(cleaned_rows, logger)
    return deduped
