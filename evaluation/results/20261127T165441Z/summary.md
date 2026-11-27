# Evaluation run 20261127T165441Z (tune-current-main)

**Provisional.** Don't report these numbers as final yet:

- Conversations not finished: ancient_world, health_advice, history_class, news_catchup, space_night, tech_talk, true_crime.
- 14 of 14 conversations don't have two teammates' review yet.
- 3 found claims still need a decision.
- Match decisions a teammate hasn't confirmed: 3 by claude.
- Real claims not labelled in the dataset yet: 1.

7 conversations, model `openai/gpt-oss-120b`, input: text.

| Metric | Result |
|---|---|
| **% correct** (planted claims found with the right verdict) | **81.0% (34/42, 95% CI 67-90%)** |
| Verdict accuracy (of planted claims found) | 85.0% (34/40, 95% CI 71-93%) |
| Detection recall (planted claims found) | 95.2% (40/42, 95% CI 84-99%) |
| Detection precision (found claims that were planted) | 90.9% (40/44, 95% CI 79-96%) |

## Does it catch wrong claims?

Whether a claim is flagged, whatever the exact label. Flagged means called false or misleading.

| Metric | Result |
|---|---|
| Wrong claims flagged (planted false and misleading claims) | 87.5% (21/24, 95% CI 69-96%) |
| False claims called true (of those found) | 0.0% (0/12, 95% CI 0-24%) |
| True claims flagged (of those found) | 0.0% (0/10, 95% CI 0-28%) |

## By expected verdict

| Expected verdict | % correct | Verdict accuracy | Recall |
|---|---|---|---|
| true | 90.9% (10/11, 95% CI 62-98%) | 100.0% (10/10, 95% CI 72-100%) | 90.9% (10/11, 95% CI 62-98%) |
| false | 92.3% (12/13, 95% CI 67-99%) | 100.0% (12/12, 95% CI 76-100%) | 92.3% (12/13, 95% CI 67-99%) |
| misleading | 63.6% (7/11, 95% CI 35-85%) | 63.6% (7/11, 95% CI 35-85%) | 100.0% (11/11, 95% CI 74-100%) |
| unverifiable | 71.4% (5/7, 95% CI 36-92%) | 71.4% (5/7, 95% CI 36-92%) | 100.0% (7/7, 95% CI 65-100%) |

## Confusion matrix

Rows are the expected verdict and columns are the pipeline's verdict.

| Expected | true | false | misleading | unverifiable |
|---|---|---|---|---|
| true | 10 | 0 | 0 | 0 |
| false | 0 | 12 | 0 | 0 |
| misleading | 2 | 2 | 7 | 0 |
| unverifiable | 0 | 0 | 2 | 5 |

## What the found claims were

| Category | Count |
|---|---|
| Matched a planted claim | 40 |
| Repeated a claim already found | 0 |
| A labelled non-claim | 1 |
| False detection | 0 |
| Real, but not labelled (not counted in precision) | 1 |
| Waiting for a decision (counted as wrong for now) | 3 |

## Latency

From a segment reaching claim detection to the claim's verdict. Includes rate-limit waits and excludes speech-to-text.

| Stage | Median | p90 |
|---|---|---|
| detection | 8.3 s | 8.9 s |
| retrieval | 1.5 s | 2.2 s |
| verification | 98.0 s | 148.6 s |
| total | 109.2 s | 164.4 s |

## Verdict accuracy by confidence

Of planted claims found. If confidence means anything, accuracy should rise with it.

| Confidence | Verdict accuracy |
|---|---|
| 90-100 | 88.9% (16/18, 95% CI 67-97%) |
| 70-89 | 81.8% (18/22, 95% CI 61-93%) |
| 50-69 | n/a |
| 0-49 | n/a |
