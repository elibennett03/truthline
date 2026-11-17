"""Word error rate between what was said and what speech-to-text heard.

Text is put in one form first, so writing a number or word differently doesn't
count as a mistake: "nineteen twenty-four" and "1924" are the same words here.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

_UNITS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
}
_TEENS = {
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_NUMBER_WORDS = {*_UNITS, *_TEENS, *_TENS, *_SCALES}

# British spellings in the datasets. Whisper may write either.
_SPELLINGS = {
    "colour": "color",
    "colours": "colors",
    "metre": "meter",
    "metres": "meters",
    "maths": "math",
    "practise": "practice",
    "centre": "center",
}


def words(text: str) -> list[str]:
    """The text as comparable words, with numbers in digits."""
    # Keep "9.58" and "3,000" whole before punctuation goes.
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text.casefold())
    text = re.sub(r"[’']", "", text)
    tokens = re.findall(r"\d+\.\d+|\w+", text)
    return [_SPELLINGS.get(token, token) for token in _join_numbers(tokens)]


def _join_numbers(tokens: Sequence[str]) -> list[str]:
    result: list[str] = []
    index = 0
    while index < len(tokens):
        if tokens[index] not in _NUMBER_WORDS:
            result.append(tokens[index])
            index += 1
            continue
        end = index
        while end < len(tokens) and tokens[end] in _NUMBER_WORDS:
            end += 1
        number = _spoken_number(tokens[index:end])
        # "nine point five eight" is 9.58.
        if end < len(tokens) - 1 and tokens[end] == "point":
            digits = []
            after = end + 1
            while after < len(tokens) and tokens[after] in _UNITS:
                digits.append(str(_UNITS[tokens[after]]))
                after += 1
            if digits:
                number += "." + "".join(digits)
                end = after
        result.append(number)
        index = end
    return result


def _spoken_number(tokens: Sequence[str]) -> str:
    if any(token in _SCALES for token in tokens):
        return str(_cardinal(tokens))
    # Without "hundred" or "thousand", spoken numbers are read in groups:
    # "nineteen twenty four" is 1924 and "three seventy" is 370.
    groups: list[int] = []
    for token in tokens:
        if token in _UNITS and groups and groups[-1] in _TENS.values():
            groups[-1] += _UNITS[token]
        else:
            groups.append(_UNITS.get(token) or _TEENS.get(token) or _TENS.get(token, 0))
    return "".join(str(group) for group in groups)


def _cardinal(tokens: Sequence[str]) -> int:
    """A number that names its scale, such as "two thousand seven"."""
    total = 0
    current = 0
    for token in tokens:
        if token in _SCALES:
            scale = _SCALES[token]
            if scale == 100:
                current = max(current, 1) * 100
            else:
                total += max(current, 1) * scale
                current = 0
        else:
            current += _UNITS.get(token) or _TEENS.get(token) or _TENS.get(token, 0)
    return total + current


@dataclass(frozen=True)
class Alignment:
    """How one text turned into another, word by word."""

    substitutions: int
    deletions: int
    insertions: int
    reference_length: int
    # For each reference word: whether it, or the gap just after it, went wrong.
    word_errors: tuple[bool, ...]

    @property
    def errors(self) -> int:
        return self.substitutions + self.deletions + self.insertions

    @property
    def rate(self) -> float:
        return self.errors / self.reference_length if self.reference_length else 0.0


def align(reference: Sequence[str], heard: Sequence[str]) -> Alignment:
    """The smallest set of word edits turning `reference` into `heard`."""
    rows = len(reference) + 1
    columns = len(heard) + 1
    cost = [[0] * columns for _ in range(rows)]
    for row in range(rows):
        cost[row][0] = row
    for column in range(columns):
        cost[0][column] = column
    for row in range(1, rows):
        for column in range(1, columns):
            changed = reference[row - 1] != heard[column - 1]
            cost[row][column] = min(
                cost[row - 1][column - 1] + changed,
                cost[row - 1][column] + 1,
                cost[row][column - 1] + 1,
            )

    substitutions = deletions = insertions = 0
    word_errors = [False] * len(reference)
    row, column = len(reference), len(heard)
    while row or column:
        same = (
            row
            and column
            and reference[row - 1] == heard[column - 1]
            and cost[row][column] == cost[row - 1][column - 1]
        )
        if same:
            row -= 1
            column -= 1
        elif row and column and cost[row][column] == cost[row - 1][column - 1] + 1:
            substitutions += 1
            word_errors[row - 1] = True
            row -= 1
            column -= 1
        elif row and cost[row][column] == cost[row - 1][column] + 1:
            deletions += 1
            word_errors[row - 1] = True
            row -= 1
        else:
            insertions += 1
            if reference:
                word_errors[max(row - 1, 0)] = True
            column -= 1
    return Alignment(
        substitutions, deletions, insertions, len(reference), tuple(word_errors)
    )


@dataclass(frozen=True)
class ConversationErrors:
    """A conversation's alignment, and which reference words each segment owns."""

    alignment: Alignment
    segment_words: tuple[range, ...]

    def in_segments(self, segments: Sequence[int]) -> tuple[int, int]:
        """(wrong reference words, all reference words) within these segments."""
        positions = [i for s in segments for i in self.segment_words[s]]
        wrong = sum(self.alignment.word_errors[i] for i in positions)
        return wrong, len(positions)


def conversation_errors(
    said: Sequence[str], heard: Sequence[str]
) -> ConversationErrors:
    """Compare the whole conversation, since speech-to-text cuts it differently."""
    reference: list[str] = []
    ranges: list[range] = []
    for segment in said:
        segment_words = words(segment)
        ranges.append(range(len(reference), len(reference) + len(segment_words)))
        reference.extend(segment_words)
    alignment = align(reference, [w for segment in heard for w in words(segment)])
    return ConversationErrors(alignment, tuple(ranges))
