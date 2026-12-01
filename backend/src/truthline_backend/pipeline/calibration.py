"""Adjusts a verdict's confidence to how often such verdicts were right.

The LLM tends to say 90 or more even when it's wrong, so the blended number
(`source_quality.blend_confidence`) runs high. `calibrate` maps it through
`CALIBRATION_POINTS`, straight lines between points measured on the tune half
of the evaluation set (`evaluation/datasets/split.json`), so the number shown
is closer to how often verdicts like it were right.

Refit with `evaluation/scripts/check_calibration.py <run id> --split tune`
after a change to the verifier, and check the result on the held-out half.
"""

from truthline_backend.pipeline.models import Verdict

# (blended confidence, confidence to show), with both rising. Fit on the tune
# half of run FITTED_ON (40 claims) by `check_calibration.py --fit`. Numbers
# between points are on the line between them. On that run the unadjusted
# number was already within 4.8 points of how often verdicts were right, so
# these change it by a few points at most. Check them on the held-out half.
FITTED_ON = "20261127T165441Z"
CALIBRATION_POINTS: tuple[tuple[int, int], ...] = (
    (0, 0),
    (85, 81),
    (96, 92),
    (100, 92),
)


def calibrate(confidence: int, verdict: Verdict) -> int:
    """The confidence to show for a blended `confidence` from 0 to 100.

    Unverifiable verdicts are left alone: the evaluation set has too few of
    them to measure, and their confidence means something else (how sure the
    sources can't settle it).
    """
    if verdict is Verdict.UNVERIFIABLE:
        return confidence
    confidence = max(0, min(100, confidence))
    for (x0, y0), (x1, y1) in zip(
        CALIBRATION_POINTS, CALIBRATION_POINTS[1:], strict=False
    ):
        if confidence <= x1:
            return round(y0 + (y1 - y0) * (confidence - x0) / (x1 - x0))
    return CALIBRATION_POINTS[-1][1]
