import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/domain/past_session.dart';
import 'package:truthline/features/fact_check/domain/session_source.dart';
import 'package:truthline/features/fact_check/presentation/history_screen.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/past_session_card.dart';

import '../fake_fact_check_repository.dart';
import '../fake_session_history.dart';

const source = Source(
  url: 'https://example.com/moons',
  title: 'About moons',
  snippet: 'Two moons.',
  quality: 0.66,
);

PastSession past(
  String title,
  int hour, {
  SessionSource from = SessionSource.text,
}) => PastSession.of(
  const FactCheckSession()
      .apply(transcript('Well, Mars has two moons.'))
      .apply(detected('c1', 'Mars has two moons.'))
      .apply(detected('c2', 'Venus has a moon.'))
      .apply(
        verified('c1', Verdict.true_, confidence: 91, sources: const [source]),
      ),
  startedAt: DateTime.utc(2026, 11, 5, hour),
  title: title,
  source: from,
);

void main() {
  late FakeSessionHistory history;
  late List<Uri> opened;

  Future<void> show(
    WidgetTester tester,
    List<PastSession> sessions, {
    String? activeSessionId,
  }) async {
    history = FakeSessionHistory(sessions);
    opened = [];
    await tester.pumpWidget(
      MaterialApp(
        home: HistoryScreen(
          history: history,
          openLink: (url) async => opened.add(url),
          activeSessionId: activeSessionId,
        ),
      ),
    );
    await tester.pumpAndSettle();
  }

  Future<void> expand(WidgetTester tester, String title) async {
    await tester.tap(find.text(title));
    await tester.pumpAndSettle();
  }

  testWidgets('says so when there is nothing yet', (tester) async {
    await show(tester, []);

    expect(find.textContaining('will appear here'), findsOneWidget);
    expect(find.byTooltip('Clear all'), findsNothing);
  });

  testWidgets('shows one closed card per conversation, with its source and '
      'verdicts', (tester) async {
    await show(tester, [
      past('Newest', 12, from: SessionSource.video),
      past('Older', 10, from: SessionSource.recording),
    ]);

    expect(find.byType(PastSessionCard), findsNWidgets(2));
    expect(find.textContaining('YouTube video ·'), findsOneWidget);
    expect(find.textContaining('Recording ·'), findsOneWidget);
    expect(find.text('1 True'), findsNWidgets(2));
    expect(find.text('1 not finished'), findsNWidgets(2));
    expect(find.byType(ClaimCardView), findsNothing);
  });

  testWidgets('tapping a card opens its claims, and tapping again closes it', (
    tester,
  ) async {
    await show(tester, [past('Newest', 12), past('Older', 10)]);

    await expand(tester, 'Newest');
    expect(find.byType(ClaimCardView), findsNWidgets(2));
    expect(find.text('Mars has two moons.'), findsOneWidget);
    expect(find.text('True · 91% confident'), findsOneWidget);

    await expand(tester, 'Newest');
    expect(find.byType(ClaimCardView), findsNothing);
  });

  testWidgets('tells screen readers whether a card is open', (tester) async {
    final handle = tester.ensureSemantics();
    await show(tester, [past('Newest', 12)]);
    bool? expanded() => tester
        .getSemantics(find.text('Newest'))
        .getSemanticsData()
        .flagsCollection
        .isExpanded
        .toBoolOrNull();

    expect(expanded(), isFalse);
    await expand(tester, 'Newest');
    expect(expanded(), isTrue);
    handle.dispose();
  });

  group('an open card', () {
    Future<void> open(WidgetTester tester) async {
      await show(tester, [past('Newest', 12)]);
      await expand(tester, 'Newest');
    }

    testWidgets('marks a check that never finished, with no spinner', (
      tester,
    ) async {
      await open(tester);

      expect(find.text('Not finished'), findsOneWidget);
      expect(find.byType(CircularProgressIndicator), findsNothing);
    });

    testWidgets('can open its sources', (tester) async {
      await open(tester);
      await tester.tap(find.text('Why? · 1 source'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('About moons'));

      expect(opened, [Uri.parse(source.url)]);
    });

    testWidgets('shows its transcript on request', (tester) async {
      await open(tester);
      expect(find.text('Well, Mars has two moons.'), findsNothing);

      await tester.tap(find.text('Show transcript'));
      await tester.pumpAndSettle();

      expect(find.text('Well, Mars has two moons.'), findsOneWidget);
    });

    testWidgets('deletes one claim, leaving the rest', (tester) async {
      await open(tester);

      await tester.tap(find.byTooltip('Delete this claim').first);
      await tester.pumpAndSettle();

      expect(find.byType(ClaimCardView), findsOneWidget);
      expect(find.text('Claim deleted'), findsOneWidget);
      final [kept] = history.sessions.single.claims;
      expect(kept.claim.id, 'c2');
    });

    testWidgets('undo brings a deleted claim back', (tester) async {
      await open(tester);

      await tester.tap(find.byTooltip('Delete this claim').first);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();

      expect(find.byType(ClaimCardView), findsNWidgets(2));
      expect(history.sessions.single.claims, hasLength(2));
    });

    testWidgets('deleting the last claim removes the conversation', (
      tester,
    ) async {
      await open(tester);

      await tester.tap(find.byTooltip('Delete this claim').first);
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Delete this claim'));
      await tester.pumpAndSettle();

      expect(find.byType(PastSessionCard), findsNothing);
      expect(history.sessions, isEmpty);
      expect(find.textContaining('with its conversation'), findsOneWidget);
    });

    testWidgets('deletes the conversation, with an undo', (tester) async {
      await open(tester);

      await tester.tap(find.text('Delete conversation'));
      await tester.pumpAndSettle();
      expect(history.sessions, isEmpty);
      expect(find.byType(PastSessionCard), findsNothing);

      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(history.sessions, hasLength(1));
      expect(find.byType(PastSessionCard), findsOneWidget);
    });
  });

  testWidgets('a session still running shows but cannot be edited', (
    tester,
  ) async {
    final running = past('Running', 12);
    await show(tester, [running], activeSessionId: running.id);
    // Its check shows a spinner, which never settles.
    await tester.tap(find.text('Running'));
    await tester.pump(const Duration(seconds: 1));

    expect(find.textContaining('In progress'), findsOneWidget);
    expect(find.byTooltip('Delete this claim'), findsNothing);
    expect(find.text('Delete conversation'), findsNothing);
    // Its check is still going, so it isn't marked as cut short.
    expect(find.text('Not finished'), findsNothing);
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
}
