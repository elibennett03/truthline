import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/claim_filter.dart';
import 'package:truthline/features/fact_check/domain/expected_claim.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/ground_truth_score.dart';
import 'package:truthline/features/fact_check/domain/link_input.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';
import 'package:truthline/features/fact_check/domain/session_source.dart';
import 'package:truthline/features/fact_check/domain/transcript_splitter.dart';
import 'package:truthline/features/fact_check/presentation/demo_script.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';

/// The fact-check screen's state, driven by a [FactCheckRepository].
class FactCheckController extends ChangeNotifier {
  FactCheckController(
    this._repository, {
    this.finishTimeout = const Duration(seconds: 30),
    this.textFinishTimeout = const Duration(minutes: 2),
    this.demoLineGap = const Duration(seconds: 2),
    this._history,
  });

  final FactCheckRepository _repository;

  /// Where finished checks are kept, if anywhere.
  final SessionHistory? _history;

  /// How long to wait for the backend's next message after [stop] before
  /// giving up on the last checks.
  final Duration finishTimeout;

  /// The same for [checkText]. Everything is checked after the text is sent,
  /// and on the free tier's rate limits a long text can leave long gaps.
  final Duration textFinishTimeout;

  /// The pause between the demo script's sentences, as between spoken ones.
  final Duration demoLineGap;

  StreamSubscription<StreamMessage>? _messages;
  Timer? _finishTimer;
  var _waitingAllowed = Duration.zero;
  var _state = ListeningState.idle;
  var _session = const FactCheckSession();
  String? _error;
  String? _notice;
  var _disposed = false;
  var _sendingDemo = false;
  List<ExpectedClaim>? _expectedClaims;
  DateTime? _startedAt;
  String? _linkTitle;
  var _source = SessionSource.unknown;
  final Set<ClaimFilter> _selectedFilters = {};

  ListeningState get state => _state;

  /// The transcript and claim cards of the current (or last) session.
  FactCheckSession get session => _session;

  /// The latest problem to show the user, until dismissed or a new session
  /// starts.
  String? get error => _error;

  /// How the session did against its known answers, or null for a normal
  /// session, whose answers aren't known.
  GroundTruthScore? get groundTruth => switch (_expectedClaims) {
    final expected? => GroundTruthScore.of(expected, _session.claims),
    null => null,
  };

  /// Something to know about the current session, such as that only part of
  /// a page is being checked.
  String? get notice => _notice;

  /// Currently selected verdict filters. Empty means show all claims.
  Set<ClaimFilter> get selectedFilters => Set.unmodifiable(_selectedFilters);

  /// Claims visible under [selectedFilters].
  List<ClaimCheck> get filteredClaims =>
      ClaimFilter.apply(_session.claims, _selectedFilters);

  /// Toggles [filter] on or off.
  void toggleFilter(ClaimFilter filter) {
    if (!_selectedFilters.add(filter)) {
      _selectedFilters.remove(filter);
    }
    _changed();
  }

  /// Clears all active filters so every claim is shown.
  void clearFilters() {
    if (_selectedFilters.isEmpty) return;
    _selectedFilters.clear();
    _changed();
  }

  /// Starts a new session, clearing the last one's transcript and claims.
  Future<void> start() =>
      _start(useMicrophone: true, source: SessionSource.recording);

  Future<void> _start({
    required bool useMicrophone,
    required SessionSource source,
    String? linkTitle,
  }) async {
    if (_state != ListeningState.idle) return;
    _session = const FactCheckSession();
    _startedAt = DateTime.now().toUtc();
    _linkTitle = linkTitle;
    _source = source;
    _expectedClaims = null;
    _error = null;
    _notice = null;
    _selectedFilters.clear();
    _setState(ListeningState.starting);

    final Stream<StreamMessage> messages;
    try {
      messages = await _repository.start(useMicrophone: useMicrophone);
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

  /// Whether a demo script is being sent.
  bool get sendingDemo => _sendingDemo;

  /// Sends a demo script's sentences as if spoken, starting a session first
  /// if needed. A session it starts looks like listening but never opens the
  /// microphone, so the room can't add claims. The user stops it as usual.
  Future<void> sendDemoScript([DemoScript script = basicDemoScript]) async {
    if (_sendingDemo) return;
    if (_state == ListeningState.idle) {
      await _start(useMicrophone: false, source: SessionSource.recording);
    }
    if (_state != ListeningState.listening) return;
    _expectedClaims = script.expectedClaims;
    _sendingDemo = true;
    _changed();
    try {
      for (final line in script.lines) {
        if (_disposed || _state != ListeningState.listening) break;
        await sendText(line);
        await Future<void>.delayed(demoLineGap);
      }
    } finally {
      _sendingDemo = false;
      _changed();
    }
  }

  /// Sends a typed sentence to be checked like a spoken one, while listening.
  Future<void> sendText(String text) async {
    final trimmed = text.trim();
    if (_state != ListeningState.listening || trimmed.isEmpty) return;
    await _repository.sendText(trimmed);
  }

  /// Checks typed or pasted text in a new session, without the microphone.
  /// The session ends by itself once everything in it is checked.
  Future<void> checkText(String text) =>
      _checkText(text, source: SessionSource.text);

  Future<void> _checkText(
    String text, {
    required SessionSource source,
    String? linkTitle,
  }) async {
    if (_state != ListeningState.idle) return;
    final sentences = splitTranscript(text);
    if (sentences.isEmpty) return;
    await _start(useMicrophone: false, source: source, linkTitle: linkTitle);
    if (_state != ListeningState.listening) return;
    for (final sentence in sentences) {
      await _repository.sendText(sentence);
    }
    await _finish(textFinishTimeout);
  }

  /// Checks the text of a web page or video, like [checkText]. Long ones are
  /// only checked from the start, and [notice] says so.
  Future<void> checkLink(Uri link) async {
    if (_state != ListeningState.idle) return;
    _session = const FactCheckSession();
    _error = null;
    _notice = null;
    _setState(ListeningState.starting);

    final LinkText linkText;
    try {
      linkText = await _repository.readLink(link);
    } on FactCheckException catch (error) {
      _error = error.message;
      _setState(ListeningState.idle);
      return;
    }
    if (_disposed) return;

    _state = ListeningState.idle;
    await _checkText(
      linkText.text,
      source: isVideoLink(link) ? SessionSource.video : SessionSource.webPage,
      linkTitle: linkText.title,
    );
    if (linkText.isPartial && _state != ListeningState.idle) {
      _notice =
          'Checking the start of "${linkText.title}" '
          '(${linkText.text.length} of ${linkText.totalChars} characters).';
      _changed();
    }
  }

  /// Stops listening. Claims already heard still get their verdicts.
  Future<void> stop() async {
    if (_state != ListeningState.listening) return;
    await _finish(finishTimeout);
  }

  Future<void> _finish(Duration waitingAllowed) async {
    _waitingAllowed = waitingAllowed;
    _setState(ListeningState.finishing);
    _restartFinishTimer();
    await _repository.stop();
  }

  /// Gives up if the backend stays silent for too long.
  void _restartFinishTimer() {
    _finishTimer?.cancel();
    _finishTimer = Timer(_waitingAllowed, () {
      _error =
          'The server took too long to finish its checks, '
          'so Truthline stopped waiting.';
      unawaited(cancel());
    });
  }

  /// Stops waiting for the last checks after [stop]. Verdicts already shown
  /// stay on screen.
  Future<void> cancel() async {
    if (_state != ListeningState.finishing) return;
    _finishTimer?.cancel();
    _finishTimer = null;
    unawaited(_messages?.cancel());
    _messages = null;
    _saveSession();
    _setState(ListeningState.idle);
    await _repository.cancel();
  }

  /// The history id of the session still running, if there is one. It changes
  /// with every verdict, so the history shouldn't edit it until it ends.
  String? get activeSessionId => _state == ListeningState.idle
      ? null
      : _startedAt?.microsecondsSinceEpoch.toString();

  /// Whether there's a finished session on screen to clear.
  bool get canStartNewConversation =>
      _state == ListeningState.idle && !_session.isEmpty;

  /// Clears the screen for a new conversation. The last session stays in the
  /// history. Does nothing during a session, so no checks are dropped.
  void newConversation() {
    if (!canStartNewConversation) return;
    _session = const FactCheckSession();
    _startedAt = null;
    _linkTitle = null;
    _expectedClaims = null;
    _error = null;
    _notice = null;
    _selectedFilters.clear();
    _changed();
  }

  void dismissError() {
    _error = null;
    _changed();
  }

  void _onMessage(StreamMessage message) {
    _session = _session.apply(message);
    if (_state == ListeningState.finishing) _restartFinishTimer();
    if (message is ErrorMessage) _error = message.message;
    if (message is ClaimVerifiedMessage) _saveSession();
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
    _saveSession();
    _setState(ListeningState.idle);
  }

  /// Saves the session as it stands. It's saved after each verdict as well as
  /// at the end, so closing the app mid-session loses little.
  void _saveSession() {
    final history = _history;
    final startedAt = _startedAt;
    if (history == null || startedAt == null || _session.isEmpty) return;
    unawaited(
      history
          .save(
            PastSession.of(
              _session,
              startedAt: startedAt,
              title: _linkTitle,
              source: _source,
            ),
          )
          .catchError((Object error) {
            // Never worth interrupting a fact check for.
            debugPrint("Couldn't save this session to the history: $error");
          }),
    );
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
    if (_state != ListeningState.idle) _saveSession();
    unawaited(_messages?.cancel());
    if (_state != ListeningState.idle) unawaited(_repository.cancel());
    super.dispose();
  }
}
