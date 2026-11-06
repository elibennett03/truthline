import 'package:flutter/material.dart';
import 'package:truthline/app/theme_mode_controller.dart';

/// An app bar button that opens a menu to pick match phone, light or dark.
class ThemeModeButton extends StatelessWidget {
  const ThemeModeButton({super.key, required this.controller});

  final ThemeModeController controller;

  static const _labels = {
    ThemeMode.system: 'Match phone',
    ThemeMode.light: 'Light',
    ThemeMode.dark: 'Dark',
  };

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) => PopupMenuButton<ThemeMode>(
        tooltip: 'Theme',
        icon: Icon(switch (controller.mode) {
          ThemeMode.system => Icons.brightness_auto,
          ThemeMode.light => Icons.light_mode,
          ThemeMode.dark => Icons.dark_mode,
        }),
        initialValue: controller.mode,
        onSelected: controller.select,
        itemBuilder: (context) => [
          for (final entry in _labels.entries)
            CheckedPopupMenuItem(
              value: entry.key,
              checked: entry.key == controller.mode,
              child: Text(entry.value),
            ),
        ],
      ),
    );
  }
}
