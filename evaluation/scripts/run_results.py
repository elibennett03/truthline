"""The files an evaluation run writes, so running and scoring stay separate.

evaluation/results/<run id>/
    run.json              how and when the run was made
    raw/<dataset>.json    everything the pipeline produced for one conversation
"""

from datetime import datetime
from enum import StrEnum
from pathlib import Path

from pydantic import Field
from truthline_backend.pipeline.models import (
    CamelModel,
    Source,
    StageTimings,
    Verdict,
)

RESULTS_DIR = Path(__file__).resolve().parents[1] / "results"


class RunStatus(StrEnum):
    COMPLETE = "complete"
    # Something failed, so the conversation is retried and never scored.
    INCOMPLETE = "incomplete"


class RawSegment(CamelModel):
    id: str
    text: str


class RawClaim(CamelModel):
    """A claim the pipeline found, and its final check."""

    id: str
    segment_id: str
    text: str
    verdict: Verdict | None = None
    explanation: str = ""
    sources: list[Source] = Field(default_factory=list)
    confidence: int | None = None
    # Before `pipeline/calibration.py` adjusted it, for refitting. Runs from
    # before calibration don't have it, and their `confidence` is unadjusted.
    uncalibrated_confidence: int | None = None
    timings: StageTimings | None = None


class ConversationResult(CamelModel):
    """One conversation's raw output."""

    dataset: str
    segments_hash: str
    status: RunStatus
    problems: list[str] = Field(default_factory=list)
    segments: list[RawSegment] = Field(default_factory=list)
    claims: list[RawClaim] = Field(default_factory=list)


class RunSession(CamelModel):
    """One start of the run. Resuming a run adds another."""

    started_at: datetime
    git_commit: str
    git_dirty: bool
    # Hash of backend/src. Other commits, such as new results, don't change answers.
    pipeline_version: str


class RunMetadata(CamelModel):
    """How a run was made, so its numbers can be trusted and compared."""

    run_id: str
    label: str
    llm_model: str
    delay: float | None = None
    input: str = "text"
    sessions: list[RunSession] = Field(default_factory=list)


class SavedTranscript(CamelModel):
    """What speech-to-text heard for one recording of a conversation."""

    dataset: str
    condition: str
    audio_sha256: str
    segments: list[str]


def transcript_path(directory: Path, dataset: str) -> Path:
    return directory / f"{dataset}.json"


def load_transcript(directory: Path, dataset: str) -> SavedTranscript:
    text = transcript_path(directory, dataset).read_text(encoding="utf-8")
    return SavedTranscript.model_validate_json(text)


def metadata_path(run_dir: Path) -> Path:
    return run_dir / "run.json"


def raw_path(run_dir: Path, dataset: str) -> Path:
    return run_dir / "raw" / f"{dataset}.json"


def write_model(path: Path, model: CamelModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        model.model_dump_json(by_alias=True, indent=2) + "\n", encoding="utf-8"
    )


def load_metadata(run_dir: Path) -> RunMetadata:
    text = metadata_path(run_dir).read_text(encoding="utf-8")
    return RunMetadata.model_validate_json(text)


def load_results(run_dir: Path) -> dict[str, ConversationResult]:
    """Every conversation in a run, by dataset name."""
    results = {}
    for path in sorted((run_dir / "raw").glob("*.json")):
        text = path.read_text(encoding="utf-8")
        results[path.stem] = ConversationResult.model_validate_json(text)
    return results
