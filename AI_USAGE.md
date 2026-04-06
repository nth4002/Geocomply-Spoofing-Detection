# AI Usage Documentation

This document outlines how AI tools were used in the GeoComply spoof detection prototype
and, critically, what was accepted, tuned, rejected, and why.

## AI Tools Used

- **DeepSeek Chat API**: Used via the OpenAI Python client for rule proposal, weak
  labeling, and event explanations.
- **Fallback mode**: Deterministic mock implementations when the API key is unavailable.

## AI Usage Philosophy

AI was used as a **hypothesis generator and explanation layer**, not as a replacement for
core detection logic. Every AI output was evaluated against empirical results before being
integrated into the system.

The intended workflow was:

1. Generate candidate ideas with AI
2. Evaluate those ideas against false-positive / false-negative patterns
3. Integrate only the parts that improve the system or improve understanding
4. Explicitly reject low-value AI outputs and document why

## 1. Rule Proposal (`propose_rules` in `ai_helper.py`)

**Prompt:**

```text
Given this mobile SDK event schema:
{schema_str}

And these confirmed spoofed examples:
{json.dumps(examples, indent=2)}

Propose 5 new interpretable detection rules not already covered by:
teleportation speed, IP/GPS mismatch, mock provider flag, perfect GPS accuracy, known spoof app.

For each rule provide:
- Rule name
- Field(s) used
- Threshold/condition
- Likely false positive scenario
Format as JSON array.
```

**How AI was used:**
DeepSeek generated five candidate rules. These were then scored manually / programmatically
on three criteria:

1. Novelty relative to existing baseline rules
2. Relevance to observed false-negative patterns
3. Implementability with a concrete threshold

**Accepted output:**
The selected candidate was:

- **Excessive Time Drift with Network Inconsistency**
- Original proposal: `ABS(time_drift_ms) > 1000 AND network_type IN ('LTE', '5G', 'WIFI')`

This rule was **not** accepted as-is. FN analysis showed stealth spoof cases with
`time_drift_ms` values around `-160`, `-176`, and `176`, so the threshold was tuned from
the AI-proposed 1000 ms down to **400 ms**.

**What was integrated:**
A new rule was added to `rules_baseline.py`:

```python
def rule_time_drift(df):
    return df["time_drift_ms"].abs() > 400
```

**Observed impact after integration:**
- Rules baseline on full train: Precision **1.0000**, Recall **0.7860**, F1 **0.8802**
- `rule_time_drift` fired on **1,502 / 15,000 rows (10.01%)**
- Hybrid validation performance remained **unchanged** at F1 **0.9014**

**Interpretation:**
This was still a successful use of AI. The model surfaced a plausible rule hypothesis,
the rule was evaluated and tuned by hand, and the final measurement showed that its
marginal value was limited because the ML model had already captured most of that signal.

## 2. Weak Labeling (`weak_label` in `ai_helper.py`)

**Prompt:**

```text
You are a fraud analyst. Based only on this location event description,
classify it as spoofed or legitimate.

Event note: {location_note}

Respond with JSON only:
{"label": 0 or 1, "confidence": 0.0-1.0, "reason": "one sentence"}
```

**How AI was used:**
DeepSeek was asked to weak-label a sample of 50 training events using only the synthetic
`location_note` field.

**Observed result:**
- Accuracy: **0.16**
- Spoof precision: **0.16**
- Spoof recall: **1.00**

**Rejected output:**
These weak labels were **not** used to augment the ML training data.

**Reason for rejection:**
The model labeled nearly everything as suspicious, which showed that the current
`location_note` field does not contain enough discriminative language for reliable
LLM-based supervision. This converted the experiment from a failed training trick into a
useful data-quality finding.

**Conclusion recorded in report:**
Weak labeling is not viable with the current `location_note` field. Future work would
require richer free-text context such as device attestation notes, security flags, or
analyst comments.

## 3. Event Explanation (`explain_event` in `ai_helper.py`)

**Prompt:**

```text
You are a fraud analyst reviewing a flagged mobile location event.
Write a 2-3 sentence explanation a human reviewer could trust, citing specific field values as evidence.

Event data:
{json.dumps(fields, indent=2)}

Be specific. Mention exact values. Conclude with a confidence assessment (high/medium/low).
```

**How AI was used:**
DeepSeek generated short natural-language explanations for the top 10 highest-scored
flagged events.

**Accepted output:**
These explanations were accepted as reviewer-facing interpretability artifacts and saved to
`results/explanations.json`.

**Why this was useful:**
The explanations consistently highlighted coherent fraud patterns such as:
- `mock_location_enabled=True`
- `rule_perfect_accuracy` firing
- elevated `time_drift_ms`
- known spoof app presence

This improved trust and interpretability without changing the core decision logic.

## Mock Fallbacks

When the DeepSeek API key is not available, the system falls back to deterministic mock
implementations so the project remains reproducible:

- `mock_propose_rules()`
- `mock_weak_label_single()`
- `mock_explain_event()`

These ensure the AI-assisted workflow can still be demonstrated without external API
access.

## Ethical and Engineering Considerations

- AI was used for augmentation, not autonomous decision-making.
- All AI-generated outputs were reviewed before acceptance.
- No sensitive real-world user data was sent to external APIs.
- Low-quality AI outputs were explicitly rejected and documented.
- The final submission preserves transparency by separating:
  - core rules / ML logic
  - AI-generated suggestions
  - human evaluation and tuning decisions

## Final Impact on Submission

AI contributed in three distinct ways:

- **Rule ideation**: generated a candidate rule that was evaluated, tuned, and integrated
- **Weak supervision experiment**: produced a negative result that became a useful
  data-quality insight
- **Explainability**: improved reviewer-facing trust with concise evidence-based summaries

The strongest evidence of effective AI usage in this submission is not just that AI was
called, but that its outputs were measured, selectively integrated, and sometimes
explicitly rejected.
