"""D08: Replayed block detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.models import DetectorHit, TrackPoint


class ReplayedBlockDetector(BaseDetector):
    name = "D08_replayed_block"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        k = self.config.replay_min_points
        n = len(points)
        if n < 2 * k:
            return hits

        # Hash k-length coordinate sequences
        hashes: dict[tuple[tuple[float, float], ...], int] = {}
        for i in range(n - k + 1):
            block = tuple((round(points[j].lat, 5), round(points[j].lon, 5)) for j in range(i, i + k))
            if block in hashes:
                earlier_idx = hashes[block]
                if i >= earlier_idx + k:  # non-overlapping replay
                    hits.append(
                        DetectorHit(
                            detector=self.name,
                            voyage=voyage_id,
                            start_idx=i,
                            end_idx=i + k - 1,
                            severity=3.5,
                            evidence={
                                "replayed_from_idx": earlier_idx,
                                "point_count": k,
                            },
                        )
                    )
            else:
                hashes[block] = i

        return hits
