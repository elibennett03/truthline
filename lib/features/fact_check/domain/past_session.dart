import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/session_source.dart';

/// A fact-checking session kept in the history.
class PastSession {
  const PastSession({
    required this.id,
    required this.title,
    required this.startedAt,
    required this.transcript,
    required this.claims,
    this.source = SessionSource.unknown,
  });

  /// A session as it stands. [title] is the page's title for a checked link.
  /// Without one, it's named after what was found or said first.
  factory PastSession.of(
    FactCheckSession session, {
    required DateTime startedAt,
    String? title,
    SessionSource source = SessionSource.unknown,
  }) => PastSession(
    id: startedAt.toUtc().microsecondsSinceEpoch.toString(),
    title:
        title ??
        session.claims.firstOrNull?.claim.text ??
        session.transcript.firstOrNull?.text ??
        'Conversation',
    startedAt: startedAt,
    transcript: session.transcript,
    claims: session.claims,
    source: source,
  );

  factory PastSession.fromJson(Object? json) => switch (json) {
    {
      'id': final String id,
      'title': final String title,
      'startedAt': final String startedAt,
      'transcript': final List<Object?> transcript,
      'claims': final List<Object?> claims,
    } =>
      PastSession(
        id: id,
        title: title,
        startedAt: DateTime.parse(startedAt),
        transcript: [
          for (final segment in transcript) TranscriptSegment.fromJson(segment),
        ],
        claims: [for (final claim in claims) ClaimCheck.fromJson(claim)],
        // Not a required key: sessions saved before it existed don't have it.
        source: SessionSource.fromJson((json as Map)['source']),
      ),
    _ => throw FormatException('Invalid past session: $json'),
  };

  final String id;
  final String title;
  final DateTime startedAt;
  final List<TranscriptSegment> transcript;
  final List<ClaimCheck> claims;

  /// What the session checked: a recording, some text or a link.
  final SessionSource source;

  /// How many claims got each verdict, without the ones that got none.
  Map<Verdict, int> get verdictCounts => {
    for (final verdict in Verdict.values)
      if (claims.where((check) => check.result?.verdict == verdict).length
          case final count when count > 0)
        verdict: count,
  };

  /// How many claims never got a verdict, because the session was cut short.
  int get unfinishedCount =>
      claims.where((check) => check.result == null).length;

  /// This session without one claim. If it was named after that claim, it's
  /// renamed after the next one, so a deleted claim's words don't stay on show.
  PastSession withoutClaim(String claimId) {
    final remaining = [
      for (final check in claims)
        if (check.claim.id != claimId) check,
    ];
    final deleted = claims.where((check) => check.claim.id == claimId);
    final namedAfterIt = deleted.any((check) => check.claim.text == title);
    return PastSession(
      id: id,
      title: namedAfterIt
          ? remaining.firstOrNull?.claim.text ?? 'Conversation'
          : title,
      startedAt: startedAt,
      transcript: transcript,
      claims: remaining,
      source: source,
    );
  }

  Map<String, Object?> toJson() => {
    'id': id,
    'title': title,
    'startedAt': startedAt.toUtc().toIso8601String(),
    'transcript': [for (final segment in transcript) segment.toJson()],
    'claims': [for (final claim in claims) claim.toJson()],
    'source': source.json,
  };
}
