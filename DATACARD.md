# DATACARD: Synthetic Android GPS Anti-Spoofing Dataset

This dataset is a synthetic Android location-telemetry dataset built for Part 1 of the GeoComply take-home. It follows the assignment requirement to create labeled train data, unlabeled test data, and an SDK-plausible telemetry schema for GPS spoof detection fileciteturn0file0.

## Files

- `data/train.csv` — 15,000 rows, labeled with `is_spoof`
- `data/test.csv` — 5,000 rows, same schema except no `is_spoof`
- `data/test_ground_truth_internal.csv` — hidden/internal reference labels for evaluation only

## Label prevalence

- Train spoof rate: **20.00%** (3,000 / 15,000)
- Test spoof rate: generated internally at **20.00%**, but labels are omitted from `data/test.csv`

## Schema

| Field | Type | Range / Values | How SDK collects it | Why it helps detect spoofing |
|---|---|---:|---|---|
| `event_id` | string (UUID) | unique UUID | App/backend-generated per event | Stable identifier for joins, audits, and error analysis |
| `device_id` | string | hashed device/session fingerprint | Device fingerprint or SDK-generated persistent ID | Lets the detector reason over repeated behavior from one handset |
| `timestamp` | ISO-8601 string | 2026-01 to 2026-03 in this synthetic set | System clock at event creation | Needed for sequence ordering, speed calculation, and drift analysis |
| `lat` | float | valid WGS84 latitude | Android `Location.getLatitude()` | Core geographic signal; used with time and previous points to find teleportation |
| `lon` | float | valid WGS84 longitude | Android `Location.getLongitude()` | Core geographic signal; used with time and previous points to find teleportation |
| `speed_kmh` | float | roughly 0 to >700 in spoof cases | Derived from consecutive points | Impossible speed is one of the strongest spoof indicators |
| `bearing_change_deg` | float | 0 to 180 | Derived from heading deltas between points | Extreme or inconsistent movement patterns can indicate synthetic routes |
| `sensor_confidence_m` | float | legit ~3–24m, spoof often 0.5–1.5m | Android `Location.getAccuracy()` | Real GNSS accuracy varies; spoofers often report suspiciously perfect accuracy |
| `altitude_m` | float | country/city-dependent, e.g. 0–1650m in this set | Android `Location.getAltitude()` | Flat or impossible altitude profiles can reveal fabricated traces |
| `satellites_in_view` | int | legit ~5–12 | Android `GnssStatus` APIs | Real satellite counts vary naturally; spoofers may emit constant counts |
| `mock_location_enabled` | bool | `true` / `false` | Android mock-provider flag such as `Location.isFromMockProvider()` or equivalent signal | Direct evidence that location may come from a mock provider |
| `ip_country` | categorical string | `VN`, `US`, `JP`, `SG`, `TH` | Reverse IP geolocation from network/IP layer | Country mismatch between IP and GPS is a strong fraud feature |
| `gps_country` | categorical string | `VN`, `US`, `JP`, `SG`, `TH` | Reverse geocode from lat/lon | Enables IP/GPS consistency checks |
| `network_type` | categorical string | `WIFI`, `LTE`, `5G` | Android `ConnectivityManager` or network callbacks | Implausible network context can strengthen other spoof signals |
| `time_drift_ms` | int | legit about ±200ms, suspicious up to ~2800ms | Device clock compared with NTP/backend time | Spoof apps or rooted setups can introduce timing anomalies |
| `known_spoof_app_present` | bool | `true` / `false` | Hash or signature of installed apps compared to a blocklist | Presence of known fake-GPS tools is a direct risk factor |
| `battery_drain_rate` | float | legit about 0.2–3.0, spoof often higher | Battery stats APIs over a recent interval | Spoofing or automation apps can create extra CPU/battery load |
| `session_id` | string | per-session identifier | SDK sessionization of consecutive events | Important for session-level rules like constant accuracy or multi-step jumps |
| `location_note` | short text | natural language sentence | Synthetic note in this dataset; in production could be templated metadata or investigator text | Useful for LLM weak labeling and explanation experiments |
| `is_spoof` | int | `0` or `1` | Synthetic ground-truth label | Target variable for train only; omitted from the public test CSV |

## Spoof taxonomy

The synthetic positives mix **five spoof types**, matching the take-home requirement fileciteturn0file0.

### 1) Teleportation
A session contains a sudden jump between two locations that implies **speed > 600 km/h** using consecutive timestamps.

Example pattern:
- `speed_kmh = 742.6`
- `gps_country = JP`
- `sensor_confidence_m = 9.8`
- `mock_location_enabled = false`

Interpretation: the route continuity is broken even though other fields may look normal.

### 2) IP / Geo mismatch
GPS resolves to one country while the IP resolves to another.

Example pattern:
- `gps_country = VN`
- `ip_country = US`
- `speed_kmh = 4.1`
- `mock_location_enabled = false`

Interpretation: device claims a plausible physical trace, but network geography contradicts it.

### 3) Mock provider
Android indicates the location came from a mock provider, usually paired with extremely low reported accuracy.

Example pattern:
- `mock_location_enabled = true`
- `sensor_confidence_m = 0.7`
- `satellites_in_view = 12`
- `time_drift_ms = 1580`

Interpretation: this is a near-direct platform hint of spoofing.

### 4) Perfect accuracy
The whole session reports a constant **0.5m** accuracy with no jitter.

Example pattern:
- `sensor_confidence_m = 0.5` for every row in the session
- `satellites_in_view = 11` repeatedly
- low/no variance in several GNSS-adjacent fields

Interpretation: real GNSS streams are noisy; perfect stability is suspicious.

### 5) Known spoof app
The installed-app signature matches a known fake-GPS tool.

Example pattern:
- `known_spoof_app_present = true`
- `battery_drain_rate = 5.4`
- `time_drift_ms = 1240`

Interpretation: direct device-risk signal, even when the raw location trace looks superficially plausible.

## Expected distributions

### Legitimate rows

- `sensor_confidence_m`: typically **8–15m** on average, with event-to-event variation; clipped roughly to **3–24m**
- `speed_kmh`: mixed by movement mode
  - stationary: near **0–1 km/h**
  - walking: about **0–7 km/h**
  - driving: about **10–95 km/h**
- `satellites_in_view`: usually **5–12**, varying naturally across events
- `time_drift_ms`: centered near **0 ms**, generally inside **±200 ms**
- `altitude_m`: tied to city/country profile (for example Vietnam sessions may be near sea level in Ho Chi Minh City or above 1400m in Da Lat)
- `ip_country == gps_country` almost always
- `mock_location_enabled = false`
- `known_spoof_app_present = false`
- `battery_drain_rate`: usually **0.2–3.0**

### Spoof rows

- `speed_kmh`: may contain extreme teleportation spikes **>600 km/h**
- `sensor_confidence_m`: often unnaturally low (**0.5–1.5m**) or perfectly constant within a session
- `satellites_in_view`: often more constant than real data, sometimes fixed near **11–12**
- `time_drift_ms`: often shifted upward, commonly **500–2800 ms** in suspicious sessions
- `ip_country != gps_country` for the mismatch subtype
- `mock_location_enabled = true` for the mock-provider subtype
- `known_spoof_app_present = true` for the spoof-app subtype
- `battery_drain_rate`: often elevated, roughly **2.5–8.0**

## Design choices

### Geography
The generator samples sessions from a small set of realistic countries and cities:
- Vietnam (`VN`): Ho Chi Minh City, Da Nang, Da Lat, Hanoi
- United States (`US`): San Francisco, Denver, Miami, Seattle
- Japan (`JP`): Tokyo, Sapporo, Nagano
- Singapore (`SG`): Singapore
- Thailand (`TH`): Bangkok, Chiang Mai, Phuket

Each city has an altitude band and typical regional context so the altitude field is not arbitrary.

### Sessions
Rows are grouped into sessions of roughly **8–35 events**. Sessionization matters because some spoof patterns are only visible across multiple events, for example:
- sudden cross-country jumps
- zero-variance accuracy across the whole session
- stable repeated sensor patterns that do not look like real GNSS drift

### Text notes
`location_note` is intentionally short and natural-language, for example:
- “Device reports Ho Chi Minh City, Vietnam; IP resolves to same region, normal walking speed, GNSS count varies normally, network=LTE.”
- “GPS places device in Hanoi, Vietnam but IP geolocation disagrees (US vs VN); movement otherwise looks ordinary.”

These notes are designed to support weak labeling or LLM explanations in later parts of the assignment.

## Limitations

This is synthetic data, so it is useful for prototyping but not a substitute for production telemetry.

1. **No real IP geolocation backend**  
   `ip_country` is generated directly from country categories, not from actual IP ranges, VPN behavior, carrier NAT, or enterprise proxies.

2. **No real installed-app inventory**  
   `known_spoof_app_present` is a simulated risk flag, not the result of hashing true Android package lists or dealing with package visibility restrictions.

3. **Movement is simplified**  
   Legitimate motion is generated from simple stationary/walking/driving templates. Real users have richer route structure, stop-and-go traffic, tunnels, elevators, and sensor dropouts.

4. **Sensor stack is incomplete**  
   A real SDK could also use accelerometer, gyroscope, barometer, Wi‑Fi/BSSID, cell tower, BLE, emulator/root checks, and OS integrity signals. Those are not modeled here.

5. **Labeling is cleaner than reality**  
   In production, spoof ground truth is often delayed, partial, or noisy. Here every positive is generated from an explicit rule, so labels are unrealistically clean.

6. **Limited network realism**  
   `network_type` is categorical and plausible, but the dataset does not model dead zones, radio transitions, roaming, or packet-level behavior.

7. **Country coverage is narrow**  
   The dataset intentionally focuses on a compact set of countries for readability and reproducibility. Real global telemetry would be much broader and more imbalanced.

## Reproducibility

- Random seed: `SEED = 42`
- Required packages: `pandas`, `numpy`, `faker`
- Run command:

```bash
pip install pandas numpy faker
python generate_data.py
```

The script writes:
- `data/train.csv`
- `data/test.csv`
- `data/test_ground_truth_internal.csv`

and prints a generation summary with row counts, spoof prevalence, and basic feature distributions.
