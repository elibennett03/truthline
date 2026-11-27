import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_source.dart';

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
          sources: const [
            Source(url: 'https://a.b', title: 'T', snippet: 'S', quality: 0.95),
          ],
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

  group('source', () {
    test('survives being written to JSON and read back', () {
      final session = PastSession.of(
        sessionOf([transcript('One.')]),
        startedAt: startedAt,
        source: SessionSource.video,
      );

      expect(
        PastSession.fromJson(jsonDecode(jsonEncode(session.toJson()))).source,
        SessionSource.video,
      );
    });

    test('is unknown for a session saved before it was recorded', () {
      final json = PastSession.of(
        sessionOf([transcript('One.')]),
        startedAt: startedAt,
      ).toJson()..remove('source');

      expect(PastSession.fromJson(json).source, SessionSource.unknown);
    });
  });

  group('withoutClaim', () {
    final session = PastSession.of(
      sessionOf([
        transcript('Said.'),
        detected('c1', 'First.'),
        detected('c2', 'Second.'),
      ]),
      startedAt: startedAt,
      source: SessionSource.text,
    );

    test('removes only that claim and keeps the rest of the session', () {
      final updated = session.withoutClaim('c2');

      expect(updated.claims.single.claim.id, 'c1');
      expect(updated.id, session.id);
      expect(updated.startedAt, startedAt);
      expect(updated.source, SessionSource.text);
      expect(updated.transcript, hasLength(1));
      expect(updated.title, 'First.');
    });

    test('renames a session that was named after that claim', () {
      expect(session.withoutClaim('c1').title, 'Second.');
    });

    test('keeps a title that came from a page', () {
      final page = PastSession.of(
        sessionOf([detected('c1', 'First.')]),
        startedAt: startedAt,
        title: 'A page',
      );

      expect(page.withoutClaim('c1').title, 'A page');
    });
  });

  test('counts claims that never got a verdict', () {
    final session = PastSession.of(
      sessionOf([
        detected('c1', 'One.'),
        detected('c2', 'Two.'),
        verified('c1', Verdict.true_),
      ]),
      startedAt: startedAt,
    );

    expect(session.unfinishedCount, 1);
  });
}
