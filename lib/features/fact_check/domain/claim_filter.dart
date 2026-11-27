import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// Filter options for the claim list: the four verdicts plus "Checking".
enum ClaimFilter {
  true_(Verdict.true_, 'True'),
  false_(Verdict.false_, 'False'),
  misleading(Verdict.misleading, 'Misleading'),
  unverifiable(Verdict.unverifiable, 'Unverifiable'),
  checking(null, 'Checking');

  const ClaimFilter(this.verdict, this.label);

  /// The verdict matched by this filter, or null for claims still checking.
  final Verdict? verdict;

  /// Label shown on the filter chip.
  final String label;

  /// Whether [check] matches this filter option.
  bool matches(ClaimCheck check) => switch (verdict) {
    final target? => check.result?.verdict == target,
    null => check.result == null,
  };

  /// Returns claims matching any filter in [selected], or all [claims] when
  /// [selected] is empty.
  static List<ClaimCheck> apply(
    List<ClaimCheck> claims,
    Set<ClaimFilter> selected,
  ) {
    if (selected.isEmpty) return claims;
    return [
      for (final check in claims)
        if (selected.any((filter) => filter.matches(check))) check,
    ];
  }
}
