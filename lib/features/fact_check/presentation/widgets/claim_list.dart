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
    required this.state,
    required this.openLink,
    this.groundTruth,
  });

  final List<ClaimCheck> claims;
  final ListeningState state;
  final LinkOpener openLink;

  /// The score to mark each card with, in a run with known answers.
  final GroundTruthScore? groundTruth;

  @override
  Widget build(BuildContext context) {
    if (claims.isEmpty) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Text(
            state == ListeningState.idle
                ? 'Tap Start listening and Truthline picks out the factual '
                      'claims in your conversation, then checks each one '
                      'against web sources.'
                : 'Listening for factual claims…',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodyLarge?.copyWith(
              color: Theme.of(context).colorScheme.onSurfaceVariant,
            ),
          ),
        ),
      );
    }
    return ListView.separated(
      // Room at the bottom so the mic button doesn't cover the last card.
      padding: const EdgeInsets.fromLTRB(12, 12, 12, 96),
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
