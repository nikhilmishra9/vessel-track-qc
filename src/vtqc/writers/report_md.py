"""Writer for human-readable anomaly_report.md."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence
from vtqc.clean.log import CleaningLogEntry
from vtqc.models import AnomalyRecord


def write_anomaly_report_md(
    out_dir: Path | str,
    anomalies: Sequence[AnomalyRecord],
    cleaning_entries: Sequence[CleaningLogEntry],
    run_stats: dict[str, Any],
) -> Path:
    """Generate human-readable markdown anomaly inspection report."""
    path = Path(out_dir) / "anomaly_report.md"

    type_counts = Counter(a.type.value for a in anomalies if a.is_anomaly)
    voyage_counts = Counter(a.voyage_id for a in anomalies if a.is_anomaly)
    rule_counts = Counter(e.rule for e in cleaning_entries)

    lines: list[str] = [
        "# Vessel Track Quality Control - Anomaly Report",
        "",
        f"**Generated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}",
        f"**Total Candidate Windows Evaluated:** {len(anomalies)}",
        f"**Confirmed Anomalies:** {sum(type_counts.values())}",
        "",
        "---",
        "",
        "## 1. Executive Summary",
        "",
        "### Anomaly Counts by Type",
        "| Anomaly Type | Count |",
        "|---|---|",
    ]

    for a_type, count in sorted(type_counts.items()):
        lines.append(f"| `{a_type}` | {count} |")

    lines.extend([
        "",
        "### Anomaly Counts by Voyage",
        "| Voyage ID | Anomalies |",
        "|---|---|",
    ])

    for v_id, count in sorted(voyage_counts.items()):
        lines.append(f"| `{v_id}` | {count} |")

    lines.extend([
        "",
        "---",
        "",
        "## 2. Review Queue (Low Confidence / Overrides)",
        "",
    ])

    review_items = [
        a for a in anomalies if a.decision.get("applied_action") == "review"
    ]
    if review_items:
        lines.append("| Anomaly ID | Voyage | Reason | Overridden By |")
        lines.append("|---|---|---|---|")
        for r in review_items:
            ov = r.decision.get("overridden_by") or "None"
            lines.append(f"| `{r.anomaly_id}` | `{r.voyage_id}` | {r.reason} | `{ov}` |")
    else:
        lines.append("*No items in review queue.*")

    lines.extend([
        "",
        "---",
        "",
        "## 3. Detailed Anomaly Log",
        "",
    ])

    for a in anomalies:
        if not a.is_anomaly:
            continue
        lines.extend([
            f"### {a.anomaly_id} ({a.type.value})",
            f"- **Voyage:** `{a.voyage_id}`",
            f"- **Confidence:** {a.confidence * 100:.1f}%",
            f"- **Action Taken:** `{a.decision.get('applied_action')}`",
            f"- **LLM Reasoning:** {a.reason}",
            f"- **Detectors Fired:** {', '.join(a.detectors_fired)}",
            "",
        ])

    lines.extend([
        "---",
        "",
        "## 4. Cleaning & Normalisation Summary",
        "",
        "| Cleaning Rule | Applications |",
        "|---|---|",
    ])

    for rule, count in sorted(rule_counts.items()):
        lines.append(f"| `{rule}` | {count} |")

    temp_path = path.with_suffix(".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    temp_path.rename(path)
    return path
