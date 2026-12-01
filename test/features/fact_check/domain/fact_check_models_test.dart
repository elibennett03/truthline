import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// One message of each kind, plus a second verdict with the optional parts
/// filled in, written by the backend's Pydantic models
/// (`backend/tests/pipeline/test_models.py` keeps it in sync with them).
List<Object?> backendFixture() => jsonDecode(
  File('backend/tests/fixtures/stream_messages.json').readAsStringSync(),
) as List<Object?>;

void main() {
  group('the backend fixture', () {
    late List<StreamMessage> messages;

    setUp(() {
      messages = [
        for (final json in backendFixture()) StreamMessage.fromJson(json),
      ];
    });

    test('parses into one message of each kind, in order', () {
      expect(messages, [
        isA<TranscriptSegmentMessage>(),
        isA<ClaimDetectedMessage>(),
        isA<ClaimVerifiedMessage>(),
        isA<ErrorMessage>(),
        isA<ClaimVerifiedMessage>(),
      ]);
    });

    test('has the transcript segment with its UTC times', () {
      final segment = (messages[0] as TranscriptSegmentMessage).segment;

      expect(segment.id, 's1');
      expect(segment.text, "And it's about 500 metres tall.");
      expect(segment.startTime, DateTime.utc(2026, 10, 21, 12));
      expect(segment.endTime, DateTime.utc(2026, 10, 21, 12, 0, 3, 500));
    });

    test('writes the same JSON it read', () {
      final fixture = backendFixture();
      final segment = (messages[0] as TranscriptSegmentMessage).segment;
      final claim = (messages[1] as ClaimDetectedMessage).claim;
      final verified = messages[2] as ClaimVerifiedMessage;

      // Dart writes fractions of a second differently, so compare parsed times.
      final segmentJson = (fixture[0]! as Map)['segment'] as Map;
      expect(segment.toJson()['id'], segmentJson['id']);
      expect(
        DateTime.parse(segment.toJson()['endTime']! as String),
        DateTime.parse(segmentJson['endTime'] as String),
      );
      expect(claim.toJson(), (fixture[1]! as Map)['claim']);
      expect(verified.result.toJson(), (fixture[2]! as Map)['result']);
      expect(verified.timings.toJson(), (fixture[2]! as Map)['timings']);
      final political = messages[4] as ClaimVerifiedMessage;
      expect(political.result.toJson(), (fixture[4]! as Map)['result']);
    });

    test('has no political bias for a claim that is not political', () {
      expect(
        (messages[2] as ClaimVerifiedMessage).result.politicalBias,
        isNull,
      );
    });

    test('has the political bias of a politically charged claim', () {
      final bias = (messages[4] as ClaimVerifiedMessage).result.politicalBias!;

      expect(bias.topic, 'crime');
      expect(bias.lean, PoliticalLean.right);
      expect(bias.reason, 'Calls it a crime wave across every city.');
    });

    test('has no fallacy for a claim with sound reasoning', () {
      expect((messages[2] as ClaimVerifiedMessage).result.fallacy, isNull);
    });

    test('has the fallacy a claim was flagged for', () {
      final fallacy = (messages[4] as ClaimVerifiedMessage).result.fallacy!;

      expect(fallacy.kind, Fallacy.hastyGeneralization);
      expect(fallacy.reason, 'Goes from a few cities to every city.');
    });

    test('has the detected claim, still checking', () {
      final message = messages[1] as ClaimDetectedMessage;

      expect(message.claim.id, 'c1');
      expect(message.claim.segmentId, 's1');
      expect(message.claim.text, 'The Eiffel Tower is about 500 metres tall.');
      expect(message.status, ClaimStatus.checking);
    });

    test('has the verdict with its sources and timings', () {
      final message = messages[2] as ClaimVerifiedMessage;
      final result = message.result;

      expect(message.status, ClaimStatus.verified);
      expect(result.claimId, 'c1');
      expect(result.verdict, Verdict.false_);
      expect(result.explanation, 'The Eiffel Tower is 330 m tall, not 500 m.');
      expect(result.confidence, 72);
      expect(
        result.sources.single.url,
        'https://en.wikipedia.org/wiki/Eiffel_Tower',
      );
      expect(result.sources.single.title, 'Eiffel Tower - Wikipedia');
      expect(result.sources.single.snippet, contains('330 metres'));
      expect(message.timings.transcriptionMs, 410.0);
      expect(message.timings.detectionMs, 612.5);
      expect(message.timings.retrievalMs, 1480.0);
      expect(message.timings.verificationMs, 903.2);
      expect(message.timings.totalMs, 3420.7);
    });

    test('has the error, not fatal', () {
      final message = messages[3] as ErrorMessage;

      expect(
        message.message,
        "Couldn't find claims in part of the conversation.",
      );
      expect(message.fatal, isFalse);
    });
  });

  test('verdicts are exactly the four decided ones', () {
    expect(Verdict.values.map((v) => v.json), [
      'true',
      'false',
      'misleading',
      'unverifiable',
    ]);
    expect(Verdict.values.map((v) => v.label), [
      'True',
      'False',
      'Misleading',
      'Unverifiable',
    ]);
  });

  test('reads a result saved before political bias and fallacies existed', () {
    final result = VerificationResult.fromJson({
      'claimId': 'c1',
      'verdict': 'true',
      'explanation': 'Yes.',
      'sources': <Object?>[],
      'confidence': 90,
    });

    expect(result.politicalBias, isNull);
    expect(result.fallacy, isNull);
  });

  test('reads a source saved before reliability ratings existed', () {
    final source = Source.fromJson({
      'url': 'https://a.b',
      'title': 'T',
      'snippet': 'S',
    });

    expect(source.quality, isNull);
    expect(source.toJson()['quality'], isNull);
  });

  test('reads a whole-number source rating as a double', () {
    final source = Source.fromJson({
      'url': 'https://a.b',
      'title': 'T',
      'snippet': 'S',
      'quality': 1,
    });

    expect(source.quality, 1.0);
  });

  test('rejects a fallacy it does not know', () {
    expect(
      () => FallacyFlag.fromJson({'kind': 'adHominem', 'reason': '?'}),
      throwsFormatException,
    );
  });

  test('rejects a political lean it does not know', () {
    expect(
      () => PoliticalBias.fromJson({
        'topic': 'taxes',
        'lean': 'centre',
        'reason': '?',
      }),
      throwsFormatException,
    );
  });

  test('political leans have the labels the app shows', () {
    expect(PoliticalLean.values.map((lean) => lean.label), [
      'Leans left',
      'Neutral framing',
      'Leans right',
    ]);
  });

  test('rejects message types it does not know', () {
    expect(
      () => StreamMessage.fromJson({'type': 'claimRetracted'}),
      throwsFormatException,
    );
    expect(
      () => StreamMessage.fromJson('not an object'),
      throwsFormatException,
    );
  });

  test('rejects messages with a missing or mistyped field', () {
    final detected = backendFixture()[1]! as Map<String, Object?>;
    final verified = backendFixture()[2]! as Map<String, Object?>;
    final result = verified['result']! as Map<String, Object?>;

    expect(
      () => StreamMessage.fromJson({
        ...detected,
        'claim': {'id': 'c1', 'text': 'No segment id.'},
      }),
      throwsFormatException,
    );
    expect(
      () => StreamMessage.fromJson({...detected, 'status': 'verified'}),
      throwsFormatException,
    );
    expect(
      () => StreamMessage.fromJson({
        ...verified,
        'result': {...result, 'verdict': 'probably'},
      }),
      throwsFormatException,
    );
  });

  test('the stop message is {"type": "stop"}', () {
    expect(jsonEncode(const StopMessage().toJson()), '{"type":"stop"}');
  });

  group('LinkText', () {
    test('parses the shared fixture', () {
      final link = LinkText.fromJson(
        jsonDecode(
          File('backend/tests/fixtures/link_text.json').readAsStringSync(),
        ),
      );

      expect(link.title, 'Napoleon complex');
      expect(link.text, contains('average height'));
      expect(link.totalChars, 4911);
      expect(link.isPartial, isTrue);
    });

    test('rejects anything else', () {
      expect(() => LinkText.fromJson({'title': 'A'}), throwsFormatException);
    });
  });
}
