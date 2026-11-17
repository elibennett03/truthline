import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';

/// Finds the history file. Tests point it at a temporary folder.
typedef HistoryFileLocator = Future<File> Function();

/// Keeps the history in one JSON file, the newest [maxSessions] sessions.
///
/// A session is saved after each verdict, so operations run one at a time, and
/// each write replaces the file in one step, so closing the app mid-write can't
/// leave half a file. A file that can't be read is set aside, not overwritten.
class JsonFileSessionHistory implements SessionHistory {
  JsonFileSessionHistory(this._locate, {this.maxSessions = 50});

  /// A history in the app's private support folder.
  factory JsonFileSessionHistory.inAppSupport() => JsonFileSessionHistory(
    () async => File(
      '${(await getApplicationSupportDirectory()).path}/fact_check_history.json',
    ),
  );

  static const _version = 1;

  final HistoryFileLocator _locate;
  final int maxSessions;

  List<PastSession>? _sessions;
  Future<void> _lastOperation = Future.value();

  @override
  Future<List<PastSession>> load() =>
      _inTurn(() async => List.unmodifiable(await _current()));

  @override
  Future<void> save(PastSession session) => _inTurn(() async {
    final others = (await _current()).where((kept) => kept.id != session.id);
    final sessions = [session, ...others]
      ..sort((a, b) => b.startedAt.compareTo(a.startedAt));
    await _write(sessions.take(maxSessions).toList());
  });

  @override
  Future<void> delete(String id) => _inTurn(() async {
    await _write((await _current()).where((kept) => kept.id != id).toList());
  });

  @override
  Future<void> clear() => _inTurn(() => _write(const []));

  /// Runs [operation] after the ones before it, whether or not they worked.
  Future<T> _inTurn<T>(Future<T> Function() operation) {
    final result = _lastOperation.then((_) => operation());
    _lastOperation = result.then<void>((_) {}, onError: (Object _) {});
    return result;
  }

  Future<List<PastSession>> _current() async =>
      _sessions ??= await _read(await _locate());

  Future<List<PastSession>> _read(File file) async {
    if (!await file.exists()) return const [];
    try {
      return switch (jsonDecode(await file.readAsString())) {
        {'version': _version, 'sessions': final List<Object?> sessions} => [
          for (final session in sessions) PastSession.fromJson(session),
        ],
        _ => throw const FormatException('Not a history file this app knows.'),
      };
    } on FormatException catch (error) {
      debugPrint('Setting aside an unreadable history file: $error');
      await file.rename('${file.path}.unreadable');
      return const [];
    }
  }

  Future<void> _write(List<PastSession> sessions) async {
    final file = await _locate();
    await file.parent.create(recursive: true);
    final temporary = File('${file.path}.tmp');
    await temporary.writeAsString(
      jsonEncode({
        'version': _version,
        'sessions': [for (final session in sessions) session.toJson()],
      }),
      flush: true,
    );
    await temporary.rename(file.path);
    _sessions = sessions;
  }
}
