"""D05: Noise burst detector."""

from __future__ import annotations

from typing import Sequence
import numpy as np
from vtqc.detectors.base import BaseDetector
from vtqc.geo import haversine_m
from vtqc.models import DetectorHit, TrackPoint


class NoiseBurstDetector(BaseDetector):
    name = "D05_noise"

    def detect(self, voyage_id: str, points: Sequence[TrackPoint]) -> list[DetectorHit]:
        hits: list[DetectorHit] = []
        n = len(points)
        if n < 7:
            return hits

        # Median filter residual
        window_size = 5
        half = window_size // 2
        residuals: list[float] = [0.0] * n

        for i in range(half, n - half):
            med_lat = float(np.median([points[j].lat for j in range(i - half, i + half + 1)]))
            med_lon = float(np.median([points[j].lon for j in range(i - half, i + half + 1)]))
            residuals[i] = haversine_m(points[i].lat, points[i].lon, med_lat, med_lon)

        non_zero_residuals = [r for r in residuals if r > 0.0]
        if not non_zero_residuals:
            return hits

        baseline = float(np.median(non_zero_residuals))
        threshold = max(self.config.noise_sigma_k * baseline, 200.0)

        i = 0
        while i < n:
            if residuals[i] > threshold:
                start_i = i
                while i < n and residuals[i] > threshold:
                    i += 1
                end_i = i - 1
                hits.append(
                    DetectorHit(
                        detector=self.name,
                        voyage=voyage_id,
                        start_idx=start_i,
                        end_idx=end_i,
                        severity=2.0,
                        evidence={
                            "max_residual_m": round(max(residuals[start_i : end_i + 1]), 1),
                            "baseline_m": round(baseline, 1),
                            "threshold_m": round(threshold, 1),
                        },
                    )
                )
            i += 1

        return hits
