import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:truthline/features/fact_check/data/microphone.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';
import 'package:web_socket_channel/status.dart' as status;
import 'package:web_socket_channel/web_socket_channel.dart';

/// Opens a WebSocket. Tests swap in an in-memory one.
typedef WebSocketConnector = WebSocketChannel Function(Uri url);

/// Fact-checks over the backend's `/ws/fact-check` WebSocket.
///
/// The microphone's audio goes up as binary frames and the stop message as a
/// text frame, and every backend message comes back as a JSON text frame
/// (the protocol is in `backend/src/truthline_backend/api/fact_check_socket.py`).
class WebSocketFactCheckRepository implements FactCheckRepository {
  WebSocketFactCheckRepository({
    required this.url,
    required this.linkTextUrl,
    required this._microphone,
    this._connect = WebSocketChannel.connect,
    http.Client? httpClient,
  }) : _http = httpClient ?? http.Client();

  /// The fact-checking WebSocket's URL.
  final Uri url;

  /// The backend's endpoint that turns a link into text.
  final Uri linkTextUrl;
  final http.Client _http;
  final Microphone _microphone;
  final WebSocketConnector _connect;

  WebSocketChannel? _channel;
  StreamSubscription<Uint8List>? _audio;

  @override
  Future<Stream<StreamMessage>> start({bool useMicrophone = true}) async {
    if (_channel != null) {
      throw StateError('A fact-checking session is already running.');
    }
    if (useMicrophone && !await _microphone.hasPermission()) {
      throw const FactCheckException(
        'Truthline needs microphone access to listen. '
        "You can allow it in your phone's settings.",
      );
    }

    final channel = _connect(url);
    try {
      await channel.ready;
    } on Object catch (error) {
      debugPrint('Fact-check connection to $url failed: $error');
      throw FactCheckException(
        "Couldn't reach the Truthline server at ${url.host}:${url.port}. "
        'Is the backend running?',
      );
    }
    _channel = channel;

    final messages = StreamController<StreamMessage>();
    channel.stream.listen(
      (frame) => _receive(frame, messages),
      onError: (Object error) {
        debugPrint('Fact-check connection error: $error');
        messages.addError(
          const FactCheckException(
            'The connection to the Truthline server broke.',
          ),
        );
      },
      onDone: () async {
        // A cancelled session has already been cleaned up.
        if (identical(_channel, channel)) {
          if (_brokeOff(channel.closeCode)) {
            messages.addError(
              const FactCheckException(
                'The connection to the Truthline server dropped.',
              ),
            );
          }
          _channel = null;
          await _stopAudio();
        }
        await messages.close();
      },
    );

    if (!useMicrophone) return messages.stream;

    final Stream<Uint8List> audio;
    try {
      audio = await _microphone.start();
    } on Object catch (error) {
      debugPrint("Couldn't start the microphone: $error");
      await cancel();
      throw const FactCheckException("Couldn't start the microphone.");
    }
    if (!identical(_channel, channel)) {
      // The backend ended the session (say, with a fatal error) while the
      // microphone was starting, so nothing will stop it later.
      await _microphone.stop();
      return messages.stream;
    }
    _audio = audio.listen(
      channel.sink.add,
      onError: (Object error) {
        debugPrint('Microphone error: $error');
        messages.addError(
          const FactCheckException('The microphone stopped working.'),
        );
      },
    );
    return messages.stream;
  }

  @override
  Future<LinkText> readLink(Uri link) async {
    final http.Response response;
    try {
      response = await _http
          .post(
            linkTextUrl,
            headers: const {'Content-Type': 'application/json'},
            body: jsonEncode({'url': link.toString()}),
          )
          // A little longer than the backend gives the service reading links.
          .timeout(const Duration(seconds: 35));
    } on Object catch (error) {
      debugPrint('Reading $link failed: $error');
      throw FactCheckException(
        "Couldn't reach the Truthline server at "
        '${linkTextUrl.host}:${linkTextUrl.port}. Is the backend running?',
      );
    }
    try {
      final body = jsonDecode(utf8.decode(response.bodyBytes));
      if (response.statusCode == 200) return LinkText.fromJson(body);
      if (response.statusCode == 422) {
        throw const FactCheckException("That doesn't look like a valid link.");
      }
      if (body case {'detail': final String detail}) {
        throw FactCheckException(detail);
      }
    } on FormatException catch (error) {
      debugPrint('Unexpected answer reading $link: $error');
    }
    throw const FactCheckException("Couldn't read that link.");
  }

  @override
  Future<void> sendText(String text) async {
    _channel?.sink.add(jsonEncode(TextMessage(text).toJson()));
  }

  @override
  Future<void> stop() async {
    await _stopAudio();
    _channel?.sink.add(jsonEncode(const StopMessage().toJson()));
  }

  @override
  Future<void> cancel() async {
    final channel = _channel;
    _channel = null;
    await _stopAudio();
    await channel?.sink.close(status.normalClosure);
  }

  void _receive(Object? frame, StreamController<StreamMessage> messages) {
    // The backend only sends text frames.
    if (frame is! String) return;
    try {
      messages.add(StreamMessage.fromJson(jsonDecode(frame)));
    } on FormatException catch (error) {
      // From a newer backend, say. Skip it rather than end the session.
      debugPrint('Ignored a message from the backend: $error');
    }
  }

  Future<void> _stopAudio() async {
    final audio = _audio;
    _audio = null;
    if (audio != null) {
      await audio.cancel();
      await _microphone.stop();
    }
  }
}

/// Whether a close code means the connection broke, rather than the backend
/// closing it on purpose (1000 when done, 1011 after a fatal error message).
bool _brokeOff(int? code) =>
    code == null ||
    code == status.noStatusReceived ||
    code == status.abnormalClosure;
