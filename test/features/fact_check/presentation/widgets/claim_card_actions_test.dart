import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_actions.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';

const _claim = Claim(id: 'c1', segmentId: 's1', text: 'Mars has two moons.');

const _timings = StageTimings(
  transcriptionMs: 0,
  detectionMs: 1,
  retrievalMs: 1,
  verificationMs: 1,
  totalMs: 3,
);

ClaimCheck _verified({int? confidence = 91}) =>
    const ClaimCheck.checking(_claim).verified(
      VerificationResult(
        claimId: 'c1',
        verdict: Verdict.true_,
        explanation: 'Phobos and Deimos.',
        sources: [
          Source(url: 'https://nasa.gov/mars', title: 'Mars', snippet: ''),
        ],
        confidence: confidence,
      ),
      _timings,
    );

void main() {
  test('a finished card becomes its verdict, claim, reason and sources', () {
    expect(
      claimCardText(_verified()),
      'True (91% confident)\n'
      '  Mars has two moons.\n'
      '  Phobos and Deimos.\n'
      '  - Mars (via https://nasa.gov/mars)',
    );
  });

  test('a verdict without a confidence leaves the number out', () {
    expect(claimCardText(_verified(confidence: null)), startsWith('True\n'));
  });

  test('a card still checking has no text', () {
    expect(claimCardText(const ClaimCheck.checking(_claim)), isNull);
  });

  testWidgets('a long press copies a finished card', (tester) async {
    String? copied;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      SystemChannels.platform,
      (call) async {
        if (call.method == 'Clipboard.setData') {
          copied = (call.arguments as Map)['text'] as String?;
        }
        return null;
      },
    );
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: ClaimCardView(check: _verified(), openLink: (_) async {}),
        ),
      ),
    );

    await tester.longPress(find.text('Mars has two moons.'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Copy'));
    await tester.pumpAndSettle();

    expect(copied, claimCardText(_verified()));
    expect(find.text('Copied to clipboard'), findsOneWidget);
  });
}
