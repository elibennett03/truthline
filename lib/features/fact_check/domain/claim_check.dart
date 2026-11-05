import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// A claim and how far its check has got: what one claim card shows.
class ClaimCheck {
  const ClaimCheck._(this.claim, this.status, this.result, this.timings);

  /// A claim that was just found and is being checked.
  const ClaimCheck.checking(Claim claim)
    : this._(claim, ClaimStatus.checking, null, null);

  /// Reads a claim saved with [toJson].
  factory ClaimCheck.fromJson(Object? json) => switch (json) {
    {
      'claim': final Object? claim,
      'result': final Object? result,
      'timings': final Object? timings,
    } =>
      result == null || timings == null
          ? ClaimCheck.checking(Claim.fromJson(claim))
          : ClaimCheck.checking(Claim.fromJson(claim)).verified(
              VerificationResult.fromJson(result),
              StageTimings.fromJson(timings),
            ),
    _ => throw FormatException('Invalid claim check: $json'),
  };

  final Claim claim;
  final ClaimStatus status;

  /// The verdict, once [status] is [ClaimStatus.verified].
  final VerificationResult? result;

  /// How long each stage took, once [status] is [ClaimStatus.verified].
  final StageTimings? timings;

  /// This claim with its check finished.
  ClaimCheck verified(VerificationResult result, StageTimings timings) =>
      ClaimCheck._(claim, ClaimStatus.verified, result, timings);

  Map<String, Object?> toJson() => {
    'claim': claim.toJson(),
    'result': result?.toJson(),
    'timings': timings?.toJson(),
  };
}
