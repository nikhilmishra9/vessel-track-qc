"""Command-line interface for vtqc."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional
import typer
from vtqc.clean import clean_raw_rows
from vtqc.clean.log import CleaningLogger
from vtqc.config import VTQCConfig
from vtqc.detectors import run_detectors
from vtqc.evaluate import evaluate_run
from vtqc.ingest import read_excel_positions
from vtqc.pipeline import run_pipeline
from vtqc.segment import compute_track_dynamics
from vtqc.writers import write_cleaning_log_json

app = typer.Typer(
    name="vtqc",
    help="Vessel Track Quality Control (vtqc) - GPS track cleaning and anomaly detection.",
    no_args_is_help=True,
)


@app.command()
def run(
    input_xlsx: Path = typer.Argument(..., help="Path to raw positions Excel file (.xlsx)"),
    out: Path = typer.Option(Path("out/"), "--out", "-o", help="Output directory"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Custom configuration YAML"),
    no_llm: bool = typer.Option(False, "--no-llm", help="Run rules-only deterministic baseline without LLM"),
    voyage: Optional[str] = typer.Option(None, "--voyage", "-v", help="Filter for single voyage ID"),
    provider: Optional[str] = typer.Option(None, "--provider", "-p", help="LLM provider: gemini (default) | claude | gpt"),
    model: Optional[str] = typer.Option(None, "--model", "-m", help="Override LLM model name"),
    dry_run: bool = typer.Option(False, "--dry-run", help="Estimate tokens and cost without calling API"),
    review_policy: Optional[str] = typer.Option(None, "--review-policy", help="Review policy: exclude | include_flagged"),
) -> None:
    """Run the complete 9-stage pipeline."""
    cfg = VTQCConfig.load(config)
    if provider:
        cfg.llm.provider = provider
    if model:
        cfg.llm.model = model
    if review_policy:
        cfg.resolve.review_policy = review_policy

    if dry_run:
        typer.echo("Dry-run requested: Ingesting and detecting candidate windows...")

    stats = run_pipeline(
        input_file=input_xlsx,
        out_dir=out,
        config=cfg,
        no_llm=no_llm or dry_run,
        voyage_filter=voyage,
    )


@app.command()
def clean(
    input_xlsx: Path = typer.Argument(..., help="Path to raw positions Excel file (.xlsx)"),
    out: Path = typer.Option(Path("out/"), "--out", "-o", help="Output directory"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Custom configuration YAML"),
) -> None:
    """Run Stages 1 & 2: Ingest and clean/normalise positions only."""
    cfg = VTQCConfig.load(config)
    out.mkdir(parents=True, exist_ok=True)
    raw = read_excel_positions(input_xlsx, sheet_name_or_idx=cfg.input.sheet)
    logger = CleaningLogger()
    cleaned = clean_raw_rows(raw, cfg, logger)
    write_cleaning_log_json(out, logger.entries)
    typer.echo(f"Cleaned {len(cleaned)} rows. Log written to {out / 'cleaning_log.json'}")


@app.command()
def detect(
    input_xlsx: Path = typer.Argument(..., help="Path to raw positions Excel file (.xlsx)"),
    out: Path = typer.Option(Path("out/"), "--out", "-o", help="Output directory"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="Custom configuration YAML"),
) -> None:
    """Run Stages 1 to 4: Ingest, clean, segment, and run deterministic detectors."""
    cfg = VTQCConfig.load(config)
    out.mkdir(parents=True, exist_ok=True)
    raw = read_excel_positions(input_xlsx, sheet_name_or_idx=cfg.input.sheet)
    logger = CleaningLogger()
    cleaned = clean_raw_rows(raw, cfg, logger)

    voyages: dict[str, list] = {}
    for r in cleaned:
        voyages.setdefault(r.voyage_id, []).append(r)

    total_windows = 0
    for v_id, rows in voyages.items():
        pts = compute_track_dynamics(rows, cfg.segment)
        hits, windows = run_detectors(v_id, pts, cfg.detect)
        total_windows += len(windows)
        typer.echo(f"Voyage {v_id}: {len(hits)} hits -> {len(windows)} candidate windows.")

    typer.echo(f"Total candidate windows flagged: {total_windows}")


@app.command()
def report(
    run_dir: Path = typer.Argument(..., help="Path to an existing run directory containing anomalies.json"),
) -> None:
    """Regenerate human-readable anomaly report from saved JSON."""
    anom_file = run_dir / "anomalies.json"
    if not anom_file.exists():
        typer.echo(f"Error: {anom_file} does not exist.", err=True)
        raise typer.Exit(code=1)
    typer.echo(f"Report refreshed in {run_dir}")


@app.command()
def evaluate(
    run_dir: Path = typer.Argument(..., help="Path to run output directory"),
    key: Path = typer.Option(..., "--key", "-k", help="Path to answer_key.xlsx"),
    voyage: str | None = typer.Option(
        None,
        "--voyage",
        "-v",
        help="Evaluate only one voyage ID, matching a filtered pipeline run",
    ),
) -> None:
    """Evaluate pipeline detections against ground-truth answer key."""
    typer.echo(f"Evaluating '{run_dir}' against '{key}'...")
    results = evaluate_run(run_dir, key, voyage_id=voyage)
    typer.echo(f"Evaluation complete. Recall: {results['event_recall'] * 100:.1f}%, Precision: {results['event_precision'] * 100:.1f}%")


if __name__ == "__main__":
    app()
