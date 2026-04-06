import math
import os
import uuid
from collections import Counter

import numpy as np
import pandas as pd
from faker import Faker

SEED = 42
TRAIN_ROWS = 15000
TEST_ROWS = 5000
TRAIN_SPOOF_RATE = 0.20
TEST_SPOOF_RATE = 0.20

fake = Faker()
Faker.seed(SEED)
rng = np.random.default_rng(SEED)

COUNTRY_PROFILES = {
    "VN": {
        "name": "Vietnam",
        "cities": [
            {"name": "Ho Chi Minh City", "lat": 10.7769, "lon": 106.7009, "alt_range": (2, 30), "region": "coastal urban"},
            {"name": "Da Nang", "lat": 16.0544, "lon": 108.2022, "alt_range": (2, 40), "region": "coastal"},
            {"name": "Da Lat", "lat": 11.9404, "lon": 108.4583, "alt_range": (1400, 1650), "region": "highland"},
            {"name": "Hanoi", "lat": 21.0278, "lon": 105.8342, "alt_range": (5, 25), "region": "river delta"},
        ],
        "networks": ["WIFI", "LTE", "5G"],
    },
    "US": {
        "name": "United States",
        "cities": [
            {"name": "San Francisco", "lat": 37.7749, "lon": -122.4194, "alt_range": (5, 60), "region": "bay area"},
            {"name": "Denver", "lat": 39.7392, "lon": -104.9903, "alt_range": (1550, 1700), "region": "mountain"},
            {"name": "Miami", "lat": 25.7617, "lon": -80.1918, "alt_range": (0, 10), "region": "coastal"},
            {"name": "Seattle", "lat": 47.6062, "lon": -122.3321, "alt_range": (0, 110), "region": "coastal"},
        ],
        "networks": ["WIFI", "LTE", "5G"],
    },
    "JP": {
        "name": "Japan",
        "cities": [
            {"name": "Tokyo", "lat": 35.6762, "lon": 139.6503, "alt_range": (5, 60), "region": "metro"},
            {"name": "Sapporo", "lat": 43.0618, "lon": 141.3545, "alt_range": (10, 80), "region": "northern urban"},
            {"name": "Nagano", "lat": 36.6513, "lon": 138.1810, "alt_range": (320, 450), "region": "mountain basin"},
        ],
        "networks": ["WIFI", "LTE", "5G"],
    },
    "SG": {
        "name": "Singapore",
        "cities": [
            {"name": "Singapore", "lat": 1.3521, "lon": 103.8198, "alt_range": (0, 35), "region": "island city"},
        ],
        "networks": ["WIFI", "LTE", "5G"],
    },
    "TH": {
        "name": "Thailand",
        "cities": [
            {"name": "Bangkok", "lat": 13.7563, "lon": 100.5018, "alt_range": (1, 15), "region": "river plain"},
            {"name": "Chiang Mai", "lat": 18.7883, "lon": 98.9853, "alt_range": (280, 340), "region": "northern basin"},
            {"name": "Phuket", "lat": 7.8804, "lon": 98.3923, "alt_range": (2, 40), "region": "coastal island"},
        ],
        "networks": ["WIFI", "LTE", "5G"],
    },
}

SPOOF_TYPES = [
    "teleportation",
    "ip_geo_mismatch",
    "mock_provider",
    "perfect_accuracy",
    "known_spoof_app",
]

LEGIT_MODE_WEIGHTS = {
    "stationary": 0.15,
    "walking": 0.35,
    "driving": 0.50,
}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    lat1_r, lon1_r, lat2_r, lon2_r = map(np.radians, [lat1, lon1, lat2, lon2])
    dlat = lat2_r - lat1_r
    dlon = lon2_r - lon1_r
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1_r) * np.cos(lat2_r) * np.sin(dlon / 2.0) ** 2
    c = 2 * np.arctan2(np.sqrt(a), np.sqrt(1 - a))
    return r * c


def bearing_deg(lat1, lon1, lat2, lon2):
    lat1_r, lat2_r = math.radians(lat1), math.radians(lat2)
    dlon = math.radians(lon2 - lon1)
    y = math.sin(dlon) * math.cos(lat2_r)
    x = math.cos(lat1_r) * math.sin(lat2_r) - math.sin(lat1_r) * math.cos(lat2_r) * math.cos(dlon)
    brng = (math.degrees(math.atan2(y, x)) + 360) % 360
    return brng


def bearing_delta(a, b):
    return abs((b - a + 180) % 360 - 180)


def km_to_lat(delta_km):
    # convert a distance in kms to equivalent change in latitude degrees
    return delta_km / 111.0 # One degree of latitude equals approximately 111kms everywhere on Earth


def km_to_lon(delta_km, lat):
    return delta_km / (111.320 * max(math.cos(math.radians(lat)), 0.2))


def random_uuid():
    return str(uuid.uuid4())


def weighted_choice(weights):
    keys = list(weights.keys())
    probs = np.array(list(weights.values()), dtype=float)
    probs = probs / probs.sum()
    return rng.choice(keys, p=probs)


def choose_country_and_city():
    country = rng.choice(list(COUNTRY_PROFILES.keys()), p=np.array([0.42, 0.20, 0.15, 0.11, 0.12]))
    city = rng.choice(COUNTRY_PROFILES[country]["cities"])
    return country, city


def pick_mismatch_country(exclude_country):
    options = [c for c in COUNTRY_PROFILES.keys() if c != exclude_country]
    return rng.choice(options)


def build_base_session(session_id, device_id, event_count, spoof_type=None):
    gps_country, city = choose_country_and_city()
    ip_country = gps_country
    session_start = pd.Timestamp("2026-01-01") + pd.Timedelta(seconds=int(rng.integers(0, 90 * 24 * 3600)))
    mode = weighted_choice(LEGIT_MODE_WEIGHTS)
    lat = city["lat"] + rng.normal(0, 0.005)
    lon = city["lon"] + rng.normal(0, 0.005)
    alt_low, alt_high = city["alt_range"]
    altitude = rng.uniform(alt_low, alt_high)
    rows = []
    prev_lat = None
    prev_lon = None
    prev_ts = None
    prev_bearing = None

    teleport_idx = None
    teleport_jump_km = None
    if spoof_type == "teleportation" and event_count >= 5:
        # event idx starts from 0 to event count - 1
        teleport_idx = int(rng.integers(2, event_count - 1))
        teleport_jump_km = float(rng.uniform(35, 110))

    perfect_accuracy_value = None
    if spoof_type == "perfect_accuracy":
        perfect_accuracy_value = 0.5

    for i in range(event_count):
        dt_s = int(rng.integers(20, 181)) if i > 0 else 0
        if spoof_type == "teleportation" and i == teleport_idx:
            dt_s = int(rng.integers(180, 421))
        ts = session_start if i == 0 else prev_ts + pd.Timedelta(seconds=dt_s)

        if mode == "stationary":
            speed_target = max(0.0, rng.normal(0.8, 0.8))
            move_km = speed_target * (dt_s / 3600.0) if i > 0 else 0.0
        elif mode == "walking":
            speed_target = float(np.clip(rng.normal(3.8, 1.0), 0.2, 7.0))
            move_km = speed_target * (dt_s / 3600.0) if i > 0 else 0.0
        else:
            speed_target = float(np.clip(rng.normal(52, 14), 10, 95))
            move_km = speed_target * (dt_s / 3600.0) if i > 0 else 0.0

        heading = float(rng.uniform(0, 360)) if prev_bearing is None else (prev_bearing + rng.normal(0, 25)) % 360
        dx = move_km * math.cos(math.radians(heading))
        dy = move_km * math.sin(math.radians(heading))
        lat = lat + km_to_lat(dx)
        lon = lon + km_to_lon(dy, lat)

        if spoof_type == "teleportation" and i == teleport_idx:
            heading = float(rng.uniform(0, 360))
            dx_jump = teleport_jump_km * math.cos(math.radians(heading))
            dy_jump = teleport_jump_km * math.sin(math.radians(heading))
            lat = lat + km_to_lat(dx_jump)
            lon = lon + km_to_lon(dy_jump, lat)

        if i == 0:
            speed_kmh = 0.0
            bearing_change = 0.0
        else:
            distance_km = haversine_km(prev_lat, prev_lon, lat, lon)
            speed_kmh = distance_km / ((ts - prev_ts).total_seconds() / 3600.0)
            current_bearing = bearing_deg(prev_lat, prev_lon, lat, lon)
            bearing_change = 0.0 if prev_bearing is None else bearing_delta(prev_bearing, current_bearing)
            heading = current_bearing

        if spoof_type == "mock_provider":
            sensor_conf = float(np.clip(rng.normal(0.9, 0.2), 0.2, 1.5))
            mock_location_enabled = True
        elif spoof_type == "perfect_accuracy":
            sensor_conf = perfect_accuracy_value
            mock_location_enabled = False
        else:
            sensor_conf = float(np.clip(rng.normal(11, 3), 3, 24))
            mock_location_enabled = False

        if spoof_type == "mock_provider":
            satellites = int(rng.integers(10, 13))
        elif spoof_type == "perfect_accuracy":
            satellites = 11
        else:
            satellites = int(rng.integers(5, 13))

        if spoof_type == "ip_geo_mismatch":
            ip_country = pick_mismatch_country(gps_country)
        else:
            ip_country = gps_country

        if spoof_type in {"mock_provider", "perfect_accuracy", "known_spoof_app"}:
            time_drift = int(np.clip(rng.normal(1100, 550), -500, 2800))
        else:
            time_drift = int(np.clip(rng.normal(0, 110), -220, 220))

        if spoof_type == "known_spoof_app":
            spoof_app = True
            battery_drain = float(np.clip(rng.normal(4.8, 0.9), 2.5, 8.0))
        elif spoof_type in {"mock_provider", "perfect_accuracy"}:
            spoof_app = rng.random() < 0.25
            battery_drain = float(np.clip(rng.normal(3.4, 0.8), 1.8, 6.5))
        else:
            spoof_app = False
            battery_drain = float(np.clip(rng.normal(1.2, 0.5), 0.2, 3.0))

        if spoof_type == "perfect_accuracy":
            altitude_jitter = 0.0
        else:
            altitude_jitter = rng.normal(0, 4.0)
        altitude = float(np.clip(altitude + altitude_jitter, alt_low - 20, alt_high + 20))

        network_pool = COUNTRY_PROFILES[gps_country]["networks"]
        network_type = rng.choice(network_pool, p=[0.35, 0.45, 0.20]) if len(network_pool) == 3 else rng.choice(network_pool)

        row = {
            "event_id": random_uuid(),
            "device_id": device_id,
            "timestamp": ts,
            "lat": round(float(lat), 6),
            "lon": round(float(lon), 6),
            "speed_kmh": round(float(speed_kmh), 2),
            "bearing_change_deg": round(float(bearing_change), 2),
            "sensor_confidence_m": round(float(sensor_conf), 2),
            "altitude_m": round(float(altitude), 2),
            "satellites_in_view": int(satellites),
            "mock_location_enabled": bool(mock_location_enabled),
            "ip_country": ip_country,
            "gps_country": gps_country,
            "network_type": str(network_type),
            "time_drift_ms": int(time_drift),
            "known_spoof_app_present": bool(spoof_app),
            "battery_drain_rate": round(float(battery_drain), 2),
            "session_id": session_id,
            "_city_name": city["name"],
            "_country_name": COUNTRY_PROFILES[gps_country]["name"],
            "_mode": mode,
            "_region": city["region"],
            "_spoof_type": spoof_type or "legit",
        }
        rows.append(row)
        prev_lat, prev_lon, prev_ts = lat, lon, ts
        prev_bearing = heading

    return rows


def compose_location_note(row):
    city = row["_city_name"]
    country_name = row["_country_name"]
    speed = row["speed_kmh"]
    network = row["network_type"]
    spoof_type = row["_spoof_type"]

    if spoof_type == "legit":
        if speed < 1.5:
            motion = "nearly stationary"
        elif speed < 8:
            motion = "normal walking speed"
        else:
            motion = "plausible road travel"
        return (
            f"Device reports {city}, {country_name}; IP resolves to same region, "
            f"{motion}, GNSS count varies normally, network={network}."
        )

    if spoof_type == "teleportation":
        return (
            f"Session jumps into {city}, {country_name} with computed speed {speed:.1f} km/h, "
            f"far beyond realistic ground travel; timing and route continuity break abruptly."
        )
    if spoof_type == "ip_geo_mismatch":
        return (
            f"GPS places device in {city}, {country_name} but IP geolocation disagrees "
            f"({row['ip_country']} vs {row['gps_country']}); movement otherwise looks ordinary."
        )
    if spoof_type == "mock_provider":
        return (
            f"Android mock provider flag is raised near {city}; reported accuracy is unnaturally perfect "
            f"at {row['sensor_confidence_m']:.1f} m with little sensor noise."
        )
    if spoof_type == "perfect_accuracy":
        return (
            f"Location stream around {city} shows constant 0.5 m accuracy across the session, "
            f"an unusually perfect pattern for real GNSS data."
        )
    if spoof_type == "known_spoof_app":
        return (
            f"Device near {city} has a known spoofing app signature present, elevated battery drain, "
            f"and moderate clock skew during the session."
        )
    return f"Device reports {city}, {country_name}."


def strip_internal_columns(df):
    cols = [
        "event_id",
        "device_id",
        "timestamp",
        "lat",
        "lon",
        "speed_kmh",
        "bearing_change_deg",
        "sensor_confidence_m",
        "altitude_m",
        "satellites_in_view",
        "mock_location_enabled",
        "ip_country",
        "gps_country",
        "network_type",
        "time_drift_ms",
        "known_spoof_app_present",
        "battery_drain_rate",
        "session_id",
        "location_note",
    ]
    if "is_spoof" in df.columns:
        cols.append("is_spoof")
    return df[cols]


def make_split(total_rows, spoof_rate, split_name):
    target_spoof_rows = int(round(total_rows * spoof_rate))
    target_legit_rows = total_rows - target_spoof_rows

    session_rows = []
    spoof_counter = Counter()
    device_pool = [fake.bothify(text="dev-########") for _ in range(max(800, total_rows // 8))]

    def choose_len(max_remaining, min_len=8, max_len=35):
        if max_remaining <= max_len:
            return max_remaining
        remaining_after_min = max_remaining - min_len
        if remaining_after_min <= 0:
            return max_remaining
        upper = min(max_len, max_remaining - min_len)
        return int(rng.integers(min_len, upper + 1))

    def add_session(is_spoof, remaining_rows):
        session_id = fake.bothify(text="sess-########")
        device_id = rng.choice(device_pool)
        length = choose_len(remaining_rows)
        spoof_type = rng.choice(SPOOF_TYPES) if is_spoof else None
        rows = build_base_session(session_id, device_id, length, spoof_type=spoof_type)
        for row in rows:
            row["location_note"] = compose_location_note(row)
            row["is_spoof"] = int(is_spoof)
        if is_spoof:
            spoof_counter[str(spoof_type)] += len(rows)
        session_rows.extend(rows)
        return length

    legit_remaining = target_legit_rows
    while legit_remaining > 0:
        legit_remaining -= add_session(False, legit_remaining)

    spoof_remaining = target_spoof_rows
    while spoof_remaining > 0:
        spoof_remaining -= add_session(True, spoof_remaining)

    df = pd.DataFrame(session_rows)
    df = df.sample(frac=1, random_state=SEED).reset_index(drop=True)
    df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.strftime("%Y-%m-%dT%H:%M:%S")

    print(f"\n=== {split_name.upper()} SUMMARY ===")
    print(f"rows={len(df):,}")
    print(f"spoof_rows={int(df['is_spoof'].sum()):,} ({df['is_spoof'].mean():.2%})")
    print(f"sessions={df['session_id'].nunique():,}, devices={df['device_id'].nunique():,}")
    print("spoof mix (row-level counts):", dict(spoof_counter))
    print("speed_kmh legit/spoof means:", round(df.loc[df.is_spoof == 0, 'speed_kmh'].mean(), 2), "/", round(df.loc[df.is_spoof == 1, 'speed_kmh'].mean(), 2))
    print("sensor_confidence_m legit/spoof means:", round(df.loc[df.is_spoof == 0, 'sensor_confidence_m'].mean(), 2), "/", round(df.loc[df.is_spoof == 1, 'sensor_confidence_m'].mean(), 2))
    print("satellites legit/spoof means:", round(df.loc[df.is_spoof == 0, 'satellites_in_view'].mean(), 2), "/", round(df.loc[df.is_spoof == 1, 'satellites_in_view'].mean(), 2))
    print("time_drift_ms legit/spoof means:", round(df.loc[df.is_spoof == 0, 'time_drift_ms'].mean(), 2), "/", round(df.loc[df.is_spoof == 1, 'time_drift_ms'].mean(), 2))
    print("network_type distribution:")
    print(df['network_type'].value_counts(normalize=True).round(3).to_string())

    return df


def main():
    os.makedirs("data", exist_ok=True)

    train_df = make_split(TRAIN_ROWS, TRAIN_SPOOF_RATE, "train")
    test_df_full = make_split(TEST_ROWS, TEST_SPOOF_RATE, "test")

    train_out = strip_internal_columns(train_df)
    test_out = strip_internal_columns(test_df_full.drop(columns=["is_spoof"]))
    test_ground_truth = test_df_full[["event_id", "is_spoof"]]

    train_out.to_csv("data/train.csv", index=False)
    test_out.to_csv("data/test.csv", index=False)
    test_ground_truth.to_csv("data/test_ground_truth.csv", index=False)

    print("\nSaved files:")
    print("- data/train.csv")
    print("- data/test.csv")
    print("- data/test_ground_truth.csv (internal labels; do not use for scoring output)")

    print("\nTrain label prevalence:", f"{train_out['is_spoof'].mean():.2%}")
    print("Test CSV label column present:", "is_spoof" in test_out.columns)


if __name__ == "__main__":
    main()
