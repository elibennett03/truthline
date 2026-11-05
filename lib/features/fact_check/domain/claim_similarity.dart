/// How alike two claims are, from 0 to 1, and when that's enough to call them
/// the same claim.
///
/// A port of `normalise` and `similarity` in `evaluation/scripts/scoring.py`,
/// so the app and the report match claims alike. Python's `SequenceMatcher`
/// also ignores very common characters in texts of 200 or more characters,
/// which this doesn't do. Claims are much shorter than that.
/// `evaluation/tests/fixtures/claim_similarity.json` keeps the two in step.
library;

/// At least this similar can match automatically.
const autoMatchSimilarity = 0.8;

/// The best match must beat the next best by this much to match automatically.
const clearMatchMargin = 0.05;

final _notWordOrSpace = RegExp(r'[^\p{L}\p{N}_\s]', unicode: true);
final _whitespace = RegExp(r'\s+');

String _normalise(String text) => text
    .toLowerCase()
    .replaceAll(_notWordOrSpace, ' ')
    .trim()
    .replaceAll(_whitespace, ' ');

/// The characters [a] and [b] have in common, as in Python's `difflib`: the
/// longest shared block, then the same again on each side of it.
int _matchingCharacters(String a, String b) {
  var bestLength = 0;
  var bestA = 0;
  var bestB = 0;
  // lengths[j] is the length of the shared block ending at a[i - 1], b[j - 1].
  var lengths = List<int>.filled(b.length + 1, 0);
  for (var i = 1; i <= a.length; i++) {
    final next = List<int>.filled(b.length + 1, 0);
    for (var j = 1; j <= b.length; j++) {
      if (a.codeUnitAt(i - 1) != b.codeUnitAt(j - 1)) continue;
      next[j] = lengths[j - 1] + 1;
      if (next[j] > bestLength) {
        bestLength = next[j];
        bestA = i - bestLength;
        bestB = j - bestLength;
      }
    }
    lengths = next;
  }
  if (bestLength == 0) return 0;
  return bestLength +
      _matchingCharacters(a.substring(0, bestA), b.substring(0, bestB)) +
      _matchingCharacters(
        a.substring(bestA + bestLength),
        b.substring(bestB + bestLength),
      );
}

/// How alike [a] and [b] are, ignoring case, punctuation and spacing.
double claimSimilarity(String a, String b) {
  final first = _normalise(a);
  final second = _normalise(b);
  final total = first.length + second.length;
  if (total == 0) return 1;
  return 2 * _matchingCharacters(first, second) / total;
}
