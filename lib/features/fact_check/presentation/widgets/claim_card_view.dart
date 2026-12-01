import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/claim_grade.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_actions.dart';
import 'package:truthline/features/fact_check/presentation/widgets/confidence_meter.dart';
import 'package:truthline/features/fact_check/presentation/widgets/fallacy_chip.dart';
import 'package:truthline/features/fact_check/presentation/widgets/political_bias_chip.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// Opens a source link. Passed in so tests don't launch a browser.
typedef LinkOpener = Future<void> Function(Uri url);

/// One claim's card: "checking" until its verdict arrives, then the verdict,
/// a short explanation and links to the sources it relied on.
///
/// With [onToggle], a finished card can fold away its details (explanation,
/// notes, sources and timing), leaving the verdict and the claim. The caller
/// keeps track of [expanded], so it survives scrolling and filters.
///
/// A long press on a finished card offers to copy or share it.
class ClaimCardView extends StatelessWidget {
  const ClaimCardView({
    super.key,
    required this.check,
    required this.openLink,
    this.grade,
    this.interrupted = false,
    this.onDelete,
    this.expanded = true,
    this.onToggle,
  });

  final ClaimCheck check;
  final LinkOpener openLink;

  /// The known answer, in a run that has them.
  final ClaimGrade? grade;

  /// Whether this is a saved card, whose check won't finish if it hasn't yet.
  final bool interrupted;

  /// Deletes this claim, if it can be deleted here.
  final VoidCallback? onDelete;

  /// Whether the details show. Always true for a card that can't fold.
  final bool expanded;

  /// Opens or folds the details. Null for a card that always shows them.
  final VoidCallback? onToggle;

  /// How long the cards' animations take: short, and none at all when the
  /// phone asks for less motion.
  static Duration motionOf(BuildContext context) =>
      (MediaQuery.maybeDisableAnimationsOf(context) ?? false)
      ? Duration.zero
      : const Duration(milliseconds: 250);

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final motion = ClaimCardView.motionOf(context);
    final result = check.result;
    final style = result == null
        ? null
        : VerdictStyle.of(result.verdict, theme.brightness);
    // Best rated first. Unrated sources go last, keeping their order.
    final sources = <Source>[...?result?.sources]
      ..sort((s1, s2) => (s2.quality ?? -1).compareTo(s1.quality ?? -1));
    // Only a finished card has details to fold.
    final toggle = result == null ? null : onToggle;
    final showDetails = toggle == null || expanded;
    return Card(
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(
          color: style?.color ?? theme.colorScheme.outlineVariant,
          width: 1.5,
        ),
      ),
      child: Stack(
        children: [
          // Grows smoothly when the verdict's explanation and sources arrive.
          _GrowSmoothly(
            duration: motion,
            child: _Tappable(
              expanded: showDetails,
              onTap: toggle,
              onLongPressAt: result == null
                  ? null
                  : (position) =>
                        showClaimCardActions(context, position, check),
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // Keeps the label clear of the delete button.
                    Padding(
                      padding: EdgeInsets.only(
                        right: onDelete == null ? 0 : 36,
                      ),
                      // Fades from "Checking…" to the verdict.
                      child: AnimatedSwitcher(
                        duration: motion,
                        layoutBuilder: (current, previous) => Stack(
                          alignment: Alignment.centerLeft,
                          children: [...previous, ?current],
                        ),
                        child: result != null && style != null
                            ? _VerdictLabel(
                                // Keys tell the switcher which label is which.
                                key: ValueKey(result.verdict),
                                verdict: result.verdict,
                                style: style,
                                confidence: result.confidence,
                              )
                            : interrupted
                            ? const _NotFinishedLabel(
                                key: ValueKey('notFinished'),
                              )
                            : const _CheckingLabel(key: ValueKey('checking')),
                      ),
                    ),
                    if (grade case ClaimGrade(
                      :final expected,
                      correct: final bool correct,
                    )) ...[
                      const SizedBox(height: 4),
                      _GradeLabel(expected: expected, correct: correct),
                    ],
                    const SizedBox(height: 8),
                    Text(check.claim.text, style: theme.textTheme.titleMedium),
                    if (result != null && toggle != null) ...[
                      const SizedBox(height: 4),
                      _ToggleHint(
                        expanded: showDetails,
                        sourceCount: sources.length,
                      ),
                    ],
                    if (result != null && showDetails) ...[
                      const SizedBox(height: 8),
                      Text(
                        result.explanation,
                        style: theme.textTheme.bodyMedium,
                      ),
                      if (result.politicalBias case final bias?) ...[
                        const SizedBox(height: 8),
                        PoliticalBiasChip(bias: bias),
                      ],
                      if (result.fallacy case final fallacy?) ...[
                        const SizedBox(height: 8),
                        FallacyChip(fallacy: fallacy),
                      ],
                      for (final source in sources)
                        _SourceLink(source: source, openLink: openLink),
                    ],
                    if (check.timings case final timings? when showDetails) ...[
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
            ),
          ),
          if (onDelete case final onDelete?)
            Positioned(
              top: 0,
              right: 0,
              child: IconButton(
                tooltip: 'Delete this claim',
                icon: const Icon(Icons.delete_outline),
                color: theme.colorScheme.onSurfaceVariant,
                onPressed: onDelete,
              ),
            ),
        ],
      ),
    );
  }
}

/// Animates its child's height changes, or doesn't when [duration] is zero
/// (AnimatedSize can't run with no duration).
class _GrowSmoothly extends StatelessWidget {
  const _GrowSmoothly({required this.duration, required this.child});

  final Duration duration;
  final Widget child;

  @override
  Widget build(BuildContext context) => duration == Duration.zero
      ? child
      : AnimatedSize(
          duration: duration,
          curve: Curves.easeOut,
          alignment: Alignment.topCenter,
          child: child,
        );
}

/// Makes the card tappable to open or fold its details, and tells screen
/// readers which it is. Does nothing without [onTap], but keeps the same
/// widgets either way, so the "Checking…" fade survives the verdict arriving.
class _Tappable extends StatelessWidget {
  const _Tappable({
    required this.expanded,
    required this.onTap,
    required this.child,
    this.onLongPressAt,
  });

  final bool expanded;
  final VoidCallback? onTap;
  final Widget child;

  /// Called with where a long press landed (global coordinates).
  final void Function(Offset position)? onLongPressAt;

  @override
  Widget build(BuildContext context) {
    final canTap = onTap != null;
    return Semantics(
      button: canTap,
      expanded: canTap ? expanded : null,
      onTapHint: !canTap
          ? null
          : expanded
          ? 'hide the details'
          : 'show why and the sources',
      onLongPressHint: onLongPressAt == null ? null : 'copy or share',
      child: GestureDetector(
        onLongPressStart: onLongPressAt == null
            ? null
            : (details) => onLongPressAt!(details.globalPosition),
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: onTap,
          child: child,
        ),
      ),
    );
  }
}

/// "Why? · 3 sources" with a chevron, saying the card opens, or "Hide
/// details" once it has.
class _ToggleHint extends StatelessWidget {
  const _ToggleHint({required this.expanded, required this.sourceCount});

  final bool expanded;
  final int sourceCount;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = theme.colorScheme.primary;
    final label = expanded
        ? 'Hide details'
        : switch (sourceCount) {
            0 => 'Why?',
            1 => 'Why? · 1 source',
            final count => 'Why? · $count sources',
          };
    return ExcludeSemantics(
      child: Row(
        children: [
          Text(
            label,
            style: theme.textTheme.labelMedium?.copyWith(color: color),
          ),
          Icon(
            expanded ? Icons.expand_less : Icons.expand_more,
            size: 18,
            color: color,
          ),
        ],
      ),
    );
  }
}

class _VerdictLabel extends StatelessWidget {
  const _VerdictLabel({
    super.key,
    required this.verdict,
    required this.style,
    required this.confidence,
  });

  final Verdict verdict;
  final VerdictStyle style;
  final int? confidence;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(style.icon, color: style.color, size: 20),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            switch (confidence) {
              final confidence? => '${verdict.label} · $confidence% confident',
              null => verdict.label,
            },
            style: Theme.of(context).textTheme.labelLarge
                ?.copyWith(color: style.color, fontWeight: FontWeight.bold),
          ),
        ),
        if (confidence case final confidence?) ...[
          const SizedBox(width: 8),
          ConfidenceMeter(confidence: confidence, color: style.color),
        ],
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
  const _CheckingLabel({super.key});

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

class _NotFinishedLabel extends StatelessWidget {
  const _NotFinishedLabel({super.key});

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = theme.colorScheme.onSurfaceVariant;
    return Row(
      children: [
        Icon(Icons.hourglass_disabled, size: 20, color: color),
        const SizedBox(width: 6),
        Text(
          'Not finished',
          style: theme.textTheme.labelLarge?.copyWith(color: color),
        ),
      ],
    );
  }
}

@immutable
class ReliabilityTier {
  const ReliabilityTier({
    required this.minScore,
    required this.label,
    required this.color,
    required this.textColor,
  });

  /// Inclusive lower bound of this tier's score range.
  final double minScore;
  final String label;

  /// Badge / background color.
  final Color color;

  /// Readable text color on top of [color].
  final Color textColor;
}

class _SourceLink extends StatelessWidget {
  const _SourceLink({required this.source, required this.openLink});

  final Source source;
  final LinkOpener openLink;

  static const List<ReliabilityTier> reliabilityTiers = [
    ReliabilityTier(
      minScore: 0.90,
      label: 'Highly reliable',
      color: Color(0xFF1B7F3B),
      textColor: Color(0xFFFFFFFF),
    ),
    ReliabilityTier(
      minScore: 0.65,
      label: 'Mostly reliable',
      color: Color(0xFFB5C94A),
      textColor: Color(0xFF1F2A00),
    ),
    ReliabilityTier(
      minScore: 0.45,
      label: 'Mixed',
      color: Color(0xFFF2C94C),
      textColor: Color(0xFF3D2F00),
    ),
    ReliabilityTier(
      minScore: 0.30,
      label: 'Questionable',
      color: Color(0xFFF2994A),
      textColor: Color(0xFF3D1E00),
    ),
    ReliabilityTier(
      minScore: 0.15,
      label: 'Unreliable',
      color: Color(0xFFD9534F),
      textColor: Color(0xFFFFFFFF),
    ),
    ReliabilityTier(
      minScore: 0.05,
      label: 'Not credible',
      color: Color(0xFF8B1E1E),
      textColor: Color(0xFFFFFFFF),
    ),
  ];

  ReliabilityTier getTier() {
    final quality = source.quality;
    if (quality == null || quality < 0) {
      return const ReliabilityTier(
        minScore: -1.0,
        label: '?',
        color: Color(0xFF444444),
        textColor: Color(0xFFFFFFFF),
      );
    }

    final clamped = quality.clamp(0.0, 1.0);
    for (final tier in reliabilityTiers) {
      if (clamped >= tier.minScore) return tier;
    }

    return reliabilityTiers.last;
  }

  Widget getTierWidget() {
    final tier = getTier();

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      decoration: BoxDecoration(
        color: tier.color,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Text(
        tier.label,
        style: TextStyle(
          color: tier.textColor,
          fontSize: 10,
          fontWeight: FontWeight.w600,
        ),
      ),
    );
  }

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
            getTierWidget(),
            const SizedBox(width: 6),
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
