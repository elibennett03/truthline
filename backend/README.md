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
it), for example:

```
GROQ_API_KEY=gsk_...
```
