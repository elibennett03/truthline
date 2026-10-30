# Truthline

A real-time AI fact checker built with Flutter for Android and iOS. It listens
to a conversation, transcribes it, detects checkable factual claims, and
verifies them against web sources. Each claim gets a verdict (True, False,
Misleading or Unverifiable), a short explanation and source links.

## Repo layout

- `lib/`, `test/`, `android/`, `ios/`: the Flutter app (thin client).
- `backend/`: Python (FastAPI) service that runs the fact-checking pipeline
  and holds the API keys.
- `evaluation/`: evaluation datasets and metric scripts.

## Getting started

Backend (needs [uv](https://docs.astral.sh/uv/)). Put `GROQ_API_KEY` and
`TAVILY_API_KEY` in `backend/.env` first; see `backend/README.md`.

```bash
cd backend
uv sync
uv run uvicorn truthline_backend.api.app:app --host 0.0.0.0 --port 8000
```

App (needs Flutter with Dart 3.13.4 or newer):

```bash
flutter pub get
flutter run                                                  # Android emulator, backend on this machine
flutter run --dart-define=BACKEND_URL=http://<LAN IP>:8000   # a phone on the same network
```

[`docs/setup.md`](docs/setup.md) has the full setup for macOS, Windows and
WSL, every device (Android emulator or phone, iOS simulator or iPhone) and
troubleshooting. AGENTS.md section 3 lists all the commands.

## Project docs

[`AGENTS.md`](AGENTS.md) is the team blueprint for people and AI agents: scope,
architecture, decisions, conventions and workflow.

[`docs/demo.md`](docs/demo.md) is the checklist and script for a live demo.
