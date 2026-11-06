import 'package:flutter/foundation.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';

/// The history screen's state: the kept sessions, driven by a [SessionHistory],
/// and which of them are open.
class HistoryController extends ChangeNotifier {
  HistoryController(this._history);

  final SessionHistory _history;

  var _sessions = const <PastSession>[];
  final _expanded = <String>{};
  var _loading = true;
  String? _error;
  var _disposed = false;

  /// The kept sessions, newest first.
  List<PastSession> get sessions => _sessions;

  /// Whether the first load is still running.
  bool get loading => _loading;

  /// The latest problem to show the user, until the next action.
  String? get error => _error;

  bool isExpanded(String id) => _expanded.contains(id);

  void toggleExpanded(String id) {
    if (!_expanded.remove(id)) _expanded.add(id);
    _changed();
  }

  void dismissError() {
    _error = null;
    _changed();
  }

  Future<void> load() => _run(
    "Couldn't open the past fact checks.",
    () async => _sessions = await _history.load(),
  );

  /// Deletes a session. Returns whether it worked.
  Future<bool> delete(String id) =>
      _run("Couldn't delete that conversation.", () async {
        await _history.delete(id);
        _sessions = [
          for (final session in _sessions)
            if (session.id != id) session,
        ];
      });

  /// Deletes one claim, and the session with it if that was the last one.
  /// Returns whether it worked.
  Future<bool> deleteClaim(PastSession session, String claimId) {
    final updated = session.withoutClaim(claimId);
    if (updated.claims.isEmpty) return delete(session.id);
    return restore(updated);
  }

  /// Saves [session] as it stands, adding it back if it was deleted. Returns
  /// whether it worked.
  Future<bool> restore(PastSession session) =>
      _run("Couldn't update that conversation.", () async {
        await _history.save(session);
        _sessions = [
          session,
          for (final kept in _sessions)
            if (kept.id != session.id) kept,
        ]..sort((a, b) => b.startedAt.compareTo(a.startedAt));
      });

  Future<void> clear() =>
      _run("Couldn't clear the past fact checks.", () async {
        await _history.clear();
        _sessions = const [];
        _expanded.clear();
      });

  Future<bool> _run(String failure, Future<void> Function() action) async {
    _error = null;
    var worked = true;
    try {
      await action();
    } on Object catch (error) {
      debugPrint('$failure $error');
      _error = failure;
      worked = false;
    }
    _loading = false;
    _changed();
    return worked;
  }

  void _changed() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
