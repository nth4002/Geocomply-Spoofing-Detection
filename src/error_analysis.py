import pandas as pd

DATA_DIR = "data"
RESULTS_DIR = "results"

# Load train with ground truth
train = pd.read_csv(f"{DATA_DIR}/train.csv")

# Load rule predictions on train
# rules_baseline.py saves test results — re-run on train or load if you saved it
# If you didn't save train rule results, we need to re-run rules on train
import sys
sys.path.insert(0, "src")
from rules_baseline import run_rules

train_with_rules = run_rules(train.copy())

# You need ML predictions on train too — easiest way is load the saved model
from xgboost import XGBClassifier
import json
import numpy as np
from model_train_eval import engineer_features

model = XGBClassifier()
model.load_model("models/xgb_model.json")
THRESHOLD = 0.9724  # your chosen threshold from the run

X_train = engineer_features(train_with_rules.copy())

# Drop non-feature columns
drop_cols = ["event_id","device_id","session_id","timestamp",
             "lat","lon","location_note","ip_country","gps_country",
             "network_type","is_spoof","spoof_flag_rules","spoof_score_rules",
             "rules_fired","rule_teleportation","rule_ip_mismatch",
             "rule_mock_provider","rule_perfect_accuracy","rule_spoof_app"]
feature_cols = [c for c in X_train.columns if c not in drop_cols]

# Ensure feature order matches the model's training order
feature_cols = model.feature_names_in_
X = X_train[feature_cols]

probs = model.predict_proba(X)[:, 1]
train_with_rules["spoof_score_ml"] = probs
train_with_rules["spoof_flag_ml"] = probs >= THRESHOLD

# Hybrid flag
train_with_rules["spoof_flag_hybrid"] = (
    train_with_rules["spoof_flag_rules"] | train_with_rules["spoof_flag_ml"]
)

# --- Extract FP and FN for each system ---
systems = {
    "rules": "spoof_flag_rules",
    "ml": "spoof_flag_ml",
    "hybrid": "spoof_flag_hybrid"
}

for system_name, flag_col in systems.items():
    fp = train_with_rules[
        (train_with_rules[flag_col] == True) &
        (train_with_rules["is_spoof"] == 0)
    ].head(5)

    fn = train_with_rules[
        (train_with_rules[flag_col] == False) &
        (train_with_rules["is_spoof"] == 1)
    ].head(5)

    fp.to_csv(f"{RESULTS_DIR}/fp_{system_name}.csv", index=False)
    fn.to_csv(f"{RESULTS_DIR}/fn_{system_name}.csv", index=False)
    print(f"\n=== {system_name.upper()} ===")
    print(f"FP samples: {len(fp)} saved to results/fp_{system_name}.csv")
    print(f"FN samples: {len(fn)} saved to results/fn_{system_name}.csv")

    print(f"\n-- FP fields (rules_fired, speed, sensor_confidence, ip/gps country) --")
    display_cols = ["event_id","is_spoof","rules_fired","speed_kmh",
                    "sensor_confidence_m","ip_country","gps_country",
                    "mock_location_enabled","known_spoof_app_present",
                    "time_drift_ms","spoof_score_ml"]
    existing = [c for c in display_cols if c in fp.columns]
    print(fp[existing].to_string(index=False))

    print(f"\n-- FN fields --")
    print(fn[existing].to_string(index=False))