"""D07: Land position detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.geo import is_on_land
from vtqc.models import DetectorHit, TrackPoint


class LandPositionDetector(BaseDetector):
    name = "D07_land_position"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        if not self.config.land_check:
            return hits

        n = len(points)
        i = 0
        while i < n:
            if is_on_land(points[i].lat, points[i].lon):
                start_i = i
                while i < n and is_on_land(points[i].lat, points[i].lon):
                    i += 1
                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=start_i,
                        end_idx=i - 1,
                        severity=3.0,
                        evidence={"land_points_count": i - start_i},
                    )
                )
            i += 1

        return hits
