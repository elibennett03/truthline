import 'package:flutter/material.dart';
import 'package:truthline/app/app.dart';
import 'package:truthline/app/app_config.dart';
import 'package:truthline/app/theme_mode_controller.dart';
import 'package:truthline/app/theme_mode_store.dart';
import 'package:truthline/features/fact_check/data/json_file_session_history.dart';
import 'package:truthline/features/fact_check/data/record_microphone.dart';
import 'package:truthline/features/fact_check/data/websocket_fact_check_repository.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final config = AppConfig.fromEnvironment();
  final themeMode = ThemeModeController(FileThemeModeStore.inAppSupport())
    ..load();
  runApp(
    TruthlineApp(
      repository: WebSocketFactCheckRepository(
        url: config.factCheckUrl,
        linkTextUrl: config.linkTextUrl,
        microphone: RecordMicrophone(),
      ),
      history: JsonFileSessionHistory.inAppSupport(),
      themeMode: themeMode,
    ),
  );
}
