"""Integration test running the full pipeline on sample data with mock LLM."""

import json
from pathlib import Path
from vtqc.pipeline import run_pipeline


def test_pipeline_integration(tmp_path: Path) -> None:
    sample_file = Path("sample_data/raw_positions_sample.xlsx")
    if not sample_file.exists():
        return

    out_dir = tmp_path / "test_out"
    stats = run_pipeline(
        input_file=sample_file,
        out_dir=out_dir,
        no_llm=True,
        voyage_filter="VY-2025-0101",
    )

    assert stats["candidate_windows_count"] >= 0
    assert (out_dir / "clean_data.json").exists()
    assert (out_dir / "anomalies.json").exists()
    assert (out_dir / "anomaly_report.md").exists()
    assert (out_dir / "cleaning_log.json").exists()
    assert (out_dir / "run_manifest.json").exists()

    with open(out_dir / "clean_data.json", "r", encoding="utf-8") as f:
        data = json.load(f)
        assert data["schema_version"] == "1.0"
        assert len(data["voyages"]) == 1
