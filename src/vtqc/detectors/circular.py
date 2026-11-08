"""D10: Circular track detector (GNSS spoofing signature)."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.geo import fit_circle_least_squares
from vtqc.models import DetectorHit, TrackPoint


class CircularTrackDetector(BaseDetector):
    name = "D10_circular_track"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        window_size = 20
        if n < window_size:
            return hits

        for i in range(0, n - window_size + 1, 10):
            sub = points[i : i + window_size]
            lats = [p.lat for p in sub]
            lons = [p.lon for p in sub]
            c_lat, c_lon, r_km, rmse_km = fit_circle_least_squares(lats, lons)

            if 0.1 <= r_km <= self.config.circle_max_km and rmse_km < 0.05 * r_km:
                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=i,
                        end_idx=i + window_size - 1,
                        severity=4.0,
                        evidence={
                            "center_lat": round(c_lat, 5),
                            "center_lon": round(c_lon, 5),
                            "radius_km": round(r_km, 3),
                            "rmse_km": round(rmse_km, 4),
                        },
                    )
                )

        return hits
