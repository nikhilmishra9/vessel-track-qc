"""Geodesic and spatial calculations for track analysis."""

from __future__ import annotations

import math
from typing import Sequence
import numpy as np

R_EARTH = 6371008.8  # Earth radius in meters
MS_TO_KN = 1.9438444924406  # m/s to knots


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the great-circle distance between two points on Earth in meters."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R_EARTH * c


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate the initial forward bearing between two points in degrees [0, 360)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    deg = math.degrees(math.atan2(y, x))
    return (deg + 360.0) % 360.0


def bearing_difference_deg(b1: float, b2: float) -> float:
    """Calculate the minimal difference between two bearings in degrees [-180, 180]."""
    diff = (b2 - b1 + 180.0) % 360.0 - 180.0
    return diff


def fit_circle_least_squares(
    lats: Sequence[float], lons: Sequence[float]
) -> tuple[float, float, float, float]:
    """Fit a 2D circle to coordinates (in local flat projection) using least squares.

    Returns:
        (center_lat, center_lon, radius_km, residual_rmse_km)
    """
    if len(lats) < 3:
        return 0.0, 0.0, 0.0, 0.0

    lat0 = float(np.mean(lats))
    lon0 = float(np.mean(lons))
    m_per_deg_lat = 111320.0
    m_per_deg_lon = 111320.0 * math.cos(math.radians(lat0))

    x = (np.asarray(lons) - lon0) * m_per_deg_lon
    y = (np.asarray(lats) - lat0) * m_per_deg_lat

    # Fit circle: (x - xc)^2 + (y - yc)^2 = R^2 => x^2 + y^2 = 2*x*xc + 2*y*yc + (R^2 - xc^2 - yc^2)
    A = np.column_stack([2 * x, 2 * y, np.ones_like(x)])
    f = x**2 + y**2
    sol, _, _, _ = np.linalg.lstsq(A, f, rcond=None)
    xc, yc, c_term = sol[0], sol[1], sol[2]
    r_sq = c_term + xc**2 + yc**2
    if r_sq <= 0:
        return 0.0, 0.0, 0.0, 0.0

    radius_m = float(math.sqrt(r_sq))
    residuals = np.abs(np.sqrt((x - xc) ** 2 + (y - yc) ** 2) - radius_m)
    rmse_km = float(np.sqrt(np.mean(residuals**2))) / 1000.0

    c_lat = lat0 + yc / m_per_deg_lat
    c_lon = lon0 + xc / m_per_deg_lon
    return c_lat, c_lon, radius_m / 1000.0, rmse_km


def is_on_land(lat: float, lon: float) -> bool:
    """Check if point is on land using global-land-mask."""
    try:
        from global_land_mask import globe  # type: ignore[import-untyped]

        return bool(globe.is_land(lat, lon))
    except Exception:
        return False
