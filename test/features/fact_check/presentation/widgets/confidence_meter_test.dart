import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/presentation/widgets/confidence_meter.dart';

Future<LinearProgressIndicator> _meter(
  WidgetTester tester,
  int confidence,
) async {
  await tester.pumpWidget(
    MaterialApp(
      home: Scaffold(
        body: ConfidenceMeter(confidence: confidence, color: Colors.red),
      ),
    ),
  );
  return tester.widget(find.byType(LinearProgressIndicator));
}

void main() {
  testWidgets('fills in proportion to the confidence', (tester) async {
    final meter = await _meter(tester, 82);

    expect(meter.value, closeTo(0.82, 1e-9));
    expect(meter.color, Colors.red);
  });

  testWidgets('clamps values outside 0 to 100', (tester) async {
    expect((await _meter(tester, 140)).value, 1);
    expect((await _meter(tester, -5)).value, 0);
  });
}
