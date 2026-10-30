import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';

import '../fake_fact_check_repository.dart';

FactCheckSession applyAll(List<StreamMessage> messages) =>
    messages.fold(const FactCheckSession(), (session, m) => session.apply(m));

void main() {
  test('adds each transcript segment in order', () {
    final session = applyAll([
      transcript('Hello.', id: 's1'),
      transcript('Mars has two moons.', id: 's2'),
    ]);

    expect(session.transcript.map((s) => s.text), [
      'Hello.',
      'Mars has two moons.',
    ]);
  });

  test('adds a checking card for each claim found', () {
    final session = applyAll([detected('c1', 'Mars has two moons.')]);

    final check = session.claims.single;
    expect(check.claim.text, 'Mars has two moons.');
    expect(check.status, ClaimStatus.checking);
    expect(check.result, isNull);
  });

  test('a verdict updates its card in place and leaves the others', () {
    final session = applyAll([
      detected('c1', 'The Eiffel Tower is in Berlin.'),
      detected('c2', 'Mars has two moons.'),
      verified('c1', Verdict.false_),
    ]);

    expect(session.claims.map((c) => c.claim.id), ['c1', 'c2']);
    expect(session.claims[0].status, ClaimStatus.verified);
    expect(session.claims[0].result!.verdict, Verdict.false_);
    expect(session.claims[0].timings!.totalMs, 3100);
    expect(session.claims[1].status, ClaimStatus.checking);
  });

  test('a verdict for a claim it never saw changes nothing', () {
    final before = applyAll([detected('c1', 'Mars has two moons.')]);

    final after = before.apply(verified('c9', Verdict.true_));

    expect(after.claims.single.status, ClaimStatus.checking);
  });

  test('error messages leave the session as it is', () {
    final before = applyAll([transcript('Hello.')]);

    expect(
      identical(before.apply(const ErrorMessage('Oops.')), before),
      isTrue,
    );
  });
}
