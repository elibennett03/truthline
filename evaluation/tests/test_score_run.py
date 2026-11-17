import json

import pytest
from compare_runs import IncomparableRuns, check_comparable, render_comparison
from ground_truth import GroundTruthDataset
from run_results import (
    ConversationResult,
    RawClaim,
    RunMetadata,
    RunSession,
    RunStatus,
)
from score_run import (
    pick,
    provisional_reasons,
    render_summary,
    review,
    scored_conversations,
    scores_as_dict,
    write_outputs,
)
from scoring import Category, Decision, normalise, score
from truthline_backend.pipeline.models import Verdict

SESSION = RunSession(
    started_at="2026-11-04T00:00:00Z",
    git_commit="abc",
    git_dirty=False,
    pipeline_version="p1",
)
METADATA = RunMetadata(
    run_id="run1", label="baseline", llm_model="model", sessions=[SESSION]
)
REVIEWERS = [
    {"name": "A Person", "date": "2026-11-05"},
    {"name": "B Person", "date": "2026-11-05"},
]


def dataset(reviewed: bool = True, text: str = "One.") -> GroundTruthDataset:
    return GroundTruthDataset.model_validate(
        {
            "title": "T",
            "description": "D",
            "origin": "chatbot",
            "segments": [text],
            "expectedClaims": [
                {
                    "id": "c1",
                    "text": "Sydney is the capital of Australia.",
                    "verdict": "false",
                    "evidence": "E",
                    "sourceUrl": "https://example.com",
                    "segments": [0],
                }
            ],
            "reviewedBy": REVIEWERS if reviewed else [],
        }
    )


def result(
    data: GroundTruthDataset,
    claim_text: str = "Sydney is the capital of Australia.",
    status: RunStatus = RunStatus.COMPLETE,
) -> ConversationResult:
    return ConversationResult(
        dataset="chat",
        segments_hash=data.segments_hash,
        status=status,
        claims=[
            RawClaim(id="1", segment_id="s", text=claim_text, verdict=Verdict.FALSE)
        ],
    )


def reasons_for(
    data: GroundTruthDataset,
    raw: ConversationResult,
    metadata: RunMetadata = METADATA,
) -> list[str]:
    datasets = {"chat": data}
    results = {"chat": raw}
    scored = scored_conversations(datasets, results)
    return provisional_reasons(metadata, datasets, results, scored, score(scored))


def test_an_agents_ruling_keeps_a_run_provisional_until_a_person_confirms_it() -> None:
    data = dataset()
    raw = result(data, claim_text="Something else entirely.")
    key = normalise("Something else entirely.")
    datasets = {"chat": data}
    results = {"chat": raw}
    scored = scored_conversations(datasets, results)

    def reasons(decision: Decision) -> list[str]:
        scores = score(scored, {"chat": {key: decision}})
        return provisional_reasons(METADATA, datasets, results, scored, scores)

    assert any(
        "1 by claude" in reason
        for reason in reasons(Decision(Category.FALSE_DETECTION, decided_by="claude"))
    )
    assert reasons(Decision(Category.FALSE_DETECTION)) == []


def test_a_clean_reviewed_run_is_final() -> None:
    data = dataset()

    assert reasons_for(data, result(data)) == []


def test_unreviewed_dataset_is_provisional() -> None:
    data = dataset(reviewed=False)

    assert "two teammates' review" in reasons_for(data, result(data))[0]


def test_incomplete_conversation_is_left_out_and_flagged() -> None:
    data = dataset()
    raw = result(data, status=RunStatus.INCOMPLETE)

    assert scored_conversations({"chat": data}, {"chat": raw}) == {}
    assert "not finished" in reasons_for(data, raw)[0]


def test_changed_words_are_left_out_and_flagged() -> None:
    raw = result(dataset())
    changed = dataset(text="Different words.")

    assert scored_conversations({"chat": changed}, {"chat": raw}) == {}
    assert any("changed since" in r for r in reasons_for(changed, raw))


def test_pending_claims_are_provisional() -> None:
    data = dataset()

    reasons = reasons_for(data, result(data, claim_text="Something unrelated."))

    assert any("need a decision" in reason for reason in reasons)


def test_dirty_or_mixed_code_is_provisional() -> None:
    data = dataset()
    dirty = METADATA.model_copy(
        update={"sessions": [SESSION.model_copy(update={"git_dirty": True})]}
    )
    mixed = METADATA.model_copy(
        update={
            "sessions": [SESSION, SESSION.model_copy(update={"pipeline_version": "p2"})]
        }
    )

    assert any("uncommitted" in r for r in reasons_for(data, result(data), dirty))
    assert any("more than one" in r for r in reasons_for(data, result(data), mixed))


def test_commits_that_leave_the_pipeline_alone_stay_final() -> None:
    data = dataset()
    resumed = METADATA.model_copy(
        update={"sessions": [SESSION, SESSION.model_copy(update={"git_commit": "def"})]}
    )

    assert reasons_for(data, result(data), resumed) == []


def test_summary_and_output_files(tmp_path) -> None:
    data = dataset()
    scored = {"chat": (data, result(data))}
    scores = score(scored)

    write_outputs(tmp_path, METADATA, {"chat": data}, scored, scores, ["Not done."])

    summary = (tmp_path / "summary.md").read_text()
    assert "**Provisional.**" in summary
    assert "100.0% (1/1" in summary
    assert "| false | 0 | 1 | 0 | 0 |" in summary
    saved = json.loads((tmp_path / "scores.json").read_text())
    assert saved["correctOverall"]["count"] == 1
    assert saved["provisional"] == ["Not done."]
    assert saved["datasets"]["chat"]["segmentsHash"] == data.segments_hash
    assert "expectedVerdict" in (tmp_path / "claims.csv").read_text()


def test_final_summary_has_no_warning() -> None:
    data = dataset()
    scores = score({"chat": (data, result(data))})

    assert "Provisional" not in render_summary(METADATA, scores, [], 1)


def test_review_saves_each_answer_and_can_quit() -> None:
    data = dataset()
    texts = ["Unknown A.", "Unknown B.", "Unknown C."]
    raw = result(data)
    raw.claims = [
        RawClaim(id=t, segment_id="s", text=t, verdict=Verdict.TRUE) for t in texts
    ]
    pending = score({"chat": (data, raw)}).pending
    answers = iter(["1", "f", "q"])
    saves = []
    decisions = {}

    review(
        pending,
        decisions,
        ask=lambda _: next(answers),
        save=lambda current: saves.append(len(current["chat"])),
    )

    chat = decisions["chat"]
    assert chat[normalise(texts[0])].category is Category.MATCHED
    assert chat[normalise(texts[0])].expected_id == "c1"
    assert chat[normalise(texts[1])].category is Category.FALSE_DETECTION
    assert normalise(texts[2]) not in chat
    assert saves == [1, 2]


def scored_dict(data: GroundTruthDataset, run_id: str = "run1") -> dict:
    scored = {"chat": (data, result(data))}
    metadata = METADATA.model_copy(update={"run_id": run_id, "label": run_id})
    return scores_as_dict(metadata, {"chat": data}, scored, score(scored), [])


def test_comparison_allows_the_same_conversations() -> None:
    data = dataset()
    runs = [scored_dict(data, "a"), scored_dict(data, "b")]

    assert check_comparable(runs) == []
    table = render_comparison(runs)
    assert "| Metric | a | b |" in table
    assert "% correct, false" in table


def test_comparison_refuses_different_conversations() -> None:
    runs = [scored_dict(dataset()), scored_dict(dataset(text="Other."), "b")]

    with pytest.raises(IncomparableRuns):
        check_comparable(runs)


def test_comparison_warns_about_different_labels() -> None:
    relabelled = dataset().model_copy(deep=True)
    relabelled.expected_claims[0].evidence = "Better evidence."
    runs = [scored_dict(dataset()), scored_dict(relabelled, "b")]

    assert "different labels" in check_comparable(runs)[0]


def test_pick_keeps_only_the_named_datasets() -> None:
    datasets = {"a": object(), "b": object()}

    assert pick(datasets, ["b", "not_a_dataset"]) == {"b": datasets["b"]}
