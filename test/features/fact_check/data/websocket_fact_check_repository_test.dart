import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:truthline/features/fact_check/data/microphone.dart';
import 'package:truthline/features/fact_check/data/websocket_fact_check_repository.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:web_socket/testing.dart';
import 'package:web_socket/web_socket.dart';
import 'package:web_socket_channel/adapter_web_socket_channel.dart';

class FakeMicrophone implements Microphone {
  FakeMicrophone({this.allowed = true, this.startsWhen});

  final bool allowed;

  /// If set, [start] waits for it, like a slow microphone.
  final Future<void>? startsWhen;

  // Broadcast, like the `record` package's audio stream.
  final audio = StreamController<Uint8List>.broadcast();
  var started = false;
  var stopped = false;

  @override
  Future<bool> hasPermission() async => allowed;

  @override
  Future<Stream<Uint8List>> start() async {
    await startsWhen;
    started = true;
    return audio.stream;
  }

  @override
  Future<void> stop() async {
    stopped = true;
    await audio.close();
  }
}

final serverUrl = Uri.parse('ws://backend.test:8000/ws/fact-check');
final linkTextUrl = Uri.parse('http://backend.test:8000/link-text');

const claimDetectedJson =
    '{"type": "claimDetected", "status": "checking", '
    '"claim": {"id": "c1", "segmentId": "s1", "text": "Mars has two moons."}}';

void main() {
  late FakeMicrophone microphone;
  // The backend's end of the in-memory connection, and what it received.
  late WebSocket server;
  late List<WebSocketEvent> received;
  late List<Uri> connectedTo;

  WebSocketFactCheckRepository repository({
    WebSocketConnector? connect,
    http.Client? httpClient,
  }) {
    final (app, backend) = fakes();
    server = backend;
    received = [];
    server.events.listen(received.add);
    return WebSocketFactCheckRepository(
      url: serverUrl,
      linkTextUrl: linkTextUrl,
      httpClient: httpClient,
      microphone: microphone,
      connect:
          connect ??
          (url) {
            connectedTo.add(url);
            return AdapterWebSocketChannel(app);
          },
    );
  }

  setUp(() {
    microphone = FakeMicrophone();
    connectedTo = [];
  });

  test(
    'connects to its URL and streams the microphone as binary frames',
    () async {
      final repo = repository();

      await repo.start();
      microphone.audio.add(Uint8List.fromList([1, 2, 3]));
      microphone.audio.add(Uint8List.fromList([4, 5]));
      await pumpEventQueue();

      expect(connectedTo, [serverUrl]);
      expect(received.map((e) => (e as BinaryDataReceived).data), [
        [1, 2, 3],
        [4, 5],
      ]);
    },
  );

  test('passes on the backend messages', () async {
    final messages = await repository().start();

    server.sendText(claimDetectedJson);

    final message = await messages.first as ClaimDetectedMessage;
    expect(message.claim.text, 'Mars has two moons.');
  });

  test(
    'skips messages it cannot parse instead of ending the session',
    () async {
      final messages = await repository().start();

      server.sendText('not json');
      server.sendText('{"type": "fromTheFuture"}');
      server.sendText(claimDetectedJson);

      expect(await messages.first, isA<ClaimDetectedMessage>());
    },
  );

  test('a text-only session never touches the microphone', () async {
    // Permission denied, which would stop a session that needs the microphone.
    microphone = FakeMicrophone(allowed: false);
    final repo = repository();

    await repo.start(useMicrophone: false);
    await repo.sendText('Mars has two moons.');
    await repo.stop();
    await pumpEventQueue();

    expect(microphone.started, isFalse);
    expect(microphone.stopped, isFalse);
    expect(
      received.whereType<TextDataReceived>().map((e) => jsonDecode(e.text)),
      [
        {'type': 'text', 'text': 'Mars has two moons.'},
        {'type': 'stop'},
      ],
    );
  });

  test('stop stops the microphone and sends the stop message', () async {
    final repo = repository();
    await repo.start();

    await repo.stop();
    await pumpEventQueue();

    expect(microphone.stopped, isTrue);
    expect((received.single as TextDataReceived).text, '{"type":"stop"}');
  });

  test('the messages end when the backend closes the connection', () async {
    final messages = await repository().start();

    await server.close(1000);

    expect(messages, emitsDone);
  });

  test('a dropped connection is an error, then the messages end', () async {
    final messages = await repository().start();

    await server.close();

    expect(
      messages,
      emitsInOrder([emitsError(isA<FactCheckException>()), emitsDone]),
    );
  });

  test(
    'stops the microphone if the backend ends the session while it starts',
    () async {
      final microphoneReady = Completer<void>();
      microphone = FakeMicrophone(startsWhen: microphoneReady.future);
      final repo = repository();

      final starting = repo.start();
      await pumpEventQueue();
      // Like a backend with a missing API key: a fatal error, then it closes.
      server.sendText(
        '{"type": "error", "message": "The backend couldn\'t start.", "fatal": true}',
      );
      // (The real backend closes with 1011; the fake only allows 1000 here.)
      await server.close(1000);
      await pumpEventQueue();
      microphoneReady.complete();
      final messages = await starting;

      expect(microphone.stopped, isTrue);
      final [error] = await messages.toList();
      expect((error as ErrorMessage).fatal, isTrue);
    },
  );

  test('without microphone access it does not connect', () async {
    microphone = FakeMicrophone(allowed: false);
    final repo = repository();

    await expectLater(
      repo.start(),
      throwsA(
        isA<FactCheckException>().having(
          (e) => e.message,
          'message',
          contains('microphone access'),
        ),
      ),
    );
    expect(connectedTo, isEmpty);
  });

  test('says which server it could not reach', () async {
    final repo = repository(
      connect: (url) => AdapterWebSocketChannel(
        Future<WebSocket>.error(const SocketException('Connection refused')),
      ),
    );

    await expectLater(
      repo.start(),
      throwsA(
        isA<FactCheckException>().having(
          (e) => e.message,
          'message',
          contains('backend.test:8000'),
        ),
      ),
    );
    expect(microphone.started, isFalse);
  });

  test('cancel stops the microphone and closes the connection', () async {
    final repo = repository();
    await repo.start();

    await repo.cancel();
    await pumpEventQueue();

    expect(microphone.stopped, isTrue);
    expect((received.single as CloseReceived).code, 1000);
  });

  test('sendText sends the typed sentence as a text frame', () async {
    final repo = repository();
    await repo.start();

    await repo.sendText('Mars has two moons.');
    await pumpEventQueue();

    expect(jsonDecode((received.single as TextDataReceived).text), {
      'type': 'text',
      'text': 'Mars has two moons.',
    });
  });

  test('the stop message is valid JSON for the backend', () {
    expect(jsonDecode(jsonEncode(const StopMessage().toJson())), {
      'type': 'stop',
    });
  });

  group('readLink', () {
    final link = Uri.parse('https://example.com/a');

    Future<LinkText> readWith(MockClientHandler handler) =>
        repository(httpClient: MockClient(handler)).readLink(link);

    test('posts the link to the backend and parses the answer', () async {
      late http.Request sent;
      final text = await readWith((request) async {
        sent = request;
        return http.Response.bytes(
          utf8.encode('{"title": "Café", "text": "A b.", "totalChars": 4}'),
          200,
        );
      });

      expect(sent.url, linkTextUrl);
      expect(sent.method, 'POST');
      expect(jsonDecode(sent.body), {'url': 'https://example.com/a'});
      expect(text.title, 'Café');
    });

    Matcher failsWith(String message) => throwsA(
      isA<FactCheckException>().having((e) => e.message, 'message', message),
    );

    test('shows the reason the backend gives', () {
      expect(
        readWith(
          (_) async => http.Response('{"detail": "No transcript."}', 502),
        ),
        failsWith('No transcript.'),
      );
    });

    test('calls a refused link invalid', () {
      expect(
        readWith((_) async => http.Response('{"detail": []}', 422)),
        failsWith("That doesn't look like a valid link."),
      );
    });

    test('copes with an answer it does not understand', () {
      expect(
        readWith((_) async => http.Response('<html>', 500)),
        failsWith("Couldn't read that link."),
      );
    });

    test('says which server it could not reach', () {
      expect(
        readWith((_) async => throw http.ClientException('refused')),
        throwsA(
          isA<FactCheckException>().having(
            (e) => e.message,
            'message',
            contains('backend.test:8000'),
          ),
        ),
      );
    });
  });
}
