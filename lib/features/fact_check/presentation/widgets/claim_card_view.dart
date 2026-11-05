import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/claim_grade.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// Opens a source link. Passed in so tests don't launch a browser.
typedef LinkOpener = Future<void> Function(Uri url);

/// One claim's card: "checking" until its verdict arrives, then the verdict,
/// a short explanation and links to the sources it relied on.
class ClaimCardView extends StatelessWidget {
  const ClaimCardView({
    super.key,
    required this.check,
    required this.openLink,
    this.grade,
  });

  final ClaimCheck check;
  final LinkOpener openLink;

  /// The known answer, in a run that has them.
  final ClaimGrade? grade;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final result = check.result;
    final style = result == null
        ? null
        : VerdictStyle.of(result.verdict, theme.brightness);
    return Card(
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(
          color: style?.color ?? theme.colorScheme.outlineVariant,
          width: 1.5,
        ),
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (result != null && style != null)
              _VerdictLabel(verdict: result.verdict, style: style)
            else
              const _CheckingLabel(),
            if (grade case ClaimGrade(
              :final expected,
              correct: final bool correct,
            )) ...[
              const SizedBox(height: 4),
              _GradeLabel(expected: expected, correct: correct),
            ],
            const SizedBox(height: 8),
            Text(check.claim.text, style: theme.textTheme.titleMedium),
            if (result != null) ...[
              const SizedBox(height: 8),
              Text(result.explanation, style: theme.textTheme.bodyMedium),
              for (final source in result.sources)
                _SourceLink(source: source, openLink: openLink),
            ],
            if (check.timings case final timings?) ...[
              const SizedBox(height: 8),
              Text(
                'Checked in ${(timings.totalMs / 1000).toStringAsFixed(1)} s',
                style: theme.textTheme.labelSmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _VerdictLabel extends StatelessWidget {
  const _VerdictLabel({required this.verdict, required this.style});

  final Verdict verdict;
  final VerdictStyle style;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(style.icon, color: style.color, size: 20),
        const SizedBox(width: 6),
        Text(
          verdict.label,
          style: Theme.of(context).textTheme.labelLarge
              ?.copyWith(color: style.color, fontWeight: FontWeight.bold),
        ),
      ],
    );
  }
}

class _GradeLabel extends StatelessWidget {
  const _GradeLabel({required this.expected, required this.correct});

  final Verdict expected;
  final bool correct;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = correct ? theme.colorScheme.primary : theme.colorScheme.error;
    return Text(
      '${correct ? '✓' : '✗'} Expected ${expected.label}',
      style: theme.textTheme.labelMedium?.copyWith(color: color),
    );
  }
}

class _CheckingLabel extends StatelessWidget {
  const _CheckingLabel();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      children: [
        const SizedBox.square(
          dimension: 16,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: 8),
        Text(
          'Checking…',
          style: theme.textTheme.labelLarge?.copyWith(
            color: theme.colorScheme.primary,
          ),
        ),
      ],
    );
  }
}

class _SourceLink extends StatelessWidget {
  const _SourceLink({required this.source, required this.openLink});

  final Source source;
  final LinkOpener openLink;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final url = Uri.tryParse(source.url);
    return InkWell(
      onTap: url == null ? null : () => openLink(url),
      child: Padding(
        padding: const EdgeInsets.only(top: 8),
        child: Row(
          children: [
            Icon(Icons.link, size: 18, color: theme.colorScheme.primary),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                source.title,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: theme.colorScheme.primary,
                  decoration: TextDecoration.underline,
                ),
              ),
            ),
            if (url != null) ...[
              const SizedBox(width: 6),
              Text(
                url.host.replaceFirst(RegExp(r'^www\.'), ''),
                style: theme.textTheme.labelSmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
