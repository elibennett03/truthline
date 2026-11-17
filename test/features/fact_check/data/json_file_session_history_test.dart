import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/data/json_file_session_history.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';

import '../fake_fact_check_repository.dart';

PastSession session(int hour, {String title = 'Session'}) => PastSession.of(
  const FactCheckSession()
      .apply(detected('c1', 'Mars has two moons.'))
      .apply(verified('c1', Verdict.true_, confidence: 75)),
  startedAt: DateTime.utc(2026, 11, 5, hour),
  title: title,
);

void main() {
  late Directory folder;
  late File file;

  JsonFileSessionHistory open({int maxSessions = 50}) =>
      JsonFileSessionHistory((() async => file), maxSessions: maxSessions);

  setUp(() async {
    folder = await Directory.systemTemp.createTemp('history_test');
    file = File('${folder.path}/nested/history.json');
  });

  tearDown(() => folder.delete(recursive: true));

  test('starts empty when there is no file', () async {
    expect(await open().load(), isEmpty);
  });

  test('sessions are still there after reopening, with their cards', () async {
    await open().save(session(10));

    final [kept] = await open().load();

    expect(kept.claims.single.result?.confidence, 75);
    expect(kept.startedAt, DateTime.utc(2026, 11, 5, 10));
  });

  test('saving the same session again replaces it', () async {
    final history = open();
    await history.save(session(10, title: 'First'));
    await history.save(session(10, title: 'Later'));

    final [kept] = await open().load();

    expect(kept.title, 'Later');
  });

  test('keeps the newest first, whatever order they are saved in', () async {
    final history = open();
    await history.save(session(11));
    await history.save(session(12));
    await history.save(session(10));

    final hours = (await history.load()).map((s) => s.startedAt.hour);

    expect(hours, [12, 11, 10]);
  });

  test('keeps only the newest sessions over the limit', () async {
    final history = open(maxSessions: 2);
    for (final hour in [10, 11, 12]) {
      await history.save(session(hour));
    }

    final hours = (await open().load()).map((s) => s.startedAt.hour);

    expect(hours, [12, 11]);
  });

  test('saves that overlap all land', () async {
    final history = open();

    await Future.wait([
      for (var hour = 0; hour < 10; hour++) history.save(session(hour)),
    ]);

    expect(await open().load(), hasLength(10));
  });

  test('a failed operation does not block later ones', () async {
    await file.parent.create(recursive: true);
    await Directory('${file.path}.tmp').create();
    final history = open();
    await expectLater(history.save(session(10)), throwsA(anything));

    await Directory('${file.path}.tmp').delete();
    await history.save(session(11));

    expect(await open().load(), hasLength(1));
  });

  test('delete removes one session, and it stays gone', () async {
    final history = open();
    await history.save(session(10));
    await history.save(session(11));
    final newest = (await history.load()).first;

    await history.delete(newest.id);

    expect((await open().load()).single.startedAt.hour, 10);
  });

  test('clear removes every session, and they stay gone', () async {
    final history = open();
    await history.save(session(10));

    await history.clear();

    expect(await history.load(), isEmpty);
    expect(await open().load(), isEmpty);
  });

  for (final (what, contents) in [
    ('not JSON', 'not json {'),
    ('another format', '{"version": 2, "sessions": []}'),
    ('a bad session', '{"version": 1, "sessions": [{"id": "x"}]}'),
  ]) {
    test('sets aside a file with $what and carries on', () async {
      await file.parent.create(recursive: true);
      await file.writeAsString(contents);

      final history = open();
      expect(await history.load(), isEmpty);
      await history.save(session(10));

      expect(await File('${file.path}.unreadable').readAsString(), contents);
      expect(await open().load(), hasLength(1));
    });
  }
}
