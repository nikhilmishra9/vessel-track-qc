"""Writer for run_manifest.json reproducibility artifact."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any
import openpyxl
import pandas
import pydantic
import vtqc


def compute_file_sha256(file_path: Path | str) -> str:
    """Calculate SHA-256 digest of input file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def write_run_manifest_json(
    out_dir: Path | str,
    input_file: Path | str,
    config_dict: dict[str, Any],
    stats: dict[str, Any],
) -> Path:
    """Atomically record run parameters, package versions, and cost metrics."""
    path = Path(out_dir) / "run_manifest.json"
    in_path = Path(input_file)

    manifest_data = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "input_file": str(in_path),
        "input_sha256": compute_file_sha256(in_path) if in_path.exists() else None,
        "packages": {
            "vtqc": vtqc.__version__,
            "pandas": pandas.__version__,
            "openpyxl": openpyxl.__version__,
            "pydantic": pydantic.__version__,
        },
        "config": config_dict,
        "execution_stats": stats,
    }

    temp_path = path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(manifest_data, f, indent=2)
    temp_path.rename(path)
    return path
