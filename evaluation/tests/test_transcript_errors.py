import pytest
from transcript_errors import align, conversation_errors, words


@pytest.mark.parametrize(
    ("spoken", "written"),
    [
        ("in nineteen twenty-four", "in 1924"),
        ("in two thousand seven", "in 2007"),
        ("in twenty twenty", "in 2020"),
        ("in twelve fifteen", "in 1215"),
        ("in fourteen ninety-two", "in 1492"),
        ("flight three seventy", "flight 370"),
        ("seventy-nine AD", "79 AD"),
        ("three thousand years", "3,000 years"),
        ("twenty-three medals", "23 medals"),
        ("nine point five eight seconds", "9.58 seconds"),
        ("eight glasses", "8 glasses"),
        ("nineteen hundred", "1900"),
        ("the colour red", "the color red"),
        ("It's TRUE!", "its true"),
    ],
)
def test_the_same_words_written_differently_match(spoken: str, written: str) -> None:
    assert words(spoken) == words(written)


def test_different_numbers_still_differ() -> None:
    assert words("in nineteen twenty-four") != words("in 1934")


def test_point_after_a_number_only_joins_digits() -> None:
    assert words("nine point of view") == ["9", "point", "of", "view"]


def test_identical_text_has_no_errors() -> None:
    result = align(["a", "b", "c"], ["a", "b", "c"])

    assert result.errors == 0
    assert result.rate == 0
    assert result.word_errors == (False, False, False)


def test_hand_worked_substitution_deletion_and_insertion() -> None:
    # the (cat -> dog) sat [on deleted] the mat [now inserted]
    result = align(
        ["the", "cat", "sat", "on", "the", "mat"],
        ["the", "dog", "sat", "the", "mat", "now"],
    )

    assert (result.substitutions, result.deletions, result.insertions) == (1, 1, 1)
    assert result.rate == pytest.approx(3 / 6)
    assert result.word_errors == (False, True, False, True, False, True)


def test_nothing_heard_is_all_deletions() -> None:
    result = align(["a", "b"], [])

    assert (result.substitutions, result.deletions, result.insertions) == (0, 2, 0)
    assert result.rate == 1


def test_empty_reference_does_not_crash() -> None:
    result = align([], ["a"])

    assert result.insertions == 1
    assert result.rate == 0


def test_errors_are_traced_to_each_segment_even_if_cut_differently() -> None:
    said = ["Mars has two moons.", "Venus is the hottest planet.", "Thanks."]
    # Speech-to-text joined the first two segments and misheard one word.
    heard = ["Mars has 2 moons. Venus is the hottest plan it.", "Thanks."]

    errors = conversation_errors(said, heard)

    assert errors.in_segments([0]) == (0, 4)
    assert errors.in_segments([1])[0] > 0
    assert errors.in_segments([2]) == (0, 1)


def test_split_claim_counts_both_of_its_segments() -> None:
    errors = conversation_errors(["red blue", "green pink"], ["red blue", "green gold"])

    assert errors.in_segments([0, 1]) == (1, 4)
