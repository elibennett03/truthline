"""Check the ground-truth datasets and print how much of the target they cover.

Needs no API keys.

    uv run --project backend python evaluation/scripts/validate_datasets.py
"""

import argparse
import logging
from collections import Counter
from pathlib import Path

from ground_truth import GROUND_TRUTH_DIR, GroundTruthDataset, load_dataset
from pydantic import ValidationError
from truthline_backend.pipeline.models import Verdict

logger = logging.getLogger("validate_datasets")

TARGET_CONVERSATIONS = 16
TARGET_CLAIMS = 90


def validate(
    paths: list[Path],
) -> tuple[dict[Path, GroundTruthDataset], dict[Path, str]]:
    """Load each file, returning the valid datasets and each file's errors."""
    datasets: dict[Path, GroundTruthDataset] = {}
    errors: dict[Path, str] = {}
    for path in paths:
        try:
            datasets[path] = load_dataset(path)
        except (ValidationError, ValueError) as error:
            errors[path] = str(error)
    return datasets, errors


def report(datasets: dict[Path, GroundTruthDataset]) -> None:
    claims = [c for d in datasets.values() for c in d.expected_claims]
    non_claims = [n for d in datasets.values() for n in d.non_claims]
    for path, dataset in sorted(datasets.items()):
        logger.info(
            "%-24s %-8s %3d segments %3d claims %3d non-claims %d of 2 reviews",
            path.stem,
            dataset.origin,
            len(dataset.segments),
            len(dataset.expected_claims),
            len(dataset.non_claims),
            len(dataset.reviewed_by),
        )
    logger.info(
        "\nConversations: %d of %d. Claims: %d of about %d. Non-claims: %d.",
        len(datasets),
        TARGET_CONVERSATIONS,
        len(claims),
        TARGET_CLAIMS,
        len(non_claims),
    )
    verdicts = Counter(claim.verdict for claim in claims)
    logger.info("Verdicts: %s", ", ".join(f"{v.value} {verdicts[v]}" for v in Verdict))
    origins = Counter(dataset.origin.value for dataset in datasets.values())
    logger.info("Origins: %s", ", ".join(f"{k} {origins[k]}" for k in sorted(origins)))
    kinds = Counter(non_claim.kind.value for non_claim in non_claims)
    logger.info("Non-claims: %s", ", ".join(f"{k} {kinds[k]}" for k in sorted(kinds)))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--dir", type=Path, default=GROUND_TRUTH_DIR, help="folder of dataset files"
    )
    parser.add_argument(
        "--require-reviewed",
        action="store_true",
        help="also fail if a file doesn't have two teammates' sign-off",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    paths = sorted(args.dir.glob("*.json"))
    if not paths:
        logger.error("No dataset files in %s", args.dir)
        return 1
    datasets, errors = validate(paths)
    report(datasets)
    for path, error in errors.items():
        logger.error("\nINVALID %s:\n%s", path.name, error)
    if errors:
        return 1
    unreviewed = [p.stem for p, d in sorted(datasets.items()) if not d.is_reviewed]
    if unreviewed:
        logger.info("\nStill need two reviews: %s", ", ".join(unreviewed))
        if args.require_reviewed:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
