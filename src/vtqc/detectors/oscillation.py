"""D09: Oscillation detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.geo import haversine_m
from vtqc.models import DetectorHit, TrackPoint


class OscillationDetector(BaseDetector):
    name = "D09_oscillation"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        min_pts = self.config.osc_min_points
        if n < min_pts:
            return hits

        for i in range(n - min_pts + 1):
            window = points[i : i + min_pts]
            # Check for alternating displacement: dist(p[k], p[k+2]) small while dist(p[k], p[k+1]) large
            alternating = True
            for k in range(len(window) - 2):
                step1 = haversine_m(window[k].lat, window[k].lon, window[k + 1].lat, window[k + 1].lon)
                step2 = haversine_m(window[k + 1].lat, window[k + 1].lon, window[k + 2].lat, window[k + 2].lon)
                skip = haversine_m(window[k].lat, window[k].lon, window[k + 2].lat, window[k + 2].lon)
                if not (step1 >= self.config.osc_min_m and step2 >= self.config.osc_min_m and skip < step1 * 0.4):
                    alternating = False
                    break

            if alternating:
                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=i,
                        end_idx=i + min_pts - 1,
                        severity=3.0,
                        evidence={"oscillating_points": min_pts},
                    )
                )

        return hits
