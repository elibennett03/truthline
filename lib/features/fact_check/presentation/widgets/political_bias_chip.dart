import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// A note on a politically charged claim: its topic, which way its wording
/// leans, and why.
///
/// It uses the same neutral colours whichever way the claim leans, so no side
/// looks better or worse than the other.
class PoliticalBiasChip extends StatelessWidget {
  const PoliticalBiasChip({super.key, required this.bias});

  final PoliticalBias bias;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    return Tooltip(
      message:
          'An automated estimate of how the claim is worded, not whether '
          "it's true or what the speaker believes.",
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
            Icon(Icons.account_balance_outlined, size: 18, color: muted),
            const SizedBox(width: 8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Political topic: ${bias.topic} · ${bias.lean.label}',
                    style: theme.textTheme.labelLarge?.copyWith(
                      color: theme.colorScheme.onSurface,
                    ),
                  ),
                  if (bias.reason.isNotEmpty) ...[
                    const SizedBox(height: 2),
                    Text(
                      bias.reason,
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
