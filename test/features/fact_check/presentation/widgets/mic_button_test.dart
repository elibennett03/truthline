import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';
import 'package:truthline/features/fact_check/presentation/widgets/mic_button.dart';

Widget _button(ListeningState state) => MaterialApp(
  home: Scaffold(
    body: Pulse(
      enabled: state == ListeningState.listening,
      child: MicButton(
        state: state,
        onStart: () {},
        onStop: () {},
        onCancel: () {},
      ),
    ),
  ),
);

void main() {
  testWidgets('shows how long it has been listening', (tester) async {
    await tester.pumpWidget(_button(ListeningState.starting));
    await tester.pumpWidget(_button(ListeningState.listening));

    expect(find.text('Stop'), findsOneWidget);
    expect(find.text('00:00'), findsOneWidget);

    // The stopwatch runs on real time, so give it a real second.
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 1100)),
    );
    await tester.pump(const Duration(milliseconds: 250));

    expect(find.text('00:01'), findsOneWidget);
  });

  testWidgets('pulses while listening and settles once it stops', (
    tester,
  ) async {
    await tester.pumpWidget(_button(ListeningState.listening));
    await tester.pump(const Duration(milliseconds: 100));
    expect(tester.hasRunningAnimations, isTrue);

    await tester.pumpWidget(_button(ListeningState.idle));
    await tester.pumpAndSettle();
    expect(tester.hasRunningAnimations, isFalse);
  });

  testWidgets('does not pulse when the phone asks for less motion', (
    tester,
  ) async {
    tester.platformDispatcher.accessibilityFeaturesTestValue =
        const FakeAccessibilityFeatures(disableAnimations: true);
    addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);

    await tester.pumpWidget(_button(ListeningState.listening));
    await tester.pump(const Duration(milliseconds: 100));

    expect(tester.hasRunningAnimations, isFalse);
  });
}
