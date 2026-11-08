"""Coordinate parsing, precision detection, and range validation."""

from __future__ import annotations

import re
from typing import Any
from vtqc.clean.log import CleaningLogger

DMS_RE = re.compile(
    r"""(?P<deg>[+-]?\d+)[°\s]+(?P<min>\d+)['\s]+(?P<sec>\d+(?:\.\d+)?)(?:["\s]*(?P<hemi>[NSEWnsew]))?""",
    re.VERBOSE,
)
DDM_RE = re.compile(
    r"""(?P<deg>[+-]?\d+)[°\s]+(?P<min>\d+(?:\.\d+)?)['\s]*(?P<hemi>[NSEWnsew])?""",
    re.VERBOSE,
)
HEMI_PREFIX_RE = re.compile(r"^([NSEWnsew])\s*([0-9.,]+)$")
HEMI_SUFFIX_RE = re.compile(r"^([0-9.,]+)\s*([NSEWnsew])$")


def extract_raw_precision(val_str: str) -> int | None:
    """Extract number of decimal places from raw numeric string."""
    clean = val_str.strip().replace(",", ".")
    m = re.search(r"\.(\d+)", clean)
    if m:
        return len(m.group(1))
    return None


def parse_coordinate(
    raw_val: Any,
    is_latitude: bool,
    source_row: int,
    logger: CleaningLogger,
    sentinels: list[float] | None = None,
) -> tuple[float | None, int | None, bool]:
    """Parse coordinate value, return (val, precision, is_valid)."""
    if sentinels is None:
        sentinels = [999.0, -999.0, 9999.0, -9999.0]

    field_name = "latitude" if is_latitude else "longitude"
    if raw_val is None:
        logger.log(source_row, field_name, None, None, "missing_coord")
        return None, None, False

    # Float/Int
    if isinstance(raw_val, (int, float)):
        val = float(raw_val)
        if any(abs(val - s) < 1e-4 for s in sentinels):
            logger.log(source_row, field_name, raw_val, None, "sentinel_value")
            return None, None, False

        max_bound = 90.0 if is_latitude else 180.0
        if abs(val) > max_bound:
            logger.log(source_row, field_name, raw_val, val, "coord_out_of_bounds")
            return val, None, False

        return val, None, True

    raw_str = str(raw_val).strip()
    if not raw_str or raw_str.lower() in ("null", "none", "nan", "-", "n/a"):
        logger.log(source_row, field_name, raw_val, None, "missing_coord")
        return None, None, False

    precision = extract_raw_precision(raw_str)

    # Decimal comma replacement
    clean_str = raw_str.replace(",", ".")

    # DMS check
    m_dms = DMS_RE.search(clean_str)
    if m_dms:
        deg = float(m_dms.group("deg"))
        minute = float(m_dms.group("min"))
        sec = float(m_dms.group("sec"))
        hemi = (m_dms.group("hemi") or "").upper()
        sign = -1.0 if deg < 0 or hemi in ("S", "W") else 1.0
        val = (abs(deg) + minute / 60.0 + sec / 3600.0) * sign
        logger.log(source_row, field_name, raw_val, val, "parsed_dms")
        return val, precision, True

    # DDM check
    m_ddm = DDM_RE.search(clean_str)
    if m_ddm:
        deg = float(m_ddm.group("deg"))
        minute = float(m_ddm.group("min"))
        hemi = (m_ddm.group("hemi") or "").upper()
        sign = -1.0 if deg < 0 or hemi in ("S", "W") else 1.0
        val = (abs(deg) + minute / 60.0) * sign
        logger.log(source_row, field_name, raw_val, val, "parsed_ddm")
        return val, precision, True

    # Hemisphere prefix
    m_pref = HEMI_PREFIX_RE.match(clean_str)
    if m_pref:
        hemi = m_pref.group(1).upper()
        num = float(m_pref.group(2))
        val = -num if hemi in ("S", "W") else num
        logger.log(source_row, field_name, raw_val, val, "parsed_hemi_prefix")
        return val, precision, True

    # Hemisphere suffix
    m_suff = HEMI_SUFFIX_RE.match(clean_str)
    if m_suff:
        num = float(m_suff.group(1))
        hemi = m_suff.group(2).upper()
        val = -num if hemi in ("S", "W") else num
        logger.log(source_row, field_name, raw_val, val, "parsed_hemi_suffix")
        return val, precision, True

    # Standard numeric float
    try:
        val = float(clean_str)
        if any(abs(val - s) < 1e-4 for s in sentinels):
            logger.log(source_row, field_name, raw_val, None, "sentinel_value")
            return None, precision, False

        max_bound = 90.0 if is_latitude else 180.0
        if abs(val) > max_bound:
            logger.log(source_row, field_name, raw_val, val, "coord_out_of_bounds")
            return val, precision, False

        if clean_str != raw_str:
            logger.log(source_row, field_name, raw_str, val, "decimal_comma_fixed")

        return val, precision, True
    except ValueError:
        logger.log(source_row, field_name, raw_str, None, "unparseable_coord")
        return None, precision, False
