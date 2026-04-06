import os
from pathlib import Path
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (
    classification_report,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from xgboost import XGBClassifier

try:
    from rules_baseline import run_rules
except ImportError:
    try:
        from src.rules_baseline import run_rules
    except ImportError:
        run_rules = None


SEED = 42
# THRESHOLD = 0.9724
THRESHOLD = 0.9
FEATURE_COLUMNS = [
    "speed_kmh",
    "bearing_change_deg",
    "sensor_confidence_m",
    "altitude_m",
    "satellites_in_view",
    "time_drift_ms",
    "battery_drain_rate",
    "mock_location_enabled",
    "known_spoof_app_present",
    "ip_country_match",
    "session_speed_std",
    "session_accuracy_std",
    "session_satellite_mean",
    "session_timedrift_max",
]
DROP_COLUMNS = [
    "event_id",
    "device_id",
    "session_id",
    "timestamp",
    "lat",
    "lon",
    "location_note",
    "ip_country",
    "gps_country",
    "network_type",
]
MODEL_DIR = Path("models")
RESULTS_DIR = Path("results")
DATA_DIR = Path("data")


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply feature engineering and return a transformed dataframe that still
    contains event_id / labels for downstream joining, but excludes raw dropped
    columns from the model feature set.
    """
    out = df.copy()

    numeric_cols = [
        "speed_kmh",
        "bearing_change_deg",
        "sensor_confidence_m",
        "altitude_m",
        "satellites_in_view",
        "time_drift_ms",
        "battery_drain_rate",
    ]
    for col in numeric_cols:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    out["mock_location_enabled"] = out["mock_location_enabled"].fillna(False).astype(int)
    out["known_spoof_app_present"] = out["known_spoof_app_present"].fillna(False).astype(int)

    ip_country = out["ip_country"].astype(str).str.strip().str.upper()
    gps_country = out["gps_country"].astype(str).str.strip().str.upper()
    out["ip_country_match"] = (ip_country == gps_country).astype(int)

    session_aggs = (
        out.groupby("session_id", dropna=False)
        .agg(
            session_speed_std=("speed_kmh", "std"),
            session_accuracy_std=("sensor_confidence_m", "std"),
            session_satellite_mean=("satellites_in_view", "mean"),
            session_timedrift_max=("time_drift_ms", lambda s: np.nanmax(np.abs(pd.to_numeric(s, errors="coerce")))),
        )
        .reset_index()
    )

    out = out.merge(session_aggs, on="session_id", how="left")

    for col in FEATURE_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    # Fill numeric missing values conservatively with feature medians.
    medians = out[FEATURE_COLUMNS].median(numeric_only=True)
    out[FEATURE_COLUMNS] = out[FEATURE_COLUMNS].fillna(medians)

    drop_candidates = [col for col in DROP_COLUMNS if col in out.columns]
    out = out.drop(columns=drop_candidates)

    return out


def train_model(X_train: pd.DataFrame, y_train: pd.Series) -> XGBClassifier:
    model = XGBClassifier(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.05,
        scale_pos_weight=4,
        random_state=42,
        eval_metric="aucpr",
        use_label_encoder=False,
    )
    model.fit(X_train, y_train)
    return model


def find_threshold(model: XGBClassifier, X_val: pd.DataFrame, y_val: pd.Series) -> float:
    scores = model.predict_proba(X_val)[:, 1]
    precision, recall, thresholds = precision_recall_curve(y_val, scores)

    if len(thresholds) == 0:
        best_threshold = 0.5
    else:
        f1_values = 2 * precision[:-1] * recall[:-1] / np.clip(precision[:-1] + recall[:-1], 1e-12, None)
        best_idx = int(np.nanargmax(f1_values))
        best_threshold = float(thresholds[best_idx])

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(8, 6))
    plt.plot(recall, precision, label="PR curve")
    plt.xlabel("Recall")
    plt.ylabel("Precision")
    plt.title("Precision-Recall Curve")
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    pr_path = RESULTS_DIR / "pr_curve.png"
    plt.savefig(pr_path, dpi=150)
    plt.close()

    y_pred = (scores >= best_threshold).astype(int)
    best_f1 = f1_score(y_val, y_pred, zero_division=0)
    best_precision = precision_score(y_val, y_pred, zero_division=0)
    best_recall = recall_score(y_val, y_pred, zero_division=0)

    print("\n=== Threshold Selection ===")
    print(f"Chosen threshold: {best_threshold:.4f}")
    print(
        "Justification: selected threshold maximizes validation-set F1 on the "
        "precision-recall tradeoff."
    )
    print(f"Validation Precision @ threshold: {best_precision:.4f}")
    print(f"Validation Recall    @ threshold: {best_recall:.4f}")
    print(f"Validation F1        @ threshold: {best_f1:.4f}")
    print(f"Saved PR curve to: {pr_path}")

    return best_threshold


def evaluate_model(model: XGBClassifier, X: pd.DataFrame, y: pd.Series, threshold: float) -> tuple[np.ndarray, np.ndarray]:
    scores = model.predict_proba(X)[:, 1]
    preds = (scores >= threshold).astype(int)

    precision = precision_score(y, preds, zero_division=0)
    recall = recall_score(y, preds, zero_division=0)
    f1 = f1_score(y, preds, zero_division=0)

    print("\n=== ML Model Evaluation ===")
    print(f"Precision: {precision:.4f}")
    print(f"Recall:    {recall:.4f}")
    print(f"F1 Score:  {f1:.4f}")
    print("\nClassification report:")
    print(classification_report(y, preds, digits=4, zero_division=0))

    return scores, preds


def save_feature_importance(model: XGBClassifier, feature_names: list[str]) -> None:
    importances = pd.Series(model.feature_importances_, index=feature_names).sort_values(ascending=False)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    plt.figure(figsize=(10, 6))
    importances.sort_values().plot(kind="barh")
    plt.xlabel("Importance")
    plt.ylabel("Feature")
    plt.title("XGBoost Feature Importance")
    plt.tight_layout()
    out_path = RESULTS_DIR / "feature_importance.png"
    plt.savefig(out_path, dpi=150)
    plt.close()

    print(f"Saved feature importance plot to: {out_path}")


def metric_row(name: str, y_true: pd.Series, y_pred: np.ndarray) -> dict:
    return {
        "system": name,
        "precision": precision_score(y_true, y_pred, zero_division=0),
        "recall": recall_score(y_true, y_pred, zero_division=0),
        "f1": f1_score(y_true, y_pred, zero_division=0),
        "positive_rate": float(np.mean(y_pred)),
    }


def run_ablation(
    val_raw_df: pd.DataFrame,
    val_ml_scores: np.ndarray,
    threshold: float,
    test_df: pd.DataFrame,
) -> None:
    """
    Compare Rules-only, ML-only, and Hybrid on the labeled validation set.
    Also print test-set positive rates using data/test_rules_results.csv when available.
    """
    if "is_spoof" not in val_raw_df.columns:
        print("Skipping ablation: validation labels not available.")
        return

    y_val = pd.to_numeric(val_raw_df["is_spoof"], errors="coerce").fillna(0).astype(int)

    if run_rules is None:
        raise ImportError(
            "Could not import run_rules from rules_baseline.py. "
            "Make sure src/rules_baseline.py exists and is importable."
        )

    val_rules_df = run_rules(val_raw_df.copy())
    val_rules_pred = val_rules_df["spoof_flag_rules"].astype(int).values
    val_ml_pred = (val_ml_scores >= threshold).astype(int)
    val_hybrid_pred = ((val_rules_pred == 1) | (val_ml_scores >= threshold)).astype(int)

    ablation_df = pd.DataFrame(
        [
            metric_row("Rules only", y_val, val_rules_pred),
            metric_row("ML only", y_val, val_ml_pred),
            metric_row("Hybrid", y_val, val_hybrid_pred),
        ]
    )

    print("\n=== Ablation on Validation Set ===")
    print(ablation_df.to_string(index=False, float_format=lambda x: f"{x:.4f}"))

    # Optional test-set summary using precomputed rules output
    test_rules_path = DATA_DIR / "test_rules_results.csv"
    if test_rules_path.exists():
        test_rules_df = pd.read_csv(test_rules_path)

        test_features_df = engineer_features(test_df.copy())
        X_test = test_features_df[FEATURE_COLUMNS]
        test_ml_scores = train_artifacts["model"].predict_proba(X_test)[:, 1]
        test_ml_pred = (test_ml_scores >= threshold).astype(int)

        merged = test_df[["event_id"]].merge(
            test_rules_df[["event_id", "spoof_flag_rules"]],
            on="event_id",
            how="left",
        )
        rules_pred_test = merged["spoof_flag_rules"].fillna(False).astype(int).values
        hybrid_pred_test = ((rules_pred_test == 1) | (test_ml_scores >= threshold)).astype(int)

        summary = pd.DataFrame(
            [
                {
                    "system": "Rules only",
                    "test_positive_rate": float(np.mean(rules_pred_test)),
                },
                {
                    "system": "ML only",
                    "test_positive_rate": float(np.mean(test_ml_pred)),
                },
                {
                    "system": "Hybrid",
                    "test_positive_rate": float(np.mean(hybrid_pred_test)),
                },
            ]
        )
        print("\n=== Test Set Predicted Positive Rate Summary ===")
        print(summary.to_string(index=False, float_format=lambda x: f"{x:.4f}"))


def build_explanation(row: dict) -> str:
    reasons = []
    if float(row.get("speed_kmh", 0)) > 500:
        reasons.append(f"speed of {float(row['speed_kmh']):.1f} km/h is physically impossible")
    ip = str(row.get("ip_country", "")).strip().upper()
    gps = str(row.get("gps_country", "")).strip().upper()
    if ip and gps and ip != gps:
        reasons.append(f"IP country ({row['ip_country']}) does not match GPS country ({row['gps_country']})")
    if bool(row.get("mock_location_enabled")):
        reasons.append("mock location provider is active")
    if bool(row.get("known_spoof_app_present")):
        reasons.append("a known spoofing app is installed")
    if float(row.get("sensor_confidence_m", 99)) < 2.0:
        reasons.append(f"GPS accuracy is suspiciously perfect at {float(row['sensor_confidence_m']):.2f}m")
    if abs(float(row.get("time_drift_ms", 0))) > 1500:
        reasons.append(f"time drift elevated at {float(row['time_drift_ms']):.0f}ms")
    rules = str(row.get("rules_fired", ""))
    if rules and rules != "nan":
        reasons.append(f"triggered rules: {rules}")

    score = float(row.get("spoof_score_ml", 0))
    if not reasons:
        if score >= THRESHOLD:
            return (
                f"No individual rule fired but ML model assigned high suspicion score of {score:.4f}, "
                f"indicating subtle session-level anomalies inconsistent with legitimate device behaviour. "
                f"Confidence: medium."
            )
        return "No strong spoofing indicators detected. Confidence: low."

    confidence = "high" if len(reasons) >= 3 else "medium" if len(reasons) >= 2 else "low"
    return (
        f"This event is flagged because {'; '.join(reasons)}. "
        f"ML suspicion score: {score:.4f}. Confidence: {confidence}."
    )


def main() -> None:
    global train_artifacts

    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    train_path = DATA_DIR / "train.csv"
    test_path = DATA_DIR / "test.csv"

    if not train_path.exists():
        raise FileNotFoundError(f"Missing train file: {train_path}")
    if not test_path.exists():
        raise FileNotFoundError(f"Missing test file: {test_path}")

    print(f"Loading train data from {train_path} ...")
    train_df = pd.read_csv(train_path)
    print(f"Loading test data from {test_path} ...")
    test_df = pd.read_csv(test_path)

    train_idx, val_idx = train_test_split(
        np.arange(len(train_df)),
        test_size=0.2,
        random_state=SEED,
        stratify=train_df["is_spoof"],
    )

    train_raw = train_df.iloc[train_idx].reset_index(drop=True)
    val_raw = train_df.iloc[val_idx].reset_index(drop=True)

    train_feat = engineer_features(train_raw.copy())
    val_feat = engineer_features(val_raw.copy())
    test_feat = engineer_features(test_df.copy())

    X_train = train_feat[FEATURE_COLUMNS]
    y_train = pd.to_numeric(train_feat["is_spoof"], errors="coerce").fillna(0).astype(int)

    X_val = val_feat[FEATURE_COLUMNS]
    y_val = pd.to_numeric(val_feat["is_spoof"], errors="coerce").fillna(0).astype(int)

    X_test = test_feat[FEATURE_COLUMNS]

    print("\nTraining XGBoost model ...")
    model = train_model(X_train, y_train)
    train_artifacts = {"model": model}

    threshold = find_threshold(model, X_val, y_val)
    val_scores, val_preds = evaluate_model(model, X_val, y_val, threshold)

    save_feature_importance(model, FEATURE_COLUMNS)

    run_ablation(val_raw_df=val_raw, val_ml_scores=val_scores, threshold=threshold, test_df=test_df)

    print("\nRunning inference on test set ...")
    test_scores = model.predict_proba(X_test)[:, 1]
    test_preds = (test_scores >= threshold)

    test_results = pd.DataFrame(
        {
            "event_id": test_df["event_id"],
            "spoof_score_ml": test_scores.astype(float),
            "spoof_flag_ml": test_preds.astype(bool),
        }
    )

    test_output_path = DATA_DIR / "test_ml_results.csv"
    test_results.to_csv(test_output_path, index=False)
    print(f"Saved test inference results to: {test_output_path}")

    model_path = MODEL_DIR / "xgb_model.json"
    model.save_model(model_path)
    print(f"Saved trained model to: {model_path}")

    # Load rules results that were already generated by rules_baseline.py
    test_rules_df = pd.read_csv(DATA_DIR / "test_rules_results.csv")

    # Merge ML results with rules results and original test features
    merged = test_df.merge(test_results, on="event_id", how="left")
    merged = merged.merge(
        test_rules_df[["event_id","spoof_flag_rules","spoof_score_rules","rules_fired"]],
        on="event_id", how="left"
    )

    # Hybrid flag: ML OR rules
    merged["spoof_flag_hybrid"] = (
        merged["spoof_flag_ml"] | merged["spoof_flag_rules"].fillna(False)
    )

    results_out = []
    for _, row in merged.iterrows():
        results_out.append({
            "event_id": str(row["event_id"]),
            "spoof_score": round(float(row["spoof_score_ml"]), 4),
            "spoof_flag": bool(row["spoof_flag_hybrid"]),
            "explanation": build_explanation(row.to_dict())
        })

    results_json_path = Path("results.json")
    with open(results_json_path, "w", encoding="utf-8") as f:
        json.dump(results_out, f, indent=2, ensure_ascii=False)

    flagged = sum(1 for r in results_out if r["spoof_flag"])
    total = len(results_out)
    print(f"\n=== results.json Summary ===")
    print(f"Total test events : {total}")
    print(f"Flagged as spoof  : {flagged} ({flagged/total*100:.2f}%)")
    print(f"Clean events      : {total - flagged} ({(total-flagged)/total*100:.2f}%)")
    print(f"Saved to          : {results_json_path}")


# lightweight holder for run_ablation without changing the requested function signature
train_artifacts = {}


if __name__ == "__main__":
    main()
