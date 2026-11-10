"""The ground-truth dataset format, and the checks every file must pass.

One JSON file per conversation, in `evaluation/datasets/ground_truth/`. The
format is described in `evaluation/README.md`.
"""

import hashlib
import json
import re
from datetime import date
from enum import StrEnum
from pathlib import Path

from pydantic import ConfigDict, Field, HttpUrl, model_validator
from truthline_backend.pipeline.models import CamelModel, Verdict

GROUND_TRUTH_DIR = Path(__file__).resolve().parents[1] / "datasets" / "ground_truth"

# Which conversations prompts may be tuned on, and which are kept for reporting.
SPLIT_PATH = GROUND_TRUTH_DIR.parent / "split.json"
SPLIT_KEYS = {"tune": "tune", "held-out": "heldOut"}

# Each file needs this many different people's sign-off to count as checked.
REQUIRED_REVIEWERS = 2


class Origin(StrEnum):
    """Where a conversation came from."""

    CHATBOT = "chatbot"
    SCRIPTED = "scripted"
    NATURAL = "natural"


class NonClaimKind(StrEnum):
    """Why something a speaker said shouldn't be listed as a claim."""

    OPINION = "opinion"
    ANECDOTE = "anecdote"
    SMALL_TALK = "smallTalk"
    REACTION = "reaction"
    REPEAT = "repeat"


class _DatasetModel(CamelModel):
    model_config = ConfigDict(extra="forbid")


class Review(_DatasetModel):
    """A teammate's sign-off that they checked every label in the file."""

    name: str = Field(min_length=1)
    date: date


class ExpectedClaim(_DatasetModel):
    """A planted claim and its known answer."""

    id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    verdict: Verdict
    evidence: str = Field(min_length=1)
    source_url: HttpUrl
    segments: list[int] = Field(min_length=1)


class NonClaim(_DatasetModel):
    """Something said that the claim detector should skip."""

    text: str = Field(min_length=1)
    segments: list[int] = Field(min_length=1)
    kind: NonClaimKind


class Dispute(_DatasetModel):
    """A disagreement over a label, and how it was settled."""

    item: str = Field(min_length=1)
    note: str = Field(min_length=1)
    outcome: str = Field(min_length=1)


class GroundTruthDataset(_DatasetModel):
    """One conversation with the right answer for everything said in it."""

    title: str = Field(min_length=1)
    description: str = Field(min_length=1)
    origin: Origin
    segments: list[str] = Field(min_length=1)
    expected_claims: list[ExpectedClaim] = Field(min_length=1)
    non_claims: list[NonClaim] = Field(default_factory=list)
    reviewed_by: list[Review] = Field(default_factory=list)
    disputes: list[Dispute] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_references(self) -> "GroundTruthDataset":
        ids = [claim.id for claim in self.expected_claims]
        if len(ids) != len(set(ids)):
            raise ValueError("expected claim ids must be unique")

        count = len(self.segments)
        labelled = self.expected_claims + self.non_claims
        for item in labelled:
            for index in item.segments:
                if not 0 <= index < count:
                    raise ValueError(
                        f"{item.text!r} refers to segment {index}, "
                        f"but there are {count}"
                    )

        covered = {index for item in labelled for index in item.segments}
        if unlabelled := sorted(set(range(count)) - covered):
            raise ValueError(f"segments with no label: {unlabelled}")

        for non_claim in self.non_claims:
            spoken = " ".join(self.segments[i] for i in non_claim.segments)
            if _words(non_claim.text) not in _words(spoken):
                raise ValueError(
                    f"non-claim {non_claim.text!r} isn't said in its segments"
                )

        names = [review.name.casefold() for review in self.reviewed_by]
        if len(names) != len(set(names)):
            raise ValueError("reviewedBy lists the same person twice")

        for dispute in self.disputes:
            if dispute.item not in ids:
                raise ValueError(f"dispute refers to unknown claim {dispute.item!r}")
        return self

    @property
    def is_reviewed(self) -> bool:
        return len(self.reviewed_by) >= REQUIRED_REVIEWERS

    @property
    def segments_hash(self) -> str:
        """Changes only when what's said changes, which means a run must redo it."""
        return _hash(self.segments)

    @property
    def labels_hash(self) -> str:
        """Changes when the answers change, which only needs a re-score."""
        return _hash(
            [c.model_dump(mode="json") for c in self.expected_claims]
            + [n.model_dump(mode="json") for n in self.non_claims]
        )


def _hash(value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()[:16]


def _words(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.casefold()).split())


def load_split(half: str, path: Path = SPLIT_PATH) -> list[str]:
    """The dataset names in one half of the split: `tune` or `held-out`."""
    return json.loads(path.read_text(encoding="utf-8"))[SPLIT_KEYS[half]]


def load_dataset(path: Path) -> GroundTruthDataset:
    """Read one dataset file. Raises `pydantic.ValidationError` if it's invalid."""
    return GroundTruthDataset.model_validate_json(path.read_text(encoding="utf-8"))
