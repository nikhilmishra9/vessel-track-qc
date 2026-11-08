"""D01: Impossible speed detector (spikes and shifts)."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.geo import haversine_m
from vtqc.models import DetectorHit, TrackPoint


class ImpossibleSpeedDetector(BaseDetector):
    name = "D01_position_jump"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 2:
            return hits

        for i in range(1, n):
            p = points[i]
            if p.implied_speed_kn > self.config.max_speed_kn:
                # Check if it returns to track (spike vs persistent shift)
                is_spike = False
                if i + 1 < n:
                    p_next = points[i + 1]
                    p_prev = points[i - 1]
                    dist_km = haversine_m(p_prev.lat, p_prev.lon, p_next.lat, p_next.lon) / 1000.0
                    dt = (p_next.ts - p_prev.ts).total_seconds()
                    speed_around = (dist_km * 1000.0 / dt * 1.94384) if dt > 0 else 0.0
                    if speed_around <= self.config.max_speed_kn and dist_km <= self.config.return_tol_km:
                        is_spike = True

                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=i,
                        end_idx=i,
                        severity=min(p.implied_speed_kn / self.config.max_speed_kn, 5.0),
                        evidence={
                            "implied_speed_kn": round(p.implied_speed_kn, 2),
                            "max_speed_kn": self.config.max_speed_kn,
                            "variant": "spike" if is_spike else "shift",
                        },
                    )
                )

        return hits
