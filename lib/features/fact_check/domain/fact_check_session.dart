import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// What the user sees of one fact-checking session: the transcript so far and
/// a card per claim, in the order the claims were found.
///
/// Immutable: [apply] returns the session after a message from the backend.
class FactCheckSession {
  const FactCheckSession({this.transcript = const [], this.claims = const []});

  final List<TranscriptSegment> transcript;
  final List<ClaimCheck> claims;

  /// Whether nothing has been heard or found yet.
  bool get isEmpty => transcript.isEmpty && claims.isEmpty;

  FactCheckSession apply(StreamMessage message) => switch (message) {
    TranscriptSegmentMessage(:final segment) => FactCheckSession(
      transcript: [...transcript, segment],
      claims: claims,
    ),
    ClaimDetectedMessage(:final claim) => FactCheckSession(
      transcript: transcript,
      claims: [...claims, ClaimCheck.checking(claim)],
    ),
    // The card updates in place, keeping its position in the list.
    ClaimVerifiedMessage(:final result, :final timings) => FactCheckSession(
      transcript: transcript,
      claims: [
        for (final check in claims)
          check.claim.id == result.claimId
              ? check.verified(result, timings)
              : check,
      ],
    ),
    // Errors aren't part of the session; the screen shows them separately.
    ErrorMessage() => this,
  };
}
