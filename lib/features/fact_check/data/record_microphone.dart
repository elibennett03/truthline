import 'dart:typed_data';

import 'package:record/record.dart';
import 'package:truthline/features/fact_check/data/microphone.dart';

/// The microphone, through the `record` package's audio streaming.
class RecordMicrophone implements Microphone {
  RecordMicrophone([AudioRecorder? recorder])
    : _recorder = recorder ?? AudioRecorder();

  /// Raw PCM in the backend's format (see `pipeline/pause_chunker.py`).
  static const config = RecordConfig(
    encoder: AudioEncoder.pcm16bits,
    sampleRate: 16000,
    numChannels: 1,
  );

  final AudioRecorder _recorder;

  @override
  Future<bool> hasPermission() => _recorder.hasPermission();

  @override
  Future<Stream<Uint8List>> start() => _recorder.startStream(config);

  @override
  Future<void> stop() async {
    await _recorder.stop();
  }
}
