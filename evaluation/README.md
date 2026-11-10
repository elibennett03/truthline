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

- `run_evaluation.py [--label name] [--only a b] [--resume id]` runs the pipeline
  over the ground-truth conversations and saves the raw output in
  `results/<run id>/`. It calls the real APIs. See "Running an evaluation".
- `score_run.py <run id> [--review]` scores a run with no API calls, writing
  `scores.json`, `claims.csv` and a report-ready `summary.md` to the run's folder.
- `run_evaluation.py --split tune` and `score_run.py <run id> --split held-out`
  use one half of `datasets/split.json`. Tune prompts only against the `tune`
  half, and report results on the `held-out` half, so a prompt isn't scored on
  the conversations it was fitted to. A split score goes in
  `results/<run id>/<half>/`, and `compare_runs.py` takes that path as a run id.
- `compare_runs.py <run id> <run id>` puts scored runs side by side. It refuses
  runs over different conversations.

- `synthesize_audio.py [--only a b]` speaks each conversation with Windows' voices
  and also makes a noisy copy.
- `transcribe_dataset.py <condition>` transcribes each conversation's audio once
  and saves what speech-to-text heard. It calls the real Groq API.
- `measure_stt_impact.py --text <id> --audio <id> --repeat <id> --condition <name>`
  reports how transcription errors changed the results, with no API calls.

The tests for these scripts make no API calls:
`uv run --project backend pytest evaluation/tests`.

## Running an evaluation

```bash
uv run --project backend python evaluation/scripts/run_evaluation.py --label baseline
uv run --project backend python evaluation/scripts/score_run.py <run id> --review
```

- **Quota:** one conversation uses about 15,000 to 18,000 Groq tokens and about 7
  Tavily credits, so a run of all 16 uses up to about 290,000 tokens. That's more
  than a free key's 200,000 a day, so expect a run to take two days on one key.
- **Latency on the free tier:** the 8,000 tokens-a-minute limit makes verification
  queue up, so free-tier latency mostly measures rate-limit waits.
- **Stopping and resuming:** a conversation where anything failed is retried once,
  then the run stops and tells you how to continue. `--resume <run id>` skips
  finished conversations and works with another teammate's key
  (`GROQ_API_KEY=... uv run ...`), as long as the partial results are committed
  or copied over.
- **Failures never count as answers:** the pipeline reports a failed check as
  `unverifiable`, so the runner catches those and doesn't score them.
- **Pace:** segments arrive at the speed of speech by default, and the pace is part
  of the run. Change it with `--delay`.

### How claims are matched

- Wording at least 80% similar to one planted claim, and clearly closer to it than
  to any other, matches automatically.
- Everything else waits for a person. `score_run.py --review` asks what each claim
  is: a planted claim, a non-claim, a false detection, or a real claim the dataset
  doesn't have yet (add those to the dataset). Answers go in `match_decisions.json`,
  so every run is judged the same way. Commit that file.
- An entry with `decidedBy` came from an agent, and keeps the run provisional. To
  confirm it, check the ruling and delete that field.

### What the numbers mean

- **% correct** is the headline: planted claims both found and given the right
  verdict, out of all planted claims. A missed claim counts as wrong.
- **Verdict accuracy** only looks at planted claims that were found.
- **Wrong claims flagged** is the share of planted false and misleading claims
  that were called false or misleading: the user was told the claim is wrong,
  even if the label wasn't the exact one. It's looser than % correct, so report
  the two together. Unverifiable claims aren't part of it.
- **Precision** is the share of found claims that were planted. Repeats, non-claims
  and undecided claims count against it. Real unlabelled claims aren't counted.
- **Latency** runs from a segment reaching claim detection to the claim's verdict.
  It includes rate-limit waits and doesn't include speech-to-text yet (#14).

`summary.md` says **provisional** until every conversation has finished and has two
reviews, every claim is decided, and the run used one committed version of the
pipeline (commits that don't touch `backend/src` don't count).
Fixing a label only needs a re-score. Changing what's said in a conversation means
running that conversation again.

Commit the runs behind any reported numbers, including `raw/`.

## Measuring transcription errors

Each conversation can have audio in `audio/<dataset>/`, which git ignores because of
its size. A *condition* is the name of the file:

| Condition | File | What it is |
|---|---|---|
| `tts` | `tts.wav` | Windows' voices, taking turns |
| `tts_noisy` | `tts_noisy.wav` | The same, with white noise 10 dB below the speech |
| `recorded` | `recorded.wav` | A teammate's recording, 16 kHz mono 16-bit (`ffmpeg -i in -ar 16000 -ac 1 recorded.wav`) |

Generate or add the audio, then:

```bash
uv run --project backend python evaluation/scripts/synthesize_audio.py
uv run --project backend python evaluation/scripts/transcribe_dataset.py tts
uv run --project backend python evaluation/scripts/run_evaluation.py --label tts --transcripts tts
uv run --project backend python evaluation/scripts/run_evaluation.py --label repeat
uv run --project backend python evaluation/scripts/score_run.py <run id> --review
uv run --project backend python evaluation/scripts/measure_stt_impact.py \
    --text <baseline id> --audio <tts id> --repeat <repeat id> --condition tts
```

- **Transcribe once, then replay.** Saved transcripts mean a later LLM or search
  failure never repeats the Whisper calls. Commit them, under `results/stt/`. To
  check replay against the real thing, `run_evaluation.py --live-audio tts` sends
  the WAV through the whole pipeline.
- **The repeat run is the noise floor.** Search results and LLM answers vary between
  runs, so a changed verdict doesn't by itself prove a transcription error caused it.
  Only changes beyond the noise floor count.
- **Word error rate doesn't count different spellings of the same words,** such as
  "nineteen twenty-four" and "1924", or "colour" and "color".
- **Synthetic speech is easy to hear.** Report it as synthetic, and use team
  recordings for the real-speech figure.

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
