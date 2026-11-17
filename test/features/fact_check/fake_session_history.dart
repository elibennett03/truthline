import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';

/// A history kept in memory. Set [failWith] to make every call throw.
class FakeSessionHistory implements SessionHistory {
  FakeSessionHistory([List<PastSession> sessions = const []])
    : sessions = [...sessions];

  final List<PastSession> sessions;
  var saves = 0;
  Object? failWith;

  void _maybeFail() {
    if (failWith case final error?) throw error;
  }

  @override
  Future<List<PastSession>> load() async {
    _maybeFail();
    return [...sessions];
  }

  @override
  Future<void> save(PastSession session) async {
    _maybeFail();
    saves++;
    sessions
      ..removeWhere((kept) => kept.id == session.id)
      ..insert(0, session);
  }

  @override
  Future<void> delete(String id) async {
    _maybeFail();
    sessions.removeWhere((kept) => kept.id == id);
  }

  @override
  Future<void> clear() async {
    _maybeFail();
    sessions.clear();
  }
}
