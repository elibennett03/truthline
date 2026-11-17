# MVP decisions and why (2026-10-21)

AGENTS.md section 2.1 logs each decision's outcome in one line. This file
gives the reasons, which AGENTS.md says belong in the PR description, so it
can be pasted into the PR for `feat/mvp-pipeline`. The three choices left
blank in the task (LLM model, search API, app state management) were
delegated to the AI agent building the MVP, on the condition that everything
stays free. Those are explained in full below. The other seven came from the
team and are only listed.

Status: work in progress. See "Progress" at the end.

## Branch base

`feat/mvp-pipeline` branches from `feat/whisper-prompt-context` (c56c1e6),
not `main`. The MVP needs the Groq Whisper transcriber, pause chunker and
rate limiter, which are still in open PRs #4 and #5. Once those merge, rebase
this branch onto `main` (or retarget its PR).

## Decided by the agent

### LLM: Groq `openai/gpt-oss-120b`, low reasoning effort, strict JSON schema

- **What's available.** On 2026-10-21, Groq's model list for our key has
  only three chat models: `openai/gpt-oss-120b`, `openai/gpt-oss-20b` and
  `qwen/qwen3.8-27b`. `llama-3.3-70b-versatile`, the example in the task, has
  been retired.
- **Same free limits.** All three have the same free-tier limits: 30
  requests/min, 1,000 requests/day, 8,000 tokens/min and 200,000 tokens/day,
  per model and per organisation. These come from
  console.groq.com/docs/rate-limits and match the `x-ratelimit-*` headers on
  real responses. Qwen also enforced an undocumented 1,000 output-tokens/min
  cap that counts `max_completion_tokens`.
- **Prototype test.** Each model ran the draft prompts over a 9-segment
  scripted chat (planted claims, a claim split across two chunks, pronouns,
  opinions, an anecdote and a repeat):

  | Model | Detection | Verdicts | Latency per call |
  |---|---|---|---|
  | gpt-oss-120b (reasoning `low`) | Every planted claim. Resolved "it" and "its designer". Skipped opinions, the anecdote and the repeat | 3/3 correct, with clear explanations | 0.45–1.25 s |
  | gpt-oss-20b (reasoning `low`) | Listed "They went to Paris." as a claim. One call failed with `json_validate_failed` despite strict mode | n/a | 0.25–1.5 s |
  | qwen3.8-27b (reasoning `none`) | Found no claims at all | n/a | 0.13–0.47 s |

- **Strict structured outputs** (`json_schema` with `strict: true`) work on
  all three, and Groq accepts Pydantic's `$defs`/`$ref` schemas. Groq can
  still reject a generation with a 400. The client turns that into an
  `LlmError`, like any other failure.
- **Temperature 0** keeps evaluation runs repeatable.
- **One model for both LLM stages** keeps the decision and the later
  provider comparison simple. Each stage takes its own `JsonLlm`, so
  detection can move to another model if the shared 8K tokens/min becomes
  the bottleneck. Each model has its own quota.

### Rate limits for the LLM

- **Shared limiters.** One request limiter (30/min, 1,000/day) and one token
  limiter (8,000/min, 200,000/day) are shared per model, like the Whisper
  one. `acquire()` now takes a cost, so a limiter can count tokens.
- **Token buckets, not the sliding window the task named.** This is a
  deliberate deviation. Groq's `x-ratelimit-reset-tokens` header is exactly
  the tokens used divided by 8,000/60 per second, so Groq refills
  continuously. With `SlidingWindowRateLimiter`, once a minute's 8,000
  tokens were out, the next call waited for the whole window: a smoke test
  stalled for 52 s. `TokenBucketRateLimiter` (same interface, in
  `rate_limit.py`) refills the way Groq does, and the same test waited
  5.7 s. The Whisper transcriber (open PR #4) still uses the sliding
  window; Groq's audio limits probably refill the same way, so switching it
  is a follow-up for the team.
- **Token estimate.** Tokens are estimated before each call as prompt
  characters / 4, plus 120 for the reply (measured replies, reasoning
  included, were 20–170 tokens). This was measured: Groq deducts
  what a call actually uses. A call with `max_completion_tokens=3000`
  consumed about 170 tokens of the per-minute budget.
- **No prompt caching.** Groq doesn't count cached tokens against the
  limits, but no cache hit happened in testing, even with a 1,450-token
  prompt. Prompts are therefore kept short, with no few-shot examples.
- **Budget per call.** A detection call is about 700 tokens and a
  verification about 1,000–1,600. That allows roughly 10 detection calls a
  minute, while dense speech produces about 10 segments a minute. The
  orchestrator therefore merges segments that queue up behind a slow call
  into one detection call, so it can't fall further and further behind.
- **Daily quota.** 1,000 requests/day is roughly 1–1.5 hours of continuous
  conversation per key per day. Each teammate's key has its own quota.

### Web search: Tavily (basic search)

- **Free.** The Researcher plan gives 1,000 credits a month with no credit
  card. A basic search costs 1 credit. A development key allows 100
  requests/min.
- **Built for LLM retrieval.** Each result comes with the most relevant
  snippet from the page (`chunks_per_source`), so there's no scraping step.
- **Alternatives ruled out:**
  - The Bing Search API was retired in August 2025.
  - Brave's free tier needs a card.
  - Google Programmable Search's whole-web option is being withdrawn.
  - DuckDuckGo has no official API.
  - The free tiers of Serper, SerpAPI and Exa are one-off credits or tiny.
  - Groq's built-in browser search would fold retrieval into the verifier
    and break the `EvidenceRetriever` stage.
- **Called with `httpx`.** The REST API is called directly, without the
  `tavily-python` SDK, which would pull in `requests` and `tiktoken`.
  `httpx` was already installed through `groq`, and it moves to the
  backend's runtime dependencies.
- **Settings:** 5 results per claim, 2 chunks per source, and snippets cut
  to 700 characters (the verifier prompt caps each at 1,000).
- **Needs a key.** `TAVILY_API_KEY` isn't in `backend/.env` yet. Sign up at
  app.tavily.com (free) and add it.

### App state management: plain `ChangeNotifier`

The MVP is one screen with a little state: session status, transcript and
claim cards. `ChangeNotifier` and `ListenableBuilder` ship with Flutter, so
there's no new dependency and no codegen. A fake repository is easy to swap
in for widget tests. Riverpod or Bloc can still be adopted later without
touching the domain or data layers.

## Decided by the team (2026-10-21)

1. Claim detection: LLM prompting.
2. LLM provider: Groq (model chosen above).
3. Verification: LLM with web retrieval.
4. Web search API: chosen above.
5. Transport: WebSocket. Audio goes up as binary frames, and updates come
   down as JSON text frames.
6. App state management: chosen above.
7. Routing: none for the MVP.
8. Dart serialization: manual `fromJson`/`toJson`.
9. Local persistence: none for the MVP. (Replaced on 2026-11-05: see `AGENTS.md`
   section 2.1.)
10. Demo hosting: a laptop on the LAN.

## Design choices worth a reviewer's look

- **Stream messages** (`pipeline/models.py`) are a union tagged by `type`:
  - `transcriptSegment`
  - `claimDetected` (`status: "checking"`)
  - `claimVerified` (`status: "verified"`, the `VerificationResult` and
    `timings`)
  - `error` (`fatal` true or false)

  The app sends `{"type": "stop"}` when the user stops listening.
  `backend/tests/fixtures/stream_messages.json` holds one message of each
  kind, written by the Pydantic models. The Dart tests will parse the same
  file, so the two sides can't drift apart silently.
- **Planned WebSocket protocol** for `/ws/fact-check`:
  - The app sends binary 16 kHz mono PCM16 frames, then the stop message.
  - The backend sends stream messages, and closes with code 1000 once every
    claim has its verdict, so stopping the mic doesn't lose the last claims.
  - An abrupt disconnect cancels all work still in flight.
- **Provider interface.** The LLM stages talk to a small interface,
  `JsonLlm` in `pipeline/llm.py`, so another provider can be compared later
  without touching them.
- **Claim detector:**
  - The prompt includes the last 3 segments as context and the last 20
    claims found.
  - Exact repeats (ignoring case and punctuation) are dropped in code.
  - There is deliberately no fuzzy matching. "Built in 1889" and "built in
    1887" are 97% similar but are different claims.
  - A rule tells the model to leave a sentence that a chunk cuts off for the
    next chunk. In the prototype, the model pulled half a claim out of a
    chunk that ended mid-sentence.
- **Failure handling.** Every claim always gets a verdict:

  | Failure | Result |
  |---|---|
  | Search fails | Unverifiable, "The web search failed…" |
  | No sources found | Unverifiable |
  | LLM fails or gives an unparseable reply | Unverifiable |
  | Detection fails | Non-fatal error message, and the session carries on |
  | Speech-to-text fails (for example, a used-up quota) | Fatal error, but claims already heard still get verdicts |

- **Timings per claim:** `detectionMs`, `retrievalMs`, `verificationMs`, and
  `totalMs`, which runs from the segment's arrival to the verdict. STT time
  is logged by the transcriber but isn't in `totalMs` yet.

## Smoke-test results (real Groq, no web search yet)

`evaluation/scripts/check_transcript.py` ran over the three sample
conversations in `evaluation/datasets/` (20 planted claims). There's no
Tavily key yet, so a scratch harness replaced the retriever with one that
finds nothing, and every verdict came out unverifiable. These runs test
claim detection only.

- **Recall** was 100% in all 11 runs: every planted claim was found,
  including both claims split across two segments and every pronoun
  reference.
- **Precision** ranged from 75% to 100%. The extras were:
  - the speakers' own anecdotes ("They went to Paris.");
  - remarks about the show itself;
  - a speaker's correction of a claim already found ("Vikings did not wear
    horned helmets").

  Prompt rules for each now exist, though they don't catch every case.
- **Prompt examples.** The ones that echoed the sample conversations were
  replaced, so they can't flatter the scores.
- **Latency per claim**, with the token bucket and detection at about
  1 claim per 1.7 s: median 0.6–2.3 s, worst 3.1 s. The fixed 52 s stall is
  gone.
- **Reasoning effort.** Detection at `medium` was tried:
  - it fixed the anecdote and pronoun slips in the travel chat (3/3 runs at
    100%);
  - it added extras elsewhere;
  - it costs about 20% more tokens and 0.4 s per call.

  With no clear win, both stages stay on `low`. Compare this properly on
  the evaluation set.
- **Daily quota.** These runs used most of the day's 200,000-token Groq
  quota. Prompt tuning should move to the real evaluation set, with a
  budget.

## Packages

- Backend: `httpx` moves from a dev to a runtime dependency (see Tavily
  above).
- App (added with `flutter pub add`):
  - `record` 7.1.2 streams raw PCM16 from the mic on Android and iOS. Maintained,
    160/160 pub points.
  - `web_socket_channel` 3.0.3 is the Dart team's WebSocket client.
  - `url_launcher` 6.3.3 opens source links.
  - `web_socket` 1.0.1 (Dart team) is a dev dependency, for the in-memory
    WebSockets used in the repository tests.

  `permission_handler` isn't needed, because `record` requests the mic
  permission itself.

## Environment notes

- **Flutter version.** `pubspec.yaml` needs Dart `^3.13.4`, and the project
  was created with Flutter 3.47.5. Flutter 3.47.4 (Dart 3.13.3) can't build
  it. Run `flutter upgrade`; current stable is 3.47.7 with Dart 3.13.5.
- **Backend in WSL2, app from Windows.** With the backend running in WSL2
  (NAT networking), the simplest way to reach it from an Android phone on
  USB is `adb reverse tcp:8000 tcp:8000` plus
  `--dart-define=BACKEND_URL=http://127.0.0.1:8000`. Reaching it over the
  LAN from WSL2 needs a `netsh portproxy` and a firewall rule, or mirrored
  networking.

## Progress (2026-10-21, end of day)

Done, committed and green:
- **Backend:** 122 tests pass and ruff is clean.
  - Cost-aware limiters, sliding window and token bucket
  - Groq JSON LLM client
  - LLM claim detector, Tavily retriever, LLM verifier
  - Stream messages and the shared fixture
  - Orchestrator and pipeline factory
  - The `/ws/fact-check` WebSocket
  - The evaluation smoke-test script and 3 sample conversations
- **App:** 44 tests pass and analyze reports 0 issues.
  - Domain models parsed from the backend fixture, and the session logic
  - The WebSocket and mic repository
  - The `ChangeNotifier` controller
  - The screen: mic button, transcript strip, claim cards
  - `--dart-define=BACKEND_URL`
  - Android and iOS mic, network and cleartext config
- **Docs:** AGENTS.md (2.2, 3, 4.1, 4.2), and the root, backend and
  evaluation READMEs.

Live path, checked over a real WebSocket with real Groq APIs:
- **Real server.** uvicorn started with the AGENTS.md command (on
  `--port 8010`, because another local project already listens on 8000).
  - `GET /health` returned `{"status":"ok"}`.
  - With no Tavily key, the WebSocket sent a fatal error naming the key and
    closed with 1011, as designed.
- **Same app, search stubbed out.** A 24 s Windows-TTS WAV (16 kHz mono)
  was streamed in real time, 100 ms per frame.
  - The pause chunker cut it into one chunk per sentence, and Whisper took
    0.44–0.77 s per chunk.
  - The detector found the three planted claims 0.4–1.25 s after each
    transcript line. It skipped the small talk, the "we went to Paris"
    anecdote and the opinion, dropped the "The guide said" attribution, and
    resolved "it".
  - After the stop message, the last sentence was transcribed and the
    backend closed with 1000.
  - The verdicts were unverifiable, as expected without search.

Android build: `flutter build apk --debug` succeeds with Flutter 3.47.7,
AGP 9.1, Kotlin 2.4, `record` and `url_launcher`. The APK's merged manifest
has `INTERNET`, `RECORD_AUDIO` and, in debug, `usesCleartextTraffic`. The
iOS build hasn't been tried, since it needs a Mac.

A bug fix from review: if the backend ended a session while the phone's
microphone was still starting (as it does at once when an API key is
missing), the microphone stayed on. The repository now stops it, and a
regression test covers it.

Still to do:
1. **Add `TAVILY_API_KEY` to `backend/.env`** (free at app.tavily.com), then
   run `check_transcript.py` on a dataset to check verdicts with real
   sources. Nothing so far has exercised Tavily or verification on real
   evidence.
2. **Run the app on a phone** with an up-to-date Flutter (see Environment
   notes).
3. **Known gaps:**
   - If the backend never closes after Stop, the app stays on "Finishing
     checks…": there's no timeout or cancel button yet.
   - Transcription time isn't in the per-claim timings; it's only logged.
   - The Whisper limiter is still a sliding window.
