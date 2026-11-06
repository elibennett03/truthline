import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/app/theme_mode_controller.dart';

import 'fake_theme_mode_store.dart';

void main() {
  test('starts by following the phone', () {
    expect(ThemeModeController(FakeThemeModeStore()).mode, ThemeMode.system);
  });

  test('load restores the saved mode', () async {
    final controller = ThemeModeController(FakeThemeModeStore(ThemeMode.dark));
    await controller.load();
    expect(controller.mode, ThemeMode.dark);
  });

  test('load falls back to the phone when the store fails', () async {
    final controller = ThemeModeController(
      FakeThemeModeStore(ThemeMode.dark)..failWith = StateError('no disk'),
    );
    await controller.load();
    expect(controller.mode, ThemeMode.system);
  });

  test('select switches at once, saves and notifies', () async {
    final store = FakeThemeModeStore();
    final controller = ThemeModeController(store);
    var notified = 0;
    controller.addListener(() => notified++);

    await controller.select(ThemeMode.dark);

    expect(controller.mode, ThemeMode.dark);
    expect(store.saved, ThemeMode.dark);
    expect(notified, 1);
  });

  test('select keeps the new mode when saving fails', () async {
    final controller = ThemeModeController(
      FakeThemeModeStore()..failWith = StateError('no disk'),
    );
    await controller.select(ThemeMode.light);
    expect(controller.mode, ThemeMode.light);
  });
}
