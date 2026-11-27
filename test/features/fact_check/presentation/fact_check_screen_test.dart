import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/demo_script.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_screen.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/ground_truth_summary.dart';

import '../fake_fact_check_repository.dart';
import '../fake_session_history.dart';

const eiffelSource = Source(
  url: 'https://en.wikipedia.org/wiki/Eiffel_Tower',
  title: 'Eiffel Tower - Wikipedia',
  snippet: 'The tower is 330 metres tall.',
  quality: 0.55,
);

void main() {
  late FakeFactCheckRepository repository;
  late FakeSessionHistory history;
  late List<Uri> opened;

  Future<void> showScreen(WidgetTester tester, {Object? startError}) async {
    repository = FakeFactCheckRepository(startError: startError);
    history = FakeSessionHistory();
    opened = [];
    // The mic button pulses forever while listening, which pumpAndSettle
    // can't wait out, so these tests run with reduced motion.
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    await tester.pumpWidget(
      MaterialApp(
        home: FactCheckScreen(
          repository: repository,
          history: history,
          openLink: (url) async => opened.add(url),
        ),
      ),
    );
  }

  Future<void> startListening(WidgetTester tester) async {
    await tester.tap(find.text('Start listening'));
    await tester.pump();
  }

  Future<void> sendDemo(WidgetTester tester, DemoScript script) async {
    await tester.tap(find.byTooltip('Send a demo script'));
    await tester.pumpAndSettle();
    await tester.tap(find.text(script.name));
    await tester.pump();
    for (var i = 0; i < script.lines.length; i++) {
      await tester.pump(const Duration(seconds: 2));
    }
  }

  testWidgets('idle: offers to start and explains what happens', (
    tester,
  ) async {
    await showScreen(tester);

    expect(find.text('Start listening'), findsOneWidget);
    expect(find.textContaining('picks out the factual claims'), findsOneWidget);
    expect(find.byType(Card), findsNothing);
  });

  testWidgets('listening: shows the transcript, then a card that updates from '
      'checking to its verdict', (tester) async {
    await showScreen(tester);
    await startListening(tester);
    expect(find.text('Stop'), findsOneWidget);
    expect(repository.starts, 1);

    repository.send(transcript('And it is about 500 metres tall.'));
    repository.send(
      detected('c1', 'The Eiffel Tower is about 500 metres tall.'),
    );
    await tester.pump();
    expect(find.text('And it is about 500 metres tall.'), findsOneWidget);
    expect(
      find.text('The Eiffel Tower is about 500 metres tall.'),
      findsOneWidget,
    );
    expect(find.text('Checking…'), findsOneWidget);

    repository.send(
      verified(
        'c1',
        Verdict.false_,
        explanation: 'It is 330 m tall, not 500 m.',
        sources: [eiffelSource],
      ),
    );
    await tester.pump();
    expect(find.text('Checking…'), findsNothing);
    expect(
      find.descendant(
        of: find.byType(ClaimCardView),
        matching: find.text('False'),
      ),
      findsOneWidget,
    );
    // The details are folded until the card is tapped.
    expect(find.text('It is 330 m tall, not 500 m.'), findsNothing);
    expect(find.text('Why? · 1 source'), findsOneWidget);
    await tester.tap(find.text('Why? · 1 source'));
    await tester.pump();
    expect(find.text('It is 330 m tall, not 500 m.'), findsOneWidget);
    expect(find.text('Checked in 3.1 s'), findsOneWidget);
    expect(find.byType(Card), findsOneWidget);

    await tester.tap(find.text('Eiffel Tower - Wikipedia'));
    expect(opened, [Uri.parse(eiffelSource.url)]);
  });

  testWidgets('newest claims come first', (tester) async {
    await showScreen(tester);
    await startListening(tester);

    repository.send(detected('c1', 'Mars has two moons.'));
    repository.send(detected('c2', 'Bananas are berries.'));
    await tester.pump();

    final first = tester.getTopLeft(find.text('Bananas are berries.'));
    final second = tester.getTopLeft(find.text('Mars has two moons.'));
    expect(first.dy, lessThan(second.dy));
  });

  testWidgets('stopping finishes the last checks, then can start again', (
    tester,
  ) async {
    await showScreen(tester);
    await startListening(tester);
    repository.send(detected('c1', 'Mars has two moons.'));
    await tester.pump();

    await tester.tap(find.text('Stop'));
    await tester.pump();
    expect(find.text('Finishing checks…'), findsOneWidget);
    expect(repository.stops, 1);

    repository.send(verified('c1', Verdict.true_));
    await repository.finish();
    await tester.pump();
    expect(find.text('Start listening'), findsOneWidget);
    expect(
      find.descendant(
        of: find.byType(ClaimCardView),
        matching: find.text('True'),
      ),
      findsOneWidget,
    );
  });

  for (final script in demoScripts) {
    testWidgets('the demo menu starts a session and sends "${script.name}"', (
      tester,
    ) async {
      await showScreen(tester);

      await sendDemo(tester, script);

      expect(repository.starts, 1);
      expect(repository.sentTexts, script.lines);
      expect(find.text('Stop'), findsOneWidget);
    });
  }

  testWidgets('a demo run marks each card and sums up the score', (
    tester,
  ) async {
    await showScreen(tester);
    await sendDemo(tester, basicDemoScript);

    final right = basicDemoScript.expectedClaims[2];
    final wrong = basicDemoScript.expectedClaims[1];
    repository
      ..send(detected('c1', right.text))
      ..send(detected('c2', wrong.text))
      ..send(detected('c3', 'Honey never spoils.'));
    await tester.pump();
    expect(find.text('0 of 3 verdicts correct (0%)'), findsOneWidget);
    expect(find.text('2 still checking'), findsOneWidget);
    expect(find.textContaining('Expected'), findsNothing);

    repository
      ..send(verified('c1', Verdict.true_))
      ..send(verified('c2', Verdict.misleading))
      ..send(verified('c3', Verdict.true_));
    await tester.pump();
    expect(find.text('1 of 3 verdicts correct (33%)'), findsOneWidget);
    expect(find.text('✓ Expected True'), findsOneWidget);
    expect(find.text('✗ Expected False'), findsOneWidget);
    expect(find.textContaining('Missed:'), findsNothing);

    await tester.tap(find.text('Stop'));
    await repository.finish();
    await tester.pump();
    expect(find.text('1 missed · 1 extra found'), findsOneWidget);
    expect(
      find.text('Missed: ${basicDemoScript.expectedClaims[0].text}'),
      findsOneWidget,
    );
  });

  testWidgets('a normal session shows no scores', (tester) async {
    await showScreen(tester);
    await startListening(tester);
    repository
      ..send(detected('c1', basicDemoScript.expectedClaims[2].text))
      ..send(verified('c1', Verdict.true_));
    await tester.pump();

    expect(find.byType(GroundTruthSummary), findsNothing);
    expect(find.textContaining('Expected'), findsNothing);
  });

  testWidgets('tapping Finishing checks stops waiting for them', (
    tester,
  ) async {
    await showScreen(tester);
    await startListening(tester);
    repository.send(detected('c1', 'Mars has two moons.'));
    await tester.pump();
    await tester.tap(find.text('Stop'));
    await tester.pump();

    await tester.tap(find.text('Finishing checks…'));
    await tester.pump();

    expect(repository.cancels, 1);
    expect(find.text('Start listening'), findsOneWidget);
    expect(find.text('Mars has two moons.'), findsOneWidget);
  });

  testWidgets('shows why a session could not start, until dismissed', (
    tester,
  ) async {
    await showScreen(
      tester,
      startError: const FactCheckException(
        'Truthline needs microphone access.',
      ),
    );

    await startListening(tester);
    expect(find.text('Truthline needs microphone access.'), findsOneWidget);
    expect(find.text('Start listening'), findsOneWidget);

    await tester.tap(find.byTooltip('Dismiss'));
    await tester.pump();
    expect(find.text('Truthline needs microphone access.'), findsNothing);
  });

  testWidgets('shows backend errors and keeps listening', (tester) async {
    await showScreen(tester);
    await startListening(tester);

    repository.send(const ErrorMessage("Couldn't look for claims."));
    await tester.pump();

    expect(find.text("Couldn't look for claims."), findsOneWidget);
    expect(find.text('Stop'), findsOneWidget);
  });

  group('typed or pasted text', () {
    Future<void> openSheet(WidgetTester tester) async {
      await tester.tap(find.byTooltip('Check text or a link'));
      await tester.pumpAndSettle();
    }

    // Not pumpAndSettle: the finishing spinner never settles, and pumping that
    // long would run out the finish timeout.
    Future<void> closeSheet(WidgetTester tester) async {
      await tester.pump();
      await tester.pump(const Duration(seconds: 1));
    }

    testWidgets('is checked as a session without the microphone', (
      tester,
    ) async {
      await showScreen(tester);
      await openSheet(tester);

      await tester.enterText(find.byType(TextField), 'Mars has two moons.');
      await tester.pump();
      await tester.tap(find.text('Check'));
      await closeSheet(tester);

      expect(repository.usedMicrophone, isFalse);
      expect(repository.sentTexts, ['Mars has two moons.']);
      expect(find.text('Finishing checks…'), findsOneWidget);
      expect(find.text('Looking for factual claims…'), findsOneWidget);

      repository
        ..send(detected('c1', 'Mars has two moons.'))
        ..send(verified('c1', Verdict.true_));
      await repository.finish();
      await tester.pump();
      expect(
        find.descendant(
          of: find.byType(ClaimCardView),
          matching: find.text('True'),
        ),
        findsOneWidget,
      );
      expect(find.text('Start listening'), findsOneWidget);
    });

    testWidgets('needs some text before it can be checked', (tester) async {
      await showScreen(tester);
      await openSheet(tester);

      await tester.tap(find.text('Check'));
      await tester.pumpAndSettle();

      expect(repository.starts, 0);
      expect(find.byType(TextField), findsOneWidget);
    });

    testWidgets('backing out starts nothing', (tester) async {
      await showScreen(tester);
      await openSheet(tester);

      await tester.tapAt(const Offset(10, 10));
      await tester.pumpAndSettle();

      expect(find.byType(TextField), findsNothing);
      expect(repository.starts, 0);
    });

    testWidgets('says so when the text has no claims in it', (tester) async {
      await showScreen(tester);
      await openSheet(tester);
      await tester.enterText(find.byType(TextField), 'I love Paris.');
      await tester.pump();
      await tester.tap(find.text('Check'));
      await closeSheet(tester);

      repository.send(transcript('I love Paris.'));
      await repository.finish();
      await tester.pump();

      expect(
        find.textContaining('No checkable factual claims'),
        findsOneWidget,
      );
    });

    testWidgets('can only start while idle', (tester) async {
      await showScreen(tester);
      await startListening(tester);

      await tester.tap(find.byTooltip('Check text or a link'));
      await tester.pumpAndSettle();

      expect(find.byType(TextField), findsNothing);
    });
  });

  testWidgets('a pasted link is read, and a long page says it is partial', (
    tester,
  ) async {
    repository = FakeFactCheckRepository(
      linkText: const LinkText(
        title: 'A page',
        text: 'Mars has two moons.',
        totalChars: 4000,
      ),
    );
    await tester.pumpWidget(
      MaterialApp(
        home: FactCheckScreen(
          repository: repository,
          history: FakeSessionHistory(),
          openLink: (url) async {},
        ),
      ),
    );
    await tester.tap(find.byTooltip('Check text or a link'));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), 'https://example.com/a');
    await tester.pump();
    await tester.tap(find.text('Check'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));

    expect(repository.readLinks, [Uri.parse('https://example.com/a')]);
    expect(repository.sentTexts, ['Mars has two moons.']);
    expect(
      find.textContaining('Checking the start of "A page"'),
      findsOneWidget,
    );
    await repository.finish();
    await tester.pump();
  });

  group('confidence', () {
    testWidgets('shows next to the verdict', (tester) async {
      await showScreen(tester);
      await startListening(tester);
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(verified('c1', Verdict.true_, confidence: 88));
      await tester.pump();

      expect(find.text('True · 88% confident'), findsOneWidget);
    });

    testWidgets('is left out when there is none', (tester) async {
      await showScreen(tester);
      await startListening(tester);
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(verified('c1', Verdict.unverifiable));
      await tester.pump();

      expect(
        find.descendant(
          of: find.byType(ClaimCardView),
          matching: find.text('Unverifiable'),
        ),
        findsOneWidget,
      );
      expect(find.textContaining('confident'), findsNothing);
    });
  });

  group('New conversation', () {
    Finder button() => find.text('New conversation');

    testWidgets('only shows once a session has finished', (tester) async {
      await showScreen(tester);
      expect(button(), findsNothing);

      await startListening(tester);
      repository.send(transcript('Mars has two moons.'));
      await tester.pump();
      expect(button(), findsNothing);

      await tester.tap(find.text('Stop'));
      await tester.pump();
      expect(button(), findsNothing);

      await repository.finish();
      await tester.pump();
      expect(button(), findsOneWidget);
    });

    testWidgets('clears the screen but keeps the session in the history', (
      tester,
    ) async {
      await showScreen(tester);
      await startListening(tester);
      repository.send(transcript('Mars has two moons.'));
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(verified('c1', Verdict.true_));
      await tester.pump();
      await repository.finish();
      await tester.pump();

      await tester.tap(button());
      await tester.pump();

      expect(find.byType(Card), findsNothing);
      expect(button(), findsNothing);
      expect(
        find.textContaining('picks out the factual claims'),
        findsOneWidget,
      );
      expect(
        history.sessions.single.claims.single.claim.text,
        contains('Mars'),
      );
    });
  });

  testWidgets('the history icon opens the past fact checks', (tester) async {
    await showScreen(tester);

    await tester.tap(find.byTooltip('Past fact checks'));
    await tester.pumpAndSettle();

    expect(find.text('Past fact checks'), findsOneWidget);
    expect(find.textContaining('will appear here'), findsOneWidget);
  });

  testWidgets('the info icon explains the verdicts', (tester) async {
    await showScreen(tester);

    await tester.tap(find.byTooltip('What do the verdicts mean?'));
    await tester.pumpAndSettle();

    expect(find.text('What the verdicts mean'), findsOneWidget);
  });

  testWidgets('verdict filter chips filter cards and show empty message', (
    tester,
  ) async {
    await showScreen(tester);
    await startListening(tester);
    repository
      ..send(detected('c1', 'Mars has two moons.'))
      ..send(detected('c2', 'Bats are blind.'))
      ..send(detected('c3', 'Venus is hot.'))
      ..send(verified('c1', Verdict.true_))
      ..send(verified('c2', Verdict.false_));
    await tester.pump();

    expect(find.byType(ClaimCardView), findsNWidgets(3));

    await tester.tap(find.widgetWithText(FilterChip, 'False'));
    await tester.pump();
    expect(find.text('Bats are blind.'), findsOneWidget);
    expect(find.text('Mars has two moons.'), findsNothing);
    expect(find.text('Venus is hot.'), findsNothing);

    await tester.tap(find.widgetWithText(FilterChip, 'Checking'));
    await tester.pump();
    expect(find.text('Bats are blind.'), findsOneWidget);
    expect(find.text('Venus is hot.'), findsOneWidget);

    await tester.tap(find.widgetWithText(FilterChip, 'False'));
    await tester.tap(find.widgetWithText(FilterChip, 'Checking'));
    await tester.tap(find.widgetWithText(FilterChip, 'Misleading'));
    await tester.pump();
    expect(find.text('No claims match the selected filters.'), findsOneWidget);

    await tester.tap(find.text('Show all claims'));
    await tester.pump();
    expect(find.byType(ClaimCardView), findsNWidgets(3));
  });
}
