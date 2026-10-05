"""FastAPI entry point."""

from fastapi import FastAPI

app = FastAPI(title="Truthline backend")


@app.get("/health")
async def health() -> dict[str, str]:
    """Liveness check for the app and for deployment."""
    return {"status": "ok"}
