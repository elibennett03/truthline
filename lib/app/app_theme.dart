import 'package:flutter/material.dart';

/// The app's light and dark themes. The theme mode setting picks one, or
/// follows the phone (see `ThemeModeController`).
abstract final class AppTheme {
  static const _seed = Color(0xFF3657C8);

  static ThemeData light() =>
      ThemeData(colorScheme: ColorScheme.fromSeed(seedColor: _seed));

  /// The dark theme uses the near-black blue palette from the launch video:
  /// the same seed as [light], with these surfaces and text colours.
  static ThemeData dark() => ThemeData(
    colorScheme:
        ColorScheme.fromSeed(
          seedColor: _seed,
          brightness: Brightness.dark,
        ).copyWith(
          surface: const Color(0xFF121318),
          onSurface: const Color(0xFFE3E2E9),
          onSurfaceVariant: const Color(0xFFC6C5D0),
          primary: const Color(0xFFB5C4FF),
          surfaceContainerLow: const Color(0xFF1B1B21),
          surfaceContainer: const Color(0xFF1F1F25),
          surfaceContainerHigh: const Color(0xFF25262D),
          surfaceContainerHighest: const Color(0xFF25262D),
          outline: const Color(0xFF90909A),
          outlineVariant: const Color(0xFF46464F),
        ),
    scaffoldBackgroundColor: const Color(0xFF121318),
  );
}
