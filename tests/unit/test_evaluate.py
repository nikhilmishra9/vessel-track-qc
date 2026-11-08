"""Tests for evaluation filtering."""

import json
from pathlib import Path

from openpyxl import Workbook

from vtqc.evaluate import evaluate_run


def test_evaluate_filters_run_and_answer_key_by_voyage(tmp_path: Path) -> None:
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "anomalies.json").write_text(
        json.dumps(
            [
                {"voyage_id": "VY-2025-0101", "is_anomaly": True},
                {"voyage_id": "VY-2025-0102", "is_anomaly": True},
            ]
        ),
        encoding="utf-8",
    )

    key_path = tmp_path / "answer_key.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Anomalies"
    sheet.append(["anomaly_id", "voyage"])
    sheet.append(["A-0101", "VY-2025-0101"])
    sheet.append(["A-0102", "VY-2025-0102"])
    workbook.save(key_path)

    results = evaluate_run(run_dir, key_path, voyage_id="vy-2025-0101")

    assert results["voyage_filter"] == "VY-2025-0101"
    assert results["total_planted_anomalies"] == 1
    assert results["total_flagged_detections"] == 1
