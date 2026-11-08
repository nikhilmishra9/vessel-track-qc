# Architecture Overview

`vessel-track-qc` is designed as a modular 9-stage pipeline that balances high-recall deterministic detectors with high-precision LLM reasoning and hard physics verification.

## Pipeline Flow

```
xlsx
 -> 1 INGEST        Read Excel, find header row, map canonical columns, preserve source_row
 -> 2 CLEAN         Parse & normalise timestamps, coords, IDs, handle nulls/duplicates -> cleaning_log.json
 -> 3 SEGMENT       Sort by voyage & time, compute dynamics (dt, speed, bearing), detect motion states
 -> 4 DETECT        Deterministic detectors identify candidate windows (over-flagging)
 -> 5 CONTEXT       Extract compact window summaries (20-50 context points, detector metrics)
 -> 6 LLM TRIAGE   Structured tool call requesting anomaly assessment, reason, and action
 -> 7 VERIFY        Verify schema, validate indices, recompute cited metrics, apply hard-rule overrides
 -> 8 RESOLVE       Resolve overlapping windows, apply remediation actions, assign quality tags
 -> 9 WRITE         Emit clean_data.json, anomalies.json, anomaly_report.md, run_manifest.json
```

## Stage Responsibilities

1. **Ingest (`vtqc.ingest`):** Reads the worksheet without lossy auto-conversions. Preserves original row indices (`source_row`) for auditability.
2. **Clean (`vtqc.clean`):** Standardises formats (ISO 8601 UTC timestamps, WGS84 decimal degrees, canonical `VY-YYYY-NNNN` voyage format). Records all operations in `cleaning_log.json`. Does not perform semantic coordinate swaps or edits.
3. **Segment (`vtqc.segment`):** Identifies voyage breaks based on temporal gaps (`gap_factor * median_dt`). Classifies points into motion states (`stationary`, `manoeuvring`, `underway`) using hysteresis.
4. **Detect (`vtqc.detectors`):** Runs 13 deterministic detectors (D01-D13) designed for high recall. Overlapping and adjacent candidate hits are merged into candidate windows.
5. **Context Builder (`vtqc.context`):** Prepares token-efficient JSON representations (~300-900 tokens) of candidate windows with downsampled points and contextual metadata.
6. **LLM Triage (`vtqc.llm`):** Sends candidate summaries to Gemini by default; Anthropic Claude and OpenAI GPT are also supported. Provider responses are cached on disk. Gemini JSON uses the same canonical enum values as `LLMVerdict`, with a small compatibility mapping for legacy labels.
7. **Verify (`vtqc.verify`):** Validates affected point IDs, type/action compatibility, the confidence floor, and hard-speed overrides. Recomputing each metric cited by the LLM is planned, but is not yet implemented.
8. **Resolve (`vtqc.resolve`):** Constructs the trusted track by applying point drops, coordinate swap-backs, and the configured review exclusion policy. Interpolation, timestamp shifting, and overlap precedence remain planned work.
9. **Writers (`vtqc.writers`):** Atomically writes final artifacts and the run manifest.
