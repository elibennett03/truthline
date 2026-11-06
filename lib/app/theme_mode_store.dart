import 'dart:io';

import 'package:flutter/material.dart';
import 'package:path_provider/path_provider.dart';

/// Remembers which theme mode the person picked.
abstract interface class ThemeModeStore {
  Future<ThemeMode> load();

  Future<void> save(ThemeMode mode);
}

/// Keeps the theme mode in a one-word file in the app's support folder.
class FileThemeModeStore implements ThemeModeStore {
  FileThemeModeStore(this._locate);

  /// A store in the app's private support folder.
  factory FileThemeModeStore.inAppSupport() => FileThemeModeStore(
    () async =>
        File('${(await getApplicationSupportDirectory()).path}/theme_mode.txt'),
  );

  final Future<File> Function() _locate;

  /// The saved mode, or [ThemeMode.system] if there's none or it's unreadable.
  @override
  Future<ThemeMode> load() async {
    try {
      final file = await _locate();
      if (!await file.exists()) return ThemeMode.system;
      final name = (await file.readAsString()).trim();
      return ThemeMode.values.asNameMap()[name] ?? ThemeMode.system;
    } on FileSystemException {
      return ThemeMode.system;
    }
  }

  @override
  Future<void> save(ThemeMode mode) async {
    final file = await _locate();
    await file.writeAsString(mode.name, flush: true);
  }
}
