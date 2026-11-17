import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/app/app_config.dart';

Uri socketFor(String backendUrl) =>
    AppConfig(backendUrl: Uri.parse(backendUrl)).factCheckUrl;

void main() {
  test('defaults to a backend on the Android emulator host', () {
    expect(
      AppConfig.fromEnvironment().factCheckUrl,
      Uri.parse('ws://10.0.2.2:8000/ws/fact-check'),
    );
  });

  test('an http backend gets a ws socket on the same host and port', () {
    expect(
      socketFor('http://192.168.1.20:8000'),
      Uri.parse('ws://192.168.1.20:8000/ws/fact-check'),
    );
  });

  test('an https backend gets a wss socket', () {
    expect(
      socketFor('https://truthline.example.com'),
      Uri.parse('wss://truthline.example.com/ws/fact-check'),
    );
  });

  test('keeps a path the backend is served under', () {
    expect(
      socketFor('http://example.com:8000/truthline/'),
      Uri.parse('ws://example.com:8000/truthline/ws/fact-check'),
    );
  });

  test('the link endpoint is on the same backend', () {
    expect(
      AppConfig(backendUrl: Uri.parse('http://192.168.1.20:8000/')).linkTextUrl,
      Uri.parse('http://192.168.1.20:8000/link-text'),
    );
  });
}
