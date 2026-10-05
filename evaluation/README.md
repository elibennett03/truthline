# Evaluation

The evaluation set and scripts (AGENTS.md section 6). Kept separate from unit
tests.

- `datasets/`: conversations with planted true, false and misleading claims,
  plus the expected claims and verdicts for each.
- `scripts/`: Python scripts that run the backend pipeline over a dataset and
  report claim-detection precision/recall, verdict accuracy and end-to-end
  latency. Run them with the backend environment, for example
  `uv run --project backend python evaluation/scripts/<script>.py`.
