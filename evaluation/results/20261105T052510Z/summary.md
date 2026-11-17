# Evaluation run 20261105T052510Z (baseline)

**Provisional.** Don't report these numbers as final yet:

- 14 of 14 conversations don't have two teammates' review yet.
- Match decisions a teammate hasn't confirmed: 11 by claude.
- Real claims not labelled in the dataset yet: 1.

14 conversations, model `openai/gpt-oss-120b`, input: text.

| Metric | Result |
|---|---|
| **% correct** (planted claims found with the right verdict) | **64.7% (55/85, 95% CI 54-74%)** |
| Verdict accuracy (of planted claims found) | 64.7% (55/85, 95% CI 54-74%) |
| Detection recall (planted claims found) | 100.0% (85/85, 95% CI 96-100%) |
| Detection precision (found claims that were planted) | 92.4% (85/92, 95% CI 85-96%) |

## Does it catch wrong claims?

Whether a claim is flagged, whatever the exact label. Flagged means called false or misleading.

| Metric | Result |
|---|---|
| Wrong claims flagged (planted false and misleading claims) | 95.8% (46/48, 95% CI 86-99%) |
| False claims called true (of those found) | 0.0% (0/25, 95% CI 0-13%) |
| True claims flagged (of those found) | 0.0% (0/22, 95% CI 0-15%) |

## By expected verdict

| Expected verdict | % correct | Verdict accuracy | Recall |
|---|---|---|---|
| true | 100.0% (22/22, 95% CI 85-100%) | 100.0% (22/22, 95% CI 85-100%) | 100.0% (22/22, 95% CI 85-100%) |
| false | 100.0% (25/25, 95% CI 87-100%) | 100.0% (25/25, 95% CI 87-100%) | 100.0% (25/25, 95% CI 87-100%) |
| misleading | 30.4% (7/23, 95% CI 16-51%) | 30.4% (7/23, 95% CI 16-51%) | 100.0% (23/23, 95% CI 86-100%) |
| unverifiable | 6.7% (1/15, 95% CI 1-30%) | 6.7% (1/15, 95% CI 1-30%) | 100.0% (15/15, 95% CI 80-100%) |

## Confusion matrix

Rows are the expected verdict and columns are the pipeline's verdict.

| Expected | true | false | misleading | unverifiable |
|---|---|---|---|---|
| true | 22 | 0 | 0 | 0 |
| false | 0 | 25 | 0 | 0 |
| misleading | 2 | 14 | 7 | 0 |
| unverifiable | 3 | 3 | 8 | 1 |

## What the found claims were

| Category | Count |
|---|---|
| Matched a planted claim | 85 |
| Repeated a claim already found | 3 |
| A labelled non-claim | 4 |
| False detection | 0 |
| Real, but not labelled (not counted in precision) | 1 |
| Waiting for a decision (counted as wrong for now) | 0 |

## Latency

From a segment reaching claim detection to the claim's verdict. Includes rate-limit waits and excludes speech-to-text.

| Stage | Median | p90 |
|---|---|---|
| detection | 7.4 s | 8.3 s |
| retrieval | 1.4 s | 1.9 s |
| verification | 54.0 s | 89.4 s |
| total | 66.1 s | 99.4 s |
