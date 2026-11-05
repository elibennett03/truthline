"""Measure how speech-to-text errors change the claims found and their verdicts.

Compares a text run with a run over transcripts of the same conversations. Search
results and LLM answers also vary between runs, so a changed verdict doesn't by
itself prove a transcription error caused it. Pass a second text run as `--repeat`
to show how much changes with no speech-to-text involved at all.

Makes no API calls. Writes stt_impact.md and stt_impact_claims.csv to the audio run.

    uv run --project backend python evaluation/scripts/measure_stt_impact.py \\
        --text <run id> --audio <run id> --repeat <run id> --condition tts
"""

import argparse
import csv
import logging
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from ground_truth import GROUND_TRUTH_DIR, GroundTruthDataset, load_dataset
from run_results import (
    RESULTS_DIR,
    ConversationResult,
    RawClaim,
    RunStatus,
    load_results,
    load_transcript,
)
from scoring import Category, Decisions, Rate, classify, load_decisions
from transcript_errors import conversation_errors

logger = logging.getLogger("measure_stt_impact")


@dataclass(frozen=True)
class ClaimChange:
    """One planted claim in both runs."""

    dataset: str
    expected_id: str
    text: str
    expected: str
    first_found: bool
    first_verdict: str
    second_found: bool
    second_verdict: str
    misheard_words: int

    @property
    def first_right(self) -> bool:
        return self.first_found and self.first_verdict == self.expected

    @property
    def second_right(self) -> bool:
        return self.second_found and self.second_verdict == self.expected

    @property
    def misheard(self) -> bool:
        return self.misheard_words > 0

    @property
    def verdict_changed(self) -> bool:
        return (
            self.first_found
            and self.second_found
            and self.first_verdict != self.second_verdict
        )


def planted_verdicts(
    dataset: GroundTruthDataset,
    claims: Sequence[RawClaim],
    decisions: Decisions,
    name: str,
) -> dict[str, str]:
    """{planted claim id: verdict} for the planted claims this run found."""
    return {
        outcome.expected_id: outcome.claim.verdict.value
        for outcome in classify(dataset, claims, decisions.get(name))
        if outcome.category is Category.MATCHED
    }


def wrong_detections(
    dataset: GroundTruthDataset,
    claims: Sequence[RawClaim],
    decisions: Decisions,
    name: str,
) -> tuple[int, int]:
    """(found claims that weren't planted, of which waiting for a person)."""
    outcomes = classify(dataset, claims, decisions.get(name))
    wrong = [o for o in outcomes if o.category is not Category.MATCHED]
    return len(wrong), sum(o.category is Category.PENDING for o in wrong)


def compare_claims(
    name: str,
    dataset: GroundTruthDataset,
    first: ConversationResult,
    second: ConversationResult,
    decisions: Decisions,
    heard: Sequence[str] | None = None,
) -> list[ClaimChange]:
    """Each planted claim's outcome in both runs."""
    errors = conversation_errors(dataset.segments, heard) if heard else None
    first_verdicts = planted_verdicts(dataset, first.claims, decisions, name)
    second_verdicts = planted_verdicts(dataset, second.claims, decisions, name)
    return [
        ClaimChange(
            dataset=name,
            expected_id=claim.id,
            text=claim.text,
            expected=claim.verdict.value,
            first_found=claim.id in first_verdicts,
            first_verdict=first_verdicts.get(claim.id, ""),
            second_found=claim.id in second_verdicts,
            second_verdict=second_verdicts.get(claim.id, ""),
            misheard_words=errors.in_segments(claim.segments)[0] if errors else 0,
        )
        for claim in dataset.expected_claims
    ]


@dataclass(frozen=True)
class Impact:
    """How a set of planted claims differ between two runs."""

    claims: int
    lost: int
    gained: int
    both_found: int
    verdict_changed: int
    right_to_wrong: Rate
    wrong_to_right: int


def impact(changes: Sequence[ClaimChange]) -> Impact:
    both = [c for c in changes if c.first_found and c.second_found]
    right_first = [c for c in changes if c.first_right]
    return Impact(
        claims=len(changes),
        lost=sum(c.first_found and not c.second_found for c in changes),
        gained=sum(c.second_found and not c.first_found for c in changes),
        both_found=len(both),
        verdict_changed=sum(c.verdict_changed for c in both),
        # Includes claims the second run lost, since those are wrong to a user too.
        right_to_wrong=Rate(
            sum(not c.second_right for c in right_first), len(right_first)
        ),
        wrong_to_right=sum(c.second_right and not c.first_right for c in changes),
    )


def _impact_row(title: str, value: Impact) -> str:
    return (
        f"| {title} | {value.claims} | {value.lost} | {value.gained} | "
        f"{value.verdict_changed} of {value.both_found} | {value.right_to_wrong} | "
        f"{value.wrong_to_right} |"
    )


def render_report(
    condition: str,
    total_errors: tuple[int, int],
    claim_errors: tuple[int, int],
    changes: Sequence[ClaimChange],
    noise: Sequence[ClaimChange] | None,
    detections: dict[str, tuple[int, int]],
    conversations: int,
) -> str:
    misheard = [c for c in changes if c.misheard]
    clean = [c for c in changes if not c.misheard]
    pending = sum(waiting for _, waiting in detections.values())
    lines = [f"# Speech-to-text impact: {condition}", ""]
    if pending:
        lines += [
            f"**Provisional.** {pending} found claims, across both runs, still need a "
            "person's decision (`score_run.py --review`), and count as not matching "
            "until then.",
            "",
        ]
    if condition.startswith("tts"):
        lines += [
            "This audio is synthetic. Real voices in real rooms may be misheard more.",
            "",
        ]
    if noise is None:
        lines += [
            "**No repeat text run was given,** so changes can't be separated from the "
            "normal variation between runs.",
            "",
        ]
    lines += [
        f"{conversations} conversations.",
        "",
        "| Word error rate | Errors | Words | Rate |",
        "|---|---|---|---|",
        f"| Whole conversations | {total_errors[0]} | {total_errors[1]} | "
        f"{_percent(total_errors)} |",
        f"| Words in planted claims' segments | {claim_errors[0]} | "
        f"{claim_errors[1]} | {_percent(claim_errors)} |",
        "",
        "## What changed compared with the text-only run",
        "",
        "*Right to wrong* counts claims right in the first run that were wrong or "
        "missing in the second.",
        "",
        "| Planted claims | Claims | Lost | Gained | Verdict changed | Right to wrong "
        "| Wrong to right |",
        "|---|---|---|---|---|---|---|",
        _impact_row("Own words misheard", impact(misheard)),
        _impact_row("Own words heard correctly", impact(clean)),
        _impact_row("All", impact(changes)),
    ]
    if noise is not None:
        lines.append(_impact_row("**Noise floor:** text vs repeat", impact(noise)))
    text_wrong, _ = detections["text"]
    audio_wrong, _ = detections["audio"]
    lines += [
        "",
        f"Found claims that weren't planted: {text_wrong} in the text run, "
        f"{audio_wrong} in the audio run.",
        "",
        "## How to read this",
        "",
        "Transcription errors only explain changes beyond the noise floor. Compare "
        "the *own words misheard* row with the noise floor and with *heard correctly*. "
        "If they overlap, these runs don't show that transcription errors changed "
        "verdicts. Check `stt_impact_claims.csv` before blaming any single claim.",
    ]
    return "\n".join(lines) + "\n"


def _percent(pair: tuple[int, int]) -> str:
    return f"{100 * pair[0] / pair[1]:.1f}%" if pair[1] else "n/a"


def usable(results: dict[str, ConversationResult]) -> dict[str, ConversationResult]:
    return {n: r for n, r in results.items() if r.status is RunStatus.COMPLETE}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--text", required=True, help="the text-only run")
    parser.add_argument("--audio", required=True, help="the run over transcripts")
    parser.add_argument("--repeat", help="a second text-only run, for the noise floor")
    parser.add_argument(
        "--condition", required=True, help="the transcripts used: tts, recorded, ..."
    )
    parser.add_argument("--dir", type=Path, default=GROUND_TRUTH_DIR)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    text = usable(load_results(args.results_dir / args.text))
    audio = usable(load_results(args.results_dir / args.audio))
    repeat = (
        usable(load_results(args.results_dir / args.repeat)) if args.repeat else None
    )
    decisions = load_decisions()
    transcripts = args.results_dir / "stt" / args.condition

    changes: list[ClaimChange] = []
    noise: list[ClaimChange] = []
    total = [0, 0]
    in_claims = [0, 0]
    detections = {"text": [0, 0], "audio": [0, 0]}
    names = sorted(set(text) & set(audio))
    for name in names:
        dataset = load_dataset(args.dir / f"{name}.json")
        heard = load_transcript(transcripts, name).segments
        changes += compare_claims(
            name, dataset, text[name], audio[name], decisions, heard
        )
        if repeat and name in repeat:
            noise += compare_claims(name, dataset, text[name], repeat[name], decisions)

        errors = conversation_errors(dataset.segments, heard)
        total[0] += errors.alignment.errors
        total[1] += errors.alignment.reference_length
        claim_segments = sorted(
            {index for claim in dataset.expected_claims for index in claim.segments}
        )
        wrong, words_in_claims = errors.in_segments(claim_segments)
        in_claims[0] += wrong
        in_claims[1] += words_in_claims
        for key, result in (("text", text[name]), ("audio", audio[name])):
            found_wrong, waiting = wrong_detections(
                dataset, result.claims, decisions, name
            )
            detections[key][0] += found_wrong
            detections[key][1] += waiting

    if not names:
        raise SystemExit("Those runs have no finished conversations in common.")

    report = render_report(
        args.condition,
        tuple(total),
        tuple(in_claims),
        changes,
        noise if repeat else None,
        {key: tuple(value) for key, value in detections.items()},
        len(names),
    )
    run_dir = args.results_dir / args.audio
    (run_dir / "stt_impact.md").write_text(report, encoding="utf-8")
    with (run_dir / "stt_impact_claims.csv").open(
        "w", newline="", encoding="utf-8"
    ) as file:
        writer = csv.DictWriter(file, list(asdict(changes[0])))
        writer.writeheader()
        writer.writerows(asdict(change) for change in changes)
    logger.info(report)


if __name__ == "__main__":
    main()
