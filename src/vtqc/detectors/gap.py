"""D04: Time gap detector."""

from __future__ import annotations

from typing import Sequence
import numpy as np
from vtqc.detectors.base import BaseDetector
from vtqc.models import DetectorHit, TrackPoint


class TimeGapDetector(BaseDetector):
    name = "D04_gap"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 2:
            return hits

        dts = [p.dt_s for p in points[1:] if p.dt_s > 0]
        if not dts:
            return hits

        median_dt = float(np.median(dts))
        threshold_s = max(self.config.gap_factor * median_dt, self.config.min_gap_s)

        for i in range(1, n):
            p = points[i]
            if p.dt_s > threshold_s:
                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=i - 1,
                        end_idx=i,
                        severity=1.5,
                        evidence={
                            "dt_seconds": p.dt_s,
                            "median_dt_seconds": median_dt,
                            "threshold_seconds": threshold_s,
                        },
                    )
                )

        return hits
