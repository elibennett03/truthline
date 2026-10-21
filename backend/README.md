# Truthline backend

Python service that runs the fact-checking pipeline and keeps the LLM, search
and speech-to-text API keys off the phone. See the root `AGENTS.md` for the
architecture and commands.

```bash
uv sync                                                    # install dependencies
uv run uvicorn truthline_backend.api.app:app --reload      # run locally on :8000
uv run pytest                                              # tests
```

API keys go in a git-ignored `backend/.env` (environment variables override
it). Both have free tiers:

```
GROQ_API_KEY=gsk_...     # console.groq.com: speech-to-text and the LLM
TAVILY_API_KEY=tvly-...  # app.tavily.com: web search, 1,000 searches a month
```

Without both, the backend still starts, but each fact-checking session ends
straight away with an error that names the missing key.

## Endpoints

- `GET /health` returns `{"status": "ok"}`.
- `WebSocket /ws/fact-check` takes live mic audio and streams back the
  transcript, claims and verdicts. The protocol is in
  `src/truthline_backend/api/fact_check_socket.py`, and the messages are in
  `src/truthline_backend/pipeline/models.py`.

## Running it for a phone

Listen on every interface, so the phone can connect:

```bash
uv run uvicorn truthline_backend.api.app:app --host 0.0.0.0 --port 8000
```

Then run the app with `--dart-define=BACKEND_URL=http://<this machine>:8000`
(AGENTS.md section 3). If port 8000 is already taken, use another one with
`--port` and put the same port in `BACKEND_URL`.

## Free-tier limits

Calls are throttled in the backend to stay under each API's free tier. The
limits, and when they were checked, are next to the code that uses them:

- `pipeline/groq_whisper_transcriber.py` for Whisper
- `pipeline/groq_llm.py` for the LLM
- `pipeline/tavily_evidence_retriever.py` for search

Update them there if a plan changes. Every session on the same key shares
them, but an evaluation script running at the same time counts separately.
