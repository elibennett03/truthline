import pytest

from truthline_backend.pipeline.calibration import CALIBRATION_POINTS, calibrate
from truthline_backend.pipeline.models import Verdict


def test_points_cover_0_to_100_and_both_columns_rise():
    xs = [x for x, _ in CALIBRATION_POINTS]
    ys = [y for _, y in CALIBRATION_POINTS]
    assert xs[0] == 0 and xs[-1] == 100
    assert xs == sorted(set(xs))
    assert ys == sorted(ys)
    assert all(0 <= y <= 100 for y in ys)


@pytest.mark.parametrize(("x", "y"), CALIBRATION_POINTS)
def test_each_point_maps_to_its_value(x: int, y: int):
    assert calibrate(x, Verdict.FALSE) == y


def test_numbers_between_points_are_on_the_line_between_them():
    (x0, y0), (x1, y1) = CALIBRATION_POINTS[-2:]
    middle = (x0 + x1) // 2
    expected = round(y0 + (y1 - y0) * (middle - x0) / (x1 - x0))

    assert calibrate(middle, Verdict.TRUE) == expected


def test_a_higher_confidence_never_shows_lower():
    shown = [calibrate(x, Verdict.MISLEADING) for x in range(101)]

    assert shown == sorted(shown)


def test_out_of_range_numbers_are_limited():
    assert calibrate(-5, Verdict.TRUE) == CALIBRATION_POINTS[0][1]
    assert calibrate(250, Verdict.TRUE) == CALIBRATION_POINTS[-1][1]


def test_unverifiable_verdicts_are_left_alone():
    assert calibrate(93, Verdict.UNVERIFIABLE) == 93
