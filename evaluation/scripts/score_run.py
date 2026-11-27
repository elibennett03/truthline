"""Score an evaluation run against ground truth. Makes no API calls.

Writes scores.json, claims.csv and summary.md into the run's folder. The summary
says "provisional" until every match is decided and every dataset is reviewed.

    uv run --project backend python evaluation/scripts/score_run.py <run id>
    uv run --project backend python evaluation/scripts/score_run.py <run id> --review
"""

import argparse
import csv
import json
import logging
from collections import Counter
from collections.abc import Callable
from pathlib import Path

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
    RunMetadata,
    RunStatus,
    load_metadata,
    load_results,
)
from scoring import (
    AUTO,
    DECISIONS_PATH,
    PERSON,
    Category,
    Decision,
    Decisions,
    Outcome,
    Scores,
    load_decisions,
    normalise,
    save_decisions,
    score,
)

logger = logging.getLogger("score_run")

CSV_FIELDS = [
    "dataset",
    "expectedId",
    "expectedText",
    "expectedVerdict",
    "category",
    "foundText",
    "foundVerdict",
    "confidence",
    "uncalibratedConfidence",
    "verdictCorrect",
    "similarity",
    "decidedBy",
    "totalMs",
]


def provisional_reasons(
    metadata: RunMetadata,
    datasets: dict[str, GroundTruthDataset],
    results: dict[str, ConversationResult],
    scored: dict[str, tuple[GroundTruthDataset, ConversationResult]],
    scores: Scores,
) -> list[str]:
    """Why these numbers shouldn't be reported as final yet."""
    reasons = []
    if missing := sorted(set(datasets) - set(scored)):
        reasons.append(f"Conversations not finished: {', '.join(missing)}.")
    if changed := sorted(
        name
        for name, result in results.items()
        if name in datasets and result.segments_hash != datasets[name].segments_hash
    ):
        reasons.append(f"Conversations changed since the run: {', '.join(changed)}.")
    if unreviewed := sorted(n for n, d in datasets.items() if not d.is_reviewed):
        reasons.append(
            f"{len(unreviewed)} of {len(datasets)} conversations don't have two "
            "teammates' review yet."
        )
    if scores.pending:
        reasons.append(f"{len(scores.pending)} found claims still need a decision.")
    if unconfirmed := Counter(
        row["decidedBy"]
        for row in scores.rows
        if row["decidedBy"] not in ("", AUTO, PERSON)
    ):
        reasons.append(
            "Match decisions a teammate hasn't confirmed: "
            + ", ".join(f"{count} by {who}" for who, count in unconfirmed.items())
            + "."
        )
    if scores.unlabelled:
        reasons.append(
            f"Real claims not labelled in the dataset yet: {len(scores.unlabelled)}."
        )
    if any(session.git_dirty for session in metadata.sessions):
        reasons.append("The run was made with uncommitted changes.")
    if len({session.pipeline_version for session in metadata.sessions}) > 1:
        reasons.append("The run spans more than one version of the pipeline.")
    return reasons


def _ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value / 1000:.1f} s"


def render_summary(
    metadata: RunMetadata, scores: Scores, reasons: list[str], conversations: int
) -> str:
    title = f"# Evaluation run {metadata.run_id}"
    if metadata.label:
        title += f" ({metadata.label})"
    lines = [title, ""]
    if reasons:
        lines += ["**Provisional.** Don't report these numbers as final yet:", ""]
        lines += [f"- {reason}" for reason in reasons] + [""]
    lines += [
        f"{conversations} conversations, model `{metadata.llm_model}`, "
        f"input: {metadata.input}.",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| **% correct** (planted claims found with the right verdict) | "
        f"**{scores.correct_overall}** |",
        f"| Verdict accuracy (of planted claims found) | {scores.verdict_accuracy} |",
        f"| Detection recall (planted claims found) | {scores.recall} |",
        f"| Detection precision (found claims that were planted) | "
        f"{scores.precision} |",
        "",
        "## Does it catch wrong claims?",
        "",
        "Whether a claim is flagged, whatever the exact label. Flagged means called "
        "false or misleading.",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Wrong claims flagged (planted false and misleading claims) | "
        f"{scores.wrong_claims_flagged} |",
        f"| False claims called true (of those found) | {scores.false_called_true} |",
        f"| True claims flagged (of those found) | {scores.true_claims_flagged} |",
        "",
        "## By expected verdict",
        "",
        "| Expected verdict | % correct | Verdict accuracy | Recall |",
        "|---|---|---|---|",
    ]
    for verdict, rates in scores.per_verdict.items():
        lines.append(
            f"| {verdict} | {rates['correctOverall']} | "
            f"{rates['verdictAccuracy']} | {rates['recall']} |"
        )
    verdicts = list(scores.confusion)
    lines += [
        "",
        "## Confusion matrix",
        "",
        "Rows are the expected verdict and columns are the pipeline's verdict.",
        "",
        "| Expected | " + " | ".join(verdicts) + " |",
        "|---|" + "---|" * len(verdicts),
    ]
    for expected in verdicts:
        cells = " | ".join(str(scores.confusion[expected][got]) for got in verdicts)
        lines.append(f"| {expected} | {cells} |")
    categories = scores.categories
    lines += [
        "",
        "## What the found claims were",
        "",
        "| Category | Count |",
        "|---|---|",
        f"| Matched a planted claim | {categories[Category.MATCHED.value]} |",
        f"| Repeated a claim already found | {categories[Category.DUPLICATE.value]} |",
        f"| A labelled non-claim | {categories[Category.NON_CLAIM.value]} |",
        f"| False detection | {categories[Category.FALSE_DETECTION.value]} |",
        f"| Real, but not labelled (not counted in precision) | "
        f"{categories[Category.UNLABELLED.value]} |",
        f"| Waiting for a decision (counted as wrong for now) | "
        f"{categories[Category.PENDING.value]} |",
        "",
        "## Latency",
        "",
        "From a segment reaching claim detection to the claim's verdict. Includes "
        "rate-limit waits and excludes speech-to-text.",
        "",
        "| Stage | Median | p90 |",
        "|---|---|---|",
    ]
    for stage, values in scores.latency_ms.items():
        lines.append(f"| {stage} | {_ms(values['median'])} | {_ms(values['p90'])} |")
    if scores.by_confidence:
        lines += [
            "",
            "## Verdict accuracy by confidence",
            "",
            "Of planted claims found. If confidence means anything, accuracy should "
            "rise with it.",
            "",
            "| Confidence | Verdict accuracy |",
            "|---|---|",
        ]
        lines += [f"| {band} | {rate} |" for band, rate in scores.by_confidence.items()]
    return "\n".join(lines) + "\n"


def scores_as_dict(
    metadata: RunMetadata,
    datasets: dict[str, GroundTruthDataset],
    scored: dict[str, tuple[GroundTruthDataset, ConversationResult]],
    scores: Scores,
    reasons: list[str],
) -> dict:
    return {
        "runId": metadata.run_id,
        "label": metadata.label,
        "llmModel": metadata.llm_model,
        "input": metadata.input,
        "provisional": reasons,
        "datasets": {
            name: {
                "segmentsHash": dataset.segments_hash,
                "labelsHash": dataset.labels_hash,
            }
            for name, (dataset, _) in sorted(scored.items())
        },
        "correctOverall": scores.correct_overall.as_dict(),
        "verdictAccuracy": scores.verdict_accuracy.as_dict(),
        "recall": scores.recall.as_dict(),
        "precision": scores.precision.as_dict(),
        "wrongClaimsFlagged": scores.wrong_claims_flagged.as_dict(),
        "falseCalledTrue": scores.false_called_true.as_dict(),
        "trueClaimsFlagged": scores.true_claims_flagged.as_dict(),
        "perVerdict": {
            verdict: {name: rate.as_dict() for name, rate in rates.items()}
            for verdict, rates in scores.per_verdict.items()
        },
        "confusion": scores.confusion,
        "categories": scores.categories,
        "nonClaimKinds": scores.non_claim_kinds,
        "latencyMs": scores.latency_ms,
        "byConfidence": {
            band: rate.as_dict() for band, rate in scores.by_confidence.items()
        },
    }


def write_outputs(
    run_dir: Path,
    metadata: RunMetadata,
    datasets: dict[str, GroundTruthDataset],
    scored: dict[str, tuple[GroundTruthDataset, ConversationResult]],
    scores: Scores,
    reasons: list[str],
) -> None:
    (run_dir / "scores.json").write_text(
        json.dumps(
            scores_as_dict(metadata, datasets, scored, scores, reasons),
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    with (run_dir / "claims.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, CSV_FIELDS)
        writer.writeheader()
        writer.writerows(scores.rows)
    (run_dir / "summary.md").write_text(
        render_summary(metadata, scores, reasons, len(scored)), encoding="utf-8"
    )


def scored_conversations(
    datasets: dict[str, GroundTruthDataset],
    results: dict[str, ConversationResult],
) -> dict[str, tuple[GroundTruthDataset, ConversationResult]]:
    """Conversations that finished, and whose words still match the dataset."""
    return {
        name: (datasets[name], result)
        for name, result in results.items()
        if name in datasets
        and result.status is RunStatus.COMPLETE
        and result.segments_hash == datasets[name].segments_hash
    }


def pick(
    datasets: dict[str, GroundTruthDataset], names: list[str]
) -> dict[str, GroundTruthDataset]:
    """Only the named datasets, such as one half of the split."""
    return {name: datasets[name] for name in names if name in datasets}


def review(
    pending: list[tuple[str, Outcome]],
    decisions: Decisions,
    ask: Callable[[str], str] = input,
    save: Callable[[Decisions], None] = save_decisions,
) -> None:
    """Ask a person about each undecided claim, saving after each answer."""
    seen: set[tuple[str, str]] = set()
    for name, outcome in pending:
        key = normalise(outcome.claim.text)
        if (name, key) in seen:
            continue
        seen.add((name, key))
        logger.info("\n[%s] Found: %s", name, outcome.claim.text)
        for number, candidate in enumerate(outcome.candidates, start=1):
            what = candidate.expected_id or candidate.non_claim_kind
            logger.info(
                "  %d) %s (%.2f): %s",
                number,
                what,
                candidate.similarity,
                candidate.text,
            )
        answer = (
            ask(
                "Number to match, f = false detection, u = real but unlabelled, "
                "s = skip, q = quit: "
            )
            .strip()
            .casefold()
        )
        if answer == "q":
            return
        decision = _decision_from(answer, outcome)
        if decision is not None:
            decisions.setdefault(name, {})[key] = decision
            save(decisions)


def _decision_from(answer: str, outcome: Outcome) -> Decision | None:
    if answer == "f":
        return Decision(Category.FALSE_DETECTION)
    if answer == "u":
        return Decision(Category.UNLABELLED)
    if answer.isdigit() and 1 <= int(answer) <= len(outcome.candidates):
        candidate = outcome.candidates[int(answer) - 1]
        if candidate.expected_id:
            return Decision(Category.MATCHED, expected_id=candidate.expected_id)
        return Decision(Category.NON_CLAIM, non_claim_kind=candidate.non_claim_kind)
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_id")
    parser.add_argument(
        "--review", action="store_true", help="decide the undecided claims first"
    )
    parser.add_argument(
        "--split",
        choices=sorted(SPLIT_KEYS),
        help="score only one half of datasets/split.json, into a folder of that "
        "name inside the run's folder",
    )
    parser.add_argument("--dir", type=Path, default=GROUND_TRUTH_DIR)
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument("--decisions", type=Path, default=DECISIONS_PATH)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    run_dir = args.results_dir / args.run_id
    metadata = load_metadata(run_dir)
    results = load_results(run_dir)
    datasets = {path.stem: load_dataset(path) for path in args.dir.glob("*.json")}
    out_dir = run_dir
    if args.split:
        datasets = pick(datasets, load_split(args.split))
        out_dir = run_dir / args.split
        out_dir.mkdir(exist_ok=True)
    decisions = load_decisions(args.decisions)
    scored = scored_conversations(datasets, results)
    scores = score(scored, decisions)

    if args.review:
        review(
            scores.pending,
            decisions,
            save=lambda current: save_decisions(current, args.decisions),
        )
        scores = score(scored, decisions)

    reasons = provisional_reasons(metadata, datasets, results, scored, scores)
    write_outputs(out_dir, metadata, datasets, scored, scores, reasons)
    logger.info(render_summary(metadata, scores, reasons, len(scored)))


if __name__ == "__main__":
    main()
