import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';

/// A fact-checking session kept in the history.
class PastSession {
  const PastSession({
    required this.id,
    required this.title,
    required this.startedAt,
    required this.transcript,
    required this.claims,
  });

  /// A session as it stands. [title] is the page's title for a checked link.
  /// Without one, it's named after what was found or said first.
  factory PastSession.of(
    FactCheckSession session, {
    required DateTime startedAt,
    String? title,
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
      ),
    _ => throw FormatException('Invalid past session: $json'),
  };

  final String id;
  final String title;
  final DateTime startedAt;
  final List<TranscriptSegment> transcript;
  final List<ClaimCheck> claims;

  /// How many claims got each verdict, without the ones that got none.
  Map<Verdict, int> get verdictCounts => {
    for (final verdict in Verdict.values)
      if (claims.where((check) => check.result?.verdict == verdict).length
          case final count when count > 0)
        verdict: count,
  };

  Map<String, Object?> toJson() => {
    'id': id,
    'title': title,
    'startedAt': startedAt.toUtc().toIso8601String(),
    'transcript': [for (final segment in transcript) segment.toJson()],
    'claims': [for (final claim in claims) claim.toJson()],
  };
}
