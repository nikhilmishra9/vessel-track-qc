# vessel-track-qc (`vtqc`)

> Clean, normalise, and flag anomalies in ship GPS position data using deterministic detectors plus LLM triage.

`vessel-track-qc` is a command-line tool that takes a dirty Excel export of ship GPS positions, cleans and normalises it, identifies anomalies using deterministic detectors combined with LLM triage, and outputs a trusted dataset, a machine-readable anomaly list, and a human-readable anomaly report.

## Prototype status

This is a working v0.1 prototype. The bundled sample runs through the complete
pipeline, and Gemini is the default provider; Claude and GPT adapters are also
available. It is not yet production-ready. The sections below distinguish what
the prototype does today from planned work.

---

## Available now

- **Excel ingestion:** Reads one `.xlsx` worksheet, finds the required headers, and retains the original Excel `source_row` for traceability.
- **Cleaning and normalization:** Parses supported timestamp formats; decimal, DDM, DMS, and hemisphere-form coordinates; normalizes voyage IDs; rejects missing, sentinel, out-of-range, and `(0, 0)` coordinates; removes exact duplicates; and records actions in `cleaning_log.json`.
- **Track preparation:** Sorts valid points per voyage, calculates distance, elapsed time, implied speed, bearing, bearing change, motion state, and time-gap segments.
- **Deterministic detection:** Runs 13 detectors for position jumps, frozen GPS, swapped coordinates, gaps, noise, low precision, land positions, replayed blocks, oscillation, circular tracks, timestamp regressions, conflicting duplicates, and kinematic limits.
- **LLM triage:** Sends one compact suspicious window at a time—not the full workbook—to Gemini by default, or optionally Claude/GPT. Responses are validated as structured verdicts and cached by window, prompt version, and model.
- **Implemented verification:** Checks verdict schema, affected point IDs, valid anomaly/action combinations, the configured confidence floor, and a hard-speed override for implausible positions.
- **Implemented resolution:** Drops points, swaps coordinates back when approved, and can exclude review points from the trusted output.
- **Outputs:** A full `run` writes `clean_data.json`, `anomalies.json`, `anomaly_report.md`, `cleaning_log.json`, and `run_manifest.json`.

## Planned next features

- **Complete resolution actions:** interpolate approved gaps, apply timestamp-shift corrections, retain low-precision points when configured, annotate gaps in the trusted output, and define deterministic precedence for overlapping anomalies.
- **Stronger LLM verification:** recompute each numerical metric quoted by the LLM and reject or route to review when its cited evidence disagrees with the source track.
- **Complete evaluator:** replace the current count-based smoke-test metrics with time-range/IoU event matching, type accuracy, cleaning accuracy, decoy false-positive analysis, and rules-only versus LLM lift.
- **Detector robustness:** fix the known small-fixture cadence-baseline issue in the gap detector, then expand positive, negative, and decoy detector tests.
- **LLM run controls:** implement the configured bounded concurrency and maximum-window limits, along with a true token/cost-only dry run.
- **Report command:** make `vtqc report` regenerate `anomaly_report.md` from existing saved artifacts.

## Current limitations

- `vtqc evaluate` is useful for a quick subset smoke test, including `--voyage`, but its recall and precision are count-based and are not yet a trustworthy quality benchmark.
- Only `drop_points`, `swap_back`, and review exclusion currently change the trusted point set.
- LLM-provided evidence is schema-validated but its individual cited values are not yet independently recomputed.
- One unit test for the gap detector currently fails because a two-interval test fixture distorts the detector's median cadence baseline.

---

## Quick Start

### 1. Prerequisites

- Python 3.11+
- [Poetry](https://python-poetry.org/) (2.x recommended)
- LLM API key: **Gemini** (default), Claude, or GPT (optional if running `--no-llm`)

### 2. Installation

Clone the repository and install dependencies:

```bash
poetry install --all-extras
```

Copy the example environment file and configure your API key (Gemini is the default provider):

```bash
cp .env.example .env
export GEMINI_API_KEY="your-gemini-api-key"
```

*(Alternatively, set `ANTHROPIC_API_KEY` for Claude or `OPENAI_API_KEY` for GPT).*

### 3. Worked Example

Run the complete pipeline on the provided synthetic sample dataset:

```bash
# Run full pipeline with default LLM triage (Google Gemini)
poetry run vtqc run sample_data/raw_positions_sample.xlsx --out out/

# Or run with Anthropic Claude / OpenAI GPT
poetry run vtqc run sample_data/raw_positions_sample.xlsx --out out/ --provider claude --model claude-sonnet-5-5
poetry run vtqc run sample_data/raw_positions_sample.xlsx --out out/ --provider gpt --model gpt-4o-mini

# Or run rules-only baseline without any LLM
poetry run vtqc run sample_data/raw_positions_sample.xlsx --out out/ --no-llm
```

### 4. Output Files

All full-pipeline outputs are written to the directory supplied through `--out`
(`out/` by default):

- `clean_data.json`: Cleaned, validated positions per voyage with quality flags.
- `anomalies.json`: Machine-readable detected anomalies with LLM reasons and confidence.
- `anomaly_report.md`: Human-readable summary report with review queues.
- `cleaning_log.json`: Complete audit log of every parsing and normalisation step.
- `run_manifest.json`: Reproducibility manifest with configuration, input hash, package versions, and run statistics.

---

## CLI Usage

```bash
# Full pipeline (default provider: gemini)
vtqc run input.xlsx --out out/ [--config config.yaml] [--provider gemini|claude|gpt] [--model NAME] [--no-llm] [--voyage VY-2025-0104]

# Cleaning and normalisation only; writes cleaning_log.json
vtqc clean input.xlsx --out out/

# Deterministic detection only; prints hit/window counts
vtqc detect input.xlsx --out out/

# Report command placeholder; report regeneration is planned
vtqc report out/run-dir/

# Evaluate pipeline run against an answer key
vtqc evaluate out/run-dir/ --key sample_data/answer_key.xlsx

# Evaluate a run filtered to one voyage against that voyage's key entries
vtqc evaluate out/run-dir/ --key sample_data/answer_key.xlsx --voyage VY-2025-0101
```

For a run that used `--voyage`, pass the same voyage ID to `evaluate`; otherwise it will compare the filtered output with the entire answer key.

---

## Architecture & Documentation

For in-depth details, consult:
- [`project.md`](project.md): Complete architecture blueprint, specifications, and pipeline stages.
- [`docs/architecture.md`](docs/architecture.md): Stage-by-stage architecture explanation.
- [`docs/anomaly_types.md`](docs/anomaly_types.md): Catalog of supported anomaly and decoy types.
- [`docs/output_schemas.md`](docs/output_schemas.md): Schema reference for all generated files.
