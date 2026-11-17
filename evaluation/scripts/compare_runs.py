"""Compare scored runs side by side, for experiments between stage options.

Runs are only comparable on the same conversations, so this refuses runs whose
words differ unless told otherwise. Makes no API calls.

    uv run --project backend python evaluation/scripts/compare_runs.py <run id> <run id>
"""

import argparse
import json
import logging
from pathlib import Path

from run_results import RESULTS_DIR

logger = logging.getLogger("compare_runs")

METRICS = [
    ("% correct", "correctOverall"),
    ("Verdict accuracy", "verdictAccuracy"),
    ("Detection recall", "recall"),
    ("Detection precision", "precision"),
    ("Wrong claims flagged", "wrongClaimsFlagged"),
]


class IncomparableRuns(ValueError):
    """The runs weren't made over the same conversations."""


def check_comparable(runs: list[dict]) -> list[str]:
    """Raise if the words differ. Returns warnings about other differences."""
    first = runs[0]["datasets"]
    for run in runs[1:]:
        other = run["datasets"]
        if {name: d["segmentsHash"] for name, d in first.items()} != {
            name: d["segmentsHash"] for name, d in other.items()
        }:
            raise IncomparableRuns(
                f"{runs[0]['runId']} and {run['runId']} used different conversations."
            )
    warnings = []
    for run in runs[1:]:
        if {n: d["labelsHash"] for n, d in first.items()} != {
            n: d["labelsHash"] for n, d in run["datasets"].items()
        }:
            warnings.append(
                f"{run['runId']} was scored with different labels. Re-score both "
                "runs with score_run.py."
            )
    warnings += [
        f"{run['runId']} is provisional." for run in runs if run["provisional"]
    ]
    return warnings


def _rate(rate: dict) -> str:
    if rate["percent"] is None:
        return "n/a"
    low, high = rate["interval95"]
    counts = f"{rate['count']}/{rate['total']}"
    return f"{rate['percent']:.1f}% ({counts}, {low:.0f}-{high:.0f})"


def _ms(value: float | None) -> str:
    return "n/a" if value is None else f"{value / 1000:.1f} s"


def render_comparison(runs: list[dict]) -> str:
    names = [run["label"] or run["runId"] for run in runs]
    lines = [
        "| Metric | " + " | ".join(names) + " |",
        "|---|" + "---|" * len(runs),
    ]
    for title, key in METRICS:
        if any(key not in run for run in runs):
            continue  # A run scored before this metric existed: re-score it.
        lines.append(f"| {title} | " + " | ".join(_rate(r[key]) for r in runs) + " |")
    for verdict in runs[0]["perVerdict"]:
        cells = " | ".join(
            _rate(run["perVerdict"][verdict]["correctOverall"]) for run in runs
        )
        lines.append(f"| % correct, {verdict} | {cells} |")
    for stat in ("median", "p90"):
        cells = " | ".join(_ms(run["latencyMs"]["total"][stat]) for run in runs)
        lines.append(f"| Latency, {stat} | {cells} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_ids", nargs="+", metavar="RUN_ID")
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    parser.add_argument(
        "--allow-different-datasets",
        action="store_true",
        help="compare even though the conversations differ",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    runs = [
        json.loads((args.results_dir / run_id / "scores.json").read_text("utf-8"))
        for run_id in args.run_ids
    ]
    warnings = []
    try:
        warnings = check_comparable(runs)
    except IncomparableRuns as error:
        if not args.allow_different_datasets:
            raise SystemExit(
                f"{error} Use --allow-different-datasets to go ahead."
            ) from None
        warnings.append(str(error))
    for warning in warnings:
        logger.warning("Warning: %s", warning)
    logger.info(render_comparison(runs))


if __name__ == "__main__":
    main()
