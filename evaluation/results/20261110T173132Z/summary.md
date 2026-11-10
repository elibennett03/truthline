# Evaluation run 20261110T173132Z (baseline-with-confidence)

**Provisional.** Don't report these numbers as final yet:

- Conversations not finished: tech_talk, true_crime, unsolved_journeys.
- 14 of 14 conversations don't have two teammates' review yet.
- Match decisions a teammate hasn't confirmed: 10 by claude.
- Real claims not labelled in the dataset yet: 1.

11 conversations, model `openai/gpt-oss-120b`, input: text.

| Metric | Result |
|---|---|
| **% correct** (planted claims found with the right verdict) | **67.7% (44/65, 95% CI 56-78%)** |
| Verdict accuracy (of planted claims found) | 67.7% (44/65, 95% CI 56-78%) |
| Detection recall (planted claims found) | 100.0% (65/65, 95% CI 94-100%) |
| Detection precision (found claims that were planted) | 91.5% (65/71, 95% CI 83-96%) |

## Does it catch wrong claims?

Whether a claim is flagged, whatever the exact label. Flagged means called false or misleading.

| Metric | Result |
|---|---|
| Wrong claims flagged (planted false and misleading claims) | 90.2% (37/41, 95% CI 77-96%) |
| False claims called true (of those found) | 4.8% (1/21, 95% CI 1-23%) |
| True claims flagged (of those found) | 0.0% (0/17, 95% CI 0-18%) |

## By expected verdict

| Expected verdict | % correct | Verdict accuracy | Recall |
|---|---|---|---|
| true | 100.0% (17/17, 95% CI 82-100%) | 100.0% (17/17, 95% CI 82-100%) | 100.0% (17/17, 95% CI 82-100%) |
| false | 90.5% (19/21, 95% CI 71-97%) | 90.5% (19/21, 95% CI 71-97%) | 100.0% (21/21, 95% CI 85-100%) |
| misleading | 40.0% (8/20, 95% CI 22-61%) | 40.0% (8/20, 95% CI 22-61%) | 100.0% (20/20, 95% CI 84-100%) |
| unverifiable | 0.0% (0/7, 95% CI 0-35%) | 0.0% (0/7, 95% CI 0-35%) | 100.0% (7/7, 95% CI 65-100%) |

## Confusion matrix

Rows are the expected verdict and columns are the pipeline's verdict.

| Expected | true | false | misleading | unverifiable |
|---|---|---|---|---|
| true | 17 | 0 | 0 | 0 |
| false | 1 | 19 | 1 | 0 |
| misleading | 3 | 9 | 8 | 0 |
| unverifiable | 2 | 1 | 4 | 0 |

## What the found claims were

| Category | Count |
|---|---|
| Matched a planted claim | 65 |
| Repeated a claim already found | 4 |
| A labelled non-claim | 2 |
| False detection | 0 |
| Real, but not labelled (not counted in precision) | 1 |
| Waiting for a decision (counted as wrong for now) | 0 |

## Latency

From a segment reaching claim detection to the claim's verdict. Includes rate-limit waits and excludes speech-to-text.

| Stage | Median | p90 |
|---|---|---|
| detection | 7.6 s | 8.4 s |
| retrieval | 1.6 s | 2.1 s |
| verification | 61.6 s | 100.6 s |
| total | 75.6 s | 112.6 s |

## Verdict accuracy by confidence

Of planted claims found. If confidence means anything, accuracy should rise with it.

| Confidence | Verdict accuracy |
|---|---|
| 90-100 | 78.3% (36/46, 95% CI 64-88%) |
| 70-89 | 42.1% (8/19, 95% CI 23-64%) |
| 50-69 | n/a |
| 0-49 | n/a |
