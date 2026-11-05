import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';

/// A past session, read-only: its claim cards in the order they were found,
/// then its transcript.
class PastSessionScreen extends StatelessWidget {
  const PastSessionScreen({
    super.key,
    required this.session,
    required this.openLink,
  });

  final PastSession session;
  final LinkOpener openLink;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(session.title, maxLines: 1)),
      body: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          if (session.claims.isEmpty)
            Padding(
              padding: const EdgeInsets.all(20),
              child: Text(
                'No checkable factual claims were found.',
                textAlign: TextAlign.center,
                style: theme.textTheme.bodyLarge?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ),
          for (final check in session.claims)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: ClaimCardView(
                key: ValueKey(check.claim.id),
                check: check,
                openLink: openLink,
                interrupted: true,
              ),
            ),
          if (session.transcript.isNotEmpty) ...[
            Padding(
              padding: const EdgeInsets.fromLTRB(4, 12, 4, 4),
              child: Text('Transcript', style: theme.textTheme.titleSmall),
            ),
            Padding(
              padding: const EdgeInsets.all(4),
              child: Text(
                session.transcript.map((segment) => segment.text).join(' '),
                style: theme.textTheme.bodyMedium,
              ),
            ),
          ],
        ],
      ),
    );
  }
}
