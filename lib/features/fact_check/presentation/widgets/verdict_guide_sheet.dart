import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// Explains the four verdicts and what "confident" means, for a first-time
/// user or a demo audience. Opened from the info button in the app bar.
class VerdictGuideSheet extends StatelessWidget {
  const VerdictGuideSheet({super.key});

  /// What each verdict means, in one line.
  static const meanings = {
    Verdict.true_: 'The sources back the claim up.',
    Verdict.false_: 'The sources show the claim is wrong.',
    Verdict.misleading:
        'Partly right, but missing context or stretching the facts.',
    Verdict.unverifiable:
        "The sources found can't settle it either way, or the check failed.",
  };

  /// Opens the guide as a bottom sheet.
  static Future<void> show(BuildContext context) => showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    builder: (context) => const VerdictGuideSheet(),
  );

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('What the verdicts mean', style: theme.textTheme.titleLarge),
            const SizedBox(height: 16),
            for (final verdict in Verdict.values)
              _VerdictMeaning(verdict: verdict, meaning: meanings[verdict]!),
            const SizedBox(height: 8),
            Text('Confidence', style: theme.textTheme.titleMedium),
            const SizedBox(height: 4),
            Text(
              '"82% confident" blends how sure the AI is with how good and '
              'how many its sources are, then is scaled to how often '
              'verdicts like it were right in our tests. Weak or single '
              "sources lower it. It's an estimate, so a confident verdict "
              'can still be wrong. Tap the sources to check for yourself.',
              style: theme.textTheme.bodyMedium,
            ),
          ],
        ),
      ),
    );
  }
}

class _VerdictMeaning extends StatelessWidget {
  const _VerdictMeaning({required this.verdict, required this.meaning});

  final Verdict verdict;
  final String meaning;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final style = VerdictStyle.of(verdict, theme.brightness);
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(style.icon, color: style.color),
          const SizedBox(width: 12),
          Expanded(
            child: Text.rich(
              TextSpan(
                children: [
                  TextSpan(
                    text: '${verdict.label}: ',
                    style: TextStyle(
                      color: style.color,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  TextSpan(text: meaning),
                ],
              ),
              style: theme.textTheme.bodyMedium,
            ),
          ),
        ],
      ),
    );
  }
}
