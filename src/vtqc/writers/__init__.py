"""Output writers package for Stage 9."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence
from vtqc.clean.log import CleaningLogEntry
from vtqc.writers.anomalies_json import write_anomalies_json
from vtqc.writers.clean_json import write_clean_data_json
from vtqc.writers.manifest import write_run_manifest_json
from vtqc.writers.report_md import write_anomaly_report_md


def write_cleaning_log_json(
    out_dir: Path | str,
    entries: Sequence[CleaningLogEntry],
) -> Path:
    """Atomically write cleaning_log.json."""
    path = Path(out_dir) / "cleaning_log.json"
    payload = [e.model_dump() for e in entries]

    temp_path = path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    temp_path.rename(path)
    return path


__all__ = [
    "write_clean_data_json",
    "write_anomalies_json",
    "write_anomaly_report_md",
    "write_run_manifest_json",
    "write_cleaning_log_json",
]
