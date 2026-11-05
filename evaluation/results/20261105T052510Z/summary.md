# Evaluation run 20261105T052510Z (baseline)

**Provisional.** Don't report these numbers as final yet:

- Conversations not finished: sports_bar, tech_talk, true_crime, unsolved_journeys.
- 14 of 14 conversations don't have two teammates' review yet.
- 6 found claims still need a decision.

10 conversations, model `openai/gpt-oss-120b`, input: text.

| Metric | Result |
|---|---|
| **% correct** (planted claims found with the right verdict) | **67.2% (39/58, 95% CI 54-78%)** |
| Verdict accuracy (of planted claims found) | 70.9% (39/55, 95% CI 58-81%) |
| Detection recall (planted claims found) | 94.8% (55/58, 95% CI 86-98%) |
| Detection precision (found claims that were planted) | 88.7% (55/62, 95% CI 78-94%) |

## By expected verdict

| Expected verdict | % correct | Verdict accuracy | Recall |
|---|---|---|---|
| true | 93.8% (15/16, 95% CI 72-99%) | 100.0% (15/15, 95% CI 80-100%) | 93.8% (15/16, 95% CI 72-99%) |
| false | 94.7% (18/19, 95% CI 75-99%) | 100.0% (18/18, 95% CI 82-100%) | 94.7% (18/19, 95% CI 75-99%) |
| misleading | 33.3% (6/18, 95% CI 16-56%) | 35.3% (6/17, 95% CI 17-59%) | 94.4% (17/18, 95% CI 74-99%) |
| unverifiable | 0.0% (0/5, 95% CI 0-43%) | 0.0% (0/5, 95% CI 0-43%) | 100.0% (5/5, 95% CI 57-100%) |

## Confusion matrix

Rows are the expected verdict and columns are the pipeline's verdict.

| Expected | true | false | misleading | unverifiable |
|---|---|---|---|---|
| true | 15 | 0 | 0 | 0 |
| false | 0 | 18 | 0 | 0 |
| misleading | 0 | 11 | 6 | 0 |
| unverifiable | 1 | 1 | 3 | 0 |

## What the found claims were

| Category | Count |
|---|---|
| Matched a planted claim | 55 |
| Repeated a claim already found | 0 |
| A labelled non-claim | 1 |
| False detection | 0 |
| Real, but not labelled (not counted in precision) | 0 |
| Waiting for a decision (counted as wrong for now) | 6 |

## Latency

From a segment reaching claim detection to the claim's verdict. Includes rate-limit waits and excludes speech-to-text.

| Stage | Median | p90 |
|---|---|---|
| detection | 7.3 s | 8.3 s |
| retrieval | 1.3 s | 1.8 s |
| verification | 51.8 s | 85.6 s |
| total | 63.9 s | 98.3 s |
