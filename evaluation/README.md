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
- `validate_datasets.py [--require-reviewed]` checks the ground-truth files and
  prints how far they are towards the target. It needs no API keys.

The tests for these scripts make no API calls:
`uv run --project backend pytest evaluation/tests`.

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

The three files directly in `datasets/` are small hand-written smoke tests, not
the evaluation set.

## Ground-truth dataset

`datasets/ground_truth/` is the evaluation set. The target is 16 conversations
and about 90 claims: 10 chatbot-generated, 4 scripted and 2 natural, with
roughly 25 each of True, False and Misleading and 15 Unverifiable.

Each file uses the format above, plus these fields:

```json
{
  "origin": "chatbot",
  "expectedClaims": [
    { "id": "c1", "segments": [4, 5], "...": "the fields above" }
  ],
  "nonClaims": [
    { "text": "I love this museum", "segments": [0], "kind": "opinion" }
  ],
  "reviewedBy": [{ "name": "A Teammate", "date": "2026-11-05" }],
  "disputes": [
    { "item": "c1", "note": "What was disagreed on.", "outcome": "How it ended." }
  ]
}
```

- `origin` is `chatbot`, `scripted` or `natural`, and must be honest about who
  wrote the conversation.
- `segments` lists the zero-based segments an item is said in.
- `nonClaims` holds what the detector should skip. `kind` is `opinion`,
  `anecdote`, `smallTalk`, `reaction` (such as "that can't be right") or `repeat`
  (a claim already made). `text` must be quoted from its segments.
- Every segment must be covered by at least one claim or non-claim.

### Choosing a verdict

Use the same definitions as the verifier
(`backend/src/truthline_backend/pipeline/llm_claim_verifier.py`):

| Verdict | Use it when | Example |
|---|---|---|
| `true` | Reliable sources support the claim as stated. | Venus is the hottest planet. |
| `false` | Reliable sources contradict it. | Sydney is the capital of Australia. |
| `misleading` | It has real truth in it but distorts it: exaggerated, missing context that changes its meaning, or partly wrong. | Olympic gold medals are basically solid gold. |
| `unverifiable` | It's specific and public, but reliable sources don't settle it. The evidence says why. | Jack the Ripper was Aaron Kosminski. |

Use `false` when the core of a claim is simply wrong and `misleading` when
someone could defend part of it. Don't plant predictions or personal stories as
`unverifiable` claims, because the detector skips those by design.

### Reviewing a file

Two different teammates check every label in a file, then each adds themselves to
`reviewedBy`:

1. Open each `sourceUrl` and confirm the page supports `evidence` and `verdict`.
2. Read each segment and confirm its claims and non-claims are labelled correctly.
3. If you disagree, talk it over with the author, correct the label if needed and
   record what happened in `disputes`.

### Adding a natural conversation

1. Record a real conversation, with everyone's consent.
2. Transcribe it with `transcribe_file.py` and correct the text by hand. The
   corrected text goes in `segments`.
3. Label it as above with `"origin": "natural"`, then run `validate_datasets.py`.

Keep the audio out of git.
