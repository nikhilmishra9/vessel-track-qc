# project.md - Vessel Track Anomaly Detector

> Core blueprint for the project. Everything else (code, tests, README) follows from this file.
> If code and this file disagree, either fix the code or update this file in the same change.

- **Working name:** `vessel-track-qc` (CLI: `vtqc`)
- **Status:** v0.1 working prototype
- **Language / runtime:** Python 3.11+
- **One-line summary:** A command-line tool that takes a dirty Excel export of ship GPS positions, cleans and normalises it, finds anomalies using deterministic detectors plus LLM triage, and outputs a trusted dataset, a machine-readable anomaly list and a human-readable anomaly report.

### Current prototype status

Stages 1–9 are implemented and the bundled sample can be run end-to-end. Gemini is
the default LLM provider; Claude and OpenAI adapters are also available. The
implementation is intentionally still a prototype: evaluation currently reports
count-based metrics rather than event-range matching, several resolution actions
are not yet applied, and one gap-detector unit test is known to fail because the
small fixture distorts its cadence baseline. See the README's limitations section
before relying on metrics for production decisions.

---

## 1. Purpose and scope

### 1.1 Problem
High-frequency vessel position data (timestamp, latitude, longitude, voyage) arrives from loggers and exports in inconsistent formats and contains physically impossible or suspicious positions. Downstream analytics need data that can be trusted, and a record of what was changed or removed and why.

### 1.2 What the tool does
1. Reads one Excel file of raw positions (columns: timestamp, latitude, longitude, voyage number).
2. **Cleans and normalises** it (formats, units, voyage IDs, junk rows, duplicates, ordering).
3. **Detects anomalies** with cheap deterministic detectors that over-flag on purpose.
4. **Sends only the suspicious windows** (as compact summaries, never raw data) to an LLM for judgement and a plain-language reason.
5. **Verifies** verdict IDs, action compatibility, confidence, and hard rules; recomputing every LLM-cited metric is planned work.
6. **Writes three kinds of output:** clean data JSON, anomalies JSON, anomaly report.

### 1.3 Design principles
- **Deterministic code does the maths; the LLM does the judgement.** The LLM never reads thousands of raw coordinates and never does arithmetic we rely on.
- **Over-flag cheaply, filter smartly.** Detectors favour recall; the LLM and verification step restore precision.
- **Never change data silently.** Every cleaning action and every correction is logged with before and after values and the source row.
- **Hard physics beats LLM opinion.** If a point is physically impossible, the LLM cannot declare it fine.
- **Reproducible runs.** Same input + same config + cached LLM responses = same output.
- **Cleaning fixes format; anomaly detection judges plausibility.** Cleaning never "corrects" a position because it looks wrong (for example it will not swap latitude and longitude).

### 1.4 Non-goals for v1
Live streaming, multi-vessel or AIS traffic analysis, map or web UI, training custom ML models, weather or tide modelling, automatic correction using external sources, and handling files other than `.xlsx` (CSV can come later).

---

## 2. Inputs

### 2.1 Input file contract
One `.xlsx` file, first sheet by default (`--sheet` to override). Header row is auto-detected within the first 20 rows. Column names are matched case-insensitively against aliases:

| Canonical | Accepted aliases (examples) |
|---|---|
| `timestamp` | Timestamp, Time, DateTime, Date Time, UTC Time |
| `latitude` | Latitude, Lat |
| `longitude` | Longitude, Lon, Long, Lng |
| `voyage` | Voyage Number, Voyage No, Voyage, Voyage ID |

Missing required columns stop the run with a clear error that lists what was found.

### 2.2 Known dirtiness the cleaner must handle
| Area | Examples |
|---|---|
| Timestamps | Real Excel datetimes; ISO text; `T...Z`; text with offset (`+01:00`); `DD/MM/YYYY HH:MM:SS`; US `MM/DD/YYYY h:mm AM/PM`; Unix epoch seconds; stray spaces |
| Coordinates | Numbers; text numbers; decimal comma (`51,9523`); hemisphere suffix (`33.85 S`); prefix (`N 25 07.2`); degrees-decimal-minutes (`51°57.138'N`); degrees-minutes-seconds |
| Missing / sentinel | Blank, `N/A`, `null`, `-`, `NaN`; `999`, `-999`; latitude beyond +-90; `(0,0)` |
| Voyage IDs | `vy-2025-0104`, ` VY-2025-0104 `, `VY2025-0104`, `VY-2025-104`, blank |
| Structure | Exact duplicates, same-timestamp conflicts, out-of-order rows, rows from one voyage appended at the end, junk rows (`** LOGGER RESTARTED **`), empty rows, footer text |

Assumption (configurable): timestamps with no timezone are **UTC**.

---

## 3. Outputs

All files go to `--out <dir>` (default `./out/<input-stem>-<run-id>/`).

| File | Audience | Content |
|---|---|---|
| `clean_data.json` | Downstream ingestion | Trusted points per voyage, with provenance flags |
| `anomalies.json` | Machines / review tools | Every anomaly with the LLM-style structure defined in 3.2 |
| `anomaly_report.md` | Humans | Summary, per-voyage tables, narrative per anomaly, review queue, cleaning summary |
| `cleaning_log.json` | Audit | Every normalisation action (row, field, before, after, rule) |
| `run_manifest.json` | Reproducibility | Config used, file hash, library and model versions, token usage, cost estimate, timings |

### 3.1 `clean_data.json`
```json
{
  "schema_version": "1.0",
  "generated_at": "2026-11-02T10:15:00Z",
  "source_file": "raw_positions.xlsx",
  "voyages": [
    {
      "voyage_id": "VY-2025-0101",
      "point_count": 1432,
      "start_ts": "2025-02-14T05:10:00Z",
      "end_ts": "2025-02-14T11:42:15Z",
      "median_interval_s": 15,
      "segments": [
        {"segment_id": 1, "start_ts": "...", "end_ts": "...", "reason_split": "time_gap"}
      ],
      "points": [
        {"ts": "2025-02-14T05:10:00Z", "lat": 52.000312, "lon": 3.600118,
         "source_row": 2, "quality": "original"}
      ]
    }
  ]
}
```
`quality` is one of `original`, `normalised` (format fixed only), `corrected` (swap-back or time shift applied), `interpolated`. Timestamps are ISO 8601 UTC. Coordinates are decimal degrees (WGS84) with 6 decimals.

### 3.2 `anomalies.json` (the structure defined earlier, extended)
Each LLM verdict has these core fields, wrapped with identifiers and provenance:

```json
{
  "anomaly_id": "A-VY-2025-0104-003",
  "voyage_id": "VY-2025-0104",
  "window": {"start_ts": "...", "end_ts": "...", "point_ids": [1201, 1202, 1203]},
  "is_anomaly": true,
  "type": "position_jump",
  "affected_point_indices": [1202],
  "confidence": 0.93,
  "reason": "Point 1202 implies 412 kn from point 1201 and returns to the track at 1203; 58 km off-track for one sample.",
  "recommended_action": "drop_points",
  "evidence": {"max_implied_speed_kn": 412.0, "offset_from_track_km": 58.1},
  "detectors_fired": ["D01_position_jump"],
  "source_rows": [1203, 1204, 1205],
  "verification": {"status": "passed", "checks": ["schema", "indices", "metrics_recomputed"]},
  "decision": {"applied_action": "drop_points", "overridden_by": null},
  "llm": {"model": "claude-sonnet-5-5", "cached": false, "input_tokens": 612, "output_tokens": 148}
}
```

**`type` enum:** `position_jump`, `frozen_gps`, `swapped_coords`, `gap`, `noise`, `low_precision`, `land_position`, `replayed_block`, `oscillation`, `circular_track`, `timestamp_shift`, `conflicting_duplicate`, `plausible_behaviour`, `unknown`.

**`recommended_action` enum:** `drop_points`, `interpolate`, `swap_back`, `shift_time`, `annotate_gap`, `review`, `ignore`.

### 3.3 `anomaly_report.md`
Sections: run summary; counts by type and by voyage; one block per anomaly (what, where, evidence, LLM reason, action taken); review queue (low confidence or disagreements); cleaning summary (counts per rule); data quality score per voyage (share of points kept, corrected, dropped); run cost.

### 3.4 Default handling per anomaly type
| Type | Default action in `clean_data.json` |
|---|---|
| `position_jump` (spike) | Drop affected points; optionally interpolate |
| `position_jump` (persistent shift) | Drop shifted block; record segment break |
| `frozen_gps` | Drop repeated points after the first |
| `swapped_coords` | Swap back if the swapped position fits the track, else drop |
| `gap` | Keep nothing invented; add segment boundary and annotate (`interpolate_gaps: false` by default) |
| `noise` | Drop points beyond residual threshold, keep the rest |
| `low_precision` | Drop block (or keep flagged if `keep_low_precision: true`) |
| `land_position` | Drop |
| `replayed_block` | Drop the replayed copy |
| `oscillation` | Drop the displaced points |
| `circular_track` | Drop the whole window (spoofing suspected) |
| `timestamp_shift` | Shift block by the detected offset if confidence high, else review |
| `conflicting_duplicate` | Keep the one consistent with the track, drop the other |
| `plausible_behaviour` / `ignore` | Keep untouched |
| `review` / `unknown` | Per `review_policy` (default `exclude`: kept out of `clean_data.json`, listed in report) |

---

## 4. Architecture

```
xlsx
 -> 1 INGEST        read, find header, map columns, keep source_row
 -> 2 CLEAN         parse + normalise, log every change      -> cleaning_log.json
 -> 3 SEGMENT       per voyage: sort, split on gaps, motion state
 -> 4 DETECT        deterministic detectors -> candidate windows (over-flag)
 -> 5 CONTEXT       compact summary per window (never raw data)
 -> 6 LLM TRIAGE   structured JSON verdict + reason
 -> 7 VERIFY        schema, indices, recompute metrics, hard-rule overrides
 -> 8 RESOLVE       apply actions, build trusted dataset
 -> 9 WRITE         clean_data.json, anomalies.json, anomaly_report.md, run_manifest.json
```

### 4.1 Stage 1: Ingest
- Use `openpyxl`/`pandas` with every cell read as-is (no automatic type coercion that hides dirtiness).
- Keep `source_row` (the Excel row number) on every record for traceability.
- Drop fully empty rows; mark rows with text in the timestamp column and no coordinates as `junk` (logged).

### 4.2 Stage 2: Clean and normalise
Rules run in this order; each writes an entry to the cleaning log.

1. **Voyage ID:** strip, uppercase, regex-normalise to `VY-YYYY-NNNN` (pad digits, insert dashes). Unknown patterns are kept as-is and flagged. Blank IDs are inferred from the nearest rows in time order only when both neighbours agree (logged as `inferred`).
2. **Timestamps:** try, in order: native datetime, numeric epoch (seconds, or milliseconds if > 1e11), ISO with `Z`/offset (convert to UTC), then a list of explicit text formats. For `DD/MM` versus `MM/DD`, infer from the whole column (any day > 12 settles it) and apply consistently; unresolved ambiguity is flagged, not guessed.
3. **Coordinates:** parse numbers, decimal comma, hemisphere suffix or prefix (S and W become negative), DDM and DMS. Values outside +-90 / +-180, sentinels (`999`, `-999`) and exactly `(0,0)` become `invalid` (not deleted; they are removed from the trusted set and recorded).
4. **Missing values:** blank or `N/A` coordinates become `invalid`.
5. **Duplicates:** exact duplicates (same voyage, timestamp, lat, lon) are removed, keeping the first. Same timestamp but different position is **not** resolved here; it is passed to detector D12.
6. **Ordering:** keep `source_order`, then produce a time-sorted view per voyage. Out-of-order timestamps in source order are recorded as evidence for D11.
7. **Precision:** record decimal places of the raw text where available (evidence for D06).

Output of this stage is a typed table (`CleanRow`) plus `cleaning_log.json`. No semantic corrections happen here.

### 4.3 Stage 3: Segment
- Per voyage, sorted by time. Compute `dt`, step distance (haversine), implied speed (kn), bearing and bearing change.
- Split into segments where `dt > gap_factor x median_dt` (default 5x) and at least `min_gap_s`.
- Motion state per point with hysteresis: `stationary` (< 0.5 kn), `manoeuvring` (0.5 to 5 kn), `underway` (> 5 kn). This is what lets the tool tell a vessel waiting at anchor from a frozen GPS.

### 4.4 Stage 4: Deterministic detectors
Each detector returns hits `{detector, voyage, start_idx, end_idx, severity, evidence}`. Hits are merged into **candidate windows** when they overlap or sit within `merge_gap_points`, then padded with context points.

| ID | Detector | Rule (thresholds are config keys) | Catches |
|---|---|---|---|
| D01 | Impossible speed | Implied speed > `max_speed_kn` (default 30). Classify as *spike* if the track returns within `return_tol_km`, else *shift* | position_jump |
| D02 | Frozen position | >= `frozen_min_points` identical coordinates (exact equality, no jitter) lasting > `frozen_min_minutes` while the track before and after implies movement > `frozen_min_speed_kn` | frozen_gps |
| D03 | Swapped coordinates | Point is far from track but (lon, lat) swapped is near the expected track; or latitude out of range while swapped is valid | swapped_coords |
| D04 | Time gap | `dt > gap_factor x median_dt` and > `min_gap_s` | gap |
| D05 | Noise burst | Residual from a median-smoothed track exceeds `noise_sigma_k` x baseline over a window | noise |
| D06 | Low precision | Coordinates snapped to a coarse grid (>= 0.01 deg step) for > `precision_min_points`; raw decimals if known | low_precision |
| D07 | Land position | Point on land per `global-land-mask` with a coastline tolerance (`land_buffer_km`) | land_position |
| D08 | Replayed block | A run of >= `replay_min_points` coordinates equals an earlier run exactly (rolling hash) at different timestamps | replayed_block |
| D09 | Oscillation | Alternating displacement of amplitude > `osc_min_m` for >= `osc_min_points` | oscillation |
| D10 | Circular track | Least-squares circle fit with small residual, radius < `circle_max_km`, near-constant angular rate, window centre far from the surrounding track | circular_track |
| D11 | Timestamp regression / shift | Time moves backwards in source order, or a block shows implied speed collapse followed by regression, offset near a multiple of 3600 s | timestamp_shift |
| D12 | Conflicting duplicate | Same timestamp, positions differ by > `dup_conflict_m` | conflicting_duplicate |
| D13 | Kinematic limits | Turn rate or acceleration beyond vessel limits at speed | noise / position_jump support |

**Decoy awareness (must not become false positives):** anchorage swing (stationary, small radius, noisy), holding loops (circular, constant realistic speed, continuous with the track, noisy), slow-downs (fog or traffic), drifting while waiting for a pilot, and sharp turns near pilot stations. Detectors D02, D10 and D01 use motion state and continuity to avoid flagging these; anything still flagged goes to the LLM, which is given this list explicitly.

### 4.5 Stage 5: Context builder
For each candidate window produce a JSON summary of roughly 300 to 900 tokens:

- Identifiers: voyage, window id, time range, point count.
- 20 to 50 points around the window (downsampled, always including the first and last affected points), each with: `point_id`, `t_offset_s`, `lat`, `lon`, `step_m`, `implied_speed_kn`, `bearing_deg`, `bearing_change_deg`, `motion_state`.
- Detector evidence and severities.
- Voyage context: median speed, median interval, speed percentiles, vessel state before and after the window.
- Geography: nearest-land distance, on-land flag.
- Plausible-behaviour reminder list (see 4.4).

Never include the whole voyage or any file-wide raw data.

### 4.6 Stage 6: LLM triage
- **Providers:** Google Gemini is the default (`llm.provider: gemini`, `llm.model: gemini-2.5-flash`). Anthropic Claude and OpenAI GPT adapters are also supported. All sit behind an `LLMClient` interface, with a mock client for offline tests.
- **Structured output:** Anthropic uses a forced tool call and OpenAI uses Pydantic structured parsing. Gemini is instructed to return JSON matching the verdict schema; known legacy Gemini labels are normalised to the canonical enums before Pydantic validation.
- **One window per call** in v1 (simple, cacheable). Calls retry with exponential backoff on malformed output or provider errors. `max_concurrency` and `max_windows` are configuration fields reserved for the planned bounded/concurrent implementation; the current pipeline processes all windows sequentially.
- **Determinism:** lowest-variance sampling settings the model supports; responses cached on disk by `hash(window_summary + prompt_version + model)`.
- **Cost control:** only candidate windows are sent; max windows per run (`llm.max_windows`), token budget guard, `--dry-run` prints the estimated cost.

**System prompt (skeleton, versioned as `prompts/triage_v1.md`):**
```
You are a maritime data-quality analyst. You receive a summary of a suspicious
stretch of a ship's GPS track. Decide whether it is a data error or normal vessel
behaviour. Reason ONLY from the numbers provided and cite them in `reason` and
`evidence`. Do not compute new distances yourself; use the provided metrics.
Normal behaviour includes: swinging at anchor, holding loops waiting for a berth,
slow-downs, drifting while waiting for a pilot, sharp turns near ports.
Choose `type` and `recommended_action` from the allowed enums. If you cannot tell,
use type `unknown` and action `review`. Return your answer by calling the
`submit_verdict` tool.
```
A small set of labelled few-shot examples (3 to 5, covering one anomaly of each major kind plus one decoy) is appended; they come from the synthetic sample set, never from real customer data.

### 4.7 Stage 7: Verify
The current prototype accepts a verdict after Pydantic schema validation plus the implemented checks below. A failed validation becomes `review`; provider-level malformed responses are retried by the client.

1. **Schema:** valid against the pydantic model and enums.
2. **Indices:** every `affected_point_indices` entry exists inside the window.
3. **Metrics (planned):** cited metrics are not yet recomputed from the data. This is a known v1-prototype gap.
4. **Type and action consistency:** table of allowed `(type, action)` pairs (for example `swap_back` only with `swapped_coords`).
5. **Hard-rule override:** if a detector marks a point physically impossible (for example implied speed > `hard_speed_kn`, default 60, or latitude out of range) and the LLM says `plausible_behaviour`, the result becomes `review` with `overridden_by: "hard_rule"`.
6. **Confidence floor:** `confidence < confidence_floor` (default 0.6) becomes `review`.

### 4.8 Stage 8: Resolve
The prototype applies `drop_points`, `swap_back`, and the configured exclusion policy for `review`. `interpolate`, `shift_time`, gap annotations, low-precision retention, and explicit overlap precedence are planned work. It produces the trusted point set and preserves existing point quality; corrected swaps are labelled `corrected`.

### 4.9 Stage 9: Write
Write the five output files atomically (temporary file then rename). The manifest records config, input SHA-256, package versions, prompt version, model, tokens and cost.

---

## 5. Configuration

`config.yaml` (all keys have defaults; CLI flags override):

```yaml
input:
  sheet: 0
  assume_timezone: UTC
  dayfirst: auto            # auto | true | false

clean:
  voyage_pattern: "VY-{year}-{seq:04d}"
  sentinel_values: [999, -999, 9999, -9999]
  infer_blank_voyage: true

segment:
  gap_factor: 5
  min_gap_s: 120
  stationary_kn: 0.5
  manoeuvring_kn: 5

detect:
  max_speed_kn: 30
  hard_speed_kn: 60
  return_tol_km: 2.0
  frozen_min_points: 5
  frozen_min_minutes: 10
  frozen_min_speed_kn: 3
  noise_sigma_k: 4
  precision_min_points: 20
  land_check: true
  land_buffer_km: 3
  replay_min_points: 15
  osc_min_m: 800
  osc_min_points: 6
  circle_max_km: 3
  dup_conflict_m: 50
  merge_gap_points: 20
  context_pad_points: 15

llm:
  enabled: true
  provider: anthropic
  model: claude-sonnet-5-5
  max_concurrency: 4
  max_windows: 500
  max_retries: 2
  cache_dir: .vtqc_cache
  confidence_floor: 0.6

resolve:
  review_policy: exclude     # exclude | include_flagged
  interpolate_gaps: false
  keep_low_precision: false
```
The API key comes from the `ANTHROPIC_API_KEY` environment variable only; it is never written to logs, manifests or reports.

---

## 6. Command-line interface

```
vtqc run input.xlsx --out out/ [--config config.yaml] [--no-llm] [--voyage VY-2025-0104]
                      [--model NAME] [--dry-run] [--review-policy exclude|include_flagged]
vtqc clean input.xlsx --out out/           # stages 1-2 only
vtqc detect input.xlsx --out out/          # stages 1-4, prints candidate windows
vtqc report out/run-dir/                   # regenerate the report from saved JSON
vtqc evaluate out/run-dir/ --key answer_key.xlsx [--voyage VY-2025-0104]
```
`--no-llm` runs a rules-only baseline: candidate windows are classified by detector type alone. `vtqc evaluate --voyage` filters both `anomalies.json` and the answer key to the specified voyage, making it suitable for a filtered pipeline run.

---

## 7. Project layout

Python `src/` layout with a single `pyproject.toml`. The CLI is thin, the pipeline orchestrates, and each stage is its own module so it can be tested alone.

```
vessel-track-qc/
├── pyproject.toml              # metadata, deps, CLI entry point, ruff/pytest/mypy config
├── README.md                   # quick start + one worked example
├── project.md                  # this file
├── CHANGELOG.md
├── LICENSE
├── .gitignore                  # out/, .vtqc_cache/, .env, __pycache__, .venv
├── .env.example                # ANTHROPIC_API_KEY=  (placeholder only)
├── Makefile                    # make install | lint | test | sample | run
├── .pre-commit-config.yaml
├── .github/workflows/ci.yml    # lint + type check + tests (slow tests excluded)
│
├── src/vtqc/
│   ├── __init__.py  __main__.py
│   ├── cli.py                  # parse args, call pipeline, nothing else
│   ├── pipeline.py             # orchestrates stages 1-9
│   ├── config.py               # pydantic settings, defaults, validation
│   ├── models.py               # RawRow, CleanRow, Window, Hit, Verdict, Anomaly
│   ├── errors.py
│   ├── geo.py                  # haversine, bearing, circle fit, land lookup
│   ├── ingest.py
│   ├── clean/                  # timestamps.py coords.py voyage.py dedupe.py log.py
│   ├── segment.py
│   ├── detectors/              # base.py, one module per detector, merge.py
│   ├── context.py
│   ├── llm/                    # client.py (interface), anthropic_client.py, mock_client.py, cache.py
│   ├── verify.py
│   ├── resolve.py
│   ├── writers/                # clean_json.py anomalies_json.py report_md.py manifest.py
│   ├── evaluate.py
│   └── resources/              # shipped with the package
│       ├── default_config.yaml
│       └── prompts/triage_v1.md
│
├── tests/
│   ├── conftest.py
│   ├── unit/                   # mirrors src/vtqc/
│   ├── integration/            # full pipeline on sample data with the mock LLM
│   ├── slow/                   # real-API tests, excluded from CI by default
│   ├── fixtures/               # tiny hand-built inputs
│   └── golden/                 # expected outputs for integration tests
│
├── sample_data/
│   ├── raw_positions_sample.xlsx
│   └── answer_key.xlsx         # used only by `vtqc evaluate` and tests
│
├── tools/
│   └── generate_sample.py      # seeded generator for the sample data (not shipped)
│
├── docs/
│   ├── architecture.md  anomaly_types.md  output_schemas.md
│   └── decisions/              # short ADRs
│
└── out/                        # run outputs, git-ignored
```

**Conventions**
- Config defaults and prompts live inside the package (`resources/`); a user `config.yaml` overrides them.
- The LLM sits behind an interface (`llm/client.py`) with a real and a mock implementation, so most tests run offline and deterministically.
- Tests mirror the source tree and are split by speed and cost (unit, integration, slow).
- Generated output (`out/`, `.vtqc_cache/`) and secrets (`.env`) are never committed.
- The answer key is never read by the pipeline itself, only by `vtqc evaluate` and tests.

**Libraries:** `pandas`, `numpy`, `openpyxl`, `pydantic` (v2), `anthropic`, `PyYAML`, `typer` (CLI), `global-land-mask` (offline land check), `pytest`, `ruff`, `mypy`. No heavy geospatial stack is required for v1.

---

## 8. Sample data and answer key

The sample set is the test bed for the whole project. It is generated, not random: vessel motion is simulated along real shipping lanes (speed profiles, smooth turns, correlated GPS noise), then anomalies, decoys and dirt are injected on purpose. It is fully synthetic and reproducible (`tools/generate_sample.py`, fixed seed).

### 8.1 Sample file
`sample_data/raw_positions_sample.xlsx`, one sheet `RawData`, columns `Timestamp`, `Latitude`, `Longitude`, `Voyage Number`. 28,969 data rows (28,982 including junk, blank and footer rows) across 12 voyages in 2025, sampled every 15, 30 or 60 seconds:

| Voyage | Route | Interval | Notes |
|---|---|---|---|
| VY-2025-0101 | Rotterdam approach to Felixstowe approach | 15 s | Ends drifting while waiting for the pilot |
| VY-2025-0102 | Elbe approach to Rotterdam approach (German Bight) | 30 s | |
| VY-2025-0103 | Valencia to Genoa | 30 s | Includes a fog slow-down |
| VY-2025-0104 | Long Beach to San Francisco | 30 s | Offshore the Channel Islands |
| VY-2025-0105 | Singapore Strait to Kuantan | 30 s | Starts with an anchorage swing |
| VY-2025-0106 | Jebel Ali to Fujairah via Hormuz | 30 s | Contains a spoofing signature |
| VY-2025-0107 | Colombo to Cochin | 30 s | Open ocean |
| VY-2025-0108 | Western Approaches into the North Atlantic | 60 s | Long ocean leg |
| VY-2025-0109 | Busan to Shanghai | 30 s | |
| VY-2025-0110 | Sydney Heads to Newcastle (NSW) | 15 s | Southern hemisphere; ends drifting |
| VY-2025-0111 | Santos to Rio de Janeiro | 30 s | Starts with a holding loop |
| VY-2025-0112 | Galveston to Corpus Christi | 30 s | Gulf of Mexico |

### 8.2 Planted anomalies (52 events)
| Type | Events | Variants |
|---|---|---|
| `position_jump` | 14 | Isolated spikes (15 to 120 km); persistent block shifts (6 to 12 km) |
| `gap` | 9 | 25 to 180 minutes of missing data |
| `swapped_coords` | 5 | Both valid-range swaps and out-of-range (latitude > 90) swaps |
| `frozen_gps` | 5 | 25 to 50 minutes of identical coordinates while underway |
| `noise` | 5 | 350 to 800 m scatter bursts |
| `low_precision` | 4 | Rounded to 1 or 2 decimals |
| `land_position` | 3 | Block displaced onto land (verified with the land mask) |
| `oscillation` | 2 | Ping-pong between track and a point 1.8 to 2.2 km away |
| `replayed_block` | 2 | Earlier positions repeated coordinate for coordinate |
| `circular_track` | 1 | Perfect 900 m circle, 30 min (GNSS spoofing signature) |
| `timestamp_shift` | 1 | 60-row block stamped one hour late |
| `conflicting_duplicate` | 1 | Three timestamps that appear twice with positions 5 km apart |

### 8.3 Planted decoys (37 events that must NOT be flagged as errors)
Anchorage swing (1), holding loop (1), fog slow-down (1), drifting while waiting for the pilot (2), and 32 planned course changes at waypoints.

### 8.4 Planted dirtiness
- **Timestamps:** per voyage, one of six formats (native datetime, ISO text, `...Z`, day-first text, text with `+01:00` offset, US `AM/PM` text); plus row-level mixes (12 Unix-epoch rows, rows with spaces, a few day-first rows).
- **Coordinates:** seven alternative formats in blocks (decimal comma, degrees-decimal-minutes, hemisphere suffix, DMS, hemisphere prefix, numbers-as-text with spaces); voyage 0110 uses hemisphere letters throughout.
- **Missing and invalid:** 45 rows with blank, `N/A`, `null`, `-` or `NaN` coordinates; 25 rows with sentinels (`999`, `-999`), latitude 91.5, longitude 360 or `(0, 0)`.
- **Voyage IDs:** about 1.5% of rows with variants (spaces, lowercase, no dash, no zero padding, mixed case) plus 3 runs of 8 blank IDs.
- **Structure:** 38 exact duplicates (adjacent and spaced), five 20-row out-of-order blocks, eight swapped adjacent pairs, two blocks appended at the end of the sheet (voyages 0107 and 0112), 4 `** LOGGER RESTARTED **` rows, 7 empty rows and a footer.

### 8.5 Answer key
`sample_data/answer_key.xlsx` is never read by the pipeline itself, only by `vtqc evaluate` and tests. Sheets: `README`, `Anomalies` (id, type, true time range, Excel rows, expected handling), `Decoys`, `Dirty_Ranges` (block and voyage-level problems), `Dirty_Rows` (row-level problems), `Expected_Clean` (expected parsed value and disposition for every Excel row: `keep`, `duplicate_drop`, `invalid_coord`, `invalid_range`, `junk`, `empty`, `footer`) and `Voyage_Summary`.

Notes for evaluation: timestamps without a timezone are UTC; DMS/DDM blocks have rounding up to about 1e-4 degrees, so compare with that tolerance; for the timestamp-shift event the key lists the true times while the file holds times one hour later.

---

## 9. Evaluation

`vtqc evaluate` compares a run with the answer key. Supplying `--voyage` evaluates only that canonical voyage in both datasets.

**Prototype evaluation limitation:** current matching is count-based; it does not yet implement the IoU/time-range matching rule below, type accuracy calculation, cleaning-accuracy comparison, decoy analysis, or rules-versus-LLM lift. Those values are placeholders until the complete evaluator is implemented.

### Planned full evaluation

The following matching rule and targets define the intended complete evaluator;
they are not implemented by the current count-based prototype evaluator. A
detected anomaly should match a planted one when they share a voyage and their
time ranges overlap with IoU >= 0.3 (gaps and shifts get a time tolerance of one
sample interval).

| Metric | Definition | v1 target |
|---|---|---|
| Cleaning accuracy | Parsed timestamp, lat, lon and voyage equal the expected clean values | >= 99% |
| Event recall | Planted anomalies matched / planted | >= 90% |
| Event precision | Matched detections / all flagged (excluding decoys flagged as `plausible_behaviour`) | >= 80% |
| Type accuracy | Matched events with the correct type | >= 85% |
| Decoy false positives | Decoys with action other than keep | <= 1 per run |
| LLM lift | Precision (rules + LLM) minus precision (rules only) at equal recall | positive, reported |
| Cost and latency | Tokens, USD estimate, wall time per 10k rows | reported |

The current evaluator writes `evaluation.json` and `evaluation.md`. Side-by-side
rules-only versus LLM evaluation and LLM lift reporting are planned work.

---

## 10. Testing strategy

- **Current unit tests:** representative parsers, geometry helpers, selected detectors, LLM client factory/compatibility, verdict hard-speed override, and evaluation voyage filtering.
- **Current integration test:** a filtered sample voyage is run through the pipeline with the mock LLM and checked for output artifacts.
- **Slow LLM tests:** Gemini and Anthropic API smoke tests are marked `slow` and excluded from the default suite.
- **Known test failure:** `test_gap_detector` currently fails because the two-interval fixture makes the detector's median cadence 1,800 seconds instead of the intended 30 seconds. Robust cadence estimation is pending.
- **Planned tests:** full parser/detector fixtures, golden-output assertions, property tests, and answer-key accuracy targets.

---

## 11. Milestones and acceptance

| # | Milestone | Done when |
|---|---|---|
| M0 | Sample data + answer key | Generator is seeded and reproducible; land mask confirms clean tracks stay at sea and planted land points are on land; key sheets complete |
| M1 | Ingest + clean | `vtqc clean` reaches the cleaning accuracy target; `cleaning_log.json` reconciles row counts |
| M2 | Detectors + rules-only baseline | `vtqc detect` and `--no-llm` run; baseline metrics recorded |
| M3 | Context + LLM triage + verify | Real-LLM run on sample passes verification; cache works; cost reported |
| M4 | Resolve + outputs + report | All five files written; report readable by a non-engineer |
| M5 | Evaluation + docs | Targets in section 9 met or the gaps documented; README with a worked example |

**Order of work:** M0 first (everything depends on test data), then M1 to M5 in sequence.

---

## 12. Risks and open decisions

| Risk / decision | Handling |
|---|---|
| Ambiguous dates (`DD/MM` vs `MM/DD`) | Infer per column; flag unresolved cases; never guess silently |
| Land mask resolution (about 1 km) near ports | `land_buffer_km` tolerance; land flag is evidence, not proof |
| LLM cost on large files | Candidate-only calls, caching, `max_windows`, `--dry-run` |
| LLM inventing numbers | Verification recomputes every cited metric |
| LLM disagreeing with physics | Hard-rule override to `review` |
| Detector thresholds tuned to the synthetic data | Keep thresholds in config; document that real data will need re-tuning; evaluate on varied sample seeds |
| Model name or availability changes | Model is config; client behind an interface; mock client for offline work |
| Real vessel or customer data privacy | The sample set is synthetic; real data is sent to the API only with explicit user consent (`llm.enabled`) |
| Report format | v1 is Markdown; HTML or Excel report is a later option |

**Open decisions to confirm before coding:**
1. Default `review_policy` (`exclude` proposed, so the trusted file contains only high-confidence data).
2. Whether gaps should ever be interpolated by default (proposed: no).
3. Whether the report should also be exported to Excel or HTML in v1.

---

## 13. Definition of done (v1)

- `vtqc run raw_positions_sample.xlsx --out out/` completes without manual steps.
- The three deliverable outputs (clean data, anomalies, report) plus log and manifest are produced and reconcile with each other.
- Evaluation targets in section 9 are met, or each miss is explained in `evaluation.md`.
- A new developer can read this file and the README, run the sample, and understand every output.
