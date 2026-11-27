import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_screen.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_counts_bar.dart';

import '../../fake_fact_check_repository.dart';
import '../../fake_session_history.dart';

void main() {
  testWidgets('is hidden when there are no claims', (tester) async {
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(body: VerdictCountsBar(claims: [])),
      ),
    );

    expect(find.byType(Wrap), findsNothing);
    expect(find.textContaining('True'), findsNothing);
  });

  testWidgets('shows counts for all four verdicts and checking claims', (
    tester,
  ) async {
    final session = const FactCheckSession()
        .apply(detected('c1', 'One.'))
        .apply(detected('c2', 'Two.'))
        .apply(detected('c3', 'Three.'))
        .apply(detected('c4', 'Four.'))
        .apply(detected('c5', 'Five.'))
        .apply(verified('c1', Verdict.true_))
        .apply(verified('c2', Verdict.true_))
        .apply(verified('c3', Verdict.false_))
        .apply(verified('c4', Verdict.misleading));

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(body: VerdictCountsBar(claims: session.claims)),
      ),
    );

    expect(find.text('2 True'), findsOneWidget);
    expect(find.text('1 False'), findsOneWidget);
    expect(find.text('1 Misleading'), findsOneWidget);
    expect(find.text('0 Unverifiable'), findsOneWidget);
    expect(find.text('1 Checking'), findsOneWidget);
  });

  testWidgets('updates live on the fact-check screen as verdicts arrive', (
    tester,
  ) async {
    final repository = FakeFactCheckRepository();
    await tester.pumpWidget(
      MaterialApp(
        home: FactCheckScreen(
          repository: repository,
          history: FakeSessionHistory(),
          openLink: (_) async {},
        ),
      ),
    );

    expect(find.text('0 True'), findsNothing);

    await tester.tap(find.text('Start listening'));
    await tester.pump();
    repository.send(detected('c1', 'Mars has two moons.'));
    await tester.pump();

    expect(find.text('0 True'), findsOneWidget);
    expect(find.text('1 Checking'), findsOneWidget);

    repository.send(verified('c1', Verdict.true_));
    await tester.pump();

    expect(find.text('1 True'), findsOneWidget);
    expect(find.text('1 Checking'), findsNothing);
  });
}
