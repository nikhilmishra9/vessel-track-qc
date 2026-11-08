# Anomaly & Decoy Types

## Supported Anomaly Types (`type` enum)

| Type | Description | Primary Detector | Default Action |
|---|---|---|---|
| `position_jump` | Single spike or persistent step jump exceeding maximum plausible vessel speed | D01 | Drop points / segment break |
| `frozen_gps` | Unchanging coordinates over extended duration while vessel is expected to be underway | D02 | Drop subsequent repeated points |
| `swapped_coords` | Latitude and longitude values swapped | D03 | Swap back if fits track, else drop |
| `gap` | Significant missing transmission duration | D04 | Annotate segment boundary |
| `noise` | High-frequency scatter or jitter around vessel trajectory | D05 | Drop residual outliers |
| `low_precision` | Truncated coordinate precision causing artificial grid stepping | D06 | Drop block or keep flagged |
| `land_position` | Coordinates located on land beyond coastal buffer | D07 | Drop |
| `replayed_block` | Exact coordinate sequence copied from earlier timestamp | D08 | Drop replayed block |
| `oscillation` | Rapid alternating ping-pong between two coordinate paths | D09 | Drop displaced points |
| `circular_track` | Unnatural geometric circle indicating spoofing/jamming activity | D10 | Drop affected window |
| `timestamp_shift` | Temporal jump or regression (e.g. 1-hour time zone jump) | D11 | Shift timestamps or review |
| `conflicting_duplicate` | Identical timestamps with distinct discordant positions | D12 | Keep consistent point, drop other |
| `plausible_behaviour` | Legitimate maritime behaviour initially flagged by detectors | Decoy / LLM | Keep untouched |
| `unknown` | Ambiguous pattern requiring operator review | LLM | Route to operator review queue |

---

## Maritime Decoys (Legitimate Behaviours)

To prevent false alarms, the following real-world vessel dynamics are recognized:
- **Anchorage Swing:** Circular drift around an anchor chain pivot at low speed (< 0.5 kn).
- **Holding Loop:** Circular or racetrack pattern executed while awaiting port entry or pilot boarding.
- **Fog / Traffic Slowdown:** Gradual speed deceleration under restricted visibility or traffic congestion.
- **Drifting:** Low-speed unpowered drift while awaiting pilot or berth availability.
- **Waypoint Turn:** Sharp course alteration executed along designated maritime channels.
