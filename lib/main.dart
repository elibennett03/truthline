import 'package:flutter/material.dart';
import 'package:truthline/app/app.dart';
import 'package:truthline/app/app_config.dart';
import 'package:truthline/features/fact_check/data/json_file_session_history.dart';
import 'package:truthline/features/fact_check/data/record_microphone.dart';
import 'package:truthline/features/fact_check/data/websocket_fact_check_repository.dart';

void main() {
  final config = AppConfig.fromEnvironment();
  runApp(
    TruthlineApp(
      repository: WebSocketFactCheckRepository(
        url: config.factCheckUrl,
        linkTextUrl: config.linkTextUrl,
        microphone: RecordMicrophone(),
      ),
      history: JsonFileSessionHistory.inAppSupport(),
    ),
  );
}
