import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/claim_grade.dart';
import 'package:truthline/features/fact_check/domain/claim_similarity.dart';
import 'package:truthline/features/fact_check/domain/expected_claim.dart';

/// How a session's claims did against the conversation's known answers.
///
/// Claims match automatically under the same rules as
/// `evaluation/scripts/scoring.py`, and "correct" is out of every planted
/// claim, as in the report's "% correct". The report also has people rule on
/// unclear matches. There's nobody to ask here, so those count as extra, and
/// their planted claim as missed. The report leaves out checks that failed, but
/// here they count as answered, since that's what the audience saw.
class GroundTruthScore {
  GroundTruthScore._(this._grades, this.missed, this.extra, this.planted);

  factory GroundTruthScore.of(
    List<ExpectedClaim> expected,
    List<ClaimCheck> claims,
  ) {
    // Clear matches, most similar first, so each planted claim goes to its best.
    final options = {
      for (final check in claims)
        check: [
          for (final claim in expected)
            (
              claim: claim,
              score: claimSimilarity(check.claim.text, claim.text),
            ),
        ]..sort((a, b) => b.score.compareTo(a.score)),
    };
    final bestFirst = options.entries.where((e) => e.value.isNotEmpty).toList()
      ..sort((a, b) => b.value.first.score.compareTo(a.value.first.score));

    final grades = <String, ClaimGrade>{};
    final taken = <ExpectedClaim>{};
    for (final MapEntry(key: check, value: ranked) in bestFirst) {
      final best = ranked.first;
      final runnerUp = ranked.length > 1 ? ranked[1].score : 0.0;
      if (best.score >= autoMatchSimilarity &&
          best.score - runnerUp >= clearMatchMargin &&
          taken.add(best.claim)) {
        final result = check.result;
        grades[check.claim.id] = ClaimGrade(
          expected: best.claim.verdict,
          correct: result == null ? null : result.verdict == best.claim.verdict,
        );
      }
    }
    // Saying a planted claim again isn't an extra claim.
    final repeats = bestFirst.where((entry) {
      final best = entry.value.first;
      return !grades.containsKey(entry.key.claim.id) &&
          best.score >= autoMatchSimilarity &&
          taken.contains(best.claim);
    }).length;
    return GroundTruthScore._(
      grades,
      [
        for (final claim in expected)
          if (!taken.contains(claim)) claim,
      ],
      claims.length - grades.length - repeats,
      expected.length,
    );
  }

  final Map<String, ClaimGrade> _grades;

  /// Planted claims no found claim matched (yet).
  final List<ExpectedClaim> missed;

  /// How many found claims match no planted claim.
  final int extra;

  /// How many claims were planted.
  final int planted;

  /// The grade of the claim with this id, if it matched a planted claim.
  ClaimGrade? gradeOf(String claimId) => _grades[claimId];

  /// How many planted claims were found and got the right verdict.
  int get correct => _grades.values.where((g) => g.correct == true).length;

  /// How many matched claims are still being checked.
  int get checking => _grades.values.where((g) => g.correct == null).length;

  /// [correct] as a whole percentage of [planted].
  int get percent => planted == 0 ? 0 : (100 * correct / planted).round();
}
