"""Deterministic detectors suite for Stage 4."""

from __future__ import annotations

from typing import Sequence
from vtqc.config import DetectConfig
from vtqc.detectors.base import BaseDetector
from vtqc.detectors.circular import CircularTrackDetector
from vtqc.detectors.conflicting import ConflictingDuplicateDetector
from vtqc.detectors.frozen import FrozenPositionDetector
from vtqc.detectors.gap import TimeGapDetector
from vtqc.detectors.kinematics import KinematicLimitsDetector
from vtqc.detectors.land import LandPositionDetector
from vtqc.detectors.merge import merge_hits_into_windows
from vtqc.detectors.noise import NoiseBurstDetector
from vtqc.detectors.oscillation import OscillationDetector
from vtqc.detectors.precision import LowPrecisionDetector
from vtqc.detectors.replay import ReplayedBlockDetector
from vtqc.detectors.speed import ImpossibleSpeedDetector
from vtqc.detectors.swapped import SwappedCoordinatesDetector
from vtqc.detectors.timestamp_shift import TimestampShiftDetector
from vtqc.models import CandidateWindow, DetectorHit, TrackPoint


def get_all_detectors(config: DetectConfig) -> list[BaseDetector]:
    """Return instances of all D01-D13 detectors."""
    return [
        ImpossibleSpeedDetector(config),
        FrozenPositionDetector(config),
        SwappedCoordinatesDetector(config),
        TimeGapDetector(config),
        NoiseBurstDetector(config),
        LowPrecisionDetector(config),
        LandPositionDetector(config),
        ReplayedBlockDetector(config),
        OscillationDetector(config),
        CircularTrackDetector(config),
        TimestampShiftDetector(config),
        ConflictingDuplicateDetector(config),
        KinematicLimitsDetector(config),
    ]


def run_detectors(
    voyage_id: str,
    points: Sequence[TrackPoint],
    config: DetectConfig,
) -> tuple[list[DetectorHit], list[CandidateWindow]]:
    """Run all detectors on track points, returning all hits and merged windows."""
    detectors = get_all_detectors(config)
    all_hits: list[DetectorHit] = []

    for d in detectors:
        hits = d.detect(voyage_id, points)
        all_hits.extend(hits)

    windows = merge_hits_into_windows(voyage_id, all_hits, points, config)
    return all_hits, windows
