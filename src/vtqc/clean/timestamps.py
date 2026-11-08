"""Timestamp parsing and UTC normalisation."""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any
from vtqc.clean.log import CleaningLogger

ISO_CLEAN_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}:[0-9]{2}")


def parse_timestamp(
    raw_val: Any,
    source_row: int,
    logger: CleaningLogger,
    assume_timezone: str = "UTC",
    dayfirst: bool = False,
) -> datetime | None:
    """Parse raw timestamp into timezone-aware UTC datetime."""
    if raw_val is None:
        return None

    # 1. Native datetime
    if isinstance(raw_val, datetime):
        if raw_val.tzinfo is None:
            dt = raw_val.replace(tzinfo=timezone.utc)
            logger.log(source_row, "timestamp", str(raw_val), dt.isoformat(), "native_dt_assume_utc")
            return dt
        dt = raw_val.astimezone(timezone.utc)
        return dt

    raw_str = str(raw_val).strip()
    if not raw_str or raw_str.lower() in ("null", "none", "nan", "-"):
        return None

    # 2. Numeric epoch (seconds or milliseconds)
    try:
        val_float = float(raw_str)
        if val_float > 1e11:  # milliseconds
            val_sec = val_float / 1000.0
            dt = datetime.fromtimestamp(val_sec, tz=timezone.utc)
            logger.log(source_row, "timestamp", raw_str, dt.isoformat(), "epoch_ms_to_utc")
            return dt
        elif val_float > 1e8:  # seconds
            dt = datetime.fromtimestamp(val_float, tz=timezone.utc)
            logger.log(source_row, "timestamp", raw_str, dt.isoformat(), "epoch_sec_to_utc")
            return dt
    except ValueError:
        pass

    # 3. ISO format
    try:
        dt = datetime.fromisoformat(raw_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        logger.log(source_row, "timestamp", raw_str, dt.isoformat(), "iso_to_utc")
        return dt
    except ValueError:
        pass

    # 4. Explicit string formats
    formats = [
        "%d/%m/%Y %H:%M:%S" if dayfirst else "%m/%d/%Y %H:%M:%S",
        "%d/%m/%Y %I:%M:%S %p" if dayfirst else "%m/%d/%Y %I:%M:%S %p",
        "%d/%m/%Y %H:%M" if dayfirst else "%m/%d/%Y %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
    ]

    for fmt in formats:
        try:
            parsed = datetime.strptime(raw_str, fmt)
            dt = parsed.replace(tzinfo=timezone.utc)
            logger.log(source_row, "timestamp", raw_str, dt.isoformat(), f"strptime_{fmt}")
            return dt
        except ValueError:
            continue

    logger.log(source_row, "timestamp", raw_str, None, "unparseable_timestamp")
    return None
