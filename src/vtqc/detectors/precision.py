"""D06: Low precision detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.models import DetectorHit, TrackPoint


class LowPrecisionDetector(BaseDetector):
    name = "D06_low_precision"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < self.config.precision_min_points:
            return hits

        i = 0
        while i < n:
            # Check if points round to 2 or fewer decimal places
            start_i = i
            while i < n and (
                round(points[i].lat, 2) == round(points[i].lat, 6)
                and round(points[i].lon, 2) == round(points[i].lon, 6)
            ):
                i += 1

            count = i - start_i
            if count >= self.config.precision_min_points:
                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=start_i,
                        end_idx=i - 1,
                        severity=1.5,
                        evidence={"coarse_point_count": count},
                    )
                )
            i += 1

        return hits
