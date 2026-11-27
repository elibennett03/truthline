"""Scores a run's claims against ground truth. No API calls, so it's repeatable.

Each claim the pipeline found is sorted into one category. Clear text matches
are automatic. Anything else waits for a person, whose decision is saved in
`evaluation/match_decisions.json` so every run is judged the same way.
"""

import difflib
import json
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path

from ground_truth import GroundTruthDataset
from run_results import ConversationResult, RawClaim
from truthline_backend.pipeline.models import Verdict

DECISIONS_PATH = Path(__file__).resolve().parents[1] / "match_decisions.json"

# At least this similar (0 to 1) can match automatically.
AUTO_MATCH = 0.8
# The best match must beat the next best by this much, or a person decides.
CLEAR_MARGIN = 0.05
# Used by the smoke-test script, where matches are checked by eye.
ROUGH_MATCH = 0.6

Z_95 = 1.959964


PERSON = "person"
AUTO = "auto"


class Category(StrEnum):
    MATCHED = "matched"
    DUPLICATE = "duplicate"
    NON_CLAIM = "nonClaim"
    FALSE_DETECTION = "falseDetection"
    # A real claim the dataset forgot to label. It should be added to the dataset.
    UNLABELLED = "unlabelled"
    PENDING = "pending"


@dataclass(frozen=True)
class Decision:
    """A ruling on one found claim, normally a person's."""

    category: Category
    expected_id: str | None = None
    non_claim_kind: str | None = None
    # Anything but PERSON is reported as still needing a teammate's confirmation.
    decided_by: str = PERSON


# {dataset name: {normalised claim text: decision}}
Decisions = dict[str, dict[str, Decision]]


@dataclass(frozen=True)
class Candidate:
    """Something a found claim might be, for a reviewer to choose from."""

    similarity: float
    expected_id: str | None
    non_claim_kind: str | None
    text: str


@dataclass(frozen=True)
class Outcome:
    """What one found claim turned out to be."""

    claim: RawClaim
    category: Category
    expected_id: str | None = None
    non_claim_kind: str | None = None
    decided_by: str = AUTO
    similarity: float = 0.0
    candidates: tuple[Candidate, ...] = ()


def normalise(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, normalise(a), normalise(b)).ratio()


def match_claims(
    expected: Sequence[str], found: Sequence[str]
) -> dict[int, tuple[int, float]]:
    """Pair each expected claim with at most one found claim, most similar first.

    Returns {expected index: (found index, similarity)}. A rough match for the
    smoke-test script. Scoring uses `classify` instead.
    """
    pairs = sorted(
        (
            (similarity(e, f), i, j)
            for i, e in enumerate(expected)
            for j, f in enumerate(found)
        ),
        reverse=True,
    )
    matches: dict[int, tuple[int, float]] = {}
    used: set[int] = set()
    for score, i, j in pairs:
        if score < ROUGH_MATCH:
            break
        if i not in matches and j not in used:
            matches[i] = (j, score)
            used.add(j)
    return matches


def classify(
    dataset: GroundTruthDataset,
    claims: Sequence[RawClaim],
    decisions: dict[str, Decision] | None = None,
) -> list[Outcome]:
    """Sort a conversation's found claims into categories, keeping their order."""
    decisions = decisions or {}
    outcomes: dict[int, Outcome] = {}
    taken: set[str] = set()

    for index, claim in enumerate(claims):
        decision = decisions.get(normalise(claim.text))
        if decision is None:
            continue
        category = decision.category
        if category is Category.MATCHED:
            if decision.expected_id in taken:
                category = Category.DUPLICATE
            else:
                taken.add(decision.expected_id)
        outcomes[index] = Outcome(
            claim=claim,
            category=category,
            expected_id=decision.expected_id,
            non_claim_kind=decision.non_claim_kind,
            decided_by=decision.decided_by,
        )

    undecided = [i for i in range(len(claims)) if i not in outcomes]
    scores = {
        i: sorted(
            (
                (similarity(claims[i].text, expected.text), expected.id)
                for expected in dataset.expected_claims
            ),
            reverse=True,
        )
        for i in undecided
    }

    # Clear matches, most similar first, so each planted claim goes to its best.
    best_first = sorted(undecided, key=lambda i: scores[i][0][0], reverse=True)
    for index in best_first:
        options = scores[index]
        score, expected_id = options[0]
        runner_up = options[1][0] if len(options) > 1 else 0.0
        if (
            score >= AUTO_MATCH
            and score - runner_up >= CLEAR_MARGIN
            and expected_id not in taken
        ):
            taken.add(expected_id)
            outcomes[index] = Outcome(
                claim=claims[index],
                category=Category.MATCHED,
                expected_id=expected_id,
                similarity=score,
            )

    for index in undecided:
        if index not in outcomes:
            outcomes[index] = _classify_unmatched(dataset, claims[index], taken)

    return [outcomes[i] for i in range(len(claims))]


def _classify_unmatched(
    dataset: GroundTruthDataset, claim: RawClaim, taken: set[str]
) -> Outcome:
    candidates = sorted(
        [
            Candidate(similarity(claim.text, e.text), e.id, None, e.text)
            for e in dataset.expected_claims
        ]
        + [
            Candidate(similarity(claim.text, n.text), None, n.kind.value, n.text)
            for n in dataset.non_claims
        ],
        key=lambda candidate: candidate.similarity,
        reverse=True,
    )
    best = candidates[0]
    if best.similarity >= AUTO_MATCH:
        if best.expected_id in taken:
            return Outcome(
                claim=claim,
                category=Category.DUPLICATE,
                expected_id=best.expected_id,
                similarity=best.similarity,
            )
        if best.non_claim_kind:
            return Outcome(
                claim=claim,
                category=Category.NON_CLAIM,
                non_claim_kind=best.non_claim_kind,
                similarity=best.similarity,
            )
    return Outcome(
        claim=claim,
        category=Category.PENDING,
        similarity=best.similarity,
        candidates=tuple(candidates[:5]),
    )


@dataclass(frozen=True)
class Rate:
    """A proportion with its 95% Wilson confidence interval."""

    count: int
    total: int

    @property
    def percent(self) -> float | None:
        return 100 * self.count / self.total if self.total else None

    @property
    def interval(self) -> tuple[float, float] | None:
        if not self.total:
            return None
        n = self.total
        p = self.count / n
        z2 = Z_95**2
        centre = (p + z2 / (2 * n)) / (1 + z2 / n)
        spread = Z_95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n**2)) / (1 + z2 / n)
        return (100 * max(0.0, centre - spread), 100 * min(1.0, centre + spread))

    def as_dict(self) -> dict:
        interval = self.interval
        return {
            "count": self.count,
            "total": self.total,
            "percent": None if self.percent is None else round(self.percent, 1),
            "interval95": None if interval is None else [round(x, 1) for x in interval],
        }

    def __str__(self) -> str:
        if not self.total:
            return "n/a"
        low, high = self.interval
        return (
            f"{self.percent:.1f}% ({self.count}/{self.total}, "
            f"95% CI {low:.0f}-{high:.0f}%)"
        )


def percentile(values: Sequence[float], fraction: float) -> float | None:
    """Linear-interpolation percentile. `fraction` runs from 0 to 1."""
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


# Confidence bands for checking calibration, as (label, lowest value in the band).
CONFIDENCE_BANDS = (("90-100", 90), ("70-89", 70), ("50-69", 50), ("0-49", 0))


def confidence_band(confidence: int) -> str:
    """Which of `CONFIDENCE_BANDS` a confidence falls in."""
    return next(label for label, low in CONFIDENCE_BANDS if confidence >= low)


@dataclass
class Scores:
    """Every metric for a set of conversations."""

    correct_overall: Rate
    verdict_accuracy: Rate
    recall: Rate
    precision: Rate
    per_verdict: dict[str, dict[str, Rate]]
    confusion: dict[str, dict[str, int]]
    categories: dict[str, int]
    non_claim_kinds: dict[str, int]
    latency_ms: dict[str, dict[str, float | None]]
    rows: list[dict] = field(default_factory=list)
    pending: list[tuple[str, Outcome]] = field(default_factory=list)
    unlabelled: list[tuple[str, str]] = field(default_factory=list)
    # Of planted claims found, how many had the right verdict at each confidence.
    # Empty for runs from before verdicts had a confidence.
    by_confidence: dict[str, Rate] = field(default_factory=dict)
    # Whether a wrong claim gets flagged, whatever the exact label: planted false
    # and misleading claims called false or misleading. A missed claim isn't flagged.
    wrong_claims_flagged: Rate = field(default_factory=lambda: Rate(0, 0))
    # Of false claims found, how many were called true.
    false_called_true: Rate = field(default_factory=lambda: Rate(0, 0))
    # Of true claims found, how many were called false or misleading.
    true_claims_flagged: Rate = field(default_factory=lambda: Rate(0, 0))


def score(
    conversations: dict[str, tuple[GroundTruthDataset, ConversationResult]],
    decisions: Decisions | None = None,
) -> Scores:
    """Score complete conversations against their ground truth."""
    decisions = decisions or {}
    verdicts = [verdict.value for verdict in Verdict]
    confusion = {e: dict.fromkeys(verdicts, 0) for e in verdicts}
    planted = Counter()
    found_per = Counter()
    correct_per = Counter()
    categories = Counter({category.value: 0 for category in Category})
    kinds = Counter()
    rows: list[dict] = []
    pending: list[tuple[str, Outcome]] = []
    unlabelled: list[tuple[str, str]] = []
    timings = {"detection": [], "retrieval": [], "verification": [], "total": []}
    band_found = Counter()
    band_correct = Counter()

    for name, (dataset, result) in sorted(conversations.items()):
        outcomes = classify(dataset, result.claims, decisions.get(name))
        matched = {o.expected_id: o for o in outcomes if o.category is Category.MATCHED}
        for outcome in outcomes:
            categories[outcome.category.value] += 1
            if outcome.category is Category.NON_CLAIM and outcome.non_claim_kind:
                kinds[outcome.non_claim_kind] += 1
            if outcome.category is Category.PENDING:
                pending.append((name, outcome))
            if outcome.category is Category.UNLABELLED:
                unlabelled.append((name, outcome.claim.text))
            if outcome.claim.timings:
                time = outcome.claim.timings
                timings["detection"].append(time.detection_ms)
                timings["retrieval"].append(time.retrieval_ms)
                timings["verification"].append(time.verification_ms)
                timings["total"].append(time.total_ms)
            if outcome.category is not Category.MATCHED:
                rows.append(_row(name, None, outcome))

        for expected in dataset.expected_claims:
            verdict = expected.verdict.value
            planted[verdict] += 1
            outcome = matched.get(expected.id)
            if outcome is None:
                rows.append(_row(name, expected, None))
                continue
            found_per[verdict] += 1
            got = outcome.claim.verdict.value
            confusion[verdict][got] += 1
            correct_per[verdict] += got == verdict
            if outcome.claim.confidence is not None:
                band = confidence_band(outcome.claim.confidence)
                band_found[band] += 1
                band_correct[band] += got == verdict
            rows.append(_row(name, expected, outcome))

    all_planted = sum(planted.values())
    all_matched = sum(found_per.values())
    all_correct = sum(correct_per.values())
    all_found = sum(categories.values())
    judged = all_found - categories[Category.UNLABELLED.value]
    wrong, flags = ("false", "misleading"), ("false", "misleading")

    def called(expected: Sequence[str], got: Sequence[str]) -> int:
        return sum(confusion[e][g] for e in expected for g in got)

    return Scores(
        correct_overall=Rate(all_correct, all_planted),
        verdict_accuracy=Rate(all_correct, all_matched),
        recall=Rate(all_matched, all_planted),
        precision=Rate(all_matched, judged),
        per_verdict={
            v: {
                "correctOverall": Rate(correct_per[v], planted[v]),
                "verdictAccuracy": Rate(correct_per[v], found_per[v]),
                "recall": Rate(found_per[v], planted[v]),
            }
            for v in verdicts
        },
        confusion=confusion,
        categories=dict(categories),
        non_claim_kinds=dict(kinds),
        latency_ms={
            stage: {
                "median": percentile(values, 0.5),
                "p90": percentile(values, 0.9),
            }
            for stage, values in timings.items()
        },
        rows=rows,
        pending=pending,
        unlabelled=unlabelled,
        by_confidence={
            label: Rate(band_correct[label], band_found[label])
            for label, _ in CONFIDENCE_BANDS
        }
        if band_found
        else {},
        wrong_claims_flagged=Rate(
            called(wrong, flags), sum(planted[verdict] for verdict in wrong)
        ),
        false_called_true=Rate(called(["false"], ["true"]), found_per["false"]),
        true_claims_flagged=Rate(called(["true"], flags), found_per["true"]),
    )


def _row(name: str, expected, outcome: Outcome | None) -> dict:
    claim = outcome.claim if outcome else None
    got = claim.verdict.value if claim and claim.verdict else ""
    want = expected.verdict.value if expected else ""
    return {
        "dataset": name,
        "expectedId": expected.id if expected else "",
        "expectedText": expected.text if expected else "",
        "expectedVerdict": want,
        "category": outcome.category.value if outcome else "missed",
        "foundText": claim.text if claim else "",
        "foundVerdict": got,
        "confidence": ""
        if claim is None or claim.confidence is None
        else claim.confidence,
        "uncalibratedConfidence": _uncalibrated(claim),
        "verdictCorrect": (got == want) if expected and outcome else "",
        "similarity": round(outcome.similarity, 2) if outcome else "",
        "decidedBy": outcome.decided_by if outcome else "",
        "totalMs": claim.timings.total_ms if claim and claim.timings else "",
    }


def _uncalibrated(claim: RawClaim | None) -> int | str:
    """A claim's confidence before calibration, or "" if it has none."""
    if claim is None:
        return ""
    if claim.uncalibrated_confidence is not None:
        return claim.uncalibrated_confidence
    # Runs from before calibration only have the unadjusted number.
    return "" if claim.confidence is None else claim.confidence


def load_decisions(path: Path = DECISIONS_PATH) -> Decisions:
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {
        dataset: {
            text: Decision(
                Category(value["category"]),
                value.get("expectedId"),
                value.get("nonClaimKind"),
                value.get("decidedBy", PERSON),
            )
            for text, value in entries.items()
        }
        for dataset, entries in raw.items()
    }


def save_decisions(decisions: Decisions, path: Path = DECISIONS_PATH) -> None:
    raw = {
        dataset: {
            text: {
                key: value
                for key, value in (
                    ("category", decision.category.value),
                    ("expectedId", decision.expected_id),
                    ("nonClaimKind", decision.non_claim_kind),
                    (
                        "decidedBy",
                        None if decision.decided_by == PERSON else decision.decided_by,
                    ),
                )
                if value is not None
            }
            for text, decision in sorted(entries.items())
        }
        for dataset, entries in sorted(decisions.items())
    }
    path.write_text(
        json.dumps(raw, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
