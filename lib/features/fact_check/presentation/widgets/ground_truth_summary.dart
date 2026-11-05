import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/ground_truth_score.dart';

/// The score of a conversation whose answers are known. Claims can only be
/// called missed or extra for certain once the session is [finished].
class GroundTruthSummary extends StatelessWidget {
  const GroundTruthSummary({
    super.key,
    required this.score,
    required this.finished,
  });

  final GroundTruthScore score;
  final bool finished;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final detail = [
      if (score.checking > 0) '${score.checking} still checking',
      if (finished) '${score.missed.length} missed',
      if (finished) '${score.extra} extra found',
    ].join(' · ');
    return Container(
      width: double.infinity,
      color: theme.colorScheme.secondaryContainer,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '${score.correct} of ${score.planted} verdicts correct '
            '(${score.percent}%)',
            style: theme.textTheme.titleSmall,
          ),
          if (detail.isNotEmpty) Text(detail, style: theme.textTheme.bodySmall),
          if (finished)
            for (final claim in score.missed)
              Text('Missed: ${claim.text}', style: theme.textTheme.bodySmall),
        ],
      ),
    );
  }
}
