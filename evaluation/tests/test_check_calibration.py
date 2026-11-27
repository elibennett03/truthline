import csv
from pathlib import Path

import pytest
from check_calibration import Checked, calibration_gap, fit_points, load_checked
from truthline_backend.pipeline.models import Verdict


def checked(uncalibrated: int, correct: bool) -> Checked:
    return Checked("chat", Verdict.FALSE, uncalibrated, correct)


def claims(uncalibrated: int, right: int, wrong: int) -> list[Checked]:
    return [checked(uncalibrated, True)] * right + [
        checked(uncalibrated, False)
    ] * wrong


def unadjusted(confidence: int, _: Verdict) -> int:
    return confidence


def test_gap_is_zero_when_confidence_matches_how_often_it_is_right() -> None:
    assert calibration_gap(claims(80, right=4, wrong=1), unadjusted) == 0


def test_gap_weights_each_band_by_its_claims() -> None:
    # 95 shown, 50% right (gap 45) for 2 claims; 80 shown, 80% right for 5.
    sample = claims(95, right=1, wrong=1) + claims(80, right=4, wrong=1)

    assert calibration_gap(sample, unadjusted) == pytest.approx(45 * 2 / 7)


def test_fit_places_a_point_per_band_with_enough_claims() -> None:
    sample = claims(97, right=4, wrong=1) + claims(85, right=3, wrong=2)

    assert fit_points(sample) == ((0, 0), (85, 60), (97, 80), (100, 80))


def test_fit_skips_bands_with_too_few_claims() -> None:
    sample = claims(97, right=4, wrong=1) + claims(85, right=1, wrong=1)

    assert fit_points(sample) == ((0, 0), (97, 80), (100, 80))


def test_fit_merges_bands_so_the_points_always_rise() -> None:
    # The 80s were right more often than the 90s here, so they're pooled.
    sample = claims(97, right=3, wrong=2) + claims(85, right=5, wrong=0)

    points = fit_points(sample)

    assert points == ((0, 0), (91, 80), (100, 80))
    assert [y for _, y in points] == sorted(y for _, y in points)


def test_load_reads_found_planted_claims_and_falls_back_to_confidence(
    tmp_path: Path,
) -> None:
    path = tmp_path / "claims.csv"
    fields = [
        "dataset",
        "foundVerdict",
        "confidence",
        "uncalibratedConfidence",
        "verdictCorrect",
    ]
    rows = [
        ["a", "false", "70", "92", "True"],
        ["a", "true", "88", "", "False"],  # a run from before calibration
        ["a", "true", "", "", "False"],  # a failed check: no confidence
        ["a", "true", "90", "90", ""],  # not a planted claim
        ["b", "false", "60", "80", "True"],
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(rows)

    loaded = load_checked(path, datasets={"a"})

    assert loaded == [
        Checked("a", Verdict.FALSE, 92, True),
        Checked("a", Verdict.TRUE, 88, False),
    ]
