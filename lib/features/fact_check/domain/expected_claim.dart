import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// A claim planted in a conversation, and the verdict it should get.
class ExpectedClaim {
  const ExpectedClaim({required this.text, required this.verdict});

  final String text;
  final Verdict verdict;
}
