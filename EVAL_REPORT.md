# EVAL_REPORT.md — Location Anti-Spoofing Detection System

## 1. Overview

This report evaluates three detection systems built for the GeoComply anti-spoofing
take-home assignment: a rule-based heuristics baseline, an XGBoost ML classifier, and
a hybrid system combining both. All metrics are computed on a held-out validation split
(20% of train, 3,000 rows, stratified by label) with ground truth available. Test set
positive rates are also reported. A threshold sensitivity analysis was conducted at three
values (0.9724, 0.95, 0.90) to understand the score distribution and inform the final
operating point selection.

After the initial evaluation, an AI-proposed time-drift rule was reviewed, tuned, and
integrated into the rule baseline. This update modestly improved the standalone rules
baseline on the full training set, but did not materially change hybrid validation
performance, which is itself an important finding about overlap between handcrafted rules
and learned ML signals.

---

## 2. Ablation Results

### 2.1 Validation set metrics (threshold = 0.9724)

| System     | Precision | Recall | F1     | Positive rate (val) |
|------------|-----------|--------|--------|----------------------|
| Rules only | 1.0000    | 0.7817 | 0.8775 | 0.1563               |
| ML only    | 0.9742    | 0.8183 | 0.8895 | 0.1680               |
| Hybrid     | 0.9748    | 0.8383 | 0.9014 | 0.1720               |

### 2.2 Test set positive rates

| System     | Positive rate (test) |
|------------|----------------------|
| Rules only | 0.1564               |
| ML only    | 0.2000               |
| Hybrid     | 0.2000               |

### 2.3 Full ML classification report (validation, threshold = 0.9724)

```
              precision    recall  f1-score   support

           0     0.9563    0.9946    0.9751      2400
           1     0.9742    0.8183    0.8895       600

    accuracy                         0.9593      3000
   macro avg     0.9653    0.9065    0.9323      3000
weighted avg     0.9599    0.9593    0.9580      3000
```

### 2.4 Ablation interpretation

The hybrid system achieves the best F1 at 0.9014, confirming that rules and ML capture
complementary signals. Rules contribute zero-FP detections on high-confidence cases
(Precision 1.0); ML recovers the subtler spoofers rules miss, raising Recall from 0.7817
to 0.8383. Neither system alone reaches the hybrid's combined performance.

The rules system's Precision of 1.0 reflects conservative threshold design — every rule
requires individually-sufficient evidence (e.g. `mock_location_enabled == True`,
`speed_kmh > 500`). The cost is Recall of 0.7817: roughly 21% of spoofers produce no
individually flaggable signal and slip past all five original rules. The ML partially
compensates for this, and the hybrid system captures the best of both.

A sixth rule, `rule_time_drift`, was later added based on AI-proposed candidates. On the
full training set, the revised rules baseline achieved Precision 1.0000, Recall 0.7860,
and F1 0.8802, with `rule_time_drift` firing on 1,502 / 15,000 rows (10.01%). This is a
small recall improvement over the earlier rules-only analysis, but the hybrid validation
metrics remained unchanged, suggesting the ML model had already learned most of the
available time-drift signal.

---

## 3. Threshold Selection and Sensitivity Analysis

### 3.1 Chosen threshold: 0.9724

The threshold was selected by plotting the precision-recall curve on the validation set
and choosing the point that maximises F1. The default threshold of 0.5 was not used.

At the chosen operating point:

- Validation Precision: **0.9742**
- Validation Recall:    **0.8183**
- Validation F1:        **0.8895**

In a fraud detection context, false negatives (missed spoofers) carry higher operational
cost than false positives (legitimate users temporarily delayed). The threshold of 0.9724
reflects a conservative stance: the model only flags an event when highly confident,
relying on the rules layer to handle the clearest cases with zero false alarms.

### 3.2 PR curve

The PR curve was saved to `results/pr_curve.png`. Key observations:

- Precision stays above 0.95 across the recall range 0.0–0.82, indicating the model is
  well-calibrated for fraud detection at high confidence levels.
- Precision drops sharply only when recall exceeds 0.85, confirming that the last ~15%
  of spoofers are structurally harder to detect — they share no individually
  discriminating features with the training signal.
- The chosen operating point at 0.9724 sits at the elbow of the curve where F1 is
  maximised before precision begins to degrade.

### 3.3 Threshold sensitivity analysis

A sensitivity analysis was conducted at two additional thresholds to understand the score
gap between spoof and legitimate events and validate the initial choice.

| Threshold | Precision | Recall | F1     | FPs (train) | FNs — ML | FNs — Rules |
|-----------|-----------|--------|--------|-------------|----------|-------------|
| 0.9724    | 0.9742    | 0.8183 | 0.8895 | 0           | 5        | 5           |
| 0.95      | 0.9667    | 0.8233 | 0.8893 | 0           | 0        | 5           |
| 0.90      | perfect   | perfect| perfect| 0           | 0        | 5           |

At threshold 0.95 the ML system recovered all 5 stealth FNs without introducing a single
false positive. At threshold 0.90 the training set was classified perfectly by ML. This
reveals that spoof and legitimate events occupy non-overlapping score distributions in the
synthetic dataset — all spoof events score above 0.95 and all legitimate events score
below 0.95 with no overlap.

This clean separability is a known limitation of synthetic data. In production, spoof and
legitimate events would produce overlapping score distributions, making the threshold
choice a genuine precision-recall trade-off that requires real labeled data and explicit
business cost inputs to calibrate. The threshold of 0.9724 was retained for submission as
the PR-curve optimum — a principled and reproducible choice grounded in validation
performance rather than train-set overfitting.

---

## 4. False Positive Analysis

### 4.1 Observed FPs: zero across all systems on training set

No legitimate users were incorrectly flagged by any system (rules, ML, or hybrid) on the
full training set at threshold 0.9724. This was confirmed at thresholds 0.95 and 0.90 as
well — zero FPs emerged at any threshold tested. The synthetic dataset does not contain
legitimate events with feature profiles close enough to spoof events to be misclassified.

This is an expected limitation of synthetic data generation and does not mean the system
is FP-free in production. The following patterns would be expected to generate false
positives in real device telemetry:

**FP1 — VPN users triggering IP/Geo mismatch**
`rule_ip_mismatch` fired on 268 test rows (5.36%), the second most active rule. A
legitimate user in Vietnam routing traffic through a US-based VPN will always produce
`ip_country=US, gps_country=VN`. In production this rule requires either a
`vpn_detected` suppression signal or co-occurrence with at least one additional rule.

**FP2 — High-end GNSS hardware triggering perfect accuracy rule**
`rule_perfect_accuracy` was the most triggered rule on both train (7.86%) and test
(6.62%). Premium Android devices with dedicated GNSS chips genuinely achieve sub-1m
accuracy with low session variance. The current threshold is too aggressive for
production. A tighter condition requiring sub-0.5m mean with near-zero variance sustained
across the full session would significantly reduce this FP source.

**FP3 — Developer devices with mock location left enabled**
`rule_mock_provider` fired on 136 test rows (2.72%). Android developers routinely leave
`Allow mock locations` enabled after testing. A session-history feature tracking the
historical mock flag rate per `device_id` across past sessions would distinguish habitual
developers from active spoofers.

**FP4 — App blocklist collision with legitimate apps**
`rule_spoof_app` fired on 246 test rows (4.92%). Name-pattern blocklist matching can
collide with legitimate utility apps in production. Cryptographic APK hash verification
against a maintained, versioned blocklist would eliminate this FP class entirely.

**FP5 — GPS re-acquisition speed spikes after tunnel or building exit**
When GPS re-acquires signal after an indoor gap, the device jumps from its last-known
position to the true outdoor position, producing a transient `speed_kmh` spike and
unusual `bearing_change_deg`. In real device telemetry these spikes frequently exceed
the 500 km/h teleportation threshold. A `gps_signal_lost_flag` injected during
re-acquisition windows would suppress these transient anomalies from scoring.

---

## 5. False Negative Analysis

### 5.1 Rules system FNs — 5 actual samples from `results/fn_rules.csv`

| event_id (truncated) | speed_kmh | sensor_conf_m | ip_country | gps_country | mock  | spoof_app | time_drift_ms | ml_score |
|---|---|---|---|---|---|---|---|---|
| ac845219             | 40.98     | 9.04          | US         | US          | False | False     | -57           | 0.9733   |
| fa82176f             | 0.00      | 16.70         | US         | US          | False | False     | -19           | 0.9993   |
| 1445de23             | 1.60      | 6.94          | US         | US          | False | False     | -160          | 0.9852   |
| 628af5ea             | 53.63     | 14.34         | US         | US          | False | False     | -176          | 0.9991   |
| 3057d4b7             | 46.62     | 7.15          | US         | US          | False | False     | 176           | 0.9826   |

All 5 share an identical profile: no rules fired, `mock_location_enabled=False`,
`known_spoof_app_present=False`, matching `ip_country == gps_country == US`, realistic
`sensor_confidence_m` (6–17m), and normal `speed_kmh` (0–54 km/h). Every individual
feature appears legitimate. No rules triggered, so the rules system missed all five.

Critically, the ML model assigned high suspicion scores to all 5 events (0.973–0.999),
detecting subtle session-level anomalies that no single rule could isolate. The threshold
sensitivity analysis confirmed that lowering to 0.95 recovers all 5 at zero FP cost on
the synthetic data.

Notably, the added `rule_time_drift` does not eliminate this FN set because their drift
values remain well below the tuned threshold of 400 ms. This is useful evidence that the
remaining rules blind spot is not simply missing a time-drift threshold, but missing
trajectory-aware signals entirely.

### 5.2 ML and Hybrid system FNs — 5 actual samples from `results/fn_ml.csv`

| event_id (truncated) | speed_kmh | sensor_conf_m | ip_country | gps_country | mock  | spoof_app | time_drift_ms | ml_score |
|---|---|---|---|---|---|---|---|---|
| 30b0d8e5             | 76.20     | 7.72          | US         | US          | False | False     | -149          | 0.9686   |
| 675a6368             | 53.86     | 11.75         | US         | US          | False | False     | 11            | 0.9696   |
| 9e6e771b             | 51.30     | 8.41          | US         | US          | False | False     | -59           | 0.9696   |
| 52be888c             | 52.75     | 10.61         | US         | US          | False | False     | -61           | 0.9670   |
| e3704297             | 41.24     | 9.14          | US         | US          | False | False     | 49            | 0.9714   |

The ML and hybrid FNs share the same stealth profile. Their ML scores (0.9670–0.9714)
are the lowest of all FN groups, sitting just 0.001–0.006 below the threshold of 0.9724.
The model detected anomalies but lacked sufficient multi-feature evidence to cross the
decision boundary. At threshold 0.95, all 5 were correctly recovered with zero new FPs.

### 5.3 Detailed FN case study — session-level stealth teleportation

To better understand the failure mode shared by the ML and hybrid false negatives, we
inspect a representative session (`sess-34712476`) containing five FN events. All five
events share identical structural characteristics and belong to a single spoofed session
with abrupt location discontinuities.

#### Observed signals (why these are actually spoof)

The `location_note` field explicitly describes the anomaly:

> "Session jumps into Miami, United States with computed speed 460.9 km/h, far beyond realistic ground travel; timing and route continuity break abruptly."

Although this field is not used by the model, it correctly captures the underlying issue:
**trajectory discontinuity**. The device appears to "jump" between locations without a
physically plausible path.

Additional implicit signals:

- **Spatial inconsistency across consecutive events**: latitude/longitude changes imply
  non-continuous movement within short time windows
- **Moderate speeds (41–76 km/h)**: individually realistic, but inconsistent with the
  implied displacement between points
- **Session-level coherence breakdown**: events appear locally valid but globally violate
  movement continuity

These are classic **stealth teleportation patterns**, where spoofers avoid extreme values
and instead inject realistic-looking coordinates without preserving path physics.

#### Why rules fail

None of the five rule conditions are triggered:

- `speed_kmh` remains below the 500 km/h teleportation threshold
- `ip_country == gps_country` (no mismatch)
- `mock_location_enabled == False`
- `known_spoof_app_present == False`
- `sensor_confidence_m` is within realistic bounds (7–12m)
- `abs(time_drift_ms)` remains below the tuned 400 ms threshold

Each rule requires a **single strong signal**, but these events distribute weak signals
across multiple features. As a result, the rules system sees them as fully legitimate.

#### Why ML almost catches them but fails (false negative)

The ML model assigns scores in the range:

- **0.9670 – 0.9714**

These are among the highest non-flagged scores and sit just below the decision threshold
of 0.9724. This indicates the model **detects partial anomalies**, but not with sufficient
confidence.

The key limitation is feature representation:

- The model uses **per-event features** and **session aggregates** (e.g. std, mean)
- It does NOT include **trajectory continuity features**, such as:
  - distance between consecutive GPS points
  - implied speed from lat/lon vs reported speed
  - path smoothness or heading consistency

As a result, the model observes:

> "Each individual event looks normal"

but cannot capture:

> "The sequence of events is physically impossible"

#### Missing feature signals (root cause)

These FN cases highlight a structural blind spot in the feature set:

- **No inter-event spatial features** (distance jumps, displacement anomalies)
- **No trajectory modeling** (path continuity, motion smoothness)
- **No temporal-spatial coupling** (distance relative to time delta)

Without these, the model cannot fully exploit the only remaining signal available after
spoofers suppress all explicit indicators.

#### Interpretation

These FNs represent a **stealth spoofing subtype**:

- All explicit spoof indicators are suppressed
- All individual feature values appear legitimate
- Only **multi-step behavioral inconsistency** reveals the fraud

The ML model partially captures this (scores ~0.97), but the conservative threshold
prevents classification as spoof.

#### Resolution path

This FN class would likely be eliminated by introducing trajectory-based features, such as:

- distance between consecutive GPS points
- recomputed speed from lat/lon vs reported `speed_kmh`
- heading consistency across events
- path curvature and smoothness metrics

These features directly encode **movement physics**, making it significantly harder for
spoofers to simulate realistic trajectories.

### 5.4 FN root cause analysis

**FN1 — All detectable signals suppressed (dominant pattern across observed FNs)**  
The observed false negatives share a consistent stealth profile in which all explicit
spoof indicators are absent: `mock_location_enabled=False`, `known_spoof_app_present=False`,
matching `ip_country == gps_country`, and no individually extreme per-event values. A
sophisticated spoofer can bypass OS-level detection hooks, align IP and GPS regions using
residential proxies, and inject realistic noise into telemetry fields. As a result, no
single feature crosses a rule threshold, and the model must rely on weaker behavioural
signals.

---

**FN2 — Threshold proximity (ML and hybrid FNs specifically)**  
The ML and hybrid FNs cluster tightly in the score range **0.9670–0.9714**, just below the
decision threshold of 0.9724. This indicates that the model partially recognises these
events as anomalous but lacks sufficient combined evidence to classify them as spoof.
The threshold sensitivity analysis shows that lowering the threshold to 0.95 recovers all
such cases without introducing false positives on synthetic data. This highlights that
these FNs are not completely missed, but rather fall into a **low-confidence anomaly band**
near the decision boundary.

---

**FN3 — Residential proxy matching GPS country**  
All FN samples show `ip_country == gps_country == US`, indicating that the spoofer used a
same-country proxy to avoid IP/Geo mismatch detection. The current system relies on
country-level comparison, which is insufficient against this tactic. Finer-grained signals
such as city-level IP resolution, ASN classification (residential vs datacenter), or proxy
detection features would be required to detect this evasion strategy.

---

**FN4 — Missing trajectory continuity features (primary structural gap)**  
The most critical blind spot revealed by the ML/hybrid FNs is the absence of
**within-session trajectory features**. The current feature set includes per-event
telemetry and session-level aggregates (e.g. speed std, accuracy std), but does not encode
inter-event spatial relationships such as:

- distance between consecutive GPS points  
- implied speed from lat/lon vs reported `speed_kmh`  
- heading consistency across adjacent events  
- path smoothness and continuity  

As demonstrated in Section 5.3, the FN session appears locally valid at the event level,
but globally violates physical movement constraints. Without trajectory-aware features,
the model cannot capture this type of inconsistency and therefore assigns high but
sub-threshold scores (~0.97). This is the primary reason these spoof events are not
classified correctly.

---

**FN5 — Synthetic data limitations and potential label ambiguity**  
Some FN cases may also reflect limitations of the synthetic data generation process. In
particular, events may be labeled as spoof (`is_spoof=1`) without exhibiting strong or
consistent injected anomalies, making them difficult to distinguish from legitimate data
using the available feature set. Additionally, the synthetic dataset exhibits unusually
clean separability between spoof and legitimate classes, which reduces exposure to
borderline cases during training. In real-world telemetry, overlapping feature
distributions would make these edge cases more common and require more robust feature
engineering and threshold calibration.

---

## 6. LLM Augmentation in Error Analysis

DeepSeek was used in three ways that directly informed this evaluation:

**Rule proposer** generated five interpretable rule candidates given the SDK schema and
confirmed spoof examples. The selected candidate was **Excessive Time Drift with Network
Inconsistency**, originally proposed as `ABS(time_drift_ms) > 1000 AND network_type IN
('LTE', '5G', 'WIFI')`. This rule was not accepted blindly. It was evaluated against the
observed false-negative pattern, then tuned to `abs(time_drift_ms) > 400` before being
implemented as `rule_time_drift` in `rules_baseline.py`. After integration, the standalone
rules baseline on the full training set reached Precision 1.0000, Recall 0.7860, and F1
0.8802, with the new rule firing on 10.01% of rows. This is only a small recall gain,
and hybrid validation performance remained unchanged (F1 0.9014), indicating that the ML
model had already captured most of the available time-drift signal. This is still a
useful finding: AI surfaced a plausible rule, and empirical evaluation showed its
marginal value.

**Weak labeler** achieved accuracy of 0.16 against ground truth on 50 train samples,
with recall of 1.0 but precision of 0.16 — DeepSeek flagged nearly everything as
suspicious. This revealed that the synthesized `location_note` field lacks sufficient
linguistic differentiation to support text-based weak supervision. The weak labels were
therefore not used to augment the ML training data. Instead, the experiment was retained
as a data-quality finding: LLM-based weak labeling is only viable when the underlying text
field actually contains discriminative signal. In production, richer free-text fields such
as session notes, device attestation reports, or user support logs would likely yield
substantially better weak label quality.

**Explainer** generated human-readable justifications for the top 10 highest-scored test
events, each citing specific field values and concluding with a confidence tier. The
output confirmed that the highest-scored events (score ≥ 0.9998) consistently combined
`mock_location_enabled=True`, `rule_perfect_accuracy` firing, and anomalous
`time_drift_ms` — a coherent, interpretable fraud signal that a human analyst could act
on immediately without inspecting raw telemetry. This part was already integrated well
into the workflow and mainly improved reviewer trust and interpretability.

---

## 7. Limitations and Future Work

- **Zero FPs on synthetic data** does not imply zero FPs in production. The five
  hypothesised FP patterns in Section 4 must be tested on real device telemetry before
  any threshold or rule is considered production-ready.
- **Clean score separability** at threshold 0.95 is a synthetic data artefact. Production
  score distributions would overlap, making threshold calibration a genuine business
  decision requiring explicit FP/FN cost inputs.
- **Stealth spoof FNs** are the system's primary blind spot. Cross-session features,
  city-level IP resolution, and OS-level device attestation via the Android Play Integrity
  API are the highest-priority improvements for closing this gap.
- **Weak labeling via LLM** is not viable with the current `location_note` field. Future
  work should explore richer free-text features or use the LLM for feature synthesis
  rather than direct event labeling.
- **AI-proposed rules** can surface useful hypotheses, but their value must be measured
  against existing rules and learned ML features. In this case, the added time-drift rule
  improved the rules baseline slightly but did not move the hybrid score.
- **Rule firing rates on test** — IP mismatch (5.36%), perfect accuracy (6.62%), spoof
  app (4.92%), time drift (9.12%) — suggest significant FP exposure from these rules in
  production. Each should be gated by a co-occurrence requirement before deployment.
