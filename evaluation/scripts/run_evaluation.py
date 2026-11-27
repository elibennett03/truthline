"""Run the pipeline over the ground-truth conversations and save the raw output.

Calls the real Groq and Tavily APIs, so it needs GROQ_API_KEY and TAVILY_API_KEY
in backend/.env (an environment variable overrides the file). Score the output
afterwards with `score_run.py`, which makes no API calls.

A conversation in which anything failed is retried once. If it fails again, it's
saved as incomplete and never scored, because the pipeline reports a failed check
as "unverifiable" and that would look like a real answer. The run then stops.
Continue it, on any day and with any key, using `--resume <run id>`:

    uv run --project backend python evaluation/scripts/run_evaluation.py --label base
    uv run --project backend python evaluation/scripts/run_evaluation.py --resume <id>
"""

import argparse
import asyncio
import logging
import subprocess
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Protocol

from ground_truth import (
    GROUND_TRUTH_DIR,
    SPLIT_KEYS,
    GroundTruthDataset,
    load_dataset,
    load_split,
)
from run_results import (
    RESULTS_DIR,
    ConversationResult,
    RawClaim,
    RawSegment,
    RunMetadata,
    RunSession,
    RunStatus,
    load_metadata,
    load_transcript,
    metadata_path,
    raw_path,
    transcript_path,
    write_model,
)
from synthesize_audio import AUDIO_DIR
from transcribe_file import pcm_pieces
from truthline_backend.pipeline.factory import create_pipeline
from truthline_backend.pipeline.groq_llm import GROQ_LLM_MODEL
from truthline_backend.pipeline.llm_claim_verifier import FAILED_EXPLANATION
from truthline_backend.pipeline.models import (
    ClaimDetectedMessage,
    ClaimVerifiedMessage,
    ErrorMessage,
    StreamMessage,
    TranscriptSegment,
    TranscriptSegmentMessage,
)
from truthline_backend.pipeline.orchestrator import (
    CHECK_FAILED_EXPLANATION,
    RETRIEVAL_FAILED_EXPLANATION,
)

logger = logging.getLogger("run_evaluation")

# Roughly how fast people talk. Pacing matters, because segments that queue up
# during a slow call are detected together.
WORDS_PER_SECOND = 2.5

# A failed conversation is retried once after this long, since Groq's per-minute
# limit can briefly trip when another process (or a resumed run) just used the key.
RETRY_COOLDOWN_SECONDS = 65

# A claim with one of these explanations wasn't really checked.
FAILURE_EXPLANATIONS = frozenset(
    {
        CHECK_FAILED_EXPLANATION,
        FAILED_EXPLANATION,
        RETRIEVAL_FAILED_EXPLANATION,
    }
)

Sleep = Callable[[float], Awaitable[None]]


class Pipeline(Protocol):
    """The part of `FactCheckPipeline` this script uses."""

    def run(
        self, segments: AsyncIterator[TranscriptSegment]
    ) -> AsyncIterator[StreamMessage]: ...

    def run_audio(
        self, audio: AsyncIterator[bytes]
    ) -> AsyncIterator[StreamMessage]: ...


def spoken_seconds(text: str) -> float:
    return len(text.split()) / WORDS_PER_SECOND


async def paced_segments(
    texts: Sequence[str], delay: float | None = None, sleep: Sleep = asyncio.sleep
) -> AsyncIterator[TranscriptSegment]:
    """The texts as segments, each after the last one's spoken length or `delay`."""
    for index, text in enumerate(texts):
        if index:
            previous = spoken_seconds(texts[index - 1])
            await sleep(previous if delay is None else delay)
        now = datetime.now(UTC)
        spoken = timedelta(seconds=spoken_seconds(text))
        yield TranscriptSegment(
            id=str(uuid.uuid4()), text=text, start_time=now - spoken, end_time=now
        )


async def run_conversation(
    pipeline: Pipeline,
    name: str,
    dataset: GroundTruthDataset,
    delay: float | None = None,
    sleep: Sleep = asyncio.sleep,
    texts: Sequence[str] | None = None,
) -> ConversationResult:
    """Run one conversation, marking it incomplete if anything failed.

    `texts` replaces what the dataset says, such as with a saved transcript.
    """
    segments = paced_segments(
        dataset.segments if texts is None else texts, delay, sleep
    )
    return await collect_messages(pipeline.run(segments), name, dataset)


async def collect_messages(
    messages: AsyncIterator[StreamMessage], name: str, dataset: GroundTruthDataset
) -> ConversationResult:
    """Save a pipeline's output, marking it incomplete if anything failed."""
    result = ConversationResult(
        dataset=name,
        segments_hash=dataset.segments_hash,
        status=RunStatus.COMPLETE,
    )
    claims: dict[str, RawClaim] = {}
    try:
        async for message in messages:
            _record(message, result, claims)
    except Exception as error:
        logger.exception("The pipeline stopped during %s", name)
        result.problems.append(f"The pipeline stopped: {error}")

    result.claims = list(claims.values())
    for claim in result.claims:
        if claim.verdict is None:
            result.problems.append(f"No verdict for: {claim.text}")
        elif claim.explanation in FAILURE_EXPLANATIONS:
            result.problems.append(f"Check failed for: {claim.text}")
    if result.problems:
        result.status = RunStatus.INCOMPLETE
    return result


def _record(
    message: StreamMessage,
    result: ConversationResult,
    claims: dict[str, RawClaim],
) -> None:
    match message:
        case ClaimDetectedMessage(claim=claim):
            claims[claim.id] = RawClaim(
                id=claim.id, segment_id=claim.segment_id, text=claim.text
            )
        case ClaimVerifiedMessage(result=verified, timings=timings):
            claim = claims[verified.claim_id]
            claim.verdict = verified.verdict
            claim.explanation = verified.explanation
            claim.sources = verified.sources
            claim.confidence = verified.confidence
            claim.uncalibrated_confidence = verified.uncalibrated_confidence
            claim.timings = timings
        case ErrorMessage(message=text):
            result.problems.append(text)
        case TranscriptSegmentMessage(segment=segment):
            result.segments.append(RawSegment(id=segment.id, text=segment.text))


def is_finished(run_dir: Path, name: str, dataset: GroundTruthDataset) -> bool:
    """Whether this conversation already has a usable result in the run."""
    path = raw_path(run_dir, name)
    if not path.exists():
        return False
    saved = ConversationResult.model_validate_json(path.read_text(encoding="utf-8"))
    return (
        saved.status is RunStatus.COMPLETE
        and saved.segments_hash == dataset.segments_hash
    )


async def run_all(
    run_dir: Path,
    datasets: dict[str, GroundTruthDataset],
    new_pipeline: Callable[[], Pipeline],
    delay: float | None = None,
    sleep: Sleep = asyncio.sleep,
    transcripts: dict[str, Sequence[str]] | None = None,
    live_audio: dict[str, Path] | None = None,
) -> bool:
    """Run every unfinished conversation. Returns whether they all finished.

    `transcripts` replays saved transcripts instead of the datasets' words.
    `live_audio` sends WAV files through the whole pipeline instead.
    """

    def attempt(name: str, dataset: GroundTruthDataset) -> Awaitable:
        pipeline = new_pipeline()
        if live_audio:
            messages = pipeline.run_audio(pcm_pieces(live_audio[name]))
            return collect_messages(messages, name, dataset)
        texts = transcripts[name] if transcripts else None
        return run_conversation(pipeline, name, dataset, delay, sleep, texts)

    for name, dataset in datasets.items():
        if is_finished(run_dir, name, dataset):
            logger.info("%s: already done", name)
            continue
        logger.info("%s: running", name)
        result = await attempt(name, dataset)
        if result.status is RunStatus.INCOMPLETE:
            logger.warning(
                "%s: incomplete, retrying in %d s: %s",
                name,
                RETRY_COOLDOWN_SECONDS,
                "; ".join(result.problems),
            )
            await sleep(RETRY_COOLDOWN_SECONDS)
            result = await attempt(name, dataset)
        write_model(raw_path(run_dir, name), result)
        if result.status is RunStatus.INCOMPLETE:
            logger.error("%s: incomplete: %s", name, "; ".join(result.problems))
            return False
        logger.info("%s: done, %d claims found", name, len(result.claims))
    return True


def current_session() -> RunSession:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], capture_output=True, text=True, check=True
        ).stdout.strip()

    # New results don't make the code that produced them any less committed.
    changes = git("status", "--porcelain", "--", ".", ":(exclude)evaluation/results")
    return RunSession(
        started_at=datetime.now(UTC),
        git_commit=git("rev-parse", "HEAD"),
        git_dirty=bool(changes),
        pipeline_version=git("rev-parse", "HEAD:backend/src"),
    )


def select_datasets(
    directory: Path, only: Sequence[str] | None
) -> dict[str, GroundTruthDataset]:
    paths = sorted(directory.glob("*.json"))
    if only:
        known = {path.stem for path in paths}
        if unknown := set(only) - known:
            raise SystemExit(f"Unknown datasets: {', '.join(sorted(unknown))}")
        paths = [path for path in paths if path.stem in only]
    return {path.stem: load_dataset(path) for path in paths}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--label", default="", help="what this run is for")
    parser.add_argument("--resume", metavar="RUN_ID", help="continue an earlier run")
    chosen = parser.add_mutually_exclusive_group()
    chosen.add_argument("--only", nargs="+", help="only these dataset names")
    chosen.add_argument(
        "--split",
        choices=sorted(SPLIT_KEYS),
        help="only one half of datasets/split.json: tune prompts on `tune`, "
        "report results on `held-out`",
    )
    parser.add_argument(
        "--delay",
        type=float,
        help="seconds between segments (default: each segment's spoken length)",
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--transcripts",
        metavar="CONDITION",
        help="replay transcripts saved by transcribe_dataset.py, such as tts",
    )
    source.add_argument(
        "--live-audio",
        metavar="CONDITION",
        help="send evaluation/audio/<dataset>/<CONDITION>.wav through the whole "
        "pipeline, including speech-to-text",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="also show the pipeline's logs, including tokens used per call",
    )
    parser.add_argument("--dir", type=Path, default=GROUND_TRUTH_DIR)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    logger.setLevel(logging.INFO)
    if args.verbose:
        logging.getLogger("truthline_backend").setLevel(logging.INFO)

    if args.transcripts:
        input_name = f"transcript:{args.transcripts}"
    elif args.live_audio:
        input_name = f"live-audio:{args.live_audio}"
    else:
        input_name = "text"

    if args.resume:
        run_dir = args.results_dir / args.resume
        if not metadata_path(run_dir).exists():
            raise SystemExit(f"No run to resume at {run_dir}")
        metadata = load_metadata(run_dir)
        if args.delay is not None and args.delay != metadata.delay:
            raise SystemExit("A resumed run must keep the pace it started with.")
        if input_name != metadata.input:
            raise SystemExit(f"A resumed run must keep its input: {metadata.input}.")
    else:
        run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        run_dir = args.results_dir / run_id
        metadata = RunMetadata(
            run_id=run_id,
            label=args.label,
            llm_model=GROQ_LLM_MODEL,
            delay=args.delay,
            input=input_name,
        )
    metadata.sessions.append(current_session())
    write_model(metadata_path(run_dir), metadata)

    only = load_split(args.split) if args.split else args.only
    datasets = select_datasets(args.dir, only)
    transcripts = None
    live_audio = None
    if args.transcripts:
        folder = args.results_dir / "stt" / args.transcripts
        datasets = {
            name: dataset
            for name, dataset in datasets.items()
            if transcript_path(folder, name).exists()
        }
        transcripts = {
            name: load_transcript(folder, name).segments for name in datasets
        }
    if args.live_audio:
        live_audio = {
            name: AUDIO_DIR / name / f"{args.live_audio}.wav" for name in datasets
        }
        datasets = {n: d for n, d in datasets.items() if live_audio[n].exists()}
    if not datasets:
        raise SystemExit("Nothing to run for that input.")

    try:
        finished = asyncio.run(
            run_all(
                run_dir,
                datasets,
                create_pipeline,
                metadata.delay,
                transcripts=transcripts,
                live_audio=live_audio,
            )
        )
    except RuntimeError as error:
        raise SystemExit(f"Can't start the pipeline: {error}") from None

    if not finished:
        logger.error(
            "\nStopped early, perhaps because a quota ran out. Continue with: "
            "--resume %s",
            metadata.run_id,
        )
        return 2
    logger.info("\nRun %s finished: %s", metadata.run_id, run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
