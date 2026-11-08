"""Unit tests for clean package components."""

from datetime import datetime, timezone
from vtqc.clean.coords import parse_coordinate
from vtqc.clean.log import CleaningLogger
from vtqc.clean.timestamps import parse_timestamp
from vtqc.clean.voyage import normalise_voyage_id


def test_voyage_id_normalisation() -> None:
    logger = CleaningLogger()
    assert normalise_voyage_id("vy-2025-0104", 2, logger) == "VY-2025-0104"
    assert normalise_voyage_id(" VY-2025-104 ", 3, logger) == "VY-2025-0104"
    assert normalise_voyage_id("VY2025-0104", 4, logger) == "VY-2025-0104"


def test_timestamp_parsing() -> None:
    logger = CleaningLogger()
    # Native ISO
    dt = parse_timestamp("2025-02-14T05:10:00Z", 2, logger)
    assert dt == datetime(2025, 2, 14, 5, 10, 0, tzinfo=timezone.utc)

    # Epoch seconds
    dt_epoch = parse_timestamp("1739512200", 3, logger)
    assert dt_epoch is not None and dt_epoch.year == 2025


def test_coord_parsing_variants() -> None:
    logger = CleaningLogger()
    # Decimal comma
    val, prec, valid = parse_coordinate("51,9523", True, 2, logger)
    assert valid and abs(val - 51.9523) < 1e-4

    # Hemisphere suffix
    val, prec, valid = parse_coordinate("33.85 S", True, 3, logger)
    assert valid and abs(val - (-33.85)) < 1e-4

    # Sentinel
    val, prec, valid = parse_coordinate("999", True, 4, logger)
    assert not valid
