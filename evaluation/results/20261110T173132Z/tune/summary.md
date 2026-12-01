# Evaluation run 20261110T173132Z (baseline-with-confidence)

**Provisional.** Don't report these numbers as final yet:

- Conversations not finished: unsolved_journeys.
- 7 of 7 conversations don't have two teammates' review yet.
- Match decisions a teammate hasn't confirmed: 6 by claude.
- Real claims not labelled in the dataset yet: 1.

6 conversations, model `openai/gpt-oss-120b`, input: text.

| Metric | Result |
|---|---|
| **% correct** (planted claims found with the right verdict) | **71.4% (25/35, 95% CI 55-84%)** |
| Verdict accuracy (of planted claims found) | 71.4% (25/35, 95% CI 55-84%) |
| Detection recall (planted claims found) | 100.0% (35/35, 95% CI 90-100%) |
| Detection precision (found claims that were planted) | 92.1% (35/38, 95% CI 79-97%) |

## Does it catch wrong claims?

Whether a claim is flagged, whatever the exact label. Flagged means called false or misleading.

| Metric | Result |
|---|---|
| Wrong claims flagged (planted false and misleading claims) | 91.3% (21/23, 95% CI 73-98%) |
| False claims called true (of those found) | 0.0% (0/12, 95% CI 0-24%) |
| True claims flagged (of those found) | 0.0% (0/9, 95% CI 0-30%) |

## By expected verdict

| Expected verdict | % correct | Verdict accuracy | Recall |
|---|---|---|---|
| true | 100.0% (9/9, 95% CI 70-100%) | 100.0% (9/9, 95% CI 70-100%) | 100.0% (9/9, 95% CI 70-100%) |
| false | 91.7% (11/12, 95% CI 65-99%) | 91.7% (11/12, 95% CI 65-99%) | 100.0% (12/12, 95% CI 76-100%) |
| misleading | 45.5% (5/11, 95% CI 21-72%) | 45.5% (5/11, 95% CI 21-72%) | 100.0% (11/11, 95% CI 74-100%) |
| unverifiable | 0.0% (0/3, 95% CI 0-56%) | 0.0% (0/3, 95% CI 0-56%) | 100.0% (3/3, 95% CI 44-100%) |

## Confusion matrix

Rows are the expected verdict and columns are the pipeline's verdict.

| Expected | true | false | misleading | unverifiable |
|---|---|---|---|---|
| true | 9 | 0 | 0 | 0 |
| false | 0 | 11 | 1 | 0 |
| misleading | 2 | 4 | 5 | 0 |
| unverifiable | 1 | 1 | 1 | 0 |

## What the found claims were

| Category | Count |
|---|---|
| Matched a planted claim | 35 |
| Repeated a claim already found | 2 |
| A labelled non-claim | 1 |
| False detection | 0 |
| Real, but not labelled (not counted in precision) | 1 |
| Waiting for a decision (counted as wrong for now) | 0 |

## Latency

From a segment reaching claim detection to the claim's verdict. Includes rate-limit waits and excludes speech-to-text.

| Stage | Median | p90 |
|---|---|---|
| detection | 7.5 s | 8.4 s |
| retrieval | 1.6 s | 2.1 s |
| verification | 64.0 s | 101.8 s |
| total | 80.3 s | 113.2 s |

## Verdict accuracy by confidence

Of planted claims found. If confidence means anything, accuracy should rise with it.

| Confidence | Verdict accuracy |
|---|---|
| 90-100 | 81.8% (18/22, 95% CI 61-93%) |
| 70-89 | 53.8% (7/13, 95% CI 29-77%) |
| 50-69 | n/a |
| 0-49 | n/a |
