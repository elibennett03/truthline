import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';

import '../fake_fact_check_repository.dart';

final startedAt = DateTime.utc(2026, 11, 5, 12);

FactCheckSession sessionOf(List<StreamMessage> messages) => messages.fold(
  const FactCheckSession(),
  (session, message) => session.apply(message),
);

void main() {
  test('survives being written to JSON and read back', () {
    final original = PastSession.of(
      sessionOf([
        transcript('Mars has two moons. Venus has one.'),
        detected('c1', 'Mars has two moons.'),
        detected('c2', 'Venus has one moon.'),
        verified(
          'c1',
          Verdict.true_,
          confidence: 88,
          sources: const [Source(url: 'https://a.b', title: 'T', snippet: 'S')],
        ),
      ]),
      startedAt: startedAt,
    );

    final read = PastSession.fromJson(
      jsonDecode(jsonEncode(original.toJson())),
    );

    expect(read.id, original.id);
    expect(read.title, 'Mars has two moons.');
    expect(read.startedAt, startedAt);
    expect(read.transcript.single.text, contains('Venus'));
    expect(read.transcript.single.startTime, DateTime.utc(2026, 10, 21, 12));
    expect(read.claims[0].status, ClaimStatus.verified);
    expect(read.claims[0].result?.confidence, 88);
    expect(read.claims[0].result?.sources.single.url, 'https://a.b');
    expect(read.claims[0].timings?.totalMs, 3100);
    expect(read.claims[1].status, ClaimStatus.checking);
    expect(read.claims[1].result, isNull);
  });

  test('rejects JSON that is not a session', () {
    expect(() => PastSession.fromJson({'id': 'x'}), throwsFormatException);
  });

  group('title', () {
    test('is the given one if there is one', () {
      final session = PastSession.of(
        sessionOf([detected('c1', 'A claim.')]),
        startedAt: startedAt,
        title: 'A page',
      );

      expect(session.title, 'A page');
    });

    test('is the first claim, or else the first thing said', () {
      expect(
        PastSession.of(
          sessionOf([
            transcript('Said first.'),
            detected('c1', 'Found first.'),
            detected('c2', 'Found second.'),
          ]),
          startedAt: startedAt,
        ).title,
        'Found first.',
      );
      expect(
        PastSession.of(
          sessionOf([transcript('Said first.')]),
          startedAt: startedAt,
        ).title,
        'Said first.',
      );
    });
  });

  test('counts only the verdicts it got', () {
    final session = PastSession.of(
      sessionOf([
        detected('c1', 'One.'),
        detected('c2', 'Two.'),
        detected('c3', 'Three.'),
        verified('c1', Verdict.false_),
        verified('c2', Verdict.false_),
      ]),
      startedAt: startedAt,
    );

    expect(session.verdictCounts, {Verdict.false_: 2});
  });
}
