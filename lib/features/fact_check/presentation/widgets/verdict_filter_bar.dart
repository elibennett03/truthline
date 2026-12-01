import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/claim_filter.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// Horizontal row of filter chips for the four verdicts and "Checking".
class VerdictFilterBar extends StatelessWidget {
  const VerdictFilterBar({
    super.key,
    required this.selected,
    required this.onToggle,
  });

  final Set<ClaimFilter> selected;
  final ValueChanged<ClaimFilter> onToggle;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      width: double.infinity,
      child: SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
        child: Row(
          children: [
            for (final filter in ClaimFilter.values) ...[
              _VerdictFilterChip(
                filter: filter,
                selected: selected.contains(filter),
                onSelected: () => onToggle(filter),
              ),
              if (filter != ClaimFilter.values.last) const SizedBox(width: 8),
            ],
          ],
        ),
      ),
    );
  }
}

class _VerdictFilterChip extends StatelessWidget {
  const _VerdictFilterChip({
    required this.filter,
    required this.selected,
    required this.onSelected,
  });

  final ClaimFilter filter;
  final bool selected;
  final VoidCallback onSelected;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final verdict = filter.verdict;
    final style = verdict == null
        ? null
        : VerdictStyle.of(verdict, theme.brightness);
    return FilterChip(
      avatar: Icon(
        style?.icon ?? Icons.hourglass_top,
        size: 16,
        color: style?.color ?? theme.colorScheme.primary,
      ),
      label: Text(filter.label),
      selected: selected,
      onSelected: (_) => onSelected(),
    );
  }
}
