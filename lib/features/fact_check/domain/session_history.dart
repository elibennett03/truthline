import 'package:truthline/features/fact_check/domain/past_session.dart';

/// The fact-checking sessions kept on this device.
abstract interface class SessionHistory {
  /// Every kept session, newest first.
  Future<List<PastSession>> load();

  /// Adds [session], or replaces the kept one with the same id.
  Future<void> save(PastSession session);

  /// Removes one session.
  Future<void> delete(String id);

  /// Removes every session.
  Future<void> clear();
}
