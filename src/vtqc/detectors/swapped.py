"""D03: Swapped coordinates detector."""

from __future__ import annotations

from typing import Sequence
from vtqc.detectors.base import BaseDetector
from vtqc.geo import haversine_m
from vtqc.models import DetectorHit, TrackPoint


class SwappedCoordinatesDetector(BaseDetector):
    name = "D03_swapped_coords"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 3:
            return hits

        for i in range(1, n - 1):
            p = points[i]
            prev = points[i - 1]
            nxt = points[i + 1]

            # Original distances
            d_prev = haversine_m(prev.lat, prev.lon, p.lat, p.lon)
            d_next = haversine_m(p.lat, p.lon, nxt.lat, nxt.lon)

            # Swapped coordinates (lat <-> lon)
            swapped_lat, swapped_lon = p.lon, p.lat
            if abs(swapped_lat) <= 90.0 and abs(swapped_lon) <= 180.0:
                d_swapped_prev = haversine_m(prev.lat, prev.lon, swapped_lat, swapped_lon)
                d_swapped_next = haversine_m(swapped_lat, swapped_lon, nxt.lat, nxt.lon)

                # If original is far and swapped fits neatly between prev and next
                if (d_prev > 10_000.0 or d_next > 10_000.0) and (
                    d_swapped_prev < d_prev * 0.1 and d_swapped_next < d_next * 0.1
                ):
                    hits.append(
                        DetectorHit(
                            detector=self.name,
                            voyage=voyage_id,
                            start_idx=i,
                            end_idx=i,
                            severity=4.0,
                            evidence={
                                "original_lat": p.lat,
                                "original_lon": p.lon,
                                "swapped_lat": swapped_lat,
                                "swapped_lon": swapped_lon,
                            },
                        )
                    )

        return hits
