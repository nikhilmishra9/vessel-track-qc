# Output File Schemas

This document defines the schemas of all artifacts generated in the output directory.

## 1. `clean_data.json`

Downstream ingestion format containing trusted track data partitioned by voyage.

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
        {
          "segment_id": 1,
          "start_ts": "2025-02-14T05:10:00Z",
          "end_ts": "2025-02-14T08:30:00Z",
          "reason_split": "time_gap"
        }
      ],
      "points": [
        {
          "ts": "2025-02-14T05:10:00Z",
          "lat": 52.000312,
          "lon": 3.600118,
          "source_row": 2,
          "quality": "original"
        }
      ]
    }
  ]
}
```

### Point Quality Enums
- `original`: Point parsed without alterations.
- `normalised`: Point parsed and normalised for format/units only.
- `corrected`: Point coordinate swapped back or shifted in time.
- `interpolated`: Point synthesised across a short missing gap.

---

## 2. `anomalies.json`

Machine-readable catalog of all detected candidate windows, LLM assessments, verification checks, and final actions.

```json
[
  {
    "anomaly_id": "A-VY-2025-0104-003",
    "voyage_id": "VY-2025-0104",
    "window": {
      "start_ts": "2025-03-01T12:00:00Z",
      "end_ts": "2025-03-01T12:05:00Z",
      "point_ids": [1201, 1202, 1203]
    },
    "is_anomaly": true,
    "type": "position_jump",
    "affected_point_indices": [1202],
    "confidence": 0.93,
    "reason": "Point 1202 implies 412 kn from point 1201 and returns to track at 1203; 58 km off-track for one sample.",
    "recommended_action": "drop_points",
    "evidence": {
      "max_implied_speed_kn": 412.0,
      "offset_from_track_km": 58.1
    },
    "detectors_fired": ["D01_position_jump"],
    "source_rows": [1203, 1204, 1205],
    "verification": {
      "status": "passed",
      "checks": ["schema", "indices", "metrics_recomputed"]
    },
    "decision": {
      "applied_action": "drop_points",
      "overridden_by": null
    },
    "llm": {
      "model": "claude-sonnet-5-5",
      "cached": false,
      "input_tokens": 612,
      "output_tokens": 148
    }
  }
]
```

---

## 3. `cleaning_log.json`

Audit trail of each format normalisation or row rejection.

```json
[
  {
    "source_row": 15,
    "field": "timestamp",
    "before": "1739512200",
    "after": "2025-02-14T05:50:00Z",
    "rule": "epoch_seconds_to_iso_utc"
  }
]
```

---

## 4. `run_manifest.json`

Execution parameters, input fingerprint, package versions, and cost metrics for reproducibility.

---

## 5. `evaluation.json` and `evaluation.md`

Created by `vtqc evaluate`. Passing `--voyage VY-YYYY-NNNN` adds that canonical
value as `voyage_filter` and restricts both run detections and answer-key events
to the selected voyage. Omitting it evaluates all voyages.

```json
{
  "voyage_filter": "VY-2025-0101",
  "total_planted_anomalies": 5,
  "total_flagged_detections": 7,
  "matched_detections": 5,
  "event_recall": 1.0,
  "event_precision": 0.714
}
```

The current prototype calculates these as count-based smoke-test metrics. It does
not yet perform event time-range/IoU matching or independently calculate type,
cleaning, and decoy metrics.
