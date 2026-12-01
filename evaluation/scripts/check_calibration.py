"""Check, and refit, how well verdict confidence matches how often it's right.

Reads a scored run's claims.csv (`score_run.py`), so it makes no API calls.
Fit on the tune half, and report on the held-out half:

    cd backend
    uv run python ../evaluation/scripts/check_calibration.py <run> --split tune --fit
    uv run python ../evaluation/scripts/check_calibration.py <run> --split held-out

`--fit` prints new `CALIBRATION_POINTS` for `pipeline/calibration.py`.
"""

import argparse
import csv
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from ground_truth import SPLIT_KEYS, load_split
from run_results import RESULTS_DIR
from truthline_backend.pipeline.calibration import calibrate
from truthline_backend.pipeline.models import Verdict

logger = logging.getLogger("check_calibration")

# Bands of the unadjusted confidence, as (label, lowest), highest first.
BANDS = [("95-100", 95), ("90-94", 90), ("80-89", 80), ("70-79", 70), ("0-69", 0)]

# A band needs this many claims to place a calibration point.
MIN_CLAIMS_PER_POINT = 5


@dataclass(frozen=True)
class Checked:
    """A planted claim the pipeline found, with its unadjusted confidence."""

    dataset: str
    verdict: Verdict
    uncalibrated: int
    correct: bool


def load_checked(path: Path, datasets: set[str] | None = None) -> list[Checked]:
    """The found planted claims in a claims.csv that have a confidence."""
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    checked = []
    for row in rows:
        if datasets is not None and row["dataset"] not in datasets:
            continue
        # Runs scored before the column existed only have the unadjusted number.
        raw = row.get("uncalibratedConfidence") or row["confidence"]
        if row["verdictCorrect"] not in ("True", "False") or not raw:
            continue
        checked.append(
            Checked(
                dataset=row["dataset"],
                verdict=Verdict(row["foundVerdict"]),
                uncalibrated=int(raw),
                correct=row["verdictCorrect"] == "True",
            )
        )
    return checked


def band_of(confidence: int) -> str:
    return next(label for label, low in BANDS if confidence >= low)


def by_band(checked: Sequence[Checked]) -> dict[str, list[Checked]]:
    bands: dict[str, list[Checked]] = {label: [] for label, _ in BANDS}
    for claim in checked:
        bands[band_of(claim.uncalibrated)].append(claim)
    return {label: claims for label, claims in bands.items() if claims}


Adjust = Callable[[int, Verdict], int]


def calibration_gap(checked: Sequence[Checked], adjust: Adjust) -> float:
    """How far, on average, the shown confidence is from how often it's right.

    Within each band, the gap between the average confidence shown and the
    % right, weighted by how many claims the band has (expected calibration
    error). 0 would be perfect.
    """
    if not checked:
        return 0.0
    total = 0.0
    for claims in by_band(checked).values():
        shown = sum(adjust(c.uncalibrated, c.verdict) for c in claims) / len(claims)
        right = 100 * sum(c.correct for c in claims) / len(claims)
        total += len(claims) * abs(shown - right)
    return total / len(checked)


def fit_points(
    checked: Sequence[Checked], min_claims: int = MIN_CLAIMS_PER_POINT
) -> tuple[tuple[int, int], ...]:
    """Calibration points from the bands with enough claims.

    Each point is a band's average unadjusted confidence and its % right.
    Neighbouring bands are merged where the % right would go down as
    confidence goes up, so the points always rise. Starts at (0, 0) and ends
    at 100, level with the last point.
    """
    groups = [
        list(claims)
        for claims in reversed(by_band(checked).values())
        if len(claims) >= min_claims
    ]
    merged: list[list[Checked]] = []
    for group in groups:
        merged.append(group)
        while len(merged) > 1 and _right(merged[-1]) < _right(merged[-2]):
            last = merged.pop()
            merged[-1] = merged[-1] + last
    points = [(0, 0)]
    for group in merged:
        x = round(sum(c.uncalibrated for c in group) / len(group))
        y = round(_right(group))
        if 0 < x < 100 and x > points[-1][0]:
            points.append((x, max(y, points[-1][1])))
    points.append((100, points[-1][1]))
    return tuple(points)


def _right(claims: Sequence[Checked]) -> float:
    return 100 * sum(c.correct for c in claims) / len(claims)


def report(checked: Sequence[Checked]) -> list[str]:
    lines = [
        "| Unadjusted confidence | Claims | % right | Shown now (avg) |",
        "|---|---|---|---|",
    ]
    for label, claims in by_band(checked).items():
        shown = sum(calibrate(c.uncalibrated, c.verdict) for c in claims) / len(claims)
        lines.append(
            f"| {label} | {len(claims)} | {_right(claims):.0f}% | {shown:.0f} |"
        )
    before = calibration_gap(checked, lambda confidence, _: confidence)
    after = calibration_gap(checked, calibrate)
    lines += [
        "",
        f"Average gap between confidence and % right: {before:.1f} points "
        f"unadjusted, {after:.1f} points with the current calibration.",
    ]
    return lines


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_id")
    parser.add_argument("--split", choices=sorted(SPLIT_KEYS))
    parser.add_argument(
        "--fit", action="store_true", help="also print new calibration points"
    )
    parser.add_argument("--results-dir", type=Path, default=RESULTS_DIR)
    args = parser.parse_args()

    datasets = set(load_split(args.split)) if args.split else None
    checked = load_checked(args.results_dir / args.run_id / "claims.csv", datasets)
    if not checked:
        raise SystemExit("No found planted claims with a confidence in that run.")
    half = f" ({args.split} half)" if args.split else ""
    logger.info("%s%s: %d claims\n", args.run_id, half, len(checked))
    logger.info("\n".join(report(checked)))
    if args.fit:
        points = fit_points(checked)
        logger.info("\nCALIBRATION_POINTS = %s", points)
        logger.info(
            "Gap with these points: %.1f",
            calibration_gap(checked, lambda c, v: _through(points, c, v)),
        )


def _through(points: Sequence[tuple[int, int]], confidence: int, _: Verdict) -> int:
    for (x0, y0), (x1, y1) in zip(points, points[1:], strict=False):
        if confidence <= x1:
            return round(y0 + (y1 - y0) * (confidence - x0) / (x1 - x0))
    return points[-1][1]


if __name__ == "__main__":
    main()
