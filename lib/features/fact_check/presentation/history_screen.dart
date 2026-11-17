import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';
import 'package:truthline/features/fact_check/presentation/history_controller.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/error_banner.dart';
import 'package:truthline/features/fact_check/presentation/widgets/past_session_card.dart';

/// The conversations kept on this device, newest first, each opening to show
/// its claims.
class HistoryScreen extends StatefulWidget {
  const HistoryScreen({
    super.key,
    required this.history,
    required this.openLink,
    this.activeSessionId,
  });

  final SessionHistory history;
  final LinkOpener openLink;

  /// The session still running, if any. It can't be edited until it ends,
  /// because its next verdict would bring back what was deleted.
  final String? activeSessionId;

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  late final _controller = HistoryController(widget.history)..load();
  ScaffoldMessengerState? _messenger;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _messenger = ScaffoldMessenger.of(context);
  }

  @override
  void dispose() {
    // An undo for this screen shouldn't follow the user off it.
    _messenger?.hideCurrentSnackBar();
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

  /// Says what was deleted, and offers to put [before] back.
  void _offerUndo(String message, PastSession before) {
    _messenger
      ?..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(message),
          duration: const Duration(seconds: 5),
          persist: false,
          action: SnackBarAction(
            label: 'Undo',
            onPressed: () => _controller.restore(before),
          ),
        ),
      );
  }

  Future<void> _delete(PastSession session) async {
    if (await _controller.delete(session.id)) {
      _offerUndo('Conversation deleted', session);
    }
  }

  Future<void> _deleteClaim(PastSession session, String claimId) async {
    final last = session.claims.length == 1;
    if (await _controller.deleteClaim(session, claimId)) {
      _offerUndo(
        last ? 'Last claim deleted, with its conversation' : 'Claim deleted',
        session,
      );
    }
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
                        // Clear of the phone's gesture bar at the end.
                        padding: EdgeInsets.fromLTRB(
                          12,
                          12,
                          12,
                          12 + MediaQuery.viewPaddingOf(context).bottom,
                        ),
                        itemCount: sessions.length,
                        separatorBuilder: (context, index) =>
                            const SizedBox(height: 8),
                        itemBuilder: (context, index) {
                          final session = sessions[index];
                          return PastSessionCard(
                            key: ValueKey(session.id),
                            session: session,
                            expanded: _controller.isExpanded(session.id),
                            inProgress: session.id == widget.activeSessionId,
                            onToggle: () =>
                                _controller.toggleExpanded(session.id),
                            onDelete: () => _delete(session),
                            onDeleteClaim: (claimId) =>
                                _deleteClaim(session, claimId),
                            openLink: widget.openLink,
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
