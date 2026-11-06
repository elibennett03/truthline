import 'package:flutter/material.dart';
import 'package:truthline/app/app_theme.dart';
import 'package:truthline/app/theme_mode_button.dart';
import 'package:truthline/app/theme_mode_controller.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_screen.dart';

/// The Truthline app. The history screens open with plain `Navigator` calls, so
/// there's no routing package (AGENTS.md 2.1).
class TruthlineApp extends StatelessWidget {
  const TruthlineApp({
    super.key,
    required this.repository,
    required this.history,
    required this.themeMode,
  });

  final FactCheckRepository repository;
  final SessionHistory history;
  final ThemeModeController themeMode;

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: themeMode,
      builder: (context, _) => MaterialApp(
        title: 'Truthline',
        theme: AppTheme.light(),
        darkTheme: AppTheme.dark(),
        themeMode: themeMode.mode,
        home: FactCheckScreen(
          repository: repository,
          history: history,
          extraActions: [ThemeModeButton(controller: themeMode)],
        ),
      ),
    );
  }
}
