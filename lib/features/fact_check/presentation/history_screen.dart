import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';
import 'package:truthline/features/fact_check/presentation/history_controller.dart';
import 'package:truthline/features/fact_check/presentation/past_session_screen.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/error_banner.dart';

/// The fact-checking sessions kept on this device, newest first.
class HistoryScreen extends StatefulWidget {
  const HistoryScreen({
    super.key,
    required this.history,
    required this.openLink,
  });

  final SessionHistory history;
  final LinkOpener openLink;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late final _controller = HistoryController(widget.history)..load();

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _confirmClear() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Clear all past fact checks?'),
        content: const Text(
          'This deletes their transcripts and verdicts from this phone. '
          "It can't be undone.",
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Keep them'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Clear all'),
          ),
        ],
      ),
    );
    if (confirmed ?? false) await _controller.clear();
  }

  void _open(PastSession session) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) =>
            PastSessionScreen(session: session, openLink: widget.openLink),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) {
        final sessions = _controller.sessions;
        return Scaffold(
          appBar: AppBar(
            title: const Text('Past fact checks'),
            actions: [
              if (sessions.isNotEmpty)
                IconButton(
                  tooltip: 'Clear all',
                  icon: const Icon(Icons.delete_sweep_outlined),
                  onPressed: _confirmClear,
                ),
            ],
          ),
          body: Column(
            children: [
              if (_controller.error case final error?)
                ErrorBanner(
                  message: error,
                  onDismiss: _controller.dismissError,
                ),
              Expanded(
                child: _controller.loading
                    ? const Center(child: CircularProgressIndicator())
                    : sessions.isEmpty
                    ? const _NoSessions()
                    : ListView.separated(
                        itemCount: sessions.length,
                        separatorBuilder: (context, index) =>
                            const Divider(height: 1),
                        itemBuilder: (context, index) {
                          final session = sessions[index];
                          return _SessionTile(
                            key: ValueKey(session.id),
                            session: session,
                            onOpen: () => _open(session),
                            onDelete: () => _controller.delete(session.id),
                          );
                        },
                      ),
              ),
            ],
          ),
        );
      },
    );
  }
}

class _NoSessions extends StatelessWidget {
  const _NoSessions();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Text(
          'Your fact checks will appear here, and stay on this phone.',
          textAlign: TextAlign.center,
          style: theme.textTheme.bodyLarge?.copyWith(
            color: theme.colorScheme.onSurfaceVariant,
          ),
        ),
      ),
    );
  }
}

class _SessionTile extends StatelessWidget {
  const _SessionTile({
    super.key,
    required this.session,
    required this.onOpen,
    required this.onDelete,
  });

  final PastSession session;
  final VoidCallback onOpen;
  final VoidCallback onDelete;

  String _summary(BuildContext context) {
    final localizations = MaterialLocalizations.of(context);
    final startedAt = session.startedAt.toLocal();
    final date = localizations.formatMediumDate(startedAt);
    final time = localizations.formatTimeOfDay(
      TimeOfDay.fromDateTime(startedAt),
    );
    final count = session.claims.length;
    final claims = count == 1 ? '1 claim' : '$count claims';
    final verdicts = [
      for (final MapEntry(key: Verdict verdict, value: int number)
          in session.verdictCounts.entries)
        '$number ${verdict.label}',
    ].join(', ');
    return '$date, $time · $claims${verdicts.isEmpty ? '' : '\n$verdicts'}';
  }

  @override
  Widget build(BuildContext context) {
    return ListTile(
      title: Text(session.title, maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text(_summary(context)),
      onTap: onOpen,
      trailing: IconButton(
        tooltip: 'Delete',
        icon: const Icon(Icons.delete_outline),
        onPressed: onDelete,
      ),
    );
  }
}
