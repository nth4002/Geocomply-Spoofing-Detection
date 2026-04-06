# GeoComply Spoof Detection: System Design

## Overview

This prototype implements a hybrid spoof detection system for Android GPS telemetry, combining rule-based, machine learning, and AI-assisted approaches. The pipeline processes location events to flag potential GPS spoofing with high precision and interpretability.

## Pipeline Architecture

### 1. Data Ingestion

- **Input**: CSV files (`train.csv`, `test.csv`) with 19 Android SDK fields per event
- **Processing**: Load data, handle missing values, validate schema
- **Output**: Cleaned pandas DataFrames ready for feature engineering

### 2. Feature Engineering

- **Sessionization**: Group events by `session_id` for temporal context
- **Numeric Features**: Compute speeds, bearings, accuracy metrics
- **Session Aggregates**: Rolling statistics (std, mean, max) for stability analysis
- **Categorical Encoding**: Binary flags for IP/GPS matches, mock providers
- **Output**: 14 engineered features per event for ML and rules

### 3. Rule-Based Detection

- **Core Rules** (5 types):
  - Teleportation: Speed > 500 km/h
  - IP/Geo Mismatch: IP country ≠ GPS country
  - Mock Provider: `mock_location_enabled = true`
  - Perfect Accuracy: Session-level low variance in sensor_confidence_m
  - Known Spoof App: `known_spoof_app_present = true`
- **Scoring**: Binary flags + score (rules fired / total rules)
- **Output**: `spoof_flag_rules`, `spoof_score_rules` per event

### 4. Machine Learning Model

- **Algorithm**: XGBoost Classifier with 200 trees, depth 6
- **Training**: 80/20 train/validation split, stratified by spoof rate
- **Threshold Selection**: Maximize F1 on precision-recall curve
- **Features**: All 14 engineered features
- **Output**: `spoof_score_ml`, `spoof_flag_ml` per event

### 5. AI Assistance (Optional)

- **Rule Proposal**: LLM generates additional detection rules
- **Weak Labeling**: Annotates unlabeled data using event descriptions
- **Explanations**: Provides human-readable justifications for flagged events
- **Fallback**: Deterministic mocks when API unavailable
- **Output**: `proposed_rules.json`, `weak_labels.csv`, `explanations.json`

### 6. Decision Fusion

- **Hybrid Scoring**: Combine rules and ML (OR logic for flags)
- **Thresholding**: Apply ML threshold for final binary decision
- **Evaluation**: Precision, recall, F1 on validation set
- **Output**: Final `spoof_flag_hybrid` per event

## Key Design Decisions

- **Hybrid Approach**: Balances interpretability (rules) with performance (ML)
- **Session-Level Rules**: Captures temporal patterns missed by per-event analysis
- **Threshold Optimization**: PR curve ensures high precision for fraud detection
- **AI Augmentation**: Enhances ideation and explainability without core dependency
- **Reproducibility**: Fixed seeds, deterministic fallbacks

## Performance Targets

- Precision > 0.90 (minimize false positives)
- Recall > 0.80 (catch most spoof attempts)
- F1 > 0.85 on validation set

## Deployment Considerations

- SDK Integration: Rules run client-side for low-latency flagging
- Server-Side ML: Batch scoring for complex features
- AI Optional: Core system functions without external APIs
