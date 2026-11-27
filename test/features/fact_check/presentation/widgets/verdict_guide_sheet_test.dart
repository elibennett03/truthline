import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_guide_sheet.dart';

void main() {
  testWidgets('opens and explains all four verdicts and confidence', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () => VerdictGuideSheet.show(context),
            child: const Text('Open'),
          ),
        ),
      ),
    );

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();

    expect(find.text('What the verdicts mean'), findsOneWidget);
    for (final verdict in Verdict.values) {
      expect(
        find.textContaining('${verdict.label}: ', findRichText: true),
        findsOneWidget,
      );
    }
    expect(find.textContaining("isn't a measured accuracy"), findsOneWidget);
  });

  test('has a meaning for every verdict', () {
    expect(VerdictGuideSheet.meanings.keys, unorderedEquals(Verdict.values));
  });
}
