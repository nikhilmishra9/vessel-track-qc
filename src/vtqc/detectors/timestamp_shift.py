"""D11: Timestamp regression or shift detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.models import DetectorHit, TrackPoint


class TimestampShiftDetector(BaseDetector):
    name = "D11_timestamp_shift"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 2:
            return hits

        # Check for out-of-order source row timestamps
        for i in range(1, n):
            if points[i].source_row > points[i - 1].source_row:
                if (points[i].ts - points[i - 1].ts).total_seconds() < 0:
                    hits.append(
                        DetectorHit(
                            detector=self.name,
                            voyage=voyage_id,
                            start_idx=i - 1,
                            end_idx=i,
                            severity=3.0,
                            evidence={"type": "time_regression"},
                        )
                    )

        return hits
