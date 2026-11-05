/// Settings that differ between environments, set at build time with
/// `--dart-define`. The one place for them (AGENTS.md section 5).
class AppConfig {
  const AppConfig({required this.backendUrl});

  /// Reads `--dart-define=BACKEND_URL=http://<host>:<port>`.
  ///
  /// Without it the app talks to a backend on the computer running the
  /// Android emulator, which the emulator calls 10.0.2.2.
  factory AppConfig.fromEnvironment() => AppConfig(
    backendUrl: Uri.parse(
      const String.fromEnvironment(
        'BACKEND_URL',
        defaultValue: defaultBackendUrl,
      ),
    ),
  );

  static const defaultBackendUrl = 'http://10.0.2.2:8000';

  /// The backend's base URL, such as `http://192.168.1.20:8000`.
  final Uri backendUrl;

  /// The endpoint on [backendUrl] that turns a link into text to check.
  Uri get linkTextUrl {
    final path = backendUrl.path.endsWith('/')
        ? backendUrl.path.substring(0, backendUrl.path.length - 1)
        : backendUrl.path;
    return backendUrl.replace(path: '$path/link-text');
  }

  /// The fact-checking WebSocket on [backendUrl]: `ws://` for an `http://`
  /// backend and `wss://` for an `https://` one.
  Uri get factCheckUrl {
    final secure = backendUrl.scheme == 'https' || backendUrl.scheme == 'wss';
    final path = backendUrl.path.endsWith('/')
        ? backendUrl.path.substring(0, backendUrl.path.length - 1)
        : backendUrl.path;
    return backendUrl.replace(
      scheme: secure ? 'wss' : 'ws',
      path: '$path/ws/fact-check',
    );
  }
}
