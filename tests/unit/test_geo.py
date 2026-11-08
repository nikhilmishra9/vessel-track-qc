"""Unit tests for geodetic and spatial maths in vtqc.geo."""

import math
from vtqc.geo import (
    bearing_difference_deg,
    fit_circle_least_squares,
    haversine_m,
    initial_bearing_deg,
)


def test_haversine_known_distance() -> None:
    # Approx distance between London (51.5074, -0.1278) and Paris (48.8566, 2.3522) is ~343 km
    dist = haversine_m(51.5074, -0.1278, 48.8566, 2.3522)
    assert 340_000 < dist < 345_000


def test_bearing_cardinal_directions() -> None:
    # Due North
    assert initial_bearing_deg(0.0, 0.0, 1.0, 0.0) == 0.0
    # Due East
    assert abs(initial_bearing_deg(0.0, 0.0, 0.0, 1.0) - 90.0) < 1e-4
    # Due South
    assert abs(initial_bearing_deg(1.0, 0.0, 0.0, 0.0) - 180.0) < 1e-4


def test_bearing_difference() -> None:
    assert bearing_difference_deg(350.0, 10.0) == 20.0
    assert bearing_difference_deg(10.0, 350.0) == -20.0


def test_circle_fit() -> None:
    # 8 points around a 1km circle
    c_lat, c_lon = 52.0, 4.0
    radius_km = 1.0
    deg_per_km_lat = 1.0 / 111.32
    deg_per_km_lon = 1.0 / (111.32 * math.cos(math.radians(c_lat)))

    lats = []
    lons = []
    for angle_deg in range(0, 360, 45):
        rad = math.radians(angle_deg)
        lats.append(c_lat + radius_km * math.sin(rad) * deg_per_km_lat)
        lons.append(c_lon + radius_km * math.cos(rad) * deg_per_km_lon)

    fit_lat, fit_lon, r_km, rmse = fit_circle_least_squares(lats, lons)
    assert abs(fit_lat - c_lat) < 0.01
    assert abs(fit_lon - c_lon) < 0.01
    assert abs(r_km - radius_km) < 0.05
    assert rmse < 0.05
