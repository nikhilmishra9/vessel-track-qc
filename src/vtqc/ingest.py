"""Stage 1: Ingestion of raw Excel position data."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
import openpyxl
from vtqc.errors import IngestError, MissingColumnsError
from vtqc.models import RawRow

CANONICAL_ALIASES: dict[str, list[str]] = {
    "timestamp": ["timestamp", "time", "datetime", "date time", "utc time"],
    "latitude": ["latitude", "lat"],
    "longitude": ["longitude", "lon", "long", "lng"],
    "voyage": ["voyage number", "voyage no", "voyage", "voyage id"],
}


def read_excel_positions(
    file_path: Path | str,
    sheet_name_or_idx: str | int = 0,
    progress_callback: Callable[[int], None] | None = None,
) -> list[RawRow]:
    """Read Excel workbook preserving exact cell contents and source row indices via single-pass streaming."""
    path = Path(file_path)
    if not path.exists():
        raise IngestError(f"Input file not found: {path}")

    wb = openpyxl.load_workbook(filename=str(path), read_only=True, data_only=True)
    if isinstance(sheet_name_or_idx, int):
        sheet = wb.worksheets[sheet_name_or_idx]
    else:
        if sheet_name_or_idx not in wb.sheetnames:
            raise IngestError(f"Sheet '{sheet_name_or_idx}' not found in workbook.")
        sheet = wb[sheet_name_or_idx]

    raw_rows: list[RawRow] = []
    header_row_idx: int | None = None
    col_map: dict[str, int] = {}

    # Stream through rows sequentially in a single pass O(N)
    for row_idx, row_values in enumerate(sheet.iter_rows(values_only=True), start=1):
        if header_row_idx is None:
            if row_idx <= 20:
                row_str_map = {
                    str(v).strip().lower(): col_idx
                    for col_idx, v in enumerate(row_values)
                    if v is not None and str(v).strip()
                }
                matched: dict[str, int] = {}
                for canonical, aliases in CANONICAL_ALIASES.items():
                    for alias in aliases:
                        if alias in row_str_map:
                            matched[canonical] = row_str_map[alias]
                            break

                if len(matched) == len(CANONICAL_ALIASES):
                    header_row_idx = row_idx
                    col_map = matched
            continue

        ts_col = col_map["timestamp"]
        lat_col = col_map["latitude"]
        lon_col = col_map["longitude"]
        vy_col = col_map["voyage"]

        num_cols = len(row_values)
        ts_val = row_values[ts_col] if ts_col < num_cols else None
        lat_val = row_values[lat_col] if lat_col < num_cols else None
        lon_val = row_values[lon_col] if lon_col < num_cols else None
        vy_val = row_values[vy_col] if vy_col < num_cols else None

        # Drop entirely empty rows
        if ts_val is None and lat_val is None and lon_val is None and vy_val is None:
            continue

        raw_rows.append(
            RawRow(
                source_row=row_idx,
                raw_timestamp=ts_val,
                raw_latitude=lat_val,
                raw_longitude=lon_val,
                raw_voyage=vy_val,
            )
        )

        if progress_callback and len(raw_rows) % 5000 == 0:
            progress_callback(len(raw_rows))

    wb.close()

    if header_row_idx is None:
        raise MissingColumnsError(
            f"Could not locate required canonical headers ({list(CANONICAL_ALIASES.keys())}) in first 20 rows."
        )

    return raw_rows
