import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/ground_truth_score.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';

/// The claim cards, newest first, or a hint while there are none. New cards
/// fade and slide in at the top.
class ClaimList extends StatefulWidget {
  const ClaimList({
    super.key,
    required this.claims,
    required this.heardSomething,
    required this.state,
    required this.openLink,
    this.groundTruth,
    this.filtered = false,
    this.onClearFilters,
  });

  final List<ClaimCheck> claims;

  /// Whether the session has any transcript, to tell "found no claims" apart
  /// from "nothing to look at yet".
  final bool heardSomething;

  final ListeningState state;
  final LinkOpener openLink;

  /// The score to mark each card with, in a run with known answers.
  final GroundTruthScore? groundTruth;

  /// Whether verdict filters are currently active.
  final bool filtered;

  /// Clears active verdict filters.
  final VoidCallback? onClearFilters;

  @override
  State<ClaimList> createState() => _ClaimListState();
}

class _ClaimListState extends State<ClaimList> {
  /// The claims already on screen, so only new ones animate in, not ones
  /// scrolled back into view or shown again when a filter changes.
  final _shown = <String>{};

  /// The claims whose details are open. Cards start folded.
  final _expanded = <String>{};

  void _toggle(String claimId) => setState(() {
    if (!_expanded.remove(claimId)) _expanded.add(claimId);
  });

  @override
  Widget build(BuildContext context) {
    final ClaimList(
      :claims,
      :heardSomething,
      :state,
      :openLink,
      :groundTruth,
      :filtered,
      :onClearFilters,
    ) = widget;
    // A new conversation starts again from no claims (and may reuse ids).
    if (claims.isEmpty && !filtered) {
      _shown.clear();
      _expanded.clear();
    }
    final arriving = {
      for (final check in claims)
        if (_shown.add(check.claim.id)) check.claim.id,
    };
    if (claims.isEmpty && filtered) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                'No claims match the selected filters.',
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodyLarge?.copyWith(
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                ),
              ),
              if (onClearFilters case final onClearFilters?) ...[
                const SizedBox(height: 8),
                TextButton(
                  onPressed: onClearFilters,
                  child: const Text('Show all claims'),
                ),
              ],
            ],
          ),
        ),
      );
    }
    if (claims.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Text(
            switch (state) {
              ListeningState.idle when heardSomething =>
                'No checkable factual claims found. Opinions, questions and '
                    'personal stories are skipped.',
              ListeningState.idle =>
                'Tap Start listening and Truthline picks out the factual '
                    'claims in your conversation, then checks each one '
                    'against web sources.',
              ListeningState.finishing => 'Looking for factual claims…',
              ListeningState.starting => 'Getting ready…',
              _ => 'Listening for factual claims…',
            },
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodyLarge?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ),
      );
    }
    return ListView.separated(
      // Room at the bottom so the buttons don't cover the last card.
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 152),
      itemCount: claims.length,
      separatorBuilder: (context, index) => const SizedBox(height: 8),
      itemBuilder: (context, index) {
        final check = claims[claims.length - 1 - index];
        final card = ClaimCardView(
          check: check,
          grade: groundTruth?.gradeOf(check.claim.id),
          openLink: openLink,
          expanded: _expanded.contains(check.claim.id),
          onToggle: () => _toggle(check.claim.id),
        );
        return arriving.contains(check.claim.id)
            ? _SlideIn(key: ValueKey(check.claim.id), child: card)
            : KeyedSubtree(key: ValueKey(check.claim.id), child: card);
      },
    );
  }
}

/// Fades its child in while sliding it down a little, once.
class _SlideIn extends StatelessWidget {
  const _SlideIn({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: ClaimCardView.motionOf(context),
      curve: Curves.easeOut,
      builder: (context, shown, child) => Opacity(
        opacity: shown,
        child: Transform.translate(
          offset: Offset(0, -16 * (1 - shown)),
          child: child,
        ),
      ),
      child: child,
    );
  }
}
