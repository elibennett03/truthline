import 'package:flutter/foundation.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';

/// The history screen's state: the kept sessions, driven by a [SessionHistory].
class HistoryController extends ChangeNotifier {
  HistoryController(this._history);

  final SessionHistory _history;

  var _sessions = const <PastSession>[];
  var _loading = true;
  String? _error;
  var _disposed = false;

  /// The kept sessions, newest first.
  List<PastSession> get sessions => _sessions;

  /// Whether the first load is still running.
  bool get loading => _loading;

  /// The latest problem to show the user, until the next action.
  String? get error => _error;

  void dismissError() {
    _error = null;
    notifyListeners();
  }

  Future<void> load() => _run(
    "Couldn't open the past fact checks.",
    () async => _sessions = await _history.load(),
  );

  Future<void> delete(String id) =>
      _run("Couldn't delete that fact check.", () async {
        await _history.delete(id);
        _sessions = [
          for (final session in _sessions)
            if (session.id != id) session,
        ];
      });

  Future<void> clear() =>
      _run("Couldn't clear the past fact checks.", () async {
        await _history.clear();
        _sessions = const [];
      });

  Future<void> _run(String failure, Future<void> Function() action) async {
    _error = null;
    try {
      await action();
    } on Object catch (error) {
      debugPrint('$failure $error');
      _error = failure;
    }
    _loading = false;
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
