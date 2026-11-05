import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// What a found claim should have got, once it matched a planted claim.
class ClaimGrade {
  const ClaimGrade({required this.expected, required this.correct});

  final Verdict expected;

  /// Whether the verdict was right, or null while it's still being checked.
  final bool? correct;
}
