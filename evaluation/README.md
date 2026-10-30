# Evaluation

The evaluation set and scripts (AGENTS.md section 6). Kept separate from unit
tests.

- `datasets/`: conversations with planted true, false and misleading claims,
  plus the expected claims and verdicts for each.
- `scripts/`: Python scripts that run the backend pipeline over a dataset and
  report claim-detection precision/recall, verdict accuracy and end-to-end
  latency. Run them with the backend environment, for example
  `uv run --project backend python evaluation/scripts/<script>.py`.

The scripts call the real APIs, so they need `GROQ_API_KEY` and
`TAVILY_API_KEY` in `backend/.env`, and they count against the same
free-tier quotas as the app.

## Scripts

- `check_transcript.py <dataset.json> [--delay 1.0] [--verbose]` runs a text
  conversation through the pipeline, skipping speech-to-text:
  - Each segment arrives `--delay` seconds after the last.
  - Claims, verdicts and per-stage timings print as they arrive.
  - At the end it matches the claims found to the expected ones by text
    similarity, then prints precision, recall, verdict accuracy and latency.

  It's a smoke test: check the matches by eye.
- `transcribe_file.py <talk.wav>` streams a 16 kHz mono WAV through the
  speech-to-text stage only, as if it were live.

## Dataset format

One JSON file per conversation, with camelCase keys:

```json
{
  "title": "Weekend in Paris",
  "description": "Who's talking, how it was made, and what it tests.",
  "segments": ["Hey, how was your weekend?", "..."],
  "expectedClaims": [
    {
      "text": "The Eiffel Tower is about 500 metres tall.",
      "verdict": "false",
      "evidence": "It is 330 m tall including its antennas.",
      "sourceUrl": "https://en.wikipedia.org/wiki/Eiffel_Tower"
    }
  ]
}
```

- `segments` are what the transcriber would produce: roughly one stretch of
  speech each.
- `verdict` is one of `true`, `false`, `misleading` or `unverifiable`.
- `evidence` and `sourceUrl` back the expected verdict. Chatbot-generated
  conversations are fine, as long as their evidence is checked (AGENTS.md
  2.1).

The three files here are small hand-written smoke tests, not the evaluation
set.
