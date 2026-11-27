import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/ground_truth_score.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';

/// The claim cards, newest first, or a hint while there are none.
class ClaimList extends StatelessWidget {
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
  Widget build(BuildContext context) {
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
        return ClaimCardView(
          key: ValueKey(check.claim.id),
          check: check,
          grade: groundTruth?.gradeOf(check.claim.id),
          openLink: openLink,
        );
      },
    );
  }
}
