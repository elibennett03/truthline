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

App:

```bash
flutter pub get
flutter run
```

Backend (needs [uv](https://docs.astral.sh/uv/)):

```bash
cd backend
uv sync
uv run uvicorn truthline_backend.api.app:app --reload
```

## Project docs

[`AGENTS.md`](AGENTS.md) is the team blueprint for people and AI agents: scope,
architecture, decisions, conventions and workflow.
