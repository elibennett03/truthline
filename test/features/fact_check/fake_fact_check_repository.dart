import 'dart:async';

import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';

/// A repository the test plays the backend for. No microphone, no network.
class FakeFactCheckRepository implements FactCheckRepository {
  FakeFactCheckRepository({this.startError, this.linkText, this.linkError});

  /// Thrown by [start] instead of starting, if set.
  final Object? startError;

  /// What [readLink] returns, unless [linkError] is set.
  final LinkText? linkText;

  /// Thrown by [readLink], if set.
  final Object? linkError;
  final readLinks = <Uri>[];

  StreamController<StreamMessage>? _messages;
  var starts = 0;
  var stops = 0;
  var cancels = 0;

  /// Whether the last [start] asked for the microphone.
  bool? usedMicrophone;
  final sentTexts = <String>[];

  /// Sends [message] as if from the backend.
  void send(StreamMessage message) => _messages!.add(message);

  /// Breaks the session, as a dropped connection would.
  void fail(Object error) => _messages!.addError(error);

  /// Ends the session, as the backend does once everything is checked.
  Future<void> finish() => _messages!.close();

  @override
  Future<Stream<StreamMessage>> start({bool useMicrophone = true}) async {
    starts++;
    usedMicrophone = useMicrophone;
    if (startError case final error?) throw error;
    _messages = StreamController<StreamMessage>();
    return _messages!.stream;
  }

  @override
  Future<LinkText> readLink(Uri link) async {
    readLinks.add(link);
    if (linkError case final error?) throw error;
    return linkText!;
  }

  @override
  Future<void> sendText(String text) async => sentTexts.add(text);

  @override
  Future<void> stop() async => stops++;

  @override
  Future<void> cancel() async {
    cancels++;
    await _messages?.close();
  }
}

TranscriptSegmentMessage transcript(String text, {String id = 's1'}) =>
    TranscriptSegmentMessage(
      TranscriptSegment(
        id: id,
        text: text,
        startTime: DateTime.utc(2026, 10, 21, 12),
        endTime: DateTime.utc(2026, 10, 21, 12, 0, 3),
      ),
    );

ClaimDetectedMessage detected(String id, String text) =>
    ClaimDetectedMessage(Claim(id: id, segmentId: 's1', text: text));

ClaimVerifiedMessage verified(
  String claimId,
  Verdict verdict, {
  String explanation = 'Because the sources say so.',
  List<Source> sources = const [],
  int? confidence,
}) => ClaimVerifiedMessage(
  VerificationResult(
    claimId: claimId,
    verdict: verdict,
    explanation: explanation,
    sources: sources,
    confidence: confidence,
  ),
  const StageTimings(
    transcriptionMs: 0,
    detectionMs: 600,
    retrievalMs: 1400,
    verificationMs: 900,
    totalMs: 3100,
  ),
);
