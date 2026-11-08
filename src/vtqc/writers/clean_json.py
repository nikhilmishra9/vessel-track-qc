"""Writer for clean_data.json output."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


def write_clean_data_json(
    out_dir: Path | str,
    source_file: str,
    voyages_data: list[dict[str, Any]],
) -> Path:
    """Atomically write clean_data.json to the output directory."""
    path = Path(out_dir) / "clean_data.json"
    payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_file": source_file,
        "voyages": voyages_data,
    }

    temp_path = path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    temp_path.rename(path)
    return path
