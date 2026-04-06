# GeoComply GPS Anti-Spoofing: Exploratory Data Analysis

This folder contains an **experimental, EDA-focused submission** for the GeoComply GPS spoofing detection take-home assignment. The primary deliverable is an interactive Jupyter notebook (`eda_antispoofing.ipynb`) that explores the synthetic dataset, visualizes key patterns, and demonstrates the spoof taxonomy used in the hybrid detection pipeline.

## Quick Start

### 1. Prerequisites

Ensure you have Python 3.7+ and a virtual environment:

```bash
cd /path/to/submission_exp
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Key packages:

- `pandas`, `numpy` — data manipulation
- `matplotlib`, `seaborn` — plotting
- `jupyter`, `ipython` — notebook environment
- `faker`, `scikit-learn`, `xgboost` — ML and data generation

### 3. Run the Notebook

```bash
jupyter notebook eda_antispoofing.ipynb
```

Or in VS Code:

- Open `eda_antispoofing.ipynb`
- Select Python kernel from `.venv`
- Run cells sequentially

## Contents

### Notebook: `eda_antispoofing.ipynb`

A comprehensive exploratory analysis covering:

- **Dataset Overview**: Shape, schema, label distribution, missing values
- **Feature Distributions**: Histograms and density plots for all 19 fields
- **Spoof Taxonomy**: Visualizations of the five spoof types:
  1. Teleportation (speed > 600 km/h)
  2. IP/Geo Mismatch (country conflicts)
  3. Mock Provider (Android mock-location flag)
  4. Perfect Accuracy (constant low sensor confidence)
  5. Known Spoof App (malware fingerprint)
- **Correlations**: Heatmaps and significance tests between features
- **Session Analysis**: Multi-event patterns and temporal behavior
- **Rule Evaluation**: Demonstrates how core detection rules perform on the training set

### Data

- `data/train.csv` — 15,000 labeled rows (20% spoof rate)
- `data/test.csv` — 5,000 unlabeled rows
- `data/test_ground_truth.csv` — Hidden ground truth for internal validation

Full schema documentation: See [DATACARD.md](DATACARD.md)

### Models & Results

- `models/xgb_model.json` — Pre-trained XGBoost classifier
- `results/explanations.json` — AI-generated explanations (optional)
- `results/proposed_rules.json` — AI-proposed rules (optional)
- `results/` — CSV files with per-event predictions from rules, ML, and hybrid systems

### Documentation

- [design.md](design.md) — System architecture and pipeline design
- [EVAL_REPORT.md](EVAL_REPORT.md) — Performance metrics and threshold analysis
- [DATACARD.md](DATACARD.md) — Dataset schema and generation methodology
- [AI_USAGE.md](AI_USAGE.md) — AI integration notes (DeepSeek API, mock fallback)
- [how_to_run.txt](how_to_run.txt) — Step-by-step execution guide for all scripts

### Source Code

- `src/generate_data.py` — Synthetic dataset generator
- `src/rules_baseline.py` — Rule-based detection system
- `src/model_train_eval.py` — XGBoost training and evaluation
- `src/ai_helper.py` — AI-assisted rule proposal and weak labeling
- `src/error_analysis.py` — Ablation studies and error case analysis

## Why This Submission?

This **EDA-focused** folder complements the main [submission/](../submission/) folder by:

1. **Interactive Exploration**: Jupyter allows dynamic data inspection, unlike static reports
2. **Visual Patterns**: Highlight key signals that distinguish legitimate from spoofed traces
3. **Taxonomy Validation**: Demonstrate that the five spoof types are well-represented in synthetic data
4. **Reproducibility**: Notebook provides step-by-step walkthrough of hypothesis generation

The core detection system, training pipeline, and production rules are in the main [submission/](../submission/) folder.

## Design Highlights

The spoof detection system combines three approaches:

### Rules (High Precision)

- Teleportation, IP/Geo mismatch, mock provider, perfect accuracy, known spoof apps
- Precision: 1.0, Recall: 0.78, F1: 0.88

### Machine Learning (High Recall)

- XGBoost on 14 engineered features
- Precision: 0.974, Recall: 0.818, F1: 0.890

### Hybrid (Best Overall)

- Combine both systems with OR logic
- Precision: 0.975, Recall: 0.838, F1: 0.901

See [EVAL_REPORT.md](EVAL_REPORT.md) for full metrics and threshold analysis.

## Key Insights

From the EDA notebook, you'll observe:

1. **Spoof types are distinct**: Each taxonomy category has clear feature fingerprints
2. **Session-level patterns matter**: Aggregated statistics (variance, continuity) outperform single-event signals
3. **Sensor confidence is noisy in real data**: Spoofers often report suspiciously perfect accuracy
4. **Speed is a strong signal**: Impossible speeds (>600 km/h) are rare in legitimate sessions
5. **Rules + ML complementarity**: Neither system alone catches all cases; hybrid leverages both

## Troubleshooting

### Kernel Issues

If the notebook won't start, ensure the kernel is using the `.venv` environment:

```bash
source .venv/bin/activate
python -m ipykernel install --user --name geocomply --display-name "GeoComply"
```

### Slow Plotting

First plot may take 3–5 seconds due to matplotlib backend initialization. Subsequent plots are faster.

### Missing Data

Ensure `data/train.csv` and `data/test.csv` exist:

```bash
# If not, generate from scratch:
python src/generate_data.py
```

## References

- **DATACARD**: [DATACARD.md](DATACARD.md) — Full field definitions, generation details, and spoof taxonomy
- **Design**: [design.md](design.md) — Pipeline architecture and component descriptions
- **Evaluation**: [EVAL_REPORT.md](EVAL_REPORT.md) — Metrics, ablation studies, and threshold sensitivity
- **AI Integration**: [AI_USAGE.md](AI_USAGE.md) — DeepSeek API configuration and fallback modes

## Contact & Notes

This is a synthetic dataset and prototype system built for demonstration. The spoof detection pipeline is designed to be integrated into an Android SDK for real-time fraud detection in mobile GPS telemetry.
