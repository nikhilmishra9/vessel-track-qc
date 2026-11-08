"""D02: Frozen position detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.models import DetectorHit, TrackPoint


class FrozenPositionDetector(BaseDetector):
    name = "D02_frozen_gps"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < self.config.frozen_min_points:
            return hits

        i = 0
        while i < n:
            run_start = i
            while (
                i + 1 < n
                and points[i + 1].lat == points[run_start].lat
                and points[i + 1].lon == points[run_start].lon
            ):
                i += 1

            run_len = i - run_start + 1
            if run_len >= self.config.frozen_min_points:
                duration_m = (points[i].ts - points[run_start].ts).total_seconds() / 60.0
                if duration_m >= self.config.frozen_min_minutes:
                    # Check motion before and after
                    speed_before = points[run_start - 1].implied_speed_kn if run_start > 0 else 0.0
                    speed_after = points[i + 1].implied_speed_kn if i + 1 < n else 0.0
                    if (
                        speed_before >= self.config.frozen_min_speed_kn
                        or speed_after >= self.config.frozen_min_speed_kn
                    ):
                        hits.append(
                            DetectorHit(
                                detector=self.name,
                                voyage=voyage_id,
                                start_idx=run_start + 1,  # after the first point
                                end_idx=i,
                                severity=2.0,
                                evidence={
                                    "identical_point_count": run_len,
                                    "duration_minutes": round(duration_m, 1),
                                },
                            )
                        )
            i += 1

        return hits
