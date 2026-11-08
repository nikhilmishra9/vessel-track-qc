"""Pipeline orchestration coordinating Stages 1 through 9 with live progress tracking."""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any
import typer
from vtqc.clean import clean_raw_rows
from vtqc.clean.log import CleaningLogger
from vtqc.config import VTQCConfig
from vtqc.context import build_window_context
from vtqc.detectors import run_detectors
from vtqc.ingest import read_excel_positions
from vtqc.llm import LLMCache, LLMClient, MockLLMClient, create_llm_client
from vtqc.models import (
    AnomalyRecord,
    CandidateWindow,
    TrackPoint,
)
from vtqc.resolve import resolve_actions
from vtqc.segment import compute_track_dynamics, identify_gap_segments
from vtqc.verify import verify_verdict
from vtqc.writers import (
    write_anomalies_json,
    write_anomaly_report_md,
    write_clean_data_json,
    write_cleaning_log_json,
    write_run_manifest_json,
)


def _log_step(step: str, title: str) -> None:
    """Print standard step header."""
    typer.secho(f"\n[{step}] {title}", fg=typer.colors.CYAN, bold=True)


def _log_done(msg: str) -> None:
    """Print success message for step."""
    typer.secho(f"  ✓ {msg}", fg=typer.colors.GREEN)


def run_pipeline(
    input_file: Path | str,
    out_dir: Path | str,
    config: VTQCConfig | None = None,
    no_llm: bool = False,
    voyage_filter: str | None = None,
    custom_llm_client: LLMClient | None = None,
    verbose: bool = True,
) -> dict[str, Any]:
    """Execute stages 1 through 9 of the vessel-track-qc pipeline with live progress."""
    start_time = time.time()
    cfg = config or VTQCConfig.load()
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # -------------------------------------------------------------
    # Stage 1: Ingest
    # -------------------------------------------------------------
    if verbose:
        _log_step("1/9", f"Ingesting Excel positions from '{input_file}'...")
    t_stage = time.time()
    raw_rows = read_excel_positions(input_file, sheet_name_or_idx=cfg.input.sheet)
    if verbose:
        _log_done(f"Ingested {len(raw_rows):,} raw rows in {time.time() - t_stage:.2f}s")

    # -------------------------------------------------------------
    # Stage 2: Clean & Normalise
    # -------------------------------------------------------------
    if verbose:
        _log_step("2/9", "Cleaning & normalising timestamps, coordinates, and voyage IDs...")
    t_stage = time.time()
    cleaning_logger = CleaningLogger()
    clean_rows = clean_raw_rows(raw_rows, cfg, cleaning_logger)
    valid_count = sum(1 for r in clean_rows if r.is_valid)
    if verbose:
        _log_done(f"Parsed {len(clean_rows):,} rows ({valid_count:,} valid, {len(cleaning_logger.entries):,} transformations/drops logged) in {time.time() - t_stage:.2f}s")

    # Group by voyage
    voyage_rows: dict[str, list[Any]] = {}
    for r in clean_rows:
        if voyage_filter and r.voyage_id != voyage_filter:
            continue
        voyage_rows.setdefault(r.voyage_id, []).append(r)

    if not voyage_rows:
        if verbose:
            typer.secho(f"  ⚠ Warning: No data found matching voyage filter '{voyage_filter}'", fg=typer.colors.YELLOW)
        return {"duration_seconds": 0.0, "candidate_windows_count": 0, "anomalies_count": 0, "tokens_used": 0}

    # -------------------------------------------------------------
    # Stage 3: Segment & Dynamics
    # -------------------------------------------------------------
    if verbose:
        _log_step("3/9", f"Computing track dynamics & temporal segmentation ({len(voyage_rows)} voyage(s))...")
    t_stage = time.time()
    voyage_points: dict[str, list[TrackPoint]] = {}
    voyage_segments: dict[str, list[dict[str, Any]]] = {}
    for v_id, rows in voyage_rows.items():
        pts = compute_track_dynamics(rows, cfg.segment)
        voyage_points[v_id] = pts
        voyage_segments[v_id] = identify_gap_segments(pts, cfg.segment)
    total_pts = sum(len(p) for p in voyage_points.values())
    if verbose:
        _log_done(f"Track dynamics computed for {total_pts:,} points across {len(voyage_rows)} voyage(s) in {time.time() - t_stage:.2f}s")

    # -------------------------------------------------------------
    # Stage 4: Deterministic Detectors
    # -------------------------------------------------------------
    if verbose:
        _log_step("4/9", "Running 13 deterministic detectors (D01-D13) & window clustering...")
    t_stage = time.time()
    all_windows: list[CandidateWindow] = []
    total_hits = 0
    for v_id, pts in voyage_points.items():
        hits, windows = run_detectors(v_id, pts, cfg.detect)
        total_hits += len(hits)
        all_windows.extend(windows)
    if verbose:
        _log_done(f"Found {total_hits} detector hits -> merged into {len(all_windows)} candidate window(s) in {time.time() - t_stage:.2f}s")

    # Setup LLM client
    llm_client: LLMClient
    provider_name = cfg.llm.provider
    model_name = cfg.llm.model
    if no_llm or not cfg.llm.enabled:
        llm_client = MockLLMClient()
        provider_name = "rules-baseline"
        model_name = "mock"
    elif custom_llm_client:
        llm_client = custom_llm_client
    else:
        cache = LLMCache(cfg.llm.cache_dir)
        llm_client = create_llm_client(
            provider=cfg.llm.provider,
            model=cfg.llm.model,
            cache=cache,
            max_retries=cfg.llm.max_retries,
        )

    # Load prompt
    prompt_res = Path(__file__).parent / "resources" / "prompts" / "triage_v1.md"
    system_prompt = (
        prompt_res.read_text(encoding="utf-8")
        if prompt_res.exists()
        else "You are a maritime data quality analyst."
    )

    # -------------------------------------------------------------
    # Stages 5, 6, 7: Context, LLM Triage, and Verification
    # -------------------------------------------------------------
    if verbose:
        _log_step("5-7/9", f"LLM Triage & Verification ({provider_name.upper()}: {model_name})...")
        if not all_windows:
            _log_done("No candidate windows flagged - clean track.")

    anomalies: list[AnomalyRecord] = []
    total_tokens = 0
    t_llm_start = time.time()
    num_windows = len(all_windows)

    for idx, win in enumerate(all_windows, start=1):
        pts = voyage_points[win.voyage_id]
        context = build_window_context(win, pts)

        pct = int(idx / num_windows * 100)
        elapsed_llm = time.time() - t_llm_start
        avg_per_win = elapsed_llm / idx
        remaining_s = int(avg_per_win * (num_windows - idx))

        if verbose:
            sys.stdout.write(f"\r  ▶ Triaging window [{idx}/{num_windows}] ({pct}%) • ETA: {remaining_s}s... ")
            sys.stdout.flush()

        verdict, meta = llm_client.triage_window(context, system_prompt)
        total_tokens += meta.get("input_tokens", 0) + meta.get("output_tokens", 0)

        win_pts = [p for p in pts if p.point_id in win.point_ids]
        verification_status, decision = verify_verdict(
            verdict, win, win_pts, cfg.detect, cfg.llm
        )

        anom_id = f"A-{win.voyage_id}-{idx:03d}"
        anomalies.append(
            AnomalyRecord(
                anomaly_id=anom_id,
                voyage_id=win.voyage_id,
                window={
                    "start_ts": win.start_ts.isoformat(),
                    "end_ts": win.end_ts.isoformat(),
                    "point_ids": win.point_ids,
                },
                is_anomaly=verdict.is_anomaly,
                type=verdict.type,
                affected_point_indices=verdict.affected_point_indices,
                confidence=verdict.confidence,
                reason=verdict.reason,
                recommended_action=verdict.recommended_action,
                evidence=win.evidence,
                detectors_fired=win.detectors_fired,
                source_rows=win.source_rows,
                verification=verification_status,
                decision=decision,
                llm=meta,
            )
        )

        if verbose:
            # Overwrite line with verdict summary
            prefix = "└──" if idx == num_windows else "├──"
            cached_tag = " (cached)" if meta.get("cached") else ""
            status_tag = f"[{verification_status['status']}]"
            verdict_text = f"{verdict.type.value} ({verdict.confidence * 100:.0f}%) -> {decision.get('applied_action')}"
            sys.stdout.write(f"\r  {prefix} Window {idx}/{num_windows} ({win.window_id}): {verdict_text} {status_tag}{cached_tag}             \n")
            sys.stdout.flush()

    if verbose and num_windows > 0:
        _log_done(f"Completed LLM triage for {num_windows} window(s) ({total_tokens:,} tokens) in {time.time() - t_llm_start:.2f}s")

    # -------------------------------------------------------------
    # Stage 8: Resolve Actions & Build Trusted Track
    # -------------------------------------------------------------
    if verbose:
        _log_step("8/9", "Resolving anomaly actions and constructing trusted dataset...")
    t_stage = time.time()
    clean_voyages_output: list[dict[str, Any]] = []
    total_kept = 0
    total_raw_points = 0

    for v_id, pts in voyage_points.items():
        total_raw_points += len(pts)
        v_anoms = [a for a in anomalies if a.voyage_id == v_id]
        trusted_pts = resolve_actions(pts, v_anoms, cfg.resolve)
        total_kept += len(trusted_pts)
        clean_voyages_output.append({
            "voyage_id": v_id,
            "point_count": len(trusted_pts),
            "start_ts": pts[0].ts.isoformat() if pts else None,
            "end_ts": pts[-1].ts.isoformat() if pts else None,
            "median_interval_s": 15,
            "segments": voyage_segments[v_id],
            "points": trusted_pts,
        })
    if verbose:
        _log_done(f"Produced trusted dataset: {total_kept:,} of {total_raw_points:,} points kept in {time.time() - t_stage:.2f}s")

    # -------------------------------------------------------------
    # Stage 9: Output Writers
    # -------------------------------------------------------------
    if verbose:
        _log_step("9/9", f"Writing deliverable outputs to '{out_path}/'...")
    t_stage = time.time()
    write_clean_data_json(out_path, str(input_file), clean_voyages_output)
    write_anomalies_json(out_path, anomalies)
    write_cleaning_log_json(out_path, cleaning_logger.entries)

    total_duration = round(time.time() - start_time, 2)
    stats = {
        "duration_seconds": total_duration,
        "candidate_windows_count": len(all_windows),
        "anomalies_count": len([a for a in anomalies if a.is_anomaly]),
        "tokens_used": total_tokens,
    }
    write_anomaly_report_md(out_path, anomalies, cleaning_logger.entries, stats)
    write_run_manifest_json(out_path, input_file, cfg.model_dump(), stats)

    if verbose:
        _log_done(f"Wrote clean_data.json, anomalies.json, anomaly_report.md, cleaning_log.json, run_manifest.json in {time.time() - t_stage:.2f}s")
        typer.secho(
            f"\n✨ Completed pipeline in {total_duration}s! Confirmed anomalies: {stats['anomalies_count']}/{stats['candidate_windows_count']} candidate windows.",
            fg=typer.colors.BRIGHT_GREEN,
            bold=True,
        )

    return stats
