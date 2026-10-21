import 'package:flutter/material.dart';
import 'package:truthline/app/app_theme.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_screen.dart';

/// The Truthline app: one screen for the MVP, so no routing (AGENTS.md 2.1).
class TruthlineApp extends StatelessWidget {
  const TruthlineApp({super.key, required this.repository});

  final FactCheckRepository repository;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Truthline',
      theme: AppTheme.light(),
      darkTheme: AppTheme.dark(),
      home: FactCheckScreen(repository: repository),
    );
  }
}
