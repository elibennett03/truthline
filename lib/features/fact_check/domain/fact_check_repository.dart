import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// Live fact-checking with the backend: microphone audio goes up, claim
/// updates come back. One session at a time.
abstract interface class FactCheckRepository {
  /// Starts a session: connects to the backend and, if [useMicrophone], gets
  /// microphone access and starts streaming audio. Without the microphone,
  /// the session only checks what's sent with [sendText].
  ///
  /// Completes once listening, with the backend's messages. Throws a
  /// `FactCheckException` if the session can't start. The message stream
  /// ends once the backend has checked everything (after [stop]), and fails
  /// with a `FactCheckException` if the connection breaks.
  Future<Stream<StreamMessage>> start({bool useMicrophone = true});

  /// Gets the text behind a web page or video link. Throws a
  /// `FactCheckException` if it can't be read. No session needs to be running.
  Future<LinkText> readLink(Uri link);

  /// Sends a sentence the user typed, checked like a transcribed one. Does
  /// nothing if no session is running.
  Future<void> sendText(String text);

  /// Stops the microphone. The backend still finishes checking what it has
  /// already heard, then the message stream ends.
  Future<void> stop();

  /// Ends the session straight away, dropping anything still being checked.
  Future<void> cancel();
}
