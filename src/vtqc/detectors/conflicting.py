"""D12: Conflicting duplicate detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.geo import haversine_m
from vtqc.models import DetectorHit, TrackPoint


class ConflictingDuplicateDetector(BaseDetector):
    name = "D12_conflicting_duplicate"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 2:
            return hits

        for i in range(1, n):
            p1 = points[i - 1]
            p2 = points[i]
            if p1.ts == p2.ts:
                dist_m = haversine_m(p1.lat, p1.lon, p2.lat, p2.lon)
                if dist_m > self.config.dup_conflict_m:
                    hits.append(
                        DetectorHit(
                            detector=self.name,
                            voyage=voyage_id,
                            start_idx=i - 1,
                            end_idx=i,
                            severity=3.0,
                            evidence={
                                "distance_m": round(dist_m, 1),
                                "conflict_threshold_m": self.config.dup_conflict_m,
                            },
                        )
                    )

        return hits
