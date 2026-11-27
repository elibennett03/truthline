import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// A note on a claim whose reasoning has a likely flaw: which fallacy, and
/// where it is in the claim.
class FallacyChip extends StatelessWidget {
  const FallacyChip({super.key, required this.fallacy});

  final FallacyFlag fallacy;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return Tooltip(
      message:
          'An automated estimate of a flaw in the reasoning, separate from '
          'whether the claim is true.',
      child: Container(
        width: double.infinity,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          color: theme.colorScheme.surfaceContainerHigh,
          borderRadius: BorderRadius.circular(8),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.psychology_alt_outlined, size: 18, color: muted),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Possible fallacy: ${fallacy.kind.label}',
                    style: theme.textTheme.labelLarge?.copyWith(
                      color: theme.colorScheme.onSurface,
                    ),
                  ),
                  if (fallacy.reason.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(
                      fallacy.reason,
                      style: theme.textTheme.bodySmall?.copyWith(color: muted),
                    ),
                  ],
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
