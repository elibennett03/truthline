# AGENTS.md

This is the single source of instructions for every AI coding agent working on
Truthline (Claude Code, Codex, Cursor, Copilot, Gemini, and others). Tool-specific
files such as `CLAUDE.md` and `GEMINI.md` only import this file. **Edit this
file, not those.**

Humans should read it too. It is the team's shared blueprint.

> **Status labels:** [Decided] | [Proposed] default (follow it until the team
> changes it) | [Open] (do not decide this yourself; ask a human)

---

## 1. Project overview

- **What:** [Decided] Truthline is a real-time AI fact checker. It listens to
  a conversation, transcribes it, detects checkable factual claims (skipping
  opinions, small talk and asides), verifies each claim against web sources
  with an LLM, and shows it on screen with a verdict, a short explanation and
  source links.
- **Verdicts:** [Decided] exactly four: True, False, Misleading, Unverifiable.
- **Context:** [Decided] University group project. Team: Alejandro Moya,
  Andrew Johnson, Adam Ryan, Eli Bennett, Abdullah Javed.
- **Platforms:** [Decided] Android and iOS (`android/`, `ios/`), plus a
  Chromium browser extension in `extension/` (plain JavaScript, a second thin
  client of the same backend). Don't add web, desktop or other platform
  folders unless the team asks for them.
- **Language / SDK:** [Decided] App: Dart `^3.13.4`, Flutter stable channel.
  Backend and evaluation: Python 3.12+, managed with `uv`, FastAPI.

### 1.1 Scope and priorities

[Decided] (per professor feedback): **build one
complete end-to-end solution first**, using the top-priority option at every
pipeline stage. Comparisons between alternatives come only after that works.
Agents must not build a second option for a stage until the team says the
end-to-end MVP is done.

| Priority | Scope |
|---|---|
| 1. MVP | Live audio -> transcript -> claim detection -> web-retrieval verification -> claim cards on screen |
| 2. Experiments | Alternative options per stage (section 4.3), compared on the evaluation set |
| 3. Stretch | Other input modes: paste a website/YouTube link, paste a raw transcript, type a single claim. Bias and logical-fallacy detection (a separate output type, not new verdicts) |

## 2. Decisions and data models

### 2.1 Decision log

One line per decision, outcome only. The reasons go in the PR description.
When the team settles an [Open] item, add a line here and update that item in
the same PR. Never change a [Decided] item without the team agreeing. If a
task conflicts with one, **stop and ask**.

- 2026-09-29: Build one complete end-to-end pipeline first; comparisons come
  after (professor feedback, section 1.1).
- 2026-09-29: Chatbot-generated conversations with mixed facts and their
  evidence are acceptable evaluation data (professor feedback).
- 2026-09-29: `AGENTS.md` is the only agent-instruction file. `CLAUDE.md` and
  `GEMINI.md` just import it.
- 2026-10-01: The pipeline runs in a Python (FastAPI) backend in `backend/`.
  The Flutter app is a thin client: it captures input, streams it to the
  backend and renders claim cards. API keys live only on the backend.
- 2026-10-01: Evaluation set and scripts live in `evaluation/`, in Python,
  reusing the backend pipeline.
- 2026-10-01: Bias and fallacy detection is a stretch goal, not part of the
  MVP.
- 2026-10-10: Speech-to-text priority 1 is the Groq Whisper API
  (`whisper-large-v3`), run on the backend. The app streams raw mic audio
  (16 kHz, mono, 16-bit PCM). The backend cuts it into chunks at the
  speaker's pauses (at most 10 s each) and transcribes each chunk.
- 2026-10-10: A stage can be implemented as soon as its own priority 1 is
  logged here. Other stages don't have to be decided first.
- 2026-10-21: Claim detection priority 1 is LLM prompting.
- 2026-10-21: LLM provider priority 1 is Groq with `openai/gpt-oss-120b`
  (reasoning effort `low`), returning JSON through strict structured outputs.
  It is used for both claim detection and verification.
- 2026-10-21: Verification priority 1 is an LLM with web retrieval.
- 2026-10-21: The web search API is Tavily (basic search). Its key is
  `TAVILY_API_KEY` in `backend/.env`.
- 2026-10-21: The app <-> backend transport is a WebSocket. Audio goes up as
  binary frames, and claim updates come down as JSON text frames.
- 2026-10-21: App state management is plain `ChangeNotifier`, with no package.
- 2026-10-21: No routing package for the MVP (one screen, plain `Navigator`).
- 2026-10-21: Dart JSON serialization is manual `fromJson`/`toJson`, with no
  codegen.
- 2026-10-21: No local persistence for the MVP (replaced on 2026-11-05, below).
- 2026-10-21: Demos run the backend on a laptop on the LAN
  (`uvicorn --host 0.0.0.0`).
- 2026-11-05: The user study is dropped, because the team doesn't have the time
  or people to run it. Usefulness and distraction aren't measured.
- 2026-11-05: Past fact checks are saved on the phone, replacing "No local
  persistence for the MVP": one JSON file on the device, the newest 50 sessions.
  The history screens use plain `Navigator`, still with no routing package.
- 2026-11-05: Each verdict has a confidence from 0 to 100, blending the LLM's
  own number with the quality and number of the sources it cited. Source quality
  comes from the Lin et al. (2023) domain ratings, as Ground News has no public
  API. The card says "confident", not "accurate", because it isn't measured.
- 2026-11-06: The app has a theme setting (match phone, light or dark), saved in
  a one-word file in the app support folder, replacing the "follows the phone"
  rule. The dark theme uses the near-black blue palette from the launch video.
- 2026-11-27: A Chromium browser extension (`extension/`) is a second thin
  client. It uses the same `/ws/fact-check` WebSocket and `/link-text` API as
  the app, can check the microphone or a browser tab's audio, and holds no API
  keys.

### 2.2 Data models

- [Decided] The Pydantic models in `backend/src/truthline_backend/pipeline/models.py`
  are the source of truth for pipeline data and the app <-> backend API.
  The Dart model classes in `lib/features/*/domain/` mirror them. There's no
  separate schema document. Read the code. A change to one side must update
  the other in the same PR.
- [Decided] Verdicts are exactly True, False, Misleading and Unverifiable.
  Don't add, remove or rename any.
- [Proposed] JSON keys use `camelCase`. Timestamps are UTC, serialized as
  ISO-8601.
- [Proposed] Formats that cross a boundary the compiler can't check (the JSON
  you ask an LLM to return, and the app <-> backend API) are defined in one
  place with their parsing code and a test that covers them: Pydantic models
  on the backend, and one Dart file per feature on the app side.
- [Proposed] The stream messages have one shared example of each kind,
  `backend/tests/fixtures/stream_messages.json`. A backend test checks that
  the Pydantic models still write exactly that, and the app's tests parse the
  same file, so a change to one side that isn't mirrored fails a test.

## 3. Commands

They must all pass before you call a task done. Run the checks for every
part you touched.

App (from the repo root):

```bash
flutter pub get          # install dependencies
dart format .            # format (unformatted code counts as failing)
flutter analyze          # static analysis, must report 0 issues
flutter test             # run all tests
flutter run              # run on a connected device/emulator (backend at 10.0.2.2:8000, the emulator's host)
flutter run --dart-define=BACKEND_URL=http://<host>:<port>   # use another backend
```

Backend (from `backend/`):

```bash
uv sync                                               # install dependencies
uv run ruff format .                                  # format
uv run ruff check .                                   # lint, must report 0 issues
uv run pytest                                         # run all tests
uv run uvicorn truthline_backend.api.app:app --reload # run locally on :8000
```

To reach a local backend from a physical phone, run uvicorn with
`--host 0.0.0.0` and point the app at your machine's LAN IP with
`--dart-define=BACKEND_URL=http://<LAN IP>:8000`. An Android phone on USB can
skip the LAN instead: run `adb reverse tcp:8000 tcp:8000` and use
`BACKEND_URL=http://127.0.0.1:8000`. With the backend in WSL2, the USB route is
the easy one, because WSL2's default NAT networking doesn't expose ports to
the LAN.

Evaluation (from the repo root). These call the real APIs, so they need the
keys in `backend/.env`:

```bash
uv run --project backend python evaluation/scripts/check_transcript.py evaluation/datasets/travel_chat.json  # text conversation -> claims, verdicts, timings
uv run --project backend python evaluation/scripts/transcribe_file.py talk.wav                              # speech-to-text only
uv run --project backend python evaluation/scripts/validate_datasets.py                                     # check the ground-truth files (no API keys)
uv run --project backend python evaluation/scripts/run_evaluation.py --label baseline                       # run every ground-truth conversation (uses a lot of quota; --resume <id> continues)
uv run --project backend python evaluation/scripts/score_run.py <run id> --review                           # % correct, precision/recall, confusion matrix, latency (no API keys)
uv run --project backend python evaluation/scripts/run_evaluation.py --split tune --label <what changed>    # only the half prompts may be tuned on (--split held-out: the half results are reported on)
uv run --project backend python evaluation/scripts/score_run.py <run id> --split held-out                   # score one half of a run, into <run id>/held-out/ (no API keys)
uv run --project backend python evaluation/scripts/compare_runs.py <run id> <run id>                        # compare scored runs side by side (no API keys)
uv run --project backend python evaluation/scripts/check_calibration.py <run id> --split tune --fit         # refit confidence calibration on the tune half (--split held-out to check it; no API keys)
uv run --project backend python evaluation/scripts/synthesize_audio.py                                      # conversations -> speech, clean and noisy (Windows voices)
uv run --project backend python evaluation/scripts/transcribe_dataset.py tts                                # save what speech-to-text heard for a condition
uv run --project backend python evaluation/scripts/measure_stt_impact.py --text <id> --audio <id> --repeat <id> --condition tts  # how transcription errors changed results (no API keys)
uv run --project backend pytest evaluation/tests                                                            # evaluation unit tests (no API keys)
uv run --project backend ruff check --config backend/pyproject.toml evaluation/                             # lint (and `ruff format`) with the backend's rules
```

## 4. Architecture

### 4.1 Folder structure [Proposed]

Repo layout:

```
lib/ test/ android/ ios/ # Flutter app (thin client)
extension/               # Chromium browser extension (thin client, plain JavaScript)
backend/                 # Python backend: runs the pipeline, holds API keys
  src/truthline_backend/
    api/                 # FastAPI app, the /ws/fact-check streaming endpoint and /link-text
    pipeline/            # models.py, stages.py (interfaces), llm.py (LLM interface),
                         # orchestrator.py, factory.py, one module per stage option,
                         # data/ (source quality ratings, with their citation)
  tests/                 # mirrors src/truthline_backend/ (fakes.py: fake stages; fixtures/: shared with the app)
evaluation/
  datasets/              # smoke-test conversations with planted claims + expected answers (JSON)
    ground_truth/        # the evaluation set: fully labelled conversations
    split.json           # which of them prompts may be tuned on, and which are kept for reporting
  scripts/               # metric scripts that run the backend pipeline
  audio/                 # conversations as speech (git-ignored)
  results/               # one folder per run: raw output, scores and summary; stt/: saved transcripts
  match_decisions.json   # people's rulings on claims that didn't match automatically
  tests/                 # unit tests for those scripts (no real API calls)
docs/                    # write-ups, such as the reasons behind decisions
```

The Flutter app is organised feature-first:

```
lib/
  main.dart              # entry point only: bootstrap + runApp
  app/                   # App widget, routing, theme, global config
  core/                  # cross-feature code: utils, constants, errors, base widgets
  features/
    <feature_name>/
      data/              # repositories, data sources, DTOs
      domain/            # models/entities, business logic
      presentation/      # screens, widgets, state (controllers/notifiers)
test/                    # mirrors lib/ exactly (lib/features/x/foo.dart -> test/features/x/foo_test.dart)
```

The MVP has one feature, `fact_check`.

Rules:
- A feature must not import another feature's `data/` or `presentation/`
  internals. Anything shared goes in `core/` or is exposed through the other
  feature's `domain/`.
- Widgets don't call data sources directly. The flow is
  **presentation -> domain -> data**.

### 4.2 Fact-checking pipeline [Decided]

```
           app                |                     backend
input source -> (Transcriber) | -> (Transcriber) -> ClaimDetector -> EvidenceRetriever -> ClaimVerifier
(mic audio)                   |                     (claims)         (sources)            (verdict + explanation)
                              |                                                                |
UI (claim cards) <------------+---------------- streamed claim updates ------------------------+
```

- The pipeline runs on the backend. Each stage is an abstract base class in
  `backend/src/truthline_backend/pipeline/stages.py` (`Transcriber`,
  `ClaimDetector`, `EvidenceRetriever`, `ClaimVerifier`), with one subclass
  per implementation in its own module. That's how the section 4.3
  alternatives can be swapped in for experiments without touching the app or
  the other stages.
- The `Transcriber` runs on whichever side the chosen STT option needs:
  on-device recognition runs in the app (a Dart `Transcriber` in its
  `domain/`/`data/` layers) and sends text segments; Whisper or a commercial
  API runs on the backend and the app streams raw audio, which the backend
  cuts into chunks at pauses (`pipeline/pause_chunker.py`).
- The app never calls LLM, search or STT APIs directly. It talks only to the
  backend, through a repository in a feature's `data/` layer.
- Every input mode, including the stretch ones, turns into transcript text
  before claim detection. Stages after the transcriber must not care where
  the text came from.
- The pipeline is streaming. Claims appear as they are detected, and each
  claim updates in place from "checking" to its final verdict. Don't block
  the UI waiting for the whole conversation.
- [Proposed] The LLM stages call the model through `JsonLlm`
  (`pipeline/llm.py`), so the LLM provider can be swapped and compared like a
  stage option. Each stage's LLM JSON format is a Pydantic model next to its
  parsing code, and is sent to the provider as the JSON schema to follow.
- [Proposed] `pipeline/orchestrator.py` (`FactCheckPipeline`) runs the stages
  for one conversation:
  - Detection takes one segment at a time, in order. Segments that queue up
    behind a slow call (such as one held back by rate limits) are detected
    together, up to 2,000 characters at a time.
  - Each claim is retrieved and verified in its own task.
  - Every claim gets a verdict. If a stage fails, the verdict is unverifiable
    and the explanation says why.
  - A verdict's `confidence` is the LLM's own number, lowered by up to 30% if
    the evidence is weak (`pipeline/source_quality.py`). Evidence goes by the
    best cited site's rating, a little lower with a single source, so good sources
    leave the number alone. Unverifiable verdicts keep the LLM's number, and a
    failed check has none. The factors are a judgement call, and `score_run.py`
    reports verdict accuracy by confidence to test them.
  - That number is then calibrated (`pipeline/calibration.py`): mapped through
    points fit on the tune half of the evaluation set, so the confidence shown
    is close to how often such verdicts were right. Unverifiable verdicts are
    left alone. `check_calibration.py` refits the points and checks them on
    the held-out half. The number before calibration isn't sent to the app.
  - If the LLM's quota is used up (`LlmQuotaError`, such as a daily limit), an
    `error` message says so once, and the session stops making API calls.
  - [Proposed] Alongside the verdict, the verifier's LLM rates politically
    charged claims (`politicalBias`: a topic, a `left`/`neutral`/`right` lean
    of the wording and a reason) and flags a clear logical fallacy
    (`fallacy`: one of a short fixed list, with a reason). Both are optional
    estimates, separate from the four verdicts, and say nothing about the
    speaker (stretch goals, #25 and #51).

  `pipeline/factory.py` builds it from each stage's priority 1.
- [Proposed] The app saves each session as it goes through `SessionHistory`
  (`domain/`), kept in a JSON file by `JsonFileSessionHistory` (`data/`). The
  backend keeps no history.
- [Proposed] A link (web page or YouTube) becomes text through `POST /link-text`
  (`pipeline/tavily_link_reader.py`, using Tavily's Extract API, so the backend
  never fetches a URL itself). The app then sends that text like typed text.
- [Proposed] The app <-> backend protocol (`api/fact_check_socket.py`) is the
  WebSocket `/ws/fact-check`:
  - The app sends binary frames of 16 kHz mono PCM16, then the text frame
    `{"type": "stop"}`. It may also send `{"type": "text", "text": "..."}`
    with text that skips speech-to-text (the app's demo-script button and its
    typed or pasted text use it). A text-only session never opens the
    microphone.
  - The backend sends one JSON text frame per stream message (`models.py`:
    `transcriptSegment`, `claimDetected`, `claimVerified`, `error`).
  - When every claim has its verdict, the backend closes with code 1000. A
    fatal error closes with 1011.
  - If the app disconnects early, everything in flight is cancelled.
- [Proposed] Each API's free-tier limits are enforced in the backend by a
  limiter shared by everything using the same key and model
  (`rate_limit.py`). The Groq LLM and Whisper limits are token buckets,
  matching how Groq refills them. A Groq LLM call takes its estimated tokens
  up front and gives back what Groq didn't count once it answers, including
  cached prompt tokens, which Groq leaves out of its limits.
- Record timings for each stage. End-to-end latency is an evaluation metric.
  Each `claimVerified` message carries `transcriptionMs`, `detectionMs`,
  `retrievalMs`, `verificationMs` and `totalMs`, which runs from the end of the
  claim's audio chunk to its verdict.
- The evaluation scripts call the backend pipeline directly (no app, no
  HTTP), so every stage option can be run headless over the evaluation set.

### 4.3 Stage options [Open]

The team picks priority 1 for each stage and records it in section 2.1. A
stage's priority 1 can be built once it's logged. Rows still marked [Open]
must not be implemented. Alternatives wait for the end-to-end MVP (section 1.1).

| Stage | Options from the proposal |
|---|---|
| Speech-to-text | **[Decided] Priority 1: Groq Whisper API (`whisper-large-v3`, backend).** Alternatives: Flutter on-device recognition / self-hosted Whisper |
| Claim detection | **[Decided] Priority 1: LLM prompting (`LlmClaimDetector`).** Alternative: lightweight classifier trained on a public claim-detection dataset |
| Verification | **[Decided] Priority 1: LLM with web retrieval (`TavilyEvidenceRetriever` + `LlmClaimVerifier`).** Alternative: LLM without retrieval (baseline) |
| LLM provider | **[Decided] Priority 1: Groq, `openai/gpt-oss-120b`.** At least one other provider is compared after the MVP |

### 4.4 Other stack decisions [Decided]

All recorded in section 2.1 on 2026-10-21. Changing one needs the team, like
any other [Decided] item.

- State management: plain `ChangeNotifier` (no package)
- Routing: no package (plain `Navigator`)
- Streaming transport between app and backend: WebSocket
- Backend hosting for demos: a laptop on the LAN
- Web search / retrieval API: Tavily
- Local persistence: past fact checks, in one JSON file on the phone
- Model serialization in Dart: manual `fromJson`/`toJson` (no codegen)

## 5. Coding conventions

- [Decided] Follow `package:flutter_lints` (see `analysis_options.yaml`). Don't
  disable lints project-wide. If you really need an exception, use a
  line-level `// ignore:` with a comment explaining why.
- [Proposed] Files: `snake_case.dart`. Classes: `PascalCase`. Members and variables: `camelCase`.
- [Proposed] One public widget/class per file. The file is named after the class.
- [Proposed] Use `const` constructors wherever possible.
- [Proposed] Keep widgets small. If a `build` method grows past ~80 lines, extract widgets
  rather than helper methods that return `Widget`.
- [Proposed] Use package imports (`package:truthline/...`), not relative imports that
  climb out of the feature folder.
- [Proposed] Don't use `print`. Use `debugPrint` or the project logger once one exists.
- [Proposed] Never hard-code secrets, API keys or URLs for different environments.
  Config goes through a single config location in `app/` or `core/`.
- [Decided] Never ship LLM, search or STT API keys inside the app binary,
  because anyone can pull them out of a mobile app. Paid API calls go through
  the backend (section 4.2). The backend reads keys from environment
  variables or a git-ignored `backend/.env`.

### 5.1 Python (backend and evaluation) [Proposed]

- Format and lint with `ruff` (config in `backend/pyproject.toml`). Don't
  disable rules project-wide. Use a line-level `# noqa: <code>` with a comment
  explaining why.
- Type-hint every public function. Async for anything that does I/O.
- Files and functions: `snake_case`. Classes: `PascalCase`.
- Don't use `print` (ruff rule `T20`). Use the `logging` module.
- Pydantic models serialize with camelCase aliases (`CamelModel` in
  `pipeline/models.py`) so the JSON matches section 2.2.

## 6. Testing

- [Proposed] Every new piece of domain/business logic gets unit tests.
- [Proposed] Every new screen gets at least one widget test covering its main state.
- [Proposed] Bug fixes include a test that fails without the fix.
- [Proposed] Unit tests never call real LLM, STT or search APIs. Use fake
  implementations of the pipeline interfaces (section 4.2), such as those in
  `backend/tests/fakes.py`.
- [Proposed] Backend tests use `pytest` and mirror `src/truthline_backend/`
  in `backend/tests/`. API endpoints are tested with FastAPI's `TestClient`.
- [Decided] Evaluation is separate from unit tests. The evaluation set is a
  set of conversations with planted true, false and misleading claims and
  known answers: scripted, natural, or chatbot-generated with evidence (as
  the professor suggested). The metrics are claim-detection precision and
  recall, verdict accuracy, end-to-end latency, and how often transcription
  errors cause wrong verdicts.
- Don't delete or weaken an existing test just to make it pass. Flag it instead.

## 7. Dependencies

- [Proposed] Before you add a package, check it's actively maintained (on pub.dev
  or PyPI), and mention it in your PR description with a one-line reason.
- Add packages with `flutter pub add <pkg>` or, in `backend/`, `uv add <pkg>`
  (`uv add --dev <pkg>` for dev tools), not by editing versions by hand.
- Commit `pubspec.lock` or `backend/uv.lock` changes only when they come with
  an intentional dependency change.

## 8. Git & collaboration

- [Proposed] Never commit directly to `main`. Branch names look like
  `<type>/<short-description>` (e.g. `feat/claim-card`, `fix/transcript-dropout`).
- [Proposed] Commit messages use [Conventional Commits](https://www.conventionalcommits.org/):
  `feat: ...`, `fix: ...`, `docs: ...`, `refactor: ...`, `test: ...`, `chore: ...`.
- [Proposed] Keep PRs small and focused. Each PR needs at least one teammate's review
  before merge.
- Changes to `AGENTS.md` need team review, because they change how everyone's
  agents behave.

## 9. Agents must not

- Edit generated or platform build output (`build/`, `.dart_tool/`,
  `*.g.dart`, `*.freezed.dart`, `backend/.venv/`). Regenerate those instead.
- Change native platform config (`android/`, `ios/`: Gradle files,
  `Info.plist`, `AndroidManifest.xml`, signing) unless the task requires it,
  and always call it out in the summary when you do. (Adding microphone
  permissions for audio capture is expected, but still call it out.)
- Make [Open] decisions on the team's behalf.
- Commit secrets, API keys, `.env` files, keystores, or backend config files
  (e.g. `google-services.json`) containing real credentials.
- Rewrite git history on shared branches.

## 10. Definition of done

A task is done when:
1. The section 3 checks pass for every part touched: `dart format .`,
   `flutter analyze` and `flutter test` for the app; `ruff format`,
   `ruff check` and `pytest` for the backend.
2. New behaviour has tests (section 6).
3. `AGENTS.md` is updated if the change affects anything it describes
   (architecture, decisions, conventions, commands).
4. The agent's summary lists anything skipped, assumed or left as TODO.
