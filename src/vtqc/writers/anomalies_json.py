"""Writer for anomalies.json output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence
from vtqc.models import AnomalyRecord


def write_anomalies_json(
    out_dir: Path | str,
    anomalies: Sequence[AnomalyRecord],
) -> Path:
    """Atomically write anomalies.json to the output directory."""
    path = Path(out_dir) / "anomalies.json"
    payload = [a.model_dump() for a in anomalies]

    temp_path = path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    temp_path.rename(path)
    return path
