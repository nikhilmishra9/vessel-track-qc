"""Sample-data generator for vessel-track-qc (tools/generate_sample.py).

Simulates 12 realistic voyages along real shipping lanes, injects deliberate anomalies,
legitimate-behaviour decoys and dirty formatting, then writes:
  raw_positions_sample.xlsx   the dirty input for the tool (sheet "RawData")
  answer_key.xlsx             ground truth (never read by the pipeline itself)

Usage:   python tools/generate_sample.py [output_dir]      (default: sample_data)
Needs:   numpy, openpyxl, global-land-mask      (pip install numpy openpyxl global-land-mask)
The run is fully reproducible (fixed seed).
"""
from __future__ import annotations

# ==========================================================================
# SIMCORE
# ==========================================================================
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import numpy as np

R_EARTH = 6371008.8
KN = 0.514444


def wrap180(a):
    return (a + 180.0) % 360.0 - 180.0


def dest(lat, lon, brg_deg, dist_m):
    lat1, lon1, b = np.radians(lat), np.radians(lon), np.radians(brg_deg)
    d = dist_m / R_EARTH
    lat2 = np.arcsin(np.sin(lat1) * np.cos(d) + np.cos(lat1) * np.sin(d) * np.cos(b))
    lon2 = lon1 + np.arctan2(np.sin(b) * np.sin(d) * np.cos(lat1),
                             np.cos(d) - np.sin(lat1) * np.sin(lat2))
    return float(np.degrees(lat2)), float((np.degrees(lon2) + 540) % 360 - 180)


def bearing(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dl = np.radians(lon2 - lon1)
    y = np.sin(dl) * np.cos(p2)
    x = np.cos(p1) * np.sin(p2) - np.sin(p1) * np.cos(p2) * np.cos(dl)
    return float((np.degrees(np.arctan2(y, x)) + 360) % 360)


def hav(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp, dl = p2 - p1, np.radians(lon2 - lon1)
    a = np.sin(dp / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R_EARTH * np.arcsin(np.sqrt(a))


def offset_m(lat, lon, east_m, north_m):
    dlat = north_m / 111320.0
    dlon = east_m / (111320.0 * np.cos(np.radians(lat)))
    return lat + dlat, lon + dlon


@dataclass
class Track:
    ts: list            # datetime (naive UTC)
    lat: np.ndarray
    lon: np.ndarray
    phase: list         # 'swing' | 'loop' | 'route' | 'drift' | 'slow'
    dt: int
    events: list = field(default_factory=list)   # decoy / anomaly event dicts


def simulate(wps, t0, dt, cruise_kn, rng, *, ramp_min=20, arrive_nm=1.2,
             turn_rate=15.0, sigma_v=0.35, slow_windows=(), pre=None,
             post_drift_min=0, gps_sigma_m=3.0):
    """Simulate a voyage along waypoints. Returns Track with GPS noise applied."""
    lats, lons, phase = [], [], []
    pos = wps[0]
    heading = bearing(*wps[0], *wps[1])

    # ---- pre-phase: anchorage swing or holding loop ----
    if pre and pre["kind"] == "swing":
        n = int(pre["minutes"] * 60 / dt)
        c = wps[0]
        th = rng.uniform(0, 2 * np.pi)
        r = rng.uniform(90, 130)
        for _ in range(n):
            th += rng.normal(0.0, 0.05)
            r = float(np.clip(r + rng.normal(0, 2.0), 70, 150))
            la, lo = offset_m(c[0], c[1], r * np.cos(th), r * np.sin(th))
            lats.append(la); lons.append(lo); phase.append("swing")
        pos = (lats[-1], lons[-1])
        heading = bearing(*pos, *wps[1])
    elif pre and pre["kind"] == "loop":
        n = int(pre["minutes"] * 60 / dt)
        R = pre["radius_nm"] * 1852.0
        v = pre["speed_kn"] * KN
        omega = v / R
        c = dest(wps[0][0], wps[0][1], 90.0, R)       # centre east of start
        phi0 = np.pi                                   # start on west edge
        for k in range(n):
            phi = phi0 - omega * dt * k                # clockwise
            la, lo = offset_m(c[0], c[1], R * np.cos(phi), R * np.sin(phi))
            lats.append(la); lons.append(lo); phase.append("loop")
        pos = (lats[-1], lons[-1])
        phi_last = phi0 - omega * dt * (n - 1)
        # clockwise tangent heading
        heading = (np.degrees(np.arctan2(-np.sin(phi_last), np.cos(phi_last))) + 360) % 360
        heading = (90 - np.degrees(phi_last) - 90 + 360) % 360 if False else heading

    n_pre = len(lats)
    target = 1
    t = 0.0
    v_dev = 0.0
    final = wps[-1]
    safety = 0
    while True:
        safety += 1
        if safety > 200000:
            raise RuntimeError("simulation did not terminate")
        rem = hav(pos[0], pos[1], final[0], final[1])
        up = min(1.0, 0.3 + 0.7 * t / (ramp_min * 60.0))
        down = min(1.0, max(0.28, rem / (9 * 1852.0)))
        v_dev = 0.995 * v_dev + rng.normal(0, sigma_v * 0.1)
        v = cruise_kn * up * down + v_dev
        ph = "route"
        for (s_min, d_min, fac) in slow_windows:
            if s_min * 60 <= t < (s_min + d_min) * 60:
                v = cruise_kn * fac + v_dev * 0.3
                ph = "slow"
        v = max(v, 0.9)
        desired = bearing(pos[0], pos[1], wps[target][0], wps[target][1])
        diff = wrap180(desired - heading)
        mt = turn_rate * dt / 60.0
        heading += float(np.clip(diff, -mt, mt)) + rng.normal(0, 0.04)
        pos = dest(pos[0], pos[1], heading, v * KN * dt)
        lats.append(pos[0]); lons.append(pos[1]); phase.append(ph)
        t += dt
        rad = arrive_nm if target < len(wps) - 1 else 0.25
        if hav(pos[0], pos[1], wps[target][0], wps[target][1]) < rad * 1852:
            target += 1
            if target >= len(wps):
                break

    # ---- post phase: drifting while waiting for pilot ----
    if post_drift_min:
        n = int(post_drift_min * 60 / dt)
        sp = 0.9
        hd = heading
        for _ in range(n):
            sp = float(np.clip(sp + rng.normal(0, 0.03), 0.2, 1.6))
            hd += rng.normal(0, 1.2)
            pos = dest(pos[0], pos[1], hd, sp * KN * dt)
            lats.append(pos[0]); lons.append(pos[1]); phase.append("drift")

    lat = np.array(lats); lon = np.array(lons)
    # correlated GPS noise
    n = len(lat)
    ne = np.zeros(n); nn = np.zeros(n)
    for i in range(1, n):
        ne[i] = 0.8 * ne[i - 1] + 0.6 * rng.normal(0, gps_sigma_m)
        nn[i] = 0.8 * nn[i - 1] + 0.6 * rng.normal(0, gps_sigma_m)
    lat = lat + nn / 111320.0
    lon = lon + ne / (111320.0 * np.cos(np.radians(lat)))
    ts = [t0 + timedelta(seconds=dt * i) for i in range(n)]
    return Track(ts=ts, lat=lat, lon=lon, phase=phase, dt=dt)


# ---------------------------------------------------------------- routes
# (id, name, waypoints, start_utc, dt_s, cruise_kn, sim kwargs)
ROUTES = [
    dict(vid="VY-2025-0101", name="Rotterdam approach -> Felixstowe approach",
         wps=[(52.00, 3.60), (52.05, 2.90), (52.00, 2.20), (51.95, 1.75), (51.94, 1.52)],
         t0=datetime(2025, 2, 14, 5, 10, 0), dt=15, kn=13.0,
         kw=dict(post_drift_min=30)),
    dict(vid="VY-2025-0102", name="Elbe approach -> Rotterdam approach (German Bight)",
         wps=[(54.00, 8.10), (54.10, 7.00), (54.10, 6.00), (53.85, 5.00),
              (53.00, 4.10), (52.40, 3.70), (52.00, 3.60)],
         t0=datetime(2025, 2, 18, 21, 30, 0), dt=30, kn=14.5, kw={}),
    dict(vid="VY-2025-0103", name="Valencia -> Genoa",
         wps=[(39.45, -0.10), (39.90, 0.90), (40.70, 2.20), (41.30, 3.90),
              (42.40, 5.50), (43.20, 7.20), (43.90, 8.40), (44.25, 8.90)],
         t0=datetime(2025, 3, 14, 8, 45, 0), dt=30, kn=15.0,
         kw=dict(slow_windows=[(800, 45, 0.24)])),
    dict(vid="VY-2025-0104", name="Long Beach -> San Francisco",
         wps=[(33.60, -118.25), (33.75, -118.60), (33.55, -119.50), (33.90, -120.80),
              (34.90, -121.60), (35.80, -122.30), (36.90, -122.50), (37.50, -122.80),
              (37.76, -122.66)],
         t0=datetime(2025, 3, 22, 17, 20, 0), dt=30, kn=15.0, kw={}),
    dict(vid="VY-2025-0105", name="Singapore Strait -> Kuantan",
         wps=[(1.22, 104.25), (1.60, 104.70), (2.60, 105.00), (3.50, 104.90),
              (3.95, 103.80)],
         t0=datetime(2025, 4, 15, 2, 0, 0), dt=30, kn=12.5,
         kw=dict(pre=dict(kind="swing", minutes=75))),
    dict(vid="VY-2025-0106", name="Jebel Ali -> Fujairah via Hormuz",
         wps=[(25.12, 54.85), (25.50, 55.00), (26.20, 55.70), (26.70, 56.30),
              (26.70, 56.75), (26.20, 57.00), (25.70, 57.00), (25.25, 56.65)],
         t0=datetime(2025, 4, 24, 11, 40, 0), dt=30, kn=13.5, kw={}),
    dict(vid="VY-2025-0107", name="Colombo -> Cochin",
         wps=[(6.95, 79.70), (7.40, 78.80), (7.85, 77.75), (8.05, 76.85),
              (9.00, 75.80), (9.90, 75.85)],
         t0=datetime(2025, 5, 16, 13, 5, 0), dt=30, kn=13.0, kw={}),
    dict(vid="VY-2025-0108", name="Western Approaches -> North Atlantic",
         wps=[(49.55, -6.60), (49.00, -13.00), (48.00, -20.00), (47.70, -23.00)],
         t0=datetime(2025, 6, 17, 22, 15, 0), dt=60, kn=17.0,
         kw=dict(arrive_nm=2.0, turn_rate=10.0)),
    dict(vid="VY-2025-0109", name="Busan -> Shanghai",
         wps=[(34.85, 129.00), (34.35, 128.40), (33.40, 128.00), (32.60, 126.90),
              (32.20, 125.50), (31.50, 124.00), (30.85, 123.00)],
         t0=datetime(2025, 7, 21, 4, 30, 0), dt=30, kn=14.5, kw={}),
    dict(vid="VY-2025-0110", name="Sydney Heads -> Newcastle (NSW)",
         wps=[(-33.85, 151.35), (-33.60, 151.60), (-33.40, 151.78), (-33.00, 151.95),
              (-32.96, 151.90)],
         t0=datetime(2025, 8, 26, 19, 0, 0), dt=15, kn=11.0,
         kw=dict(post_drift_min=25)),
    dict(vid="VY-2025-0111", name="Santos -> Rio de Janeiro",
         wps=[(-24.12, -46.30), (-24.25, -45.30), (-24.00, -44.40), (-23.70, -43.50),
              (-23.25, -43.15)],
         t0=datetime(2025, 9, 18, 9, 20, 0), dt=30, kn=13.5,
         kw=dict(pre=dict(kind="loop", minutes=35, radius_nm=0.4, speed_kn=6.0))),
    dict(vid="VY-2025-0112", name="Galveston -> Corpus Christi",
         wps=[(29.20, -94.50), (28.70, -95.10), (28.20, -95.80), (27.85, -96.60),
              (27.75, -96.95)],
         t0=datetime(2025, 10, 27, 23, 50, 0), dt=30, kn=11.5, kw={}),
]


def build_tracks(seed=20251102):
    tracks = {}
    for i, r in enumerate(ROUTES):
        rng = np.random.default_rng(seed + i)
        kw = dict(r["kw"])
        tr = simulate(r["wps"], r["t0"], r["dt"], r["kn"], rng, **kw)
        tr.route = r
        tracks[r["vid"]] = tr
    return tracks

# ==========================================================================
# ANOMALIES
# ==========================================================================
from datetime import timedelta
import numpy as np
from global_land_mask import globe

# (type, frac, params) per voyage -------------------------------------------
SPECS = {
    "VY-2025-0101": [("swap", .35, dict(n=12)), ("spike", .18, dict(n=1, km=35)),
                     ("spike", .62, dict(n=2, km=18)),
                     ("lowprec", .50, dict(minutes=12, dec=2)), ("gap", .78, dict(minutes=25))],
    "VY-2025-0102": [("gap", .15, dict(minutes=70)), ("frozen", .33, dict(minutes=35)),
                     ("dupconf", .40, dict(count=3)), ("noise", .55, dict(minutes=12, sigma=450)),
                     ("shift", .70, dict(minutes=20, km=6, brg=60))],
    "VY-2025-0103": [("swap", .20, dict(n=20)), ("pingpong", .30, dict(n=16, km=1.8)),
                     ("tsshift", .50, dict(n=60, secs=3600)), ("frozen", .75, dict(minutes=25))],
    "VY-2025-0104": [("replay", .20, dict(n=40, dst=.70)), ("spike", .25, dict(n=1, km=60)),
                     ("land", .55, dict(n=10, direction=+1)), ("gap", .40, dict(minutes=90)),
                     ("spike", .80, dict(n=1, km=25))],
    "VY-2025-0105": [("spike", .35, dict(n=1, km=120)), ("noise", .50, dict(minutes=10, sigma=600)),
                     ("lowprec", .65, dict(minutes=6, dec=1))],
    "VY-2025-0106": [("swap", .20, dict(n=8)), ("spoof", .45, dict(minutes=30, center_km=25, brg=200, radius_m=900)),
                     ("gap", .62, dict(minutes=40)), ("spike", .88, dict(n=1, km=30))],
    "VY-2025-0107": [("lowprec", .20, dict(minutes=40, dec=2)), ("frozen", .45, dict(minutes=50)),
                     ("gap", .62, dict(minutes=120)), ("shift", .85, dict(minutes=30, km=12, brg=200))],
    "VY-2025-0108": [("replay", .10, dict(n=30, dst=.60)), ("spike", .15, dict(n=1, km=45)),
                     ("gap", .35, dict(minutes=180)), ("spike", .50, dict(n=1, km=100)),
                     ("noise", .70, dict(minutes=15, sigma=800)), ("spike", .85, dict(n=1, km=22))],
    "VY-2025-0109": [("frozen", .20, dict(minutes=40)), ("swap", .50, dict(n=10)),
                     ("spike", .65, dict(n=1, km=25)), ("pingpong", .80, dict(n=14, km=2.2)),
                     ("gap", .55, dict(minutes=35))],
    "VY-2025-0110": [("swap", .30, dict(n=24)), ("land", .60, dict(n=12, direction=-1)),
                     ("noise", .85, dict(minutes=6, sigma=350))],
    "VY-2025-0111": [("spike", .25, dict(n=1, km=40)), ("frozen", .55, dict(minutes=30)),
                     ("gap", .865, dict(minutes=50)), ("lowprec", .40, dict(minutes=20, dec=2))],
    "VY-2025-0112": [("spike", .20, dict(n=1, km=15)), ("gap", .35, dict(minutes=30)),
                     ("land", .50, dict(n=14, direction=-1)), ("noise", .65, dict(minutes=10, sigma=500))],
}

META = {  # type -> (key type name, severity, expected handling)
    "spike":   ("position_jump", "high", "drop_points"),
    "shift":   ("position_jump", "high", "drop_points (persistent shift; record segment break)"),
    "frozen":  ("frozen_gps", "medium", "drop repeated points after the first"),
    "swap":    ("swapped_coords", "high", "swap_back"),
    "gap":     ("gap", "medium", "annotate_gap (no invented data; segment boundary)"),
    "noise":   ("noise", "medium", "drop points beyond residual threshold"),
    "lowprec": ("low_precision", "low", "drop block (or keep flagged)"),
    "land":    ("land_position", "high", "drop_points"),
    "replay":  ("replayed_block", "high", "drop the replayed copy"),
    "pingpong": ("oscillation", "medium", "drop the displaced points"),
    "spoof":   ("circular_track", "high", "drop the whole window (spoofing suspected)"),
    "tsshift": ("timestamp_shift", "high", "shift block back by 3600 s"),
    "dupconf": ("conflicting_duplicate", "medium", "keep the point consistent with the track, drop the other"),
}


def npts(minutes, dt):
    return max(1, int(round(minutes * 60 / dt)))


def find_turns(tr):
    n, dt = len(tr.lat), tr.dt
    s = max(1, int(120 / dt))
    ph = np.array(tr.phase)
    b = np.array([bearing(tr.lat[k], tr.lon[k], tr.lat[k + s], tr.lon[k + s]) for k in range(n - s)])
    turn = np.abs(wrap180(b[s:] - b[:-s]))
    idx = [k for k in range(len(turn)) if turn[k] > 10 and ph[k] == "route" and ph[k + 2 * s] == "route"]
    runs = []
    for k in idx:
        if runs and k - runs[-1][1] <= 3 * s:
            runs[-1][1] = k
        else:
            runs.append([k, k])
    return [(a, min(n - 1, b2 + 2 * s)) for a, b2 in runs]


def decoy_runs(tr):
    runs, cur = [], None
    for k, p in enumerate(tr.phase):
        if p != "route":
            if cur and cur[0] == p and cur[2] == k - 1:
                cur[2] = k
            else:
                cur = [str(p), k, k]
                runs.append(cur)
    return runs


DECOY_META = {
    "swing": ("anchorage_swing", "Vessel swinging at anchor: stationary, ~100 m radius, noisy. NOT an error."),
    "loop": ("holding_loop", "Holding loop (0.4 nm radius, ~6 kn) while waiting for a berth. Circular but continuous with the track. NOT an error."),
    "slow": ("slow_down", "Deliberate slow-down to ~3.5 kn (fog / traffic) for ~45 min. NOT an error."),
    "drift": ("drifting_waiting", "Drifting at 0.2-1.6 kn while waiting for the pilot. NOT an error."),
}


def prepare_voyage(vid, tr, rng, ev_counter):
    n, dt = len(tr.lat), tr.dt
    lat = tr.lat.copy(); lon = tr.lon.copy(); ts = list(tr.ts)
    lat0 = lat.copy(); lon0 = lon.copy(); ts0 = list(ts)
    used = np.zeros(n, bool)
    evmap = [None] * n          # anomaly event id per row
    decmap = [None] * n         # decoy id per row
    anchors = {}                # idx -> event id (gap anchor rows)
    events, decoys, removed, extra_rows = [], [], set(), {}

    # decoys ---------------------------------------------------------------
    for kind, a, b in decoy_runs(tr):
        did = f"D{ev_counter['d']:03d}"; ev_counter['d'] += 1
        name, desc = DECOY_META[kind]
        decoys.append(dict(id=did, voyage=vid, type=name, start_ts=ts0[a], end_ts=ts0[b],
                           n_points=b - a + 1, description=desc, expected="keep (plausible_behaviour)"))
        for k in range(a, b + 1):
            decmap[k] = did
        used[a:b + 1] = True
    for a, b in find_turns(tr):
        did = f"D{ev_counter['d']:03d}"; ev_counter['d'] += 1
        decoys.append(dict(id=did, voyage=vid, type="course_change", start_ts=ts0[a], end_ts=ts0[b],
                           n_points=b - a + 1,
                           description="Planned course change at a waypoint (10-60 deg over a few minutes). NOT an error.",
                           expected="keep (plausible_behaviour)"))
        used[a:b + 1] = True

    def claim(i, j, label):
        lo, hi = max(0, i - 10), min(n, j + 11)
        if used[lo:hi].any():
            raise AssertionError(f"{vid} {label} [{i},{j}] collides with existing range")
        used[i:j + 1] = True

    def new_event(kind, i, j, desc, extra=None, ts_from=None):
        key, sev, handling = META[kind]
        eid = f"A{ev_counter['a']:03d}"; ev_counter['a'] += 1
        e = dict(id=eid, voyage=vid, type=key, subtype=kind, severity=sev, expected=handling,
                 start_idx=i, end_idx=j, start_ts=ts0[i], end_ts=ts0[j], n_points=j - i + 1,
                 description=desc)
        if extra:
            e.update(extra)
        events.append(e)
        for k in range(i, j + 1):
            evmap[k] = eid
        return e

    for kind, f, p in SPECS[vid]:
        i = int(f * n)
        if kind == "spike":
            j = i + p["n"] - 1
            claim(i, j, kind)
            for k in range(i, j + 1):
                brg = rng.uniform(0, 360)
                lat[k], lon[k] = dest(lat[k], lon[k], brg, p["km"] * 1000 * rng.uniform(0.9, 1.1))
            new_event(kind, i, j, f"{p['n']} isolated point(s) displaced ~{p['km']} km from the track, then back on track.")
        elif kind == "shift":
            m = npts(p["minutes"], dt); j = i + m - 1
            claim(i, j, kind)
            for k in range(i, j + 1):
                lat[k], lon[k] = dest(lat[k], lon[k], p["brg"], p["km"] * 1000)
            new_event(kind, i, j, f"Block of {m} points offset by a constant {p['km']} km (bearing {p['brg']} deg), then jumps back.")
        elif kind == "frozen":
            m = npts(p["minutes"], dt); j = i + m - 1
            claim(i, j, kind)
            lat[i:j + 1] = lat[i]; lon[i:j + 1] = lon[i]
            new_event(kind, i, j, f"Identical coordinates repeated for {p['minutes']} min while the vessel is underway; position then jumps forward.")
        elif kind == "swap":
            j = i + p["n"] - 1
            claim(i, j, kind)
            la, lo = lat[i:j + 1].copy(), lon[i:j + 1].copy()
            lat[i:j + 1], lon[i:j + 1] = lo, la
            inr = bool(np.all(np.abs(lo) <= 90))
            new_event(kind, i, j, f"Latitude and longitude swapped for {p['n']} points ("
                      + ("swapped values are still within valid ranges)." if inr else "latitude out of range after swap)."),
                      extra=dict(valid_range_after_swap=inr))
        elif kind == "gap":
            m = npts(p["minutes"], dt); j = i + m - 1
            claim(i, j, kind)
            e = new_event(kind, i, j, f"No data for {p['minutes']} min ({m} samples missing).")
            e["start_ts"], e["end_ts"] = ts0[i - 1], ts0[j + 1]
            e["missing_points"] = m
            for k in range(i, j + 1):
                removed.add(k)
            anchors[i - 1] = e["id"]; anchors[j + 1] = e["id"]
        elif kind == "noise":
            m = npts(p["minutes"], dt); j = i + m - 1
            claim(i, j, kind)
            for k in range(i, j + 1):
                lat[k], lon[k] = offset_m(lat[k], lon[k], rng.normal(0, p["sigma"]), rng.normal(0, p["sigma"]))
            new_event(kind, i, j, f"Degraded fix: random scatter of ~{p['sigma']} m (1-sigma) for {p['minutes']} min.")
        elif kind == "lowprec":
            m = npts(p["minutes"], dt); j = i + m - 1
            claim(i, j, kind)
            lat[i:j + 1] = np.round(lat[i:j + 1], p["dec"]); lon[i:j + 1] = np.round(lon[i:j + 1], p["dec"])
            new_event(kind, i, j, f"Coordinates rounded to {p['dec']} decimal place(s) for {p['minutes']} min (staircase track).")
        elif kind == "land":
            j = i + p["n"] - 1
            claim(i, j, kind)
            chosen = None
            for sh in np.arange(0.3, 3.01, 0.05):
                lo2 = lon[i:j + 1] + p["direction"] * sh
                if np.all(globe.is_land(lat[i:j + 1], ((lo2 + 180) % 360) - 180)):
                    chosen = sh; break
            assert chosen is not None, f"{vid}: no land shift found"
            lon[i:j + 1] = lon[i:j + 1] + p["direction"] * chosen
            new_event(kind, i, j, f"{p['n']} points shifted {chosen:.2f} deg in longitude, placing the vessel on land.",
                      extra=dict(lon_shift_deg=round(float(p['direction'] * chosen), 2)))
        elif kind == "replay":
            m = p["n"]; j = i + m - 1
            d0 = int(p["dst"] * n); d1 = d0 + m - 1
            claim(i, j, "replay-src"); claim(d0, d1, "replay-dst")
            lat[d0:d1 + 1] = lat[i:j + 1]; lon[d0:d1 + 1] = lon[i:j + 1]
            # event covers the replayed (destination) copy
            new_event(kind, d0, d1, f"{m} points at this time repeat, coordinate for coordinate, the positions logged earlier "
                      f"({ts0[i]:%Y-%m-%d %H:%M:%S} to {ts0[j]:%H:%M:%S} UTC). Track appears to jump back and re-travel.",
                      extra=dict(source_start_ts=ts0[i], source_end_ts=ts0[j]))
        elif kind == "pingpong":
            j = i + p["n"] - 1
            claim(i, j, kind)
            for k in range(i, j + 1):
                if (k - i) % 2 == 1:
                    lat[k], lon[k] = offset_m(lat[k], lon[k], p["km"] * 1000, 0.0)
            new_event(kind, i, j, f"Position alternates between the track and a point {p['km']} km east for {p['n']} samples.")
        elif kind == "spoof":
            m = npts(p["minutes"], dt); j = i + m - 1
            claim(i, j, kind)
            cl, co = dest(lat0[i], lon0[i], p["brg"], p["center_km"] * 1000)
            period = 12 * 60.0
            th0 = rng.uniform(0, 2 * np.pi)
            for k in range(i, j + 1):
                th = th0 + 2 * np.pi * (k - i) * dt / period
                lat[k], lon[k] = offset_m(cl, co, p["radius_m"] * np.cos(th), p["radius_m"] * np.sin(th))
            new_event(kind, i, j, f"Perfect circle of {p['radius_m']} m radius (period 12 min), centre {p['center_km']} km from the true track, "
                      f"for {p['minutes']} min: typical GNSS spoofing signature.")
        elif kind == "tsshift":
            j = i + p["n"] - 1
            claim(i, j, kind)
            for k in range(i, j + 1):
                ts[k] = ts[k] + timedelta(seconds=p["secs"])
            e = new_event(kind, i, j, f"Timestamps in this block are {p['secs']//3600} h too late (clock / DST error); time then goes backwards.",
                          extra=dict(offset_s=p["secs"]))
        elif kind == "dupconf":
            ks = [i + 40 * q for q in range(p["count"])]
            for k in ks:
                claim(k, k, kind)
            e = new_event(kind, ks[0], ks[-1], f"{p['count']} timestamps appear twice with positions ~5 km apart.")
            for k in range(ks[0], ks[-1] + 1):
                evmap[k] = None
            for k in ks:
                evmap[k] = e["id"]
                la2, lo2 = dest(lat[k], lon[k], rng.uniform(0, 360), 5000.0)
                extra_rows[k] = (la2, lo2, e["id"])
            e["n_points"] = p["count"] * 2
        else:
            raise ValueError(kind)

    # build row dicts ------------------------------------------------------------
    rows = []
    for k in range(n):
        if k in removed:
            continue
        rows.append(dict(ts=ts[k], lat=float(lat[k]), lon=float(lon[k]), voy=vid,
                         ev=evmap[k], dec=decmap[k], anchor=anchors.get(k), k=k, true_ts=ts0[k]))
        if k in extra_rows:
            la2, lo2, eid = extra_rows[k]
            rows.append(dict(ts=ts[k], lat=float(la2), lon=float(lo2), voy=vid, ev=eid, dec=None,
                             anchor=None, k=k, true_ts=ts0[k], dup_extra=True))
    return rows, events, decoys

# ==========================================================================
# ASSEMBLE
# ==========================================================================
import sys, os
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

SEED = 20251102

# voyage-level timestamp format: (format, description)
TS_FMT = {
    "VY-2025-0101": "datetime", "VY-2025-0102": "iso_text", "VY-2025-0103": "datetime",
    "VY-2025-0104": "z_text", "VY-2025-0105": "datetime", "VY-2025-0106": "dmy_text",
    "VY-2025-0107": "datetime", "VY-2025-0108": "offset_text", "VY-2025-0109": "datetime",
    "VY-2025-0110": "mdy_ampm", "VY-2025-0111": "datetime", "VY-2025-0112": "datetime",
}
TS_DESC = {
    "datetime": "Native Excel datetime cells (no timezone; assumed UTC)",
    "iso_text": "Text 'YYYY-MM-DD HH:MM:SS' (UTC)",
    "z_text": "Text ISO 8601 'YYYY-MM-DDTHH:MM:SSZ' (UTC)",
    "dmy_text": "Text 'DD/MM/YYYY HH:MM:SS' (UTC, day first)",
    "offset_text": "Text 'YYYY-MM-DD HH:MM:SS+01:00' (local time with offset; convert to UTC)",
    "mdy_ampm": "Text 'MM/DD/YYYY h:mm:ss AM/PM' (UTC, US style)",
}
OFFSET_VOY = {"VY-2025-0108": 1}   # hours

COORD_BLOCKS = {  # vid -> (style, n_rows)
    "VY-2025-0101": ("comma", 80), "VY-2025-0102": ("ddm", 60), "VY-2025-0103": ("hemi_suffix", 40),
    "VY-2025-0104": ("dms", 45), "VY-2025-0105": ("hemi_suffix", 50), "VY-2025-0106": ("hemi_prefix_dm", 35),
    "VY-2025-0107": ("text_number_spaced", 30), "VY-2025-0108": ("text_number", 60),
    "VY-2025-0109": ("hemi_suffix", 40), "VY-2025-0111": ("comma", 40),
}
STYLE_DESC = {
    "comma": "Decimal comma text, e.g. '51,952300'",
    "ddm": "Degrees + decimal minutes with hemisphere, e.g. \"51°57.138'N\"",
    "hemi_suffix": "Decimal degrees text with hemisphere letter, e.g. '33.851234 S'",
    "dms": "Degrees-minutes-seconds with hemisphere, e.g. \"35°48'05.4\"N\"",
    "hemi_prefix_dm": "Hemisphere prefix + degrees + decimal minutes, e.g. 'N 25 07.200'",
    "text_number_spaced": "Numbers stored as text with leading/trailing spaces",
    "text_number": "Numbers stored as text, e.g. '9.123456'",
}
WHOLE_VOYAGE_STYLE = {"VY-2025-0110": "hemi_suffix"}
MISSING_TOKENS = [None, "N/A", "null", "-", "NaN"]


# ------------------------------------------------------------------ formatters
def fmt_ts(dt, style, vid):
    if style == "datetime":
        return dt
    if style == "iso_text":
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    if style == "iso_text_ws":
        return " " + dt.strftime("%Y-%m-%d %H:%M:%S") + " "
    if style == "z_text":
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    if style == "dmy_text":
        assert dt.day > 12
        return dt.strftime("%d/%m/%Y %H:%M:%S")
    if style == "offset_text":
        h = OFFSET_VOY[vid]
        return (dt + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S") + f"+{h:02d}:00"
    if style == "mdy_ampm":
        h12 = dt.hour % 12 or 12
        return f"{dt.month:02d}/{dt.day:02d}/{dt.year} {h12}:{dt.minute:02d}:{dt.second:02d} {'AM' if dt.hour < 12 else 'PM'}"
    if style == "epoch":
        return int(dt.replace(tzinfo=timezone.utc).timestamp())
    raise ValueError(style)


def fmt_coord(v, axis, style):
    if style == "float":
        return round(float(v), 6)
    H = ("N" if v >= 0 else "S") if axis == "lat" else ("E" if v >= 0 else "W")
    a = abs(float(v))
    if style == "text_number":
        return f"{v:.6f}"
    if style == "text_number_spaced":
        return f" {v:.6f} "
    if style == "comma":
        return f"{v:.6f}".replace(".", ",")
    if style == "hemi_suffix":
        return f"{a:.6f} {H}"
    if style in ("hemi_prefix_dm", "ddm"):
        tot = int(round(a * 60000)); deg = tot // 60000; minutes = (tot % 60000) / 1000
        if style == "hemi_prefix_dm":
            return f"{H} {deg} {minutes:06.3f}"
        d = f"{deg:02d}" if axis == "lat" else f"{deg:03d}"
        return f"{d}°{minutes:06.3f}'{H}"
    if style == "dms":
        tot = int(round(a * 36000)); deg = tot // 36000; rem = tot % 36000
        m = rem // 600; s = (rem % 600) / 10
        return f"{deg}°{m:02d}'{s:04.1f}\"{H}"
    raise ValueError(style)


def voy_variant(vid, kind):
    seq = int(vid[-4:])
    return {"space": f" {vid} ", "lower": vid.lower(), "nodash": f"VY{vid[3:]}",
            "nopad": f"VY-2025-{seq}", "mixed": "Vy" + vid[2:]}[kind]


def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    tracks = build_tracks(SEED)
    rng = np.random.default_rng(SEED + 999)
    ctr = dict(a=1, d=1)
    voy_rows, events, decoys = {}, [], []
    for vid, tr in tracks.items():
        rows, ev, dec = prepare_voyage(vid, tr, rng, ctr)
        voy_rows[vid] = rows; events += ev; decoys += dec

    GRP = {}                      # group key -> dict(voyage, issue, desc)
    def add_grp(r, key, voyage, issue, desc):
        GRP.setdefault(key, dict(voyage=voyage, issue=issue, desc=desc))
        r.setdefault("grp", []).append(key)

    for vid, rows in voy_rows.items():
        for r in rows:
            r.update(tsfmt=TS_FMT[vid], cstyle=WHOLE_VOYAGE_STYLE.get(vid, "float"),
                     vvar=None, miss=None, sent=None, dup=False)

    def free(r):
        return (r["ev"] is None and r["dec"] is None and r["anchor"] is None
                and not r.get("blk") and not r.get("dup_extra") and not r["dup"])

    def pick_block(rows, length, label):
        for _ in range(3000):
            s = int(rng.integers(30, len(rows) - length - 30))
            if all(free(x) for x in rows[s:s + length]):
                for x in rows[s:s + length]:
                    x["blk"] = label
                return s
        raise RuntimeError("no block")

    # ---- coordinate-format blocks
    for vid, (style, ln) in COORD_BLOCKS.items():
        rows = voy_rows[vid]
        s = pick_block(rows, ln, "coord")
        for x in rows[s:s + ln]:
            x["cstyle"] = style
            add_grp(x, f"coord:{vid}", vid, f"coordinate_format:{style}", STYLE_DESC[style])
    for vid, style in WHOLE_VOYAGE_STYLE.items():
        for x in voy_rows[vid]:
            add_grp(x, f"coordall:{vid}", vid, f"coordinate_format:{style}", STYLE_DESC[style] + " (entire voyage)")

    # ---- blank voyage runs (3 runs of 8)
    vids = list(voy_rows)
    for vid in ["VY-2025-0103", "VY-2025-0107", "VY-2025-0109"]:
        rows = voy_rows[vid]
        s = pick_block(rows, 8, "vblank")
        for x in rows[s:s + 8]:
            x["vvar"] = "blank"
            add_grp(x, f"vblank:{vid}", vid, "voyage_blank", "Voyage number blank; infer from neighbouring rows in time")

    # ---- pools of free rows
    pool = [(vid, i) for vid, rows in voy_rows.items() for i, r in enumerate(rows) if free(r)]
    rng.shuffle(pool)
    taken = set()
    def take(k):
        out = []
        while len(out) < k:
            c = pool.pop()
            if c not in taken:
                taken.add(c); out.append(c)
        return out

    # ---- missing coordinates (45)
    for vid, i in take(45):
        r = voy_rows[vid][i]; r["blk"] = "miss"
        which = ["lat", "lon", "both"][int(rng.integers(0, 3))]
        r["miss"] = (which, MISSING_TOKENS[int(rng.integers(0, len(MISSING_TOKENS)))],
                     MISSING_TOKENS[int(rng.integers(0, len(MISSING_TOKENS)))])
    # ---- sentinel / invalid coordinates (25)
    kinds = ["999"] * 6 + ["lat91"] * 6 + ["null_island"] * 6 + ["lon999"] * 4 + ["lon360"] * 3
    for (vid, i), k in zip(take(len(kinds)), kinds):
        r = voy_rows[vid][i]; r["blk"] = "sent"; r["sent"] = k
    # ---- voyage ID variants (~1.5%)
    var_pool = [(vid, i) for vid, rows in voy_rows.items() for i, r in enumerate(rows)
                if r["vvar"] is None and not r.get("dup_extra") and r["ev"] is None]
    rng.shuffle(var_pool)
    for vid, i in var_pool[: int(0.015 * len(var_pool))]:
        r = voy_rows[vid][i]
        r["vvar"] = ["space", "lower", "nodash", "nopad", "mixed"][int(rng.integers(0, 5))]
    # ---- timestamp mixing
    def mix(vid, frac, style, k=None):
        cands = [(i) for i, r in enumerate(voy_rows[vid]) if free(r)]
        rng.shuffle(cands)
        m = k if k else max(3, int(frac * len(voy_rows[vid])))
        for i in cands[:m]:
            r = voy_rows[vid][i]; r["tsfmt"] = style; r["blk"] = "tsmix"
            add_grp(r, f"tsmix:{vid}", vid, f"timestamp_format_mixed:{style}",
                    "Row-level timestamp written in a different format from the rest of the voyage")
    mix("VY-2025-0103", 0, "epoch", 12)
    mix("VY-2025-0105", 0.005, "iso_text")
    mix("VY-2025-0111", 0.01, "iso_text_ws")
    mix("VY-2025-0112", 0.01, "dmy_text")

    # ---- exact duplicates: 25 adjacent + 15 spaced
    for vid in vids:
        rows = voy_rows[vid]
        cands = [i for i, r in enumerate(rows) if r["ev"] is None and r["dec"] is None and r["anchor"] is None
                 and not r.get("dup_extra") and r.get("blk") not in ("miss", "sent", "vblank")
                 and 40 < i < len(rows) - 100]
        rng.shuffle(cands)
        n_adj = 2 if vid != "VY-2025-0103" else 3
        n_sp = 1 if vid != "VY-2025-0108" else 2
        adj, sp = set(cands[:n_adj]), {c: int(rng.integers(20, 60)) for c in cands[n_adj:n_adj + n_sp]}
        new, pending = [], defaultdict(list)
        for i, r in enumerate(rows):
            new.append(r)
            for c in pending.pop(i, []):
                new.append(c)
            if i in adj or i in sp:
                c = dict(r); c["dup"] = True; c["grp"] = list(r.get("grp", []))
                if i in adj:
                    new.append(c)
                else:
                    pending[i + sp[i]].append(c)
        voy_rows[vid] = new

    # ---- shuffle blocks (out-of-order)
    for vid in ["VY-2025-0101", "VY-2025-0104", "VY-2025-0106", "VY-2025-0109", "VY-2025-0111"]:
        rows = voy_rows[vid]
        for _ in range(3000):
            s = int(rng.integers(30, len(rows) - 60))
            blk = rows[s:s + 20]
            if all(free(x) and x.get("blk") is None for x in blk):
                perm = list(rng.permutation(20))
                if perm != list(range(20)):
                    rows[s:s + 20] = [blk[p] for p in perm]
                    for x in blk:
                        add_grp(x, f"shuf:{vid}", vid, "out_of_order_block",
                                "20 consecutive rows written in shuffled time order; sort by timestamp")
                        x["blk"] = "shuf"
                    break

    # ---- late-appended tails
    tails = []
    for vid, n_tail in [("VY-2025-0107", 80), ("VY-2025-0112", 150)]:
        rows = voy_rows[vid]
        t = rows[-n_tail:]; voy_rows[vid] = rows[:-n_tail]
        for x in t:
            x["late"] = True
            add_grp(x, f"late:{vid}", vid, "late_appended_block",
                    f"Last {n_tail} rows of this voyage appended at the end of the sheet (after other voyages)")
        tails.append(t)

    final = []
    for vid in vids:
        final.extend(voy_rows[vid])
    for t in tails:
        final.extend(t)

    # ---- adjacent pair swaps (8)
    done = 0; tries = 0
    while done < 8 and tries < 5000:
        tries += 1
        i = int(rng.integers(50, len(final) - 200))
        a, b = final[i], final[i + 1]
        if all(free(x) and not x.get("late") and x.get("blk") is None and not x.get("grp") for x in (a, b)) \
                and a["voy"] == b["voy"]:
            final[i], final[i + 1] = b, a
            for x in (a, b):
                add_grp(x, f"pair:{i}", x["voy"], "adjacent_rows_swapped", "Two adjacent rows written in reverse time order")
                x["blk"] = "pair"
            done += 1

    # ---- junk rows (4 restart notes, 6 blank rows) at random positions
    pos = sorted((int(p) for p in rng.integers(100, len(final) - 100, 10)), reverse=True)
    kinds = (["junk"] * 4 + ["empty"] * 6)
    for p, k in zip(pos, kinds):
        final.insert(p, dict(kind=k, text="** LOGGER RESTARTED **"))
    n_data = sum(1 for r in final if "kind" not in r)
    final += [dict(kind="empty"), dict(kind="footer", text="End of export"),
              dict(kind="footer", text=f"Records: {n_data}")]

    # ------------------------------------------------------------- raw cells
    def raw_cells(r):
        k = r.get("kind")
        if k == "junk":
            return (r["text"], None, None, None)
        if k == "empty":
            return (None, None, None, None)
        if k == "footer":
            return (r["text"], None, None, None)
        ts = fmt_ts(r["ts"], r["tsfmt"], r["voy"])
        la, lo = r["lat"], r["lon"]
        lat_c = fmt_coord(la, "lat", r["cstyle"]); lon_c = fmt_coord(lo, "lon", r["cstyle"])
        if r["miss"]:
            which, t1, t2 = r["miss"]
            if which in ("lat", "both"): lat_c = t1
            if which in ("lon", "both"): lon_c = t2
        if r["sent"]:
            s = r["sent"]
            if s == "999": lat_c, lon_c = 999.0, 999.0
            elif s == "lat91": lat_c = 91.5
            elif s == "null_island": lat_c, lon_c = 0.0, 0.0
            elif s == "lon999": lon_c = -999.0
            elif s == "lon360": lon_c = 360.0
        v = r["voy"]
        if r["vvar"] == "blank": v = None
        elif r["vvar"]: v = voy_variant(r["voy"], r["vvar"])
        return (ts, lat_c, lon_c, v)

    # ------------------------------------------------------------- workbook
    wb = Workbook(); ws = wb.active; ws.title = "RawData"
    ws.append(["Timestamp", "Latitude", "Longitude", "Voyage Number"])
    for c in ws[1]:
        c.font = Font(bold=True)
    cells_all = []
    for r in final:
        cells = raw_cells(r); cells_all.append(cells)
        ws.append(list(cells))
    for row in ws.iter_rows(min_row=2, max_col=1):
        c = row[0]
        if isinstance(c.value, datetime):
            c.number_format = "yyyy-mm-dd hh:mm:ss"
    for col, w in zip("ABCD", (24, 18, 18, 18)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    raw_path = os.path.join(outdir, "raw_positions_sample.xlsx")
    wb.save(raw_path)

    # ------------------------------------------------------------- key
    excel_row = {id(r): i + 2 for i, r in enumerate(final)}
    by_ev, by_dec, by_anchor, by_grp = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for r in final:
        if "kind" in r:
            continue
        er = excel_row[id(r)]
        if r["ev"]: by_ev[r["ev"]].append(er)
        if r["dec"]: by_dec[r["dec"]].append(er)
        if r["anchor"]: by_anchor[r["anchor"]].append(er)
        for g in r.get("grp", []): by_grp[g].append(er)

    def iso(d): return d.strftime("%Y-%m-%d %H:%M:%S")

    hdr_fill = PatternFill("solid", fgColor="1F3864")
    def style_sheet(ws, widths, wrap_cols=()):
        for c in ws[1]:
            c.font = Font(name="Arial", bold=True, color="FFFFFF", size=10)
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = w
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

    kb = Workbook()
    # README
    s0 = kb.active; s0.title = "README"
    lines = [
        ("Answer key for raw_positions_sample.xlsx", True),
        ("Synthetic data: vessel motion was simulated along real shipping lanes, then anomalies and dirt were injected on purpose. Nothing here is real vessel data.", False),
        (f"Generator seed: {SEED} (reproducible). Total data rows in RawData: {n_data}. Excel row numbers refer to the RawData sheet (row 1 = header).", False),
        ("", False),
        ("Conventions", True),
        ("- Timestamps without a timezone are UTC. Text timestamps with an offset must be converted to UTC.", False),
        ("- DD/MM/YYYY text (voyage 0106) is day-first; US-style text (voyage 0110) is month-first. All such rows have day > 12, so they are unambiguous.", False),
        ("- 'Expected_Clean' holds what the CLEANER should output per row (format fixes only). Anomalous values are NOT corrected at that stage.", False),
        ("- Coordinates in DMS/DDM blocks carry rounding up to ~0.0001 deg; compare with a tolerance of 1e-4 deg.", False),
        ("", False),
        ("Sheets", True),
        ("Anomalies: planted data errors the anomaly stage should find (type, time range, excel rows, expected handling).", False),
        ("Decoys: legitimate behaviour that must NOT be treated as an error (anchorage swing, holding loop, slow-down, drifting, course changes).", False),
        ("Dirty_Ranges: block-level and voyage-level formatting problems (timestamp formats, coordinate formats, shuffled blocks, appended blocks).", False),
        ("Dirty_Rows: row-level problems (missing/sentinel values, voyage ID variants, duplicates, junk rows).", False),
        ("Expected_Clean: per-row expected parsed values and disposition (keep / duplicate_drop / invalid_coord / invalid_range / junk / empty / footer).", False),
        ("Voyage_Summary: one row per voyage.", False),
    ]
    for t, b in lines:
        s0.append([t]); s0.cell(s0.max_row, 1).font = Font(name="Arial", bold=b, size=11 if b else 10)
    s0.column_dimensions["A"].width = 150
    for row in s0.iter_rows():
        row[0].alignment = Alignment(wrap_text=True, vertical="top")

    # Anomalies
    sa = kb.create_sheet("Anomalies")
    sa.append(["anomaly_id", "voyage", "type", "variant", "severity", "start_ts_utc", "end_ts_utc", "rows_affected",
               "excel_first_row", "excel_last_row", "description", "expected_handling", "extra"])
    for e in sorted(events, key=lambda x: (x["voyage"], x["start_ts"])):
        rows_ = by_ev.get(e["id"], [])
        extra = {k: (iso(v) if hasattr(v, "strftime") else v) for k, v in e.items()
                 if k in ("offset_s", "lon_shift_deg", "missing_points", "valid_range_after_swap",
                          "source_start_ts", "source_end_ts")}
        if e["subtype"] == "gap":
            anc = sorted(by_anchor.get(e["id"], []))
            extra["rows_bordering_gap"] = ",".join(map(str, anc))
        if e["subtype"] == "tsshift":
            extra["note"] = "start/end are TRUE times; rows are written 3600 s later"
        sa.append([e["id"], e["voyage"], e["type"], e["subtype"], e["severity"], iso(e["start_ts"]), iso(e["end_ts"]),
                   len(rows_) if e["subtype"] != "gap" else 0, min(rows_) if rows_ else None, max(rows_) if rows_ else None,
                   e["description"], e["expected"], "; ".join(f"{k}={v}" for k, v in extra.items())])
    style_sheet(sa, [11, 14, 22, 11, 9, 20, 20, 9, 11, 11, 80, 44, 50])

    # Decoys
    sd = kb.create_sheet("Decoys")
    sd.append(["decoy_id", "voyage", "type", "start_ts_utc", "end_ts_utc", "points", "excel_first_row", "excel_last_row",
               "description", "expected_handling"])
    for d in sorted(decoys, key=lambda x: (x["voyage"], x["start_ts"])):
        rows_ = by_dec.get(d["id"], [])
        sd.append([d["id"], d["voyage"], d["type"], iso(d["start_ts"]), iso(d["end_ts"]), d["n_points"],
                   min(rows_) if rows_ else None, max(rows_) if rows_ else None, d["description"], d["expected"]])
    style_sheet(sd, [10, 14, 20, 20, 20, 8, 11, 11, 90, 28])

    # Dirty_Ranges
    sr = kb.create_sheet("Dirty_Ranges")
    sr.append(["voyage", "issue", "excel_first_row", "excel_last_row", "rows", "description"])
    for vid in vids:
        body = [excel_row[id(r)] for r in final if "kind" not in r and r["voy"] == vid and not r.get("late")]
        sr.append([vid, f"timestamp_format:{TS_FMT[vid]}", min(body), max(body), len(body), TS_DESC[TS_FMT[vid]]])
    for g, info in GRP.items():
        er = by_grp.get(g, [])
        if er and not g.startswith("pair:"):
            sr.append([info["voyage"], info["issue"], min(er), max(er), len(er), info["desc"]])
    pairs = sorted((min(v), max(v)) for g, v in by_grp.items() if g.startswith("pair:"))
    for a, b in pairs:
        sr.append(["(mixed)", "adjacent_rows_swapped", a, b, 2, "Two adjacent rows written in reverse time order"])
    style_sheet(sr, [14, 40, 14, 14, 8, 90])

    # Dirty_Rows + Expected_Clean
    sw = kb.create_sheet("Dirty_Rows")
    sw.append(["excel_row", "issue", "raw_timestamp", "raw_latitude", "raw_longitude", "raw_voyage", "expected_action"])
    se = kb.create_sheet("Expected_Clean")
    se.append(["excel_row", "disposition", "expected_ts_utc", "expected_lat", "expected_lon", "expected_voyage",
               "anomaly_id", "decoy_id", "note"])
    counts = defaultdict(int)
    for i, (r, cells) in enumerate(zip(final, cells_all)):
        er = i + 2
        if "kind" in r:
            disp = {"junk": "junk", "empty": "empty", "footer": "footer"}[r["kind"]]
            if r["kind"] != "empty":
                sw.append([er, {"junk": "junk_row", "footer": "footer_row", "empty": "empty_row"}[r["kind"]], *[str(c) if c is not None else None for c in cells[:1]], None, None, None, "ignore row"])
            else:
                sw.append([er, "empty_row", None, None, None, None, "ignore row"])
            counts[disp] += 1
            se.append([er, disp, None, None, None, None, None, None, None])
            continue
        la, lo = round(r["lat"], 6), round(r["lon"], 6)
        disp, note = "keep", None
        if r["dup"]:
            disp = "duplicate_drop"; note = "exact duplicate of an earlier row"
        elif r["miss"] or r["sent"] in ("999", "null_island", "lon999", "lon360", "lat91") or r["miss"]:
            disp = "invalid_coord"
        elif abs(la) > 90 or abs(lo) > 180:
            disp = "invalid_range"; note = "out of range as written; swap candidate (anomaly stage)"
        exp_lat, exp_lon = (None, None) if disp == "invalid_coord" else (la, lo)
        if disp == "invalid_coord":
            note = f"true position was {la}, {lo} (interpolation optional)"
        if r["tsfmt"] != TS_FMT[r["voy"]] or r["tsfmt"] == "epoch":
            sw.append([er, "mixed_timestamp_format", str(cells[0]), str(cells[1]), str(cells[2]), cells[3], f"parse '{r['tsfmt']}' format"])
        if r["miss"]:
            sw.append([er, "missing_coordinate", str(cells[0]), str(cells[1]), str(cells[2]), cells[3],
                       "mark invalid; exclude from trusted data (optional interpolation)"])
        if r["sent"]:
            iss = {"999": "sentinel_value_999", "lat91": "latitude_out_of_range", "null_island": "null_island_0_0",
                   "lon999": "sentinel_value_-999", "lon360": "longitude_out_of_range"}[r["sent"]]
            sw.append([er, iss, str(cells[0]), str(cells[1]), str(cells[2]), cells[3], "mark invalid; exclude from trusted data"])
        if r["vvar"] == "blank":
            sw.append([er, "voyage_blank", str(cells[0]), str(cells[1]), str(cells[2]), None, f"infer {r['voy']} from neighbouring rows"])
        elif r["vvar"]:
            sw.append([er, "voyage_id_variant", str(cells[0]), str(cells[1]), str(cells[2]), cells[3], f"normalise to {r['voy']}"])
        if r["dup"]:
            sw.append([er, "exact_duplicate", str(cells[0]), str(cells[1]), str(cells[2]), cells[3], "remove (keep first occurrence)"])
        counts[disp] += 1
        se.append([er, disp, iso(r["ts"]), exp_lat, exp_lon, r["voy"], r["ev"], r["dec"], note])
    style_sheet(sw, [10, 28, 28, 26, 26, 18, 56])
    style_sheet(se, [10, 16, 20, 14, 14, 14, 11, 10, 60])

    # Voyage summary
    sv = kb.create_sheet("Voyage_Summary")
    sv.append(["voyage", "route", "start_ts_utc", "end_ts_utc", "interval_s", "rows_in_file", "anomalies", "decoys",
               "timestamp_format", "excel_first_row", "excel_last_row"])
    route_by = {r["vid"]: r for r in ROUTES}
    for vid in vids:
        tr = tracks[vid]
        er_all = [excel_row[id(r)] for r in final if "kind" not in r and r["voy"] == vid]
        sv.append([vid, route_by[vid]["name"], iso(tr.ts[0]), iso(tr.ts[-1]), tr.dt, len(er_all),
                   sum(1 for e in events if e["voyage"] == vid), sum(1 for d in decoys if d["voyage"] == vid),
                   TS_FMT[vid], min(er_all), max(er_all)])
    style_sheet(sv, [14, 52, 20, 20, 10, 12, 10, 8, 16, 14, 14])

    key_path = os.path.join(outdir, "answer_key.xlsx")
    kb.save(key_path)
    stats = dict(rows=len(final), data_rows=n_data, events=len(events), decoys=len(decoys),
                 dispositions=dict(counts))
    return raw_path, key_path, stats


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "sample_data"
    print(main(out))
