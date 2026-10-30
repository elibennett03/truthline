import 'package:flutter/material.dart';

/// The app's light and dark themes. The phone's setting picks one.
abstract final class AppTheme {
  static ThemeData light() => _theme(Brightness.light);

  static ThemeData dark() => _theme(Brightness.dark);

  static ThemeData _theme(Brightness brightness) => ThemeData(
    colorScheme: ColorScheme.fromSeed(
      seedColor: const Color(0xFF3657C8),
      brightness: brightness,
    ),
  );
}
