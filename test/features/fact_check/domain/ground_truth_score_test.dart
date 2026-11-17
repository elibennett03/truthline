import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/expected_claim.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/ground_truth_score.dart';

import '../fake_fact_check_repository.dart';

const mars = ExpectedClaim(
  text: 'Mars has two moons, Phobos and Deimos.',
  verdict: Verdict.true_,
);
const tower = ExpectedClaim(
  text: 'The Eiffel Tower is about five hundred metres tall.',
  verdict: Verdict.false_,
);

ClaimCheck checking(String id, String text) =>
    ClaimCheck.checking(Claim(id: id, segmentId: 's', text: text));

ClaimCheck verifiedAs(String id, String text, Verdict verdict) {
  final message = verified(id, verdict);
  return checking(id, text).verified(message.result, message.timings);
}

void main() {
  test('counts right verdicts out of every planted claim', () {
    final score = GroundTruthScore.of(
      [mars, tower],
      [verifiedAs('c1', mars.text, Verdict.true_)],
    );

    expect(score.correct, 1);
    expect(score.planted, 2);
    expect(score.percent, 50);
    expect(score.missed, [tower]);
    expect(score.extra, 0);
  });

  test('grades a reworded claim, and marks a wrong verdict', () {
    final score = GroundTruthScore.of(
      [mars, tower],
      [
        verifiedAs(
          'c1',
          'Mars has two moons named Phobos and Deimos.',
          Verdict.false_,
        ),
      ],
    );

    final grade = score.gradeOf('c1')!;
    expect(grade.expected, Verdict.true_);
    expect(grade.correct, isFalse);
    expect(score.correct, 0);
  });

  test('a claim still being checked has no result yet', () {
    final score = GroundTruthScore.of([mars], [checking('c1', mars.text)]);

    expect(score.gradeOf('c1')!.correct, isNull);
    expect(score.checking, 1);
    expect(score.correct, 0);
    expect(score.missed, isEmpty);
  });

  test('a claim nothing like a planted one counts as extra', () {
    final score = GroundTruthScore.of(
      [mars],
      [verifiedAs('c1', 'Honey never spoils.', Verdict.true_)],
    );

    expect(score.gradeOf('c1'), isNull);
    expect(score.extra, 1);
    expect(score.missed, [mars]);
  });

  test('a planted claim goes to its best match, and a repeat is not extra', () {
    final score = GroundTruthScore.of(
      [mars],
      [
        verifiedAs(
          'c1',
          'Mars has two moons named Phobos and Deimos.',
          Verdict.false_,
        ),
        verifiedAs('c2', mars.text, Verdict.true_),
      ],
    );

    expect(score.gradeOf('c1'), isNull);
    expect(score.gradeOf('c2')!.correct, isTrue);
    expect(score.extra, 0);
  });

  test(
    'a match too close to call between two planted claims is not graded',
    () {
      const similar = [
        ExpectedClaim(text: 'Mars has two moons.', verdict: Verdict.true_),
        ExpectedClaim(text: 'Mars has ten moons.', verdict: Verdict.false_),
      ];

      final score = GroundTruthScore.of(similar, [
        verifiedAs('c1', 'Mars has six moons.', Verdict.false_),
      ]);

      expect(score.gradeOf('c1'), isNull);
      expect(score.extra, 1);
      expect(score.missed, similar);
    },
  );
}
