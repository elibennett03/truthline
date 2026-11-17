import 'package:flutter/material.dart';
import 'package:truthline/app/theme_mode_store.dart';

/// A theme mode store kept in memory. Set [failWith] to make every call throw.
class FakeThemeModeStore implements ThemeModeStore {
  FakeThemeModeStore([this.saved = ThemeMode.system]);

  ThemeMode saved;
  Object? failWith;

  @override
  Future<ThemeMode> load() async {
    if (failWith case final error?) throw error;
    return saved;
  }

  @override
  Future<void> save(ThemeMode mode) async {
    if (failWith case final error?) throw error;
    saved = mode;
  }
}
