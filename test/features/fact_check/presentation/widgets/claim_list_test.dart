import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_list.dart';

/// A finished card. (A checking one has a spinner that never settles.)
ClaimCheck _checked(String id) =>
    ClaimCheck.checking(Claim(id: id, segmentId: 's1', text: 'Claim $id.'))
        .verified(
          VerificationResult(
            claimId: id,
            verdict: Verdict.true_,
            explanation: 'Right.',
          ),
          const StageTimings(
            transcriptionMs: 0,
            detectionMs: 0,
            retrievalMs: 0,
            verificationMs: 0,
            totalMs: 0,
          ),
        );

Widget _list(List<ClaimCheck> claims) => MaterialApp(
  home: Scaffold(
    body: ClaimList(
      claims: claims,
      heardSomething: true,
      state: ListeningState.idle,
      openLink: (_) async {},
    ),
  ),
);

/// How visible the card for [text] is, from 0 to 1.
double _opacityOf(WidgetTester tester, String text) {
  final opacities = tester.widgetList<Opacity>(
    find.ancestor(of: find.text(text), matching: find.byType(Opacity)),
  );
  return opacities.fold(1, (shown, opacity) => shown * opacity.opacity);
}

void main() {
  testWidgets('a new card fades in, and cards already shown stay put', (
    tester,
  ) async {
    await tester.pumpWidget(_list([_checked('c1')]));
    await tester.pumpAndSettle();
    expect(_opacityOf(tester, 'Claim c1.'), 1);

    await tester.pumpWidget(_list([_checked('c1'), _checked('c2')]));
    await tester.pump(const Duration(milliseconds: 50));

    expect(_opacityOf(tester, 'Claim c2.'), lessThan(1));
    expect(_opacityOf(tester, 'Claim c1.'), 1);

    await tester.pumpAndSettle();
    expect(_opacityOf(tester, 'Claim c2.'), 1);
  });

  testWidgets('cards appear at once when the phone asks for less motion', (
    tester,
  ) async {
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);

    await tester.pumpWidget(_list([_checked('c1')]));
    await tester.pump();

    expect(_opacityOf(tester, 'Claim c1.'), 1);
    expect(tester.hasRunningAnimations, isFalse);
  });

  testWidgets('a new conversation animates its cards in again', (tester) async {
    await tester.pumpWidget(_list([_checked('c1')]));
    await tester.pumpAndSettle();
    await tester.pumpWidget(_list(const []));
    await tester.pumpWidget(_list([_checked('c1')]));
    await tester.pump(const Duration(milliseconds: 50));

    expect(_opacityOf(tester, 'Claim c1.'), lessThan(1));
  });

  testWidgets('cards start folded and open on a tap, one at a time', (
    tester,
  ) async {
    await tester.pumpWidget(_list([_checked('c1'), _checked('c2')]));
    await tester.pumpAndSettle();
    expect(find.text('Right.'), findsNothing);

    await tester.tap(find.text('Claim c1.'));
    await tester.pumpAndSettle();
    expect(find.text('Right.'), findsOneWidget);

    // Still open after the list rebuilds, for example when a claim arrives.
    await tester.pumpWidget(
      _list([_checked('c1'), _checked('c2'), _checked('c3')]),
    );
    await tester.pumpAndSettle();
    expect(find.text('Right.'), findsOneWidget);

    await tester.tap(find.text('Claim c1.'));
    await tester.pumpAndSettle();
    expect(find.text('Right.'), findsNothing);
  });
}
