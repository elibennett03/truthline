import 'dart:typed_data';

/// The device microphone, as raw audio in the format the backend expects:
/// 16 kHz, mono, 16-bit little-endian PCM (AGENTS.md section 2.1).
abstract interface class Microphone {
  /// Whether the app may record, asking the user first if it hasn't yet.
  Future<bool> hasPermission();

  /// Starts recording and returns the audio as it comes, in pieces.
  Future<Stream<Uint8List>> start();

  /// Stops recording, which ends the stream from [start].
  Future<void> stop();
}
