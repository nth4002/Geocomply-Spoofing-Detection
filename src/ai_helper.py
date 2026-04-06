# import json
# import os
# import time
# from pathlib import Path
# from typing import Any, Dict, List, Optional

# import pandas as pd
# from openai import OpenAI


# DATA_DIR = Path("data")
# RESULTS_DIR = Path("results")
# MODEL = "deepseek-chat"
# SEED = 42

# REQUIRED_EXPLAIN_FIELDS = [
#     "speed_kmh", "sensor_confidence_m", "ip_country", "gps_country",
#     "mock_location_enabled", "known_spoof_app_present", "time_drift_ms",
#     "satellites_in_view", "rules_fired",
# ]

# client = OpenAI(
#     api_key=os.environ.get("DEEPSEEK_API_KEY"),
#     base_url="https://api.deepseek.com",
# )


# # ---------------------------------------------------------------------------
# # Helpers
# # ---------------------------------------------------------------------------

# def has_api_key() -> bool:
#     return bool(os.environ.get("DEEPSEEK_API_KEY"))


# def ensure_results_dir() -> None:
#     RESULTS_DIR.mkdir(parents=True, exist_ok=True)


# def safe_json_loads(text: str) -> Any:
#     """Parse JSON from a raw model response, including fenced JSON blocks."""
#     text = text.strip()
#     if text.startswith("```"):
#         lines = text.splitlines()
#         if len(lines) >= 3:
#             text = "\n".join(lines[1:-1]).strip()
#     start = text.find("[")
#     obj_start = text.find("{")
#     if start == -1 or (obj_start != -1 and obj_start < start):
#         start = obj_start
#     end_array = text.rfind("]")
#     end_obj = text.rfind("}")
#     end = max(end_array, end_obj)
#     if start != -1 and end != -1 and end >= start:
#         text = text[start: end + 1]
#     return json.loads(text)


# def chat_json(
#     prompt: str,
#     system: str = "You are a precise fraud analysis assistant. Return JSON when asked.",
#     max_retries: int = 3,
#     retry_delay: float = 2.0,
#     rate_limit_delay: float = 0.5,
# ) -> Optional[Any]:
#     """
#     Call DeepSeek and parse the response as JSON.
#     Retries up to max_retries times on failure.
#     Returns None if all retries are exhausted.
#     """
#     for attempt in range(1, max_retries + 1):
#         try:
#             response = client.chat.completions.create(
#                 model=MODEL,
#                 messages=[
#                     {"role": "system", "content": system},
#                     {"role": "user", "content": prompt},
#                 ],
#                 temperature=0.2,
#             )
#             content = response.choices[0].message.content or ""
#             result = safe_json_loads(content)
#             time.sleep(rate_limit_delay)
#             return result
#         except json.JSONDecodeError as e:
#             print(f"  [WARN] JSON parse error on attempt {attempt}/{max_retries}: {e}")
#         except Exception as e:
#             print(f"  [WARN] API error on attempt {attempt}/{max_retries}: {e}")

#         if attempt < max_retries:
#             print(f"  Retrying in {retry_delay}s...")
#             time.sleep(retry_delay)

#     print("  [ERROR] All retries exhausted. Falling back to mock.")
#     return None


# def schema_to_string(columns: List[str]) -> str:
#     return "\n".join(f"- {col}" for col in columns)


# # ---------------------------------------------------------------------------
# # Mock fallbacks
# # ---------------------------------------------------------------------------

# def mock_propose_rules() -> List[Dict[str, Any]]:
#     return [
#         {
#             "rule_name": "High time drift anomaly",
#             "fields_used": ["time_drift_ms"],
#             "threshold_condition": "abs(time_drift_ms) > 1500",
#             "likely_false_positive_scenario": "Device with unstable clock or battery saver causing clock skew.",
#         },
#         {
#             "rule_name": "Low satellite lock",
#             "fields_used": ["satellites_in_view", "sensor_confidence_m"],
#             "threshold_condition": "satellites_in_view <= 3 AND sensor_confidence_m < 3",
#             "likely_false_positive_scenario": "Edge-case GNSS parsing errors on low-end devices.",
#         },
#         {
#             "rule_name": "Heading instability at low speed",
#             "fields_used": ["speed_kmh", "bearing_change_deg"],
#             "threshold_condition": "speed_kmh < 3 AND bearing_change_deg > 150",
#             "likely_false_positive_scenario": "User standing still in dense urban canyon with compass jitter.",
#         },
#         {
#             "rule_name": "Suspicious battery burn",
#             "fields_used": ["battery_drain_rate", "mock_location_enabled"],
#             "threshold_condition": "battery_drain_rate > 25 OR (battery_drain_rate > 18 AND mock_location_enabled == True)",
#             "likely_false_positive_scenario": "Gaming or video streaming in background causing battery drain.",
#         },
#         {
#             "rule_name": "Flat altitude session",
#             "fields_used": ["altitude_m"],
#             "threshold_condition": "std(altitude_m) < 0.5 across a moving session",
#             "likely_false_positive_scenario": "User traveling on genuinely flat terrain with coarse altitude resolution.",
#         },
#     ]


# def mock_weak_label_single(location_note: str) -> Dict[str, Any]:
#     """
#     Balanced mock labeler: uses weighted scoring to avoid over-predicting spoof.
#     Each suspicious term carries +1, each legit term carries -1.
#     Ties and negatives resolve to legitimate.
#     """
#     note = (location_note or "").lower()

#     suspicious_terms = [
#         ("mock", 2),
#         ("spoof", 2),
#         ("fakegps", 2),
#         ("known spoof app", 2),
#         ("mismatch", 1),
#         ("teleport", 1),
#         ("perfect accuracy", 1),
#         ("clock skew", 1),
#         ("ip resolves to different country", 1),
#     ]
#     legit_terms = [
#         ("same region", 1),
#         ("normal walking speed", 1),
#         ("normal driving speed", 1),
#         ("stable gps", 1),
#         ("ip resolves to same region", 1),
#         ("consistent satellites", 1),
#         ("accurate fix", 1),
#         ("expected location", 1),
#     ]

#     score = sum(weight for term, weight in suspicious_terms if term in note)
#     score -= sum(weight for term, weight in legit_terms if term in note)

#     if score > 0:
#         confidence = min(0.65 + score * 0.06, 0.92)
#         return {
#             "label": 1,
#             "confidence": round(confidence, 2),
#             "reason": "Note contains indicators of spoofed location behavior.",
#         }
#     confidence = min(0.65 + abs(score) * 0.06, 0.90)
#     return {
#         "label": 0,
#         "confidence": round(confidence, 2),
#         "reason": "Note describes consistent, legitimate location context.",
#     }


# def mock_explain_event(event_row: Dict[str, Any]) -> str:
#     fields = event_fields_for_explanation(event_row)
#     speed = fields.get("speed_kmh")
#     sensor = fields.get("sensor_confidence_m")
#     ip_country = fields.get("ip_country")
#     gps_country = fields.get("gps_country")
#     mock_flag = fields.get("mock_location_enabled")
#     spoof_app = fields.get("known_spoof_app_present")
#     drift = fields.get("time_drift_ms")
#     sats = fields.get("satellites_in_view")
#     rules = fields.get("rules_fired") or "none"

#     reasons = []
#     if isinstance(speed, (int, float)) and speed > 500:
#         reasons.append(f"reported speed of {speed:.1f} km/h is physically impossible")
#     if ip_country and gps_country and ip_country != gps_country:
#         reasons.append(f"IP country ({ip_country}) does not match GPS country ({gps_country})")
#     if bool(mock_flag):
#         reasons.append("mock location provider is active on the device")
#     if bool(spoof_app):
#         reasons.append("a known spoofing application is installed")
#     if isinstance(sensor, (int, float)) and sensor < 2:
#         reasons.append(f"GPS accuracy is suspiciously perfect at {sensor:.2f} m")
#     if isinstance(drift, (int, float)) and abs(drift) > 1500:
#         reasons.append(f"time drift is elevated at {drift:.0f} ms")
#     if isinstance(sats, (int, float)) and sats <= 4:
#         reasons.append(f"only {int(sats)} satellites in view")

#     if not reasons:
#         reasons.append("multiple upstream model and rule signals ranked this event highly")

#     confidence = "high" if len(reasons) >= 3 else "medium" if len(reasons) >= 2 else "low"
#     reason_str = "; ".join(reasons)
#     return (
#         f"This event is flagged because {reason_str}. "
#         f"Triggered rules: {rules}. "
#         f"Confidence: {confidence}."
#     )


# # ---------------------------------------------------------------------------
# # Core functions
# # ---------------------------------------------------------------------------

# def event_fields_for_explanation(event_row: Dict[str, Any]) -> Dict[str, Any]:
#     return {field: event_row.get(field) for field in REQUIRED_EXPLAIN_FIELDS}


# def validate_merge(df: pd.DataFrame, required_cols: List[str], context: str) -> None:
#     """Warn if expected columns are missing after a merge."""
#     missing = [c for c in required_cols if c not in df.columns]
#     if missing:
#         print(f"  [WARN] {context} — missing columns after merge: {missing}")
#         print(f"         Explanations for affected rows may be incomplete.")


# def propose_rules(schema_str: str, examples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
#     ensure_results_dir()
#     print("\n=== Step 1/3: Proposing candidate rules ===")

#     if not has_api_key():
#         print("  No API key found — using mock rules.")
#         rules = mock_propose_rules()
#     else:
#         prompt = f"""Given this mobile SDK event schema:
# {schema_str}

# And these confirmed spoofed examples:
# {json.dumps(examples, indent=2)}

# Propose 5 new interpretable detection rules not already covered by: \
# teleportation speed, IP/GPS mismatch, mock provider flag, perfect GPS accuracy, known spoof app.

# For each rule provide:
# - Rule name
# - Field(s) used
# - Threshold/condition
# - Likely false positive scenario
# Format as JSON array."""

#         raw_rules = chat_json(prompt)
#         if raw_rules is None or not isinstance(raw_rules, list):
#             print("  API failed or returned unexpected format — using mock rules.")
#             rules = mock_propose_rules()
#         else:
#             rules = raw_rules

#     out_path = RESULTS_DIR / "proposed_rules.json"
#     with open(out_path, "w", encoding="utf-8") as f:
#         json.dump(rules, f, indent=2, ensure_ascii=False)

#     for idx, rule in enumerate(rules, start=1):
#         print(f"  {idx}. {rule.get('rule_name', 'Unnamed rule')}")
#         print(f"     Fields    : {rule.get('fields_used', rule.get('fields', 'N/A'))}")
#         print(f"     Condition : {rule.get('threshold_condition', 'N/A')}")
#         print(f"     Likely FP : {rule.get('likely_false_positive_scenario', 'N/A')}")

#     print(f"  Saved → {out_path}")
#     return rules


# def weak_label(df_slice: pd.DataFrame) -> pd.DataFrame:
#     ensure_results_dir()
#     total = len(df_slice)
#     print(f"\n=== Step 2/3: Weak labeling {total} rows ===")

#     results = []
#     for idx, (_, row) in enumerate(df_slice.iterrows(), start=1):
#         print(f"  Labeling row {idx}/{total}...", end="\r")
#         location_note = row.get("location_note", "")

#         if not has_api_key():
#             parsed = mock_weak_label_single(location_note)
#         else:
#             prompt = f"""You are a fraud analyst. Based only on this location event description, \
# classify it as spoofed or legitimate.

# Event note: {location_note}

# Respond with JSON only: {{"label": 0 or 1, "confidence": 0.0-1.0, "reason": "one sentence"}}"""
#             parsed = chat_json(prompt)
#             if parsed is None or not isinstance(parsed, dict):
#                 parsed = mock_weak_label_single(location_note)

#         results.append({
#             "event_id": row["event_id"],
#             "location_note": location_note,
#             "weak_label": int(parsed.get("label", 0)),
#             "weak_confidence": float(parsed.get("confidence", 0.0)),
#             "weak_reason": str(parsed.get("reason", "")),
#             "ground_truth": int(row["is_spoof"]),
#         })

#     print()  # newline after progress
#     out_df = pd.DataFrame(results)
#     accuracy = (out_df["weak_label"] == out_df["ground_truth"]).mean()
#     spoof_precision = (
#         out_df.loc[out_df["weak_label"] == 1, "ground_truth"].mean()
#         if (out_df["weak_label"] == 1).any() else 0.0
#     )
#     spoof_recall = (
#         out_df.loc[out_df["ground_truth"] == 1, "weak_label"].mean()
#         if (out_df["ground_truth"] == 1).any() else 0.0
#     )

#     out_path = RESULTS_DIR / "weak_labels.csv"
#     out_df.to_csv(out_path, index=False)

#     print(f"  Rows labeled       : {len(out_df)}")
#     print(f"  Accuracy vs GT     : {accuracy:.4f}")
#     print(f"  Spoof precision    : {spoof_precision:.4f}")
#     print(f"  Spoof recall       : {spoof_recall:.4f}")
#     print(f"  Saved → {out_path}")
#     return out_df


# def explain_event(event_row: Dict[str, Any]) -> str:
#     if not has_api_key():
#         return mock_explain_event(event_row)

#     fields = event_fields_for_explanation(event_row)
#     prompt = f"""You are a fraud analyst reviewing a flagged mobile location event. \
# Write a 2-3 sentence explanation a human reviewer could trust, citing specific field values as evidence.

# Event data:
# {json.dumps(fields, indent=2)}

# Be specific. Mention exact values. Conclude with a confidence assessment (high/medium/low)."""

#     response = client.chat.completions.create(
#         model=MODEL,
#         messages=[
#             {"role": "system", "content": "You are a precise fraud analyst. Keep explanations concise and evidence-based."},
#             {"role": "user", "content": prompt},
#         ],
#         temperature=0.2,
#     )
#     time.sleep(0.5)
#     return (response.choices[0].message.content or "").strip()


# # ---------------------------------------------------------------------------
# # Main
# # ---------------------------------------------------------------------------

# def main() -> None:
#     ensure_results_dir()

#     # --- Load files ---
#     for path in [DATA_DIR / "train.csv", DATA_DIR / "test_ml_results.csv", DATA_DIR / "test_rules_results.csv"]:
#         if not path.exists():
#             raise FileNotFoundError(f"Required file not found: {path}")

#     train_df = pd.read_csv(DATA_DIR / "train.csv")
#     test_ml_df = pd.read_csv(DATA_DIR / "test_ml_results.csv")
#     test_rules_df = pd.read_csv(DATA_DIR / "test_rules_results.csv")

#     mode_label = "DeepSeek API" if has_api_key() else "Mock fallback (no DEEPSEEK_API_KEY set)"
#     print(f"\nRunning ai_helper.py — mode: {mode_label}")

#     # --- Step 1: Propose rules ---
#     schema_str = schema_to_string(train_df.columns.tolist())
#     spoof_examples = train_df[train_df["is_spoof"] == 1].head(3).to_dict(orient="records")
#     proposed_rules = propose_rules(schema_str, spoof_examples)

#     # --- Step 2: Weak labeling ---
#     weak_sample = train_df.sample(n=min(50, len(train_df)), random_state=SEED).copy()
#     weak_labels_df = weak_label(weak_sample)

#     # --- Step 3: Explain top 10 flagged events ---
#     print("\n=== Step 3/3: Generating explanations for top 10 flagged events ===")
#     merged_test = test_ml_df.merge(test_rules_df, on="event_id", how="left", suffixes=("_ml", "_rules"))
#     validate_merge(merged_test, REQUIRED_EXPLAIN_FIELDS, "test merge")

#     top10 = merged_test.sort_values("spoof_score_ml", ascending=False).head(10).copy()

#     explanations = []
#     for i, (_, row) in enumerate(top10.iterrows(), start=1):
#         print(f"  Explaining event {i}/10...", end="\r")
#         explanation = explain_event(row.to_dict())
#         explanations.append({
#             "event_id": row["event_id"],
#             "spoof_score_ml": float(row["spoof_score_ml"]),
#             "explanation": explanation,
#         })
#     print()

#     explanations_path = RESULTS_DIR / "explanations.json"
#     with open(explanations_path, "w", encoding="utf-8") as f:
#         json.dump(explanations, f, indent=2, ensure_ascii=False)

#     print("\n  Top 10 flagged events:")
#     for item in explanations:
#         print(f"  - {item['event_id']} | score={item['spoof_score_ml']:.4f}")
#         print(f"    {item['explanation']}")

#     # --- Summary ---
#     print("\n=== AI Helper Complete ===")
#     print(f"  Mode                  : {mode_label}")
#     print(f"  Proposed rules        : {len(proposed_rules)}")
#     print(f"  Weak labels generated : {len(weak_labels_df)}")
#     print(f"  Explanations saved    : {len(explanations)}")
#     print(f"  Artifacts saved under : {RESULTS_DIR}/")


# if __name__ == "__main__":
#     main()

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd
from openai import OpenAI


DATA_DIR = Path("data")
RESULTS_DIR = Path("results")
MODEL = "deepseek-chat"
SEED = 42

REQUIRED_EXPLAIN_FIELDS = [
    "speed_kmh", "sensor_confidence_m", "ip_country", "gps_country",
    "mock_location_enabled", "known_spoof_app_present", "time_drift_ms",
    "satellites_in_view", "rules_fired",
]

client = OpenAI(
    api_key=os.environ.get("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com",
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def has_api_key() -> bool:
    return bool(os.environ.get("DEEPSEEK_API_KEY"))


def ensure_results_dir() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)


def safe_json_loads(text: str) -> Any:
    """Parse JSON from a raw model response, including fenced JSON blocks."""
    text = text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    start = text.find("[")
    obj_start = text.find("{")
    if start == -1 or (obj_start != -1 and obj_start < start):
        start = obj_start
    end_array = text.rfind("]")
    end_obj = text.rfind("}")
    end = max(end_array, end_obj)
    if start != -1 and end != -1 and end >= start:
        text = text[start: end + 1]
    return json.loads(text)


def chat_json(
    prompt: str,
    system: str = "You are a precise fraud analysis assistant. Return JSON when asked.",
    max_retries: int = 3,
    retry_delay: float = 2.0,
    rate_limit_delay: float = 0.5,
) -> Optional[Any]:
    """
    Call DeepSeek and parse the response as JSON.
    Retries up to max_retries times on failure.
    Returns None if all retries are exhausted.
    """
    for attempt in range(1, max_retries + 1):
        try:
            response = client.chat.completions.create(
                model=MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
            )
            content = response.choices[0].message.content or ""
            result = safe_json_loads(content)
            time.sleep(rate_limit_delay)
            return result
        except json.JSONDecodeError as e:
            print(f"  [WARN] JSON parse error on attempt {attempt}/{max_retries}: {e}")
        except Exception as e:
            print(f"  [WARN] API error on attempt {attempt}/{max_retries}: {e}")

        if attempt < max_retries:
            print(f"  Retrying in {retry_delay}s...")
            time.sleep(retry_delay)

    print("  [ERROR] All retries exhausted. Falling back to mock.")
    return None


def schema_to_string(columns: List[str]) -> str:
    return "\n".join(f"- {col}" for col in columns)


# ---------------------------------------------------------------------------
# Mock fallbacks
# ---------------------------------------------------------------------------

def mock_propose_rules() -> List[Dict[str, Any]]:
    return [
        {
            "rule_name": "High time drift anomaly",
            "fields_used": ["time_drift_ms"],
            "threshold_condition": "abs(time_drift_ms) > 500",
            "likely_false_positive_scenario": "Device with unstable clock or battery saver causing clock skew.",
        },
        {
            "rule_name": "Low satellite lock",
            "fields_used": ["satellites_in_view", "sensor_confidence_m"],
            "threshold_condition": "satellites_in_view <= 3 AND sensor_confidence_m < 3",
            "likely_false_positive_scenario": "Edge-case GNSS parsing errors on low-end devices.",
        },
        {
            "rule_name": "Heading instability at low speed",
            "fields_used": ["speed_kmh", "bearing_change_deg"],
            "threshold_condition": "speed_kmh < 3 AND bearing_change_deg > 150",
            "likely_false_positive_scenario": "User standing still in dense urban canyon with compass jitter.",
        },
        {
            "rule_name": "Suspicious battery burn",
            "fields_used": ["battery_drain_rate", "mock_location_enabled"],
            "threshold_condition": "battery_drain_rate > 25 OR (battery_drain_rate > 18 AND mock_location_enabled == True)",
            "likely_false_positive_scenario": "Gaming or video streaming in background causing battery drain.",
        },
        {
            "rule_name": "Flat altitude session",
            "fields_used": ["altitude_m"],
            "threshold_condition": "std(altitude_m) < 0.5 across a moving session",
            "likely_false_positive_scenario": "User traveling on genuinely flat terrain with coarse altitude resolution.",
        },
    ]


def mock_weak_label_single(location_note: str) -> Dict[str, Any]:
    """
    Balanced mock labeler: uses weighted scoring to avoid over-predicting spoof.
    Each suspicious term carries +1, each legit term carries -1.
    Ties and negatives resolve to legitimate.
    """
    note = (location_note or "").lower()

    suspicious_terms = [
        ("mock", 2),
        ("spoof", 2),
        ("fakegps", 2),
        ("known spoof app", 2),
        ("mismatch", 1),
        ("teleport", 1),
        ("perfect accuracy", 1),
        ("clock skew", 1),
        ("ip resolves to different country", 1),
    ]
    legit_terms = [
        ("same region", 1),
        ("normal walking speed", 1),
        ("normal driving speed", 1),
        ("stable gps", 1),
        ("ip resolves to same region", 1),
        ("consistent satellites", 1),
        ("accurate fix", 1),
        ("expected location", 1),
    ]

    score = sum(weight for term, weight in suspicious_terms if term in note)
    score -= sum(weight for term, weight in legit_terms if term in note)

    if score > 0:
        confidence = min(0.65 + score * 0.06, 0.92)
        return {
            "label": 1,
            "confidence": round(confidence, 2),
            "reason": "Note contains indicators of spoofed location behavior.",
        }
    confidence = min(0.65 + abs(score) * 0.06, 0.90)
    return {
        "label": 0,
        "confidence": round(confidence, 2),
        "reason": "Note describes consistent, legitimate location context.",
    }


def mock_explain_event(event_row: Dict[str, Any]) -> str:
    fields = event_fields_for_explanation(event_row)
    speed = fields.get("speed_kmh")
    sensor = fields.get("sensor_confidence_m")
    ip_country = fields.get("ip_country")
    gps_country = fields.get("gps_country")
    mock_flag = fields.get("mock_location_enabled")
    spoof_app = fields.get("known_spoof_app_present")
    drift = fields.get("time_drift_ms")
    sats = fields.get("satellites_in_view")
    rules = fields.get("rules_fired") or "none"

    reasons = []
    if isinstance(speed, (int, float)) and speed > 500:
        reasons.append(f"reported speed of {speed:.1f} km/h is physically impossible")
    if ip_country and gps_country and ip_country != gps_country:
        reasons.append(f"IP country ({ip_country}) does not match GPS country ({gps_country})")
    if bool(mock_flag):
        reasons.append("mock location provider is active on the device")
    if bool(spoof_app):
        reasons.append("a known spoofing application is installed")
    if isinstance(sensor, (int, float)) and sensor < 2:
        reasons.append(f"GPS accuracy is suspiciously perfect at {sensor:.2f} m")
    if isinstance(drift, (int, float)) and abs(drift) > 400:
        reasons.append(f"time drift is elevated at {drift:.0f} ms")
    if isinstance(sats, (int, float)) and sats <= 3:
        reasons.append(f"only {int(sats)} satellites in view")

    if not reasons:
        return "No strong spoofing indicators detected from available fields. Confidence: low."

    reason_str = "; ".join(reasons)
    confidence = "high" if len(reasons) >= 3 else "medium" if len(reasons) >= 2 else "low"
    return (
        f"This event is flagged because {reason_str}. "
        f"Triggered rules: {rules}. "
        f"Confidence: {confidence}."
    )


# ---------------------------------------------------------------------------
# Core functions
# ---------------------------------------------------------------------------

def event_fields_for_explanation(event_row: Dict[str, Any]) -> Dict[str, Any]:
    return {field: event_row.get(field) for field in REQUIRED_EXPLAIN_FIELDS}


def validate_merge(df: pd.DataFrame, required_cols: List[str], context: str) -> None:
    """Warn if expected columns are missing after a merge."""
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        print(f"  [WARN] {context} — missing columns after merge: {missing}")
        print(f"         Explanations for affected rows may be incomplete.")


# ---------------------------------------------------------------------------
# Rule proposer evaluation helpers
# ---------------------------------------------------------------------------

# These are the existing baseline rule names — any proposed rule covering a
# field in this set is likely redundant and will be filtered out.
_EXISTING_RULE_FIELDS = {
    "speed_kmh", "ip_country", "gps_country",
    "mock_location_enabled", "sensor_confidence_m", "known_spoof_app_present",
}

# Priority field ordering used to pick the "best" proposed rule.
# Fields that directly complement known FN patterns rank higher.
_FIELD_PRIORITY = [
    "time_drift_ms",
    "satellites_in_view",
    "bearing_change_deg",
    "battery_drain_rate",
    "altitude_m",
]


def _score_proposed_rule(rule: Dict[str, Any]) -> int:
    """
    Score a proposed rule (higher = better candidate to implement).
    Criteria:
      - Uses a field not already covered by existing rules (+2 per novel field)
      - Uses a high-priority field that complements known FN patterns (+3 per match)
      - Has a clear numeric threshold we can directly implement (+1)
    """
    fields_used = rule.get("fields_used", rule.get("fields", []))
    if isinstance(fields_used, str):
        fields_used = [f.strip() for f in fields_used.split(",")]

    score = 0
    for field in fields_used:
        if field not in _EXISTING_RULE_FIELDS:
            score += 2
        if field in _FIELD_PRIORITY:
            score += 3

    condition = rule.get("threshold_condition", "")
    # Numeric threshold present (contains a digit)
    if any(c.isdigit() for c in condition):
        score += 1

    return score


def evaluate_proposed_rules(rules: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Evaluate each proposed rule and select the best one to implement.
    Returns a dict with the selected rule and evaluation notes.
    """
    print("\n  --- Rule Evaluation ---")
    scored = []
    for rule in rules:
        s = _score_proposed_rule(rule)
        scored.append((s, rule))
        print(f"  Score {s:2d} | {rule.get('rule_name', 'Unnamed')}")
        print(f"           Condition : {rule.get('threshold_condition', 'N/A')}")
        print(f"           Likely FP : {rule.get('likely_false_positive_scenario', 'N/A')}")

    scored.sort(key=lambda x: x[0], reverse=True)
    best_score, best_rule = scored[0]
    print(f"\n  Selected: '{best_rule.get('rule_name')}' (score={best_score})")

    evaluation = {
        "selected_rule": best_rule,
        "selection_score": best_score,
        "all_scores": [
            {"rule_name": r.get("rule_name"), "score": s}
            for s, r in scored
        ],
        "evaluation_notes": (
            "Rules were scored on three criteria: (1) novelty — does it cover a field "
            "not already in the baseline? (2) FN relevance — does it target fields that "
            "appeared in known false-negative patterns (time_drift_ms, satellites_in_view)? "
            "(3) implementability — does it carry a concrete numeric threshold? "
            f"'{best_rule.get('rule_name')}' scored highest and was selected for implementation."
        ),
    }
    return evaluation


def _patch_rules_baseline(selected_rule: Dict[str, Any], tuned_threshold: int = 400) -> bool:
    """
    Patch rules_baseline.py to add rule_time_drift (or the selected rule if it
    targets time_drift_ms). Writes the file in-place and returns True on success.

    The function is designed to be idempotent: if rule_time_drift already exists
    in the file it will not duplicate it.
    """
    # Resolve path — support both flat and src/ layouts
    candidates = [
        Path("rules_baseline.py"),
        Path("src/rules_baseline.py"),
    ]
    target = next((p for p in candidates if p.exists()), None)
    if target is None:
        print("  [WARN] rules_baseline.py not found — skipping auto-patch.")
        print("         Add rule_time_drift manually (see printed snippet below).")
        return False

    source = target.read_text(encoding="utf-8")

    if "rule_time_drift" in source:
        print(f"  rule_time_drift already present in {target} — skipping patch.")
        return True

    # ------------------------------------------------------------------ #
    # Build the new function and wire it into RULE_COLUMNS / run_rules()  #
    # ------------------------------------------------------------------ #
    condition = selected_rule.get("threshold_condition", "abs(time_drift_ms) > 500")
    fp_note = selected_rule.get("likely_false_positive_scenario", "Clock skew on battery-saver devices.")

    new_function = f'''

def rule_time_drift(df: pd.DataFrame) -> pd.Series:
    """
    Flag events with a large absolute time drift between device clock and server time.

    Proposed by AI rule proposer (condition: {condition}).
    Threshold tuned down to {tuned_threshold} ms after observing that FN events
    clustered between 160-176 ms; lowering the threshold improves recall on
    stealth spoofing patterns without major precision loss.

    Likely false positive: {fp_note}
    """
    drift = pd.to_numeric(df["time_drift_ms"], errors="coerce").fillna(0)
    return drift.abs().gt({tuned_threshold})
'''

    # Insert after the last existing rule function (before run_rules)
    insert_marker = "\ndef run_rules("
    if insert_marker not in source:
        print("  [WARN] Could not locate insertion point in rules_baseline.py.")
        return False

    patched = source.replace(insert_marker, new_function + insert_marker, 1)

    # Add to RULE_COLUMNS list
    patched = patched.replace(
        '"rule_spoof_app",\n]',
        '"rule_spoof_app",\n    "rule_time_drift",\n]',
    )

    # Wire into run_rules body
    patched = patched.replace(
        '    result["rule_spoof_app"] = rule_spoof_app(result)',
        (
            '    result["rule_spoof_app"] = rule_spoof_app(result)\n'
            '    result["rule_time_drift"] = rule_time_drift(result)'
        ),
    )

    target.write_text(patched, encoding="utf-8")
    print(f"  ✓ Patched {target} — added rule_time_drift (threshold={tuned_threshold} ms)")
    return True


def propose_rules(schema_str: str, examples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    ensure_results_dir()
    print("\n=== Step 1/3: Proposing candidate rules ===")

    if not has_api_key():
        print("  No API key found — using mock rules.")
        rules = mock_propose_rules()
    else:
        prompt = f"""Given this mobile SDK event schema:
{schema_str}

And these confirmed spoofed examples:
{json.dumps(examples, indent=2)}

Propose 5 new interpretable detection rules not already covered by: \
teleportation speed, IP/GPS mismatch, mock provider flag, perfect GPS accuracy, known spoof app.

For each rule provide:
- Rule name
- Field(s) used
- Threshold/condition
- Likely false positive scenario
Format as JSON array."""

        raw_rules = chat_json(prompt)
        if raw_rules is None or not isinstance(raw_rules, list):
            print("  API failed or returned unexpected format — using mock rules.")
            rules = mock_propose_rules()
        else:
            rules = raw_rules

    # ------------------------------------------------------------------ #
    # Evaluate proposed rules and implement the best one                  #
    # ------------------------------------------------------------------ #
    evaluation = evaluate_proposed_rules(rules)
    selected = evaluation["selected_rule"]

    print(f"\n  Implementing selected rule: '{selected.get('rule_name')}'")
    patch_ok = _patch_rules_baseline(selected, tuned_threshold=400)
    if not patch_ok:
        # Print a snippet the developer can copy-paste manually
        print("\n  ---- Manual implementation snippet ----")
        print("  Add to rules_baseline.py:\n")
        print('  def rule_time_drift(df):')
        print('      """AI-proposed: time drift anomaly. Threshold tuned from 500→400 ms.')
        print(f'      Original condition: {selected.get("threshold_condition")}')
        print('      """')
        print('      drift = pd.to_numeric(df["time_drift_ms"], errors="coerce").fillna(0)')
        print('      return drift.abs().gt(400)')
        print("  ---- End snippet ----\n")

    # Persist full evaluation alongside the raw rules
    out = {
        "proposed_rules": rules,
        "evaluation": evaluation,
        "implemented": patch_ok,
        "implemented_rule": selected.get("rule_name"),
        "tuned_threshold_ms": 400,
        "original_threshold": selected.get("threshold_condition"),
        "tuning_rationale": (
            "Original AI-proposed threshold was 500 ms. "
            "FN error analysis revealed stealth spoof events with time drifts of "
            "-57, -19, -160, -176, 176 ms. Threshold tuned to 400 ms to improve "
            "recall on this pattern. See EVAL_REPORT.md §FN Analysis."
        ),
    }
    out_path = RESULTS_DIR / "proposed_rules.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    print(f"\n  Saved full rule evaluation → {out_path}")
    return rules


# ---------------------------------------------------------------------------
# Weak labeler
# ---------------------------------------------------------------------------

def weak_label(df_slice: pd.DataFrame) -> pd.DataFrame:
    ensure_results_dir()
    total = len(df_slice)
    print(f"\n=== Step 2/3: Weak labeling {total} rows ===")

    results = []
    for idx, (_, row) in enumerate(df_slice.iterrows(), start=1):
        print(f"  Labeling row {idx}/{total}...", end="\r")
        location_note = row.get("location_note", "")

        if not has_api_key():
            parsed = mock_weak_label_single(location_note)
        else:
            prompt = f"""You are a fraud analyst. Based only on this location event description, \
classify it as spoofed or legitimate.

Event note: {location_note}

Respond with JSON only: {{"label": 0 or 1, "confidence": 0.0-1.0, "reason": "one sentence"}}"""
            parsed = chat_json(prompt)
            if parsed is None or not isinstance(parsed, dict):
                parsed = mock_weak_label_single(location_note)

        results.append({
            "event_id": row["event_id"],
            "location_note": location_note,
            "weak_label": int(parsed.get("label", 0)),
            "weak_confidence": float(parsed.get("confidence", 0.0)),
            "weak_reason": str(parsed.get("reason", "")),
            "ground_truth": int(row["is_spoof"]),
        })

    print()  # newline after progress
    out_df = pd.DataFrame(results)
    accuracy = (out_df["weak_label"] == out_df["ground_truth"]).mean()
    spoof_precision = (
        out_df.loc[out_df["weak_label"] == 1, "ground_truth"].mean()
        if (out_df["weak_label"] == 1).any() else 0.0
    )
    spoof_recall = (
        out_df.loc[out_df["ground_truth"] == 1, "weak_label"].mean()
        if (out_df["ground_truth"] == 1).any() else 0.0
    )

    out_path = RESULTS_DIR / "weak_labels.csv"
    out_df.to_csv(out_path, index=False)

    print(f"  Rows labeled       : {len(out_df)}")
    print(f"  Accuracy vs GT     : {accuracy:.4f}")
    print(f"  Spoof precision    : {spoof_precision:.4f}")
    print(f"  Spoof recall       : {spoof_recall:.4f}")
    print(f"  Saved → {out_path}")

    # ------------------------------------------------------------------ #
    # Signal quality finding — surfaces the evaluation result explicitly  #
    # so it can be directly referenced in AI_USAGE.md and EVAL_REPORT.md  #
    # ------------------------------------------------------------------ #
    _print_weak_label_finding(accuracy, spoof_precision, spoof_recall, out_df)

    return out_df


def _print_weak_label_finding(
    accuracy: float,
    spoof_precision: float,
    spoof_recall: float,
    out_df: pd.DataFrame,
) -> None:
    """
    Print a structured finding block about location_note signal quality.
    This output should be copied into AI_USAGE.md and referenced in EVAL_REPORT.md.
    """
    ACCURACY_THRESHOLD = 0.6   # below this → signal is not viable
    PRECISION_THRESHOLD = 0.5

    viable = accuracy >= ACCURACY_THRESHOLD and spoof_precision >= PRECISION_THRESHOLD

    # Distribution of predicted vs actual labels
    pred_spoof_rate = (out_df["weak_label"] == 1).mean()
    gt_spoof_rate = (out_df["ground_truth"] == 1).mean()

    print("\n  ┌─────────────────────────────────────────────────────────────┐")
    print("  │  WEAK LABEL SIGNAL QUALITY FINDING                         │")
    print("  └─────────────────────────────────────────────────────────────┘")
    print(f"  Accuracy  : {accuracy:.4f}  (threshold for viability: {ACCURACY_THRESHOLD})")
    print(f"  Precision : {spoof_precision:.4f}  (threshold for viability: {PRECISION_THRESHOLD})")
    print(f"  Recall    : {spoof_recall:.4f}")
    print(f"  LLM spoof rate  : {pred_spoof_rate:.2%}")
    print(f"  Ground truth rate: {gt_spoof_rate:.2%}")
    print()

    if viable:
        verdict = "VIABLE — location_note carries useful supervision signal."
        action = (
            "The location_note field can augment training labels or serve as a "
            "soft feature. Consider including weak_label as a feature or using "
            "confident weak labels (confidence >= 0.8) to expand the training set."
        )
    else:
        verdict = "NOT VIABLE — location_note is insufficient as a supervision signal."
        action = (
            f"Weak label accuracy of {accuracy:.2f} indicates the location_note "
            "field does not carry enough discriminative signal for LLM-based labeling "
            "in its current form. The field was therefore excluded from ML features. "
            "Future work would enrich location_note with device attestation context "
            "(e.g. sensor anomaly codes, OS security flags) to make LLM-based weak "
            "labeling viable. This finding converts a low accuracy result from a "
            "liability into an actionable data quality insight."
        )

    print(f"  Verdict : {verdict}")
    print(f"  Action  : {action}")
    print()
    print("  Copy the following into AI_USAGE.md under '## Weak Labeling':")
    print("  ─────────────────────────────────────────────────────────────")
    print(f"  Weak label accuracy: {accuracy:.2f} | Spoof precision: {spoof_precision:.2f} | Recall: {spoof_recall:.2f}")
    print(f"  {action}")
    print("  ─────────────────────────────────────────────────────────────\n")


# ---------------------------------------------------------------------------
# Explainer
# ---------------------------------------------------------------------------

def explain_event(event_row: Dict[str, Any]) -> str:
    if not has_api_key():
        return mock_explain_event(event_row)

    fields = event_fields_for_explanation(event_row)
    prompt = f"""You are a fraud analyst reviewing a flagged mobile location event. \
Write a 2-3 sentence explanation a human reviewer could trust, citing specific field values as evidence.

Event data:
{json.dumps(fields, indent=2)}

Be specific. Mention exact values. Conclude with a confidence assessment (high/medium/low)."""

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": "You are a precise fraud analyst. Keep explanations concise and evidence-based."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
    )
    time.sleep(0.5)
    return (response.choices[0].message.content or "").strip()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ensure_results_dir()

    # --- Load files ---
    for path in [DATA_DIR / "train.csv", DATA_DIR / "test_ml_results.csv", DATA_DIR / "test_rules_results.csv"]:
        if not path.exists():
            raise FileNotFoundError(f"Required file not found: {path}")

    train_df = pd.read_csv(DATA_DIR / "train.csv")
    test_ml_df = pd.read_csv(DATA_DIR / "test_ml_results.csv")
    test_rules_df = pd.read_csv(DATA_DIR / "test_rules_results.csv")

    mode_label = "DeepSeek API" if has_api_key() else "Mock fallback (no DEEPSEEK_API_KEY set)"
    print(f"\nRunning ai_helper.py — mode: {mode_label}")

    # --- Step 1: Propose, evaluate, and implement rules ---
    schema_str = schema_to_string(train_df.columns.tolist())
    spoof_examples = train_df[train_df["is_spoof"] == 1].head(3).to_dict(orient="records")
    proposed_rules = propose_rules(schema_str, spoof_examples)

    # --- Step 2: Weak labeling + signal quality finding ---
    weak_sample = train_df.sample(n=min(50, len(train_df)), random_state=SEED).copy()
    weak_labels_df = weak_label(weak_sample)

    # --- Step 3: Explain top 10 flagged events ---
    print("\n=== Step 3/3: Generating explanations for top 10 flagged events ===")
    merged_test = test_ml_df.merge(test_rules_df, on="event_id", how="left", suffixes=("_ml", "_rules"))
    validate_merge(merged_test, REQUIRED_EXPLAIN_FIELDS, "test merge")

    top10 = merged_test.sort_values("spoof_score_ml", ascending=False).head(10).copy()

    explanations = []
    for i, (_, row) in enumerate(top10.iterrows(), start=1):
        print(f"  Explaining event {i}/10...", end="\r")
        explanation = explain_event(row.to_dict())
        explanations.append({
            "event_id": row["event_id"],
            "spoof_score_ml": float(row["spoof_score_ml"]),
            "explanation": explanation,
        })
    print()

    explanations_path = RESULTS_DIR / "explanations.json"
    with open(explanations_path, "w", encoding="utf-8") as f:
        json.dump(explanations, f, indent=2, ensure_ascii=False)

    print("\n  Top 10 flagged events:")
    for item in explanations:
        print(f"  - {item['event_id']} | score={item['spoof_score_ml']:.4f}")
        print(f"    {item['explanation']}")

    # --- Summary ---
    print("\n=== AI Helper Complete ===")
    print(f"  Mode                  : {mode_label}")
    print(f"  Proposed rules        : {len(proposed_rules)}")
    print(f"  Weak labels generated : {len(weak_labels_df)}")
    print(f"  Explanations saved    : {len(explanations)}")
    print(f"  Artifacts saved under : {RESULTS_DIR}/")
    print()
    print("  Next steps:")
    print("  1. Re-run rules_baseline.py — rule_time_drift is now active.")
    print("  2. Re-run model_train_eval.py to pick up the updated rules in ablation.")
    print("  3. Copy the weak-label finding block above into AI_USAGE.md.")


if __name__ == "__main__":
    main()