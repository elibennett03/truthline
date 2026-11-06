import 'package:flutter/material.dart';
import 'package:truthline/app/theme_mode_store.dart';

/// The theme mode the app shows: follow the phone, or always light or dark.
/// The choice is saved, and restored by [load].
class ThemeModeController extends ChangeNotifier {
  ThemeModeController(this._store);

  final ThemeModeStore _store;
  ThemeMode _mode = ThemeMode.system;

  ThemeMode get mode => _mode;

  /// Restores the saved mode. A failed read leaves the phone's setting.
  Future<void> load() async {
    try {
      _mode = await _store.load();
    } on Object {
      _mode = ThemeMode.system;
    }
    notifyListeners();
  }

  /// Switches to [mode] now and saves it. A failed save only means the choice
  /// is forgotten on the next launch.
  Future<void> select(ThemeMode mode) async {
    if (mode == _mode) return;
    _mode = mode;
    notifyListeners();
    try {
      await _store.save(mode);
    } on Object catch (error) {
      debugPrint('Could not save the theme mode: $error');
    }
  }
}
