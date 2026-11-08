"""D13: Kinematic limits detector (turn rate and acceleration)."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.models import DetectorHit, TrackPoint


class KinematicLimitsDetector(BaseDetector):
    name = "D13_kinematic_limits"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 3:
            return hits

        for i in range(1, n):
            p = points[i]
            # Turn rate > 10 deg/sec while at speed > 10 kn
            if p.implied_speed_kn > 10.0 and p.dt_s > 0:
                turn_rate_deg_s = abs(p.bearing_change_deg) / p.dt_s
                if turn_rate_deg_s > 10.0:
                    hits.append(
                        DetectorHit(
                            detector=self.name,
                            voyage=voyage_id,
                            start_idx=i - 1,
                            end_idx=i,
                            severity=2.0,
                            evidence={
                                "turn_rate_deg_s": round(turn_rate_deg_s, 2),
                                "speed_kn": round(p.implied_speed_kn, 1),
                            },
                        )
                    )

        return hits
