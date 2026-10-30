import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';

/// The fact-check screen's state, driven by a [FactCheckRepository].
class FactCheckController extends ChangeNotifier {
  FactCheckController(
    this._repository, {
    this.finishTimeout = const Duration(seconds: 30),
  });

  final FactCheckRepository _repository;

  /// How long to wait for the backend's last checks after [stop] before
  /// giving up on them.
  final Duration finishTimeout;

  StreamSubscription<StreamMessage>? _messages;
  Timer? _finishTimer;
  var _state = ListeningState.idle;
  var _session = const FactCheckSession();
  String? _error;
  var _disposed = false;

  ListeningState get state => _state;

  /// The transcript and claim cards of the current (or last) session.
  FactCheckSession get session => _session;

  /// The latest problem to show the user, until dismissed or a new session
  /// starts.
  String? get error => _error;

  /// Starts a new session, clearing the last one's transcript and claims.
  Future<void> start() async {
    if (_state != ListeningState.idle) return;
    _session = const FactCheckSession();
    _error = null;
    _setState(ListeningState.starting);

    final Stream<StreamMessage> messages;
    try {
      messages = await _repository.start();
    } on FactCheckException catch (error) {
      _error = error.message;
      _setState(ListeningState.idle);
      return;
    }
    if (_disposed) {
      unawaited(_repository.cancel());
      return;
    }
    _messages = messages.listen(_onMessage, onError: _onError, onDone: _onDone);
    _setState(ListeningState.listening);
  }

  /// Stops listening. Claims already heard still get their verdicts.
  Future<void> stop() async {
    if (_state != ListeningState.listening) return;
    _setState(ListeningState.finishing);
    _finishTimer = Timer(finishTimeout, () {
      _error =
          'The server took too long to finish its checks, '
          'so Truthline stopped waiting.';
      unawaited(cancel());
    });
    await _repository.stop();
  }

  /// Stops waiting for the last checks after [stop]. Verdicts already shown
  /// stay on screen.
  Future<void> cancel() async {
    if (_state != ListeningState.finishing) return;
    _finishTimer?.cancel();
    _finishTimer = null;
    unawaited(_messages?.cancel());
    _messages = null;
    _setState(ListeningState.idle);
    await _repository.cancel();
  }

  void dismissError() {
    _error = null;
    _changed();
  }

  void _onMessage(StreamMessage message) {
    _session = _session.apply(message);
    if (message is ErrorMessage) _error = message.message;
    _changed();
  }

  void _onError(Object error) {
    _error = error is FactCheckException
        ? error.message
        : 'Something went wrong with the fact checking.';
    _changed();
  }

  void _onDone() {
    _finishTimer?.cancel();
    _finishTimer = null;
    _messages = null;
    _setState(ListeningState.idle);
  }

  void _setState(ListeningState state) {
    _state = state;
    _changed();
  }

  void _changed() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _finishTimer?.cancel();
    unawaited(_messages?.cancel());
    if (_state != ListeningState.idle) unawaited(_repository.cancel());
    super.dispose();
  }
}
