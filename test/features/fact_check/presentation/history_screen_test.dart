import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/presentation/history_screen.dart';

import '../fake_fact_check_repository.dart';
import '../fake_session_history.dart';

const source = Source(
  url: 'https://example.com/moons',
  title: 'About moons',
  snippet: 'Two moons.',
);

PastSession past(String title, int hour) => PastSession.of(
  const FactCheckSession()
      .apply(transcript('Well, Mars has two moons.'))
      .apply(detected('c1', 'Mars has two moons.'))
      .apply(detected('c2', 'Venus has a moon.'))
      .apply(
        verified('c1', Verdict.true_, confidence: 91, sources: const [source]),
      ),
  startedAt: DateTime.utc(2026, 11, 5, hour),
  title: title,
);

void main() {
  late FakeSessionHistory history;
  late List<Uri> opened;

  Future<void> show(WidgetTester tester, List<PastSession> sessions) async {
    history = FakeSessionHistory(sessions);
    opened = [];
    await tester.pumpWidget(
      MaterialApp(
        home: HistoryScreen(
          history: history,
          openLink: (url) async => opened.add(url),
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  testWidgets('says so when there is nothing yet', (tester) async {
    await show(tester, []);

    expect(find.textContaining('will appear here'), findsOneWidget);
    expect(find.byTooltip('Clear all'), findsNothing);
  });

  testWidgets('lists sessions with their claim and verdict counts', (
    tester,
  ) async {
    await show(tester, [past('Newest', 12), past('Older', 10)]);

    expect(find.text('Newest'), findsOneWidget);
    expect(find.text('Older'), findsOneWidget);
    expect(find.textContaining('2 claims'), findsNWidgets(2));
    expect(find.textContaining('1 True'), findsNWidgets(2));
  });

  testWidgets('deletes one session', (tester) async {
    await show(tester, [past('Newest', 12), past('Older', 10)]);

    await tester.tap(find.byTooltip('Delete').first);
    await tester.pumpAndSettle();

    expect(find.text('Newest'), findsNothing);
    expect(find.text('Older'), findsOneWidget);
    expect(history.sessions.single.title, 'Older');
  });

  testWidgets('clear all asks first', (tester) async {
    await show(tester, [past('Newest', 12)]);

    await tester.tap(find.byTooltip('Clear all'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Keep them'));
    await tester.pumpAndSettle();
    expect(history.sessions, hasLength(1));

    await tester.tap(find.byTooltip('Clear all'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(TextButton, 'Clear all'));
    await tester.pumpAndSettle();

    expect(history.sessions, isEmpty);
    expect(find.textContaining('will appear here'), findsOneWidget);
  });

  testWidgets('says so when the history cannot be read', (tester) async {
    history = FakeSessionHistory()..failWith = StateError('broken');
    await tester.pumpWidget(
      MaterialApp(
        home: HistoryScreen(history: history, openLink: (_) async {}),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining("Couldn't open"), findsOneWidget);
  });

  group('a past session', () {
    Future<void> open(WidgetTester tester) async {
      await show(tester, [past('Newest', 12)]);
      await tester.tap(find.text('Newest'));
      await tester.pumpAndSettle();
    }

    testWidgets('shows its cards and transcript', (tester) async {
      await open(tester);

      expect(find.text('Mars has two moons.'), findsOneWidget);
      expect(find.text('True · 91% confident'), findsOneWidget);
      expect(find.text('Well, Mars has two moons.'), findsOneWidget);
    });

    testWidgets('marks a check that never finished, with no spinner', (
      tester,
    ) async {
      await open(tester);

      expect(find.text('Not finished'), findsOneWidget);
      expect(find.byType(CircularProgressIndicator), findsNothing);
    });

    testWidgets('can open its sources', (tester) async {
      await open(tester);

      await tester.tap(find.text('About moons'));

      expect(opened, [Uri.parse(source.url)]);
    });
  });
}
