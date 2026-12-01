import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// Compact row showing how many claims received each verdict, plus a separate
/// count for claims still checking. Hidden when there are no claims yet.
class VerdictCountsBar extends StatelessWidget {
  const VerdictCountsBar({super.key, required this.claims});

  final List<ClaimCheck> claims;

  @override
  Widget build(BuildContext context) {
    if (claims.isEmpty) return const SizedBox.shrink();

    final theme = Theme.of(context);
    final checkingCount = claims.where((check) => check.result == null).length;

    return SizedBox(
      width: double.infinity,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
        child: Wrap(
          spacing: 12,
          runSpacing: 4,
          children: [
            for (final verdict in Verdict.values)
              _CountItem(
                icon: VerdictStyle.of(verdict, theme.brightness).icon,
                color: VerdictStyle.of(verdict, theme.brightness).color,
                label:
                    '${claims.where((check) => check.result?.verdict == verdict).length} ${verdict.label}',
              ),
            if (checkingCount > 0)
              _CountItem(
                icon: Icons.hourglass_top,
                color: theme.colorScheme.primary,
                label: '$checkingCount Checking',
              ),
          ],
        ),
      ),
    );
  }
}

class _CountItem extends StatelessWidget {
  const _CountItem({
    required this.icon,
    required this.color,
    required this.label,
  });

  final IconData icon;
  final Color color;
  final String label;

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        ExcludeSemantics(child: Icon(icon, size: 16, color: color)),
        const SizedBox(width: 4),
        Flexible(
          child: Text(
            label,
            style: Theme.of(context).textTheme.labelMedium
                ?.copyWith(color: color, fontWeight: FontWeight.w600),
          ),
        ),
      ],
    );
  }
}
