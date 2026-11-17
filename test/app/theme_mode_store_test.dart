import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/app/theme_mode_store.dart';

void main() {
  late Directory dir;
  late FileThemeModeStore store;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('theme_mode_store_test');
    store = FileThemeModeStore(() async => File('${dir.path}/theme_mode.txt'));
  });

  tearDown(() => dir.deleteSync(recursive: true));

  test('follows the phone when nothing was saved', () async {
    expect(await store.load(), ThemeMode.system);
  });

  test('round-trips each mode', () async {
    for (final mode in ThemeMode.values) {
      await store.save(mode);
      expect(await store.load(), mode);
    }
  });

  test('ignores a file it does not understand', () async {
    File('${dir.path}/theme_mode.txt').writeAsStringSync('sepia');
    expect(await store.load(), ThemeMode.system);
  });
}
