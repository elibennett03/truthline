import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_source.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// One past conversation: what it was and how its claims came out. Tapping it
/// opens its claim cards and transcript underneath.
class PastSessionCard extends StatelessWidget {
  const PastSessionCard({
    super.key,
    required this.session,
    required this.expanded,
    required this.inProgress,
    required this.onToggle,
    required this.onDelete,
    required this.onDeleteClaim,
    required this.openLink,
  });

  static const _motion = Duration(milliseconds: 200);

  final PastSession session;
  final bool expanded;

  /// Whether the session is still running, so can't be edited yet.
  final bool inProgress;
  final VoidCallback onToggle;
  final VoidCallback onDelete;
  final ValueChanged<String> onDeleteClaim;
  final LinkOpener openLink;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final motion = MediaQuery.disableAnimationsOf(context)
        ? Duration.zero
        : _motion;
    return Card(
      clipBehavior: Clip.antiAlias,
      margin: EdgeInsets.zero,
      // The same shape as the claim cards, in a neutral colour.
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: theme.colorScheme.outlineVariant, width: 1.5),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _Header(
            session: session,
            expanded: expanded,
            inProgress: inProgress,
            motion: motion,
            onToggle: onToggle,
          ),
          AnimatedSize(
            duration: motion,
            curve: Curves.easeOutCubic,
            alignment: Alignment.topCenter,
            child: expanded
                ? _Body(
                    session: session,
                    inProgress: inProgress,
                    onDelete: onDelete,
                    onDeleteClaim: onDeleteClaim,
                    openLink: openLink,
                  )
                : const SizedBox(width: double.infinity),
          ),
        ],
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header({
    required this.session,
    required this.expanded,
    required this.inProgress,
    required this.motion,
    required this.onToggle,
  });

  final PastSession session;
  final bool expanded;
  final bool inProgress;
  final Duration motion;
  final VoidCallback onToggle;

  String _when(BuildContext context) {
    final localizations = MaterialLocalizations.of(context);
    final startedAt = session.startedAt.toLocal();
    final date = localizations.formatMediumDate(startedAt);
    final time = localizations.formatTimeOfDay(
      TimeOfDay.fromDateTime(startedAt),
    );
    return '$date, $time';
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final details = inProgress
        ? '${session.source.label} · In progress'
        : '${session.source.label} · ${_when(context)}';
    return Semantics(
      button: true,
      expanded: expanded,
      child: InkWell(
        onTap: onToggle,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 16, 12, 16),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              _SourceBadge(source: session.source),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      session.title,
                      maxLines: expanded ? null : 2,
                      overflow: expanded ? null : TextOverflow.ellipsis,
                      style: theme.textTheme.titleMedium,
                    ),
                    const SizedBox(height: 4),
                    Text(
                      details,
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                    const SizedBox(height: 8),
                    _Tally(session: session),
                  ],
                ),
              ),
              const SizedBox(width: 4),
              ExcludeSemantics(
                child: AnimatedRotation(
                  turns: expanded ? 0.5 : 0,
                  duration: motion,
                  curve: Curves.easeOutCubic,
                  child: Icon(
                    Icons.expand_more,
                    color: theme.colorScheme.onSurfaceVariant,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SourceBadge extends StatelessWidget {
  const _SourceBadge({required this.source});

  final SessionSource source;

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    return ExcludeSemantics(
      child: Container(
        width: 40,
        height: 40,
        decoration: BoxDecoration(
          color: colors.secondaryContainer,
          shape: BoxShape.circle,
        ),
        child: Icon(
          switch (source) {
            SessionSource.recording => Icons.mic_none,
            SessionSource.text => Icons.notes,
            SessionSource.webPage => Icons.link,
            SessionSource.video => Icons.smart_display_outlined,
            SessionSource.unknown => Icons.forum_outlined,
          },
          size: 20,
          color: colors.onSecondaryContainer,
        ),
      ),
    );
  }
}

/// How the claims came out: each verdict's icon and label with its count, so
/// colour is never the only cue, as on the claim cards.
class _Tally extends StatelessWidget {
  const _Tally({required this.session});

  final PastSession session;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final muted = theme.colorScheme.onSurfaceVariant;
    final unfinished = session.unfinishedCount;
    if (session.claims.isEmpty) {
      return Text(
        'No claims found',
        style: theme.textTheme.labelMedium?.copyWith(color: muted),
      );
    }
    return Wrap(
      spacing: 12,
      runSpacing: 4,
      children: [
        for (final MapEntry(key: Verdict verdict, value: int count)
            in session.verdictCounts.entries)
          _TallyItem(
            icon: VerdictStyle.of(verdict, theme.brightness).icon,
            color: VerdictStyle.of(verdict, theme.brightness).color,
            label: '$count ${verdict.label}',
          ),
        if (unfinished > 0)
          _TallyItem(
            icon: Icons.hourglass_disabled,
            color: muted,
            label: '$unfinished not finished',
          ),
      ],
    );
  }
}

class _TallyItem extends StatelessWidget {
  const _TallyItem({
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

class _Body extends StatefulWidget {
  const _Body({
    required this.session,
    required this.inProgress,
    required this.onDelete,
    required this.onDeleteClaim,
    required this.openLink,
  });

  final PastSession session;
  final bool inProgress;
  final VoidCallback onDelete;
  final ValueChanged<String> onDeleteClaim;
  final LinkOpener openLink;

  @override
  State<_Body> createState() => _BodyState();
}

class _BodyState extends State<_Body> {
  var _showTranscript = false;

  /// The claims whose details are open. Cards start folded, as on the live
  /// screen.
  final _expanded = <String>{};

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final session = widget.session;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        const Divider(height: 1),
        Padding(
          padding: const EdgeInsets.fromLTRB(8, 8, 8, 0),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (final check in session.claims)
                Padding(
                  key: ValueKey(check.claim.id),
                  padding: const EdgeInsets.only(bottom: 8),
                  child: ClaimCardView(
                    check: check,
                    openLink: widget.openLink,
                    interrupted: !widget.inProgress,
                    onDelete: widget.inProgress
                        ? null
                        : () => widget.onDeleteClaim(check.claim.id),
                    expanded: _expanded.contains(check.claim.id),
                    onToggle: () => setState(() {
                      if (!_expanded.remove(check.claim.id)) {
                        _expanded.add(check.claim.id);
                      }
                    }),
                  ),
                ),
            ],
          ),
        ),
        if (_showTranscript && session.transcript.isNotEmpty)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Transcript', style: theme.textTheme.titleSmall),
                const SizedBox(height: 4),
                Text(
                  session.transcript.map((segment) => segment.text).join(' '),
                  style: theme.textTheme.bodyMedium,
                ),
              ],
            ),
          ),
        Padding(
          padding: const EdgeInsets.fromLTRB(8, 0, 8, 4),
          child: Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (session.transcript.isNotEmpty)
                TextButton.icon(
                  onPressed: () =>
                      setState(() => _showTranscript = !_showTranscript),
                  icon: const Icon(Icons.subject),
                  label: Text(
                    _showTranscript ? 'Hide transcript' : 'Show transcript',
                  ),
                ),
              if (!widget.inProgress)
                TextButton.icon(
                  onPressed: widget.onDelete,
                  style: TextButton.styleFrom(
                    foregroundColor: theme.colorScheme.error,
                  ),
                  icon: const Icon(Icons.delete_outline),
                  label: const Text('Delete conversation'),
                ),
            ],
          ),
        ),
      ],
    );
  }
}
