/// The data the backend sends the app, with its JSON parsing.
///
/// These mirror the Pydantic models in
/// `backend/src/truthline_backend/pipeline/models.py`, which are the source
/// of truth (AGENTS.md section 2.2): change both in the same PR. The tests
/// parse the backend's own fixture,
/// `backend/tests/fixtures/stream_messages.json`, so a mismatch fails them.
library;

/// The four verdicts. Don't add, remove or rename any (AGENTS.md 2.1).
enum Verdict {
  // `true` and `false` are reserved words in Dart, hence the underscores.
  true_('true', 'True'),
  false_('false', 'False'),
  misleading('misleading', 'Misleading'),
  unverifiable('unverifiable', 'Unverifiable');

  const Verdict(this.json, this.label);

  /// How the backend writes it.
  final String json;

  /// How the app shows it.
  final String label;

  static Verdict fromJson(Object? json) => values.firstWhere(
    (verdict) => verdict.json == json,
    orElse: () => throw FormatException('Unknown verdict: $json'),
  );
}

/// Where a claim card is: still being checked, or verified.
enum ClaimStatus { checking, verified }

/// A piece of the live transcript.
class TranscriptSegment {
  const TranscriptSegment({
    required this.id,
    required this.text,
    required this.startTime,
    required this.endTime,
  });

  factory TranscriptSegment.fromJson(Object? json) => switch (json) {
    {
      'id': final String id,
      'text': final String text,
      'startTime': final String startTime,
      'endTime': final String endTime,
    } =>
      TranscriptSegment(
        id: id,
        text: text,
        startTime: DateTime.parse(startTime),
        endTime: DateTime.parse(endTime),
      ),
    _ => throw FormatException('Invalid transcript segment: $json'),
  };

  final String id;
  final String text;
  final DateTime startTime;
  final DateTime endTime;

  Map<String, Object?> toJson() => {
    'id': id,
    'text': text,
    'startTime': startTime.toUtc().toIso8601String(),
    'endTime': endTime.toUtc().toIso8601String(),
  };
}

/// A checkable factual claim found in a transcript segment.
class Claim {
  const Claim({required this.id, required this.segmentId, required this.text});

  factory Claim.fromJson(Object? json) => switch (json) {
    {
      'id': final String id,
      'segmentId': final String segmentId,
      'text': final String text,
    } =>
      Claim(id: id, segmentId: segmentId, text: text),
    _ => throw FormatException('Invalid claim: $json'),
  };

  final String id;
  final String segmentId;
  final String text;

  Map<String, Object?> toJson() => {
    'id': id,
    'segmentId': segmentId,
    'text': text,
  };
}

/// A piece of web evidence for or against a claim.
class Source {
  const Source({
    required this.url,
    required this.title,
    required this.snippet,
    this.quality,
  });

  factory Source.fromJson(Object? json) => switch (json) {
    {
      'url': final String url,
      'title': final String title,
      'snippet': final String snippet,
    } =>
      Source(
        url: url,
        title: title,
        snippet: snippet,
        // Optional, so sources saved before ratings existed still load.
        quality: switch (json['quality']) {
          null => null,
          final num quality => quality.toDouble(),
          final other => throw FormatException('Invalid quality: $other'),
        },
      ),
    _ => throw FormatException('Invalid source: $json'),
  };

  final String url;
  final String title;
  final String snippet;

  /// How reliable the site is, from 0 to 1, or null if it isn't rated.
  final double? quality;

  Map<String, Object?> toJson() => {
    'url': url,
    'title': title,
    'snippet': snippet,
    'quality': quality,
  };
}

/// Which way a politically charged claim's wording leans.
enum PoliticalLean {
  left('left', 'Leans left'),
  neutral('neutral', 'Neutral framing'),
  right('right', 'Leans right');

  const PoliticalLean(this.json, this.label);

  /// How the backend writes it.
  final String json;

  /// How the app shows it.
  final String label;

  static PoliticalLean fromJson(Object? json) => values.firstWhere(
    (lean) => lean.json == json,
    orElse: () => throw FormatException('Unknown political lean: $json'),
  );
}

/// How a politically charged claim is framed, shown next to its verdict.
///
/// [lean] is about the wording, not whether the claim is true. It's an
/// automated estimate, not a judgement of the speaker.
class PoliticalBias {
  const PoliticalBias({
    required this.topic,
    required this.lean,
    required this.reason,
  });

  factory PoliticalBias.fromJson(Object? json) => switch (json) {
    {
      'topic': final String topic,
      'lean': final String lean,
      'reason': final String reason,
    } =>
      PoliticalBias(
        topic: topic,
        lean: PoliticalLean.fromJson(lean),
        reason: reason,
      ),
    _ => throw FormatException('Invalid political bias: $json'),
  };

  final String topic;
  final PoliticalLean lean;
  final String reason;

  Map<String, Object?> toJson() => {
    'topic': topic,
    'lean': lean.json,
    'reason': reason,
  };
}

/// The logical fallacies a claim can be flagged for. A short fixed list.
enum Fallacy {
  cherryPicking('cherryPicking', 'Cherry-picking'),
  falseCause('falseCause', 'False cause'),
  hastyGeneralization('hastyGeneralization', 'Hasty generalisation'),
  appealToAuthority('appealToAuthority', 'Appeal to authority'),
  falseDilemma('falseDilemma', 'False dilemma'),
  slipperySlope('slipperySlope', 'Slippery slope');

  const Fallacy(this.json, this.label);

  /// How the backend writes it.
  final String json;

  /// How the app shows it.
  final String label;

  static Fallacy fromJson(Object? json) => values.firstWhere(
    (fallacy) => fallacy.json == json,
    orElse: () => throw FormatException('Unknown fallacy: $json'),
  );
}

/// A likely flaw in a claim's reasoning, shown next to its verdict.
class FallacyFlag {
  const FallacyFlag({required this.kind, required this.reason});

  factory FallacyFlag.fromJson(Object? json) => switch (json) {
    {'kind': final String kind, 'reason': final String reason} => FallacyFlag(
      kind: Fallacy.fromJson(kind),
      reason: reason,
    ),
    _ => throw FormatException('Invalid fallacy: $json'),
  };

  final Fallacy kind;
  final String reason;

  Map<String, Object?> toJson() => {'kind': kind.json, 'reason': reason};
}

/// The final verdict for a claim, as shown on its claim card.
class VerificationResult {
  const VerificationResult({
    required this.claimId,
    required this.verdict,
    required this.explanation,
    this.sources = const [],
    this.confidence,
    this.politicalBias,
    this.fallacy,
  });

  factory VerificationResult.fromJson(Object? json) => switch (json) {
    {
      'claimId': final String claimId,
      'verdict': final String verdict,
      'explanation': final String explanation,
      'sources': final List<Object?> sources,
      'confidence': final int? confidence,
    } =>
      VerificationResult(
        claimId: claimId,
        verdict: Verdict.fromJson(verdict),
        explanation: explanation,
        sources: [for (final source in sources) Source.fromJson(source)],
        confidence: confidence,
        // Optional, so sessions saved before they existed still load.
        politicalBias: switch ((json as Map)['politicalBias']) {
          null => null,
          final bias => PoliticalBias.fromJson(bias),
        },
        fallacy: switch (json['fallacy']) {
          null => null,
          final fallacy => FallacyFlag.fromJson(fallacy),
        },
      ),
    _ => throw FormatException('Invalid verification result: $json'),
  };

  final String claimId;
  final Verdict verdict;
  final String explanation;
  final List<Source> sources;

  /// An estimate from 0 to 100, not a measured accuracy. Null if the claim
  /// couldn't be checked.
  final int? confidence;

  /// Only set for politically charged claims.
  final PoliticalBias? politicalBias;

  /// Only set when the claim's reasoning has a clear flaw.
  final FallacyFlag? fallacy;

  Map<String, Object?> toJson() => {
    'claimId': claimId,
    'verdict': verdict.json,
    'explanation': explanation,
    'sources': [for (final source in sources) source.toJson()],
    'confidence': confidence,
    'politicalBias': politicalBias?.toJson(),
    'fallacy': fallacy?.toJson(),
  };
}

/// How long each stage took for one claim, in milliseconds.
///
/// [transcriptionMs] runs from the end of the claim's audio chunk to its
/// transcript, and is 0 for text that skipped speech-to-text. [totalMs] runs
/// from that same point to the verdict, so it includes waiting.
class StageTimings {
  const StageTimings({
    required this.transcriptionMs,
    required this.detectionMs,
    required this.retrievalMs,
    required this.verificationMs,
    required this.totalMs,
  });

  factory StageTimings.fromJson(Object? json) => switch (json) {
    {
      'transcriptionMs': final num transcriptionMs,
      'detectionMs': final num detectionMs,
      'retrievalMs': final num retrievalMs,
      'verificationMs': final num verificationMs,
      'totalMs': final num totalMs,
    } =>
      StageTimings(
        transcriptionMs: transcriptionMs.toDouble(),
        detectionMs: detectionMs.toDouble(),
        retrievalMs: retrievalMs.toDouble(),
        verificationMs: verificationMs.toDouble(),
        totalMs: totalMs.toDouble(),
      ),
    _ => throw FormatException('Invalid stage timings: $json'),
  };

  final double transcriptionMs;
  final double detectionMs;
  final double retrievalMs;
  final double verificationMs;
  final double totalMs;

  Map<String, Object?> toJson() => {
    'transcriptionMs': transcriptionMs,
    'detectionMs': detectionMs,
    'retrievalMs': retrievalMs,
    'verificationMs': verificationMs,
    'totalMs': totalMs,
  };
}

/// A message the backend streams to the app, one per WebSocket text frame.
sealed class StreamMessage {
  const StreamMessage();

  /// Parses a decoded text frame. Throws [FormatException] if it isn't a
  /// message this version of the app knows.
  factory StreamMessage.fromJson(Object? json) => switch (json) {
    {'type': 'transcriptSegment', 'segment': final Object? segment} =>
      TranscriptSegmentMessage(TranscriptSegment.fromJson(segment)),
    {
      'type': 'claimDetected',
      'status': 'checking',
      'claim': final Object? claim,
    } =>
      ClaimDetectedMessage(Claim.fromJson(claim)),
    {
      'type': 'claimVerified',
      'status': 'verified',
      'result': final Object? result,
      'timings': final Object? timings,
    } =>
      ClaimVerifiedMessage(
        VerificationResult.fromJson(result),
        StageTimings.fromJson(timings),
      ),
    {
      'type': 'error',
      'message': final String message,
      'fatal': final bool fatal,
    } =>
      ErrorMessage(message, fatal: fatal),
    _ => throw FormatException('Unknown message: $json'),
  };
}

/// A new piece of the live transcript.
class TranscriptSegmentMessage extends StreamMessage {
  const TranscriptSegmentMessage(this.segment);

  final TranscriptSegment segment;
}

/// A claim was found and is now being checked.
class ClaimDetectedMessage extends StreamMessage {
  const ClaimDetectedMessage(this.claim);

  final Claim claim;

  ClaimStatus get status => ClaimStatus.checking;
}

/// A claim's check finished. Its card updates in place to the verdict.
class ClaimVerifiedMessage extends StreamMessage {
  const ClaimVerifiedMessage(this.result, this.timings);

  final VerificationResult result;
  final StageTimings timings;

  ClaimStatus get status => ClaimStatus.verified;
}

/// Something went wrong. If [fatal], the backend is ending the session.
class ErrorMessage extends StreamMessage {
  const ErrorMessage(this.message, {this.fatal = false});

  final String message;
  final bool fatal;
}

/// Sent to the backend as a text frame when the user stops listening. The
/// backend finishes checking what it already heard, then closes the
/// connection.
class StopMessage {
  const StopMessage();

  Map<String, Object?> toJson() => {'type': 'stop'};
}

/// The text behind a link, as the backend's `/link-text` returns it.
///
/// [totalChars] is how much text the page had before the backend cut it to
/// what's worth checking in one go.
class LinkText {
  const LinkText({
    required this.title,
    required this.text,
    required this.totalChars,
  });

  factory LinkText.fromJson(Object? json) => switch (json) {
    {
      'title': final String title,
      'text': final String text,
      'totalChars': final int totalChars,
    } =>
      LinkText(title: title, text: text, totalChars: totalChars),
    _ => throw FormatException('Invalid link text: $json'),
  };

  final String title;
  final String text;
  final int totalChars;

  /// Whether [text] is only the start of the page.
  bool get isPartial => text.length < totalChars;
}

/// Sent to the backend with a sentence the user typed. The backend checks it
/// like a transcribed sentence, skipping speech-to-text.
class TextMessage {
  const TextMessage(this.text);

  final String text;

  Map<String, Object?> toJson() => {'type': 'text', 'text': text};
}
