# Truthline

A real-time AI fact checker. It listens to a conversation, transcribes it,
detects checkable factual claims (skipping opinions and small talk), and
verifies each one against web sources with a large language model. Each claim
appears as a card with a verdict (True, False, Misleading or Unverifiable), a
short explanation, source links and a confidence.

Truthline has three parts:

| Part | Folder | What it is |
|---|---|---|
| Backend | `backend/` | Python (FastAPI) service that runs the whole pipeline and holds the API keys |
| Mobile app | repo root (`lib/`, `android/`, `ios/`) | Flutter app for Android and iOS: records the mic and shows the claim cards |
| Browser extension | `extension/` | Optional Chromium extension, a second client of the same backend |

You always run the **backend** first, then the **app** (or the extension).

## Quick start

These steps take you from a fresh computer to the app checking claims on an
Android emulator. [`docs/setup.md`](docs/setup.md) has more detail for every
step, other devices (Android phone, iOS simulator, iPhone), Windows and WSL,
and a troubleshooting table.

### 1. Install the tools

| Tool | Needed for | Install guide |
|---|---|---|
| Git | getting the code | <https://git-scm.com/downloads> |
| uv (installs Python 3.12 for you) | the backend | <https://docs.astral.sh/uv/getting-started/installation/> |
| Flutter 3.47.5+ (Dart 3.13.4+) | the app | <https://docs.flutter.dev/install> |
| Android Studio | the Android emulator and SDK | <https://developer.android.com/studio> |

Install uv:

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```powershell
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Install Flutter and Android Studio by following
[Install Flutter, step by step](docs/setup.md#install-flutter-step-by-step).
In short: download the Flutter SDK, add its `bin` folder to your `PATH`,
install Android Studio, then run:

```bash
flutter doctor --android-licenses   # accept the Android licences
flutter doctor                      # should show ✓ for Flutter and Android toolchain
```

If anything goes wrong, the official
[Flutter install guide](https://docs.flutter.dev/install) covers
every operating system.

### 2. Get the code

```bash
git clone https://github.com/elibennett03/truthline.git
cd truthline
```

### 3. Add the API keys

The backend needs two free API keys. Create a file called `backend/.env`
containing:

```
GROQ_API_KEY=gsk_...     # free at https://console.groq.com/keys (speech-to-text and the LLM)
TAVILY_API_KEY=tvly-...  # free at https://app.tavily.com (web search)
```

This file is git-ignored, so the keys are never committed. The app itself
holds no keys.

### 4. Start the backend

In a terminal, from the repo root:

```bash
cd backend
uv sync                # first time only: installs Python 3.12 and the dependencies
uv run uvicorn truthline_backend.api.app:app --host 0.0.0.0 --port 8000
```

Leave it running. Open <http://localhost:8000/health> in a browser: it should
show `{"status":"ok"}`.

### 5. Start the app

Start an Android emulator (Android Studio → Device Manager → ▶). Then, in a
second terminal from the repo root:

```bash
flutter pub get
flutter run
```

The first Android build takes several minutes. On the emulator the app
reaches the backend at `10.0.2.2:8000` by default, so no extra settings are
needed. For a phone, see [`docs/setup.md`](docs/setup.md#4-run-the-app).

### 6. Try it

- **No microphone needed:** tap the ▶ (*Send a demo script*) button in the top
  bar and choose *Basic facts*, or tap the *Check text or a link* button (the
  icon beside it) and type a claim such as
  "The Great Wall of China is visible from the Moon." Cards appear within a
  few seconds.
- **Live audio:** tap **Start listening**, allow the microphone, say a few
  facts with pauses between sentences, then tap **Stop**. On the emulator,
  first turn on ⋯ → Microphone → *Virtual microphone uses host audio input*.

Tap a card to see its explanation, sources and timings. The ⓘ button
explains the verdicts.

### Optional: the browser extension

With the backend running, open `chrome://extensions` in Chrome or Edge, turn on
*Developer mode*, click *Load unpacked* and choose the `extension/` folder.
Click the Truthline toolbar button, set the backend URL to
`http://localhost:8000` under the settings gear, and check the microphone, a
tab's audio, text or a link. See [`extension/README.md`](extension/README.md).

## Running the tests

None of the tests call real APIs, so they need no keys.

```bash
flutter test                                        # app (from the repo root)
cd backend && uv run pytest                         # backend
uv run --project backend pytest evaluation/tests    # evaluation scripts (from the repo root)
```

## Running the evaluation

The evaluation scripts run the backend pipeline directly on the labelled
conversations in `evaluation/datasets/`. They call the real APIs, so they need
the keys in `backend/.env`. From the repo root:

```bash
uv run --project backend python evaluation/scripts/check_transcript.py evaluation/datasets/travel_chat.json  # one conversation
uv run --project backend python evaluation/scripts/run_evaluation.py --split tune --label my-run              # half the evaluation set
uv run --project backend python evaluation/scripts/score_run.py <run id>                                      # score a run (no API calls)
```

A full run uses most of a day's free Groq quota. Past runs and their scores
are in `evaluation/results/`. Section 3 of [`AGENTS.md`](AGENTS.md) lists
every command.

## Repo layout

- `lib/`, `test/`, `android/`, `ios/`: the Flutter app (thin client).
- `backend/`: Python (FastAPI) service that runs the fact-checking pipeline
  and holds the API keys. See [`backend/README.md`](backend/README.md).
- `extension/`: Chromium browser extension (plain JavaScript).
- `evaluation/`: labelled conversations, metric scripts and results.
- `docs/`: setup guide, demo checklist and presentation notes.

## Project docs

- [`docs/setup.md`](docs/setup.md): full setup and troubleshooting.
- [`AGENTS.md`](AGENTS.md): the team blueprint (scope, architecture,
  decisions, conventions and commands).
- [`docs/demo.md`](docs/demo.md): the checklist and script for a live demo.
