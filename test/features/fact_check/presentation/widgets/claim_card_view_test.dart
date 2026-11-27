import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/confidence_meter.dart';

const _claim = Claim(
  id: 'c1',
  segmentId: 's1',
  text: 'Crime is up in every city.',
);

const _timings = StageTimings(
  transcriptionMs: 0,
  detectionMs: 1,
  retrievalMs: 1,
  verificationMs: 1,
  totalMs: 3,
);

ClaimCheck _verified({
  PoliticalBias? politicalBias,
  FallacyFlag? fallacy,
  List<Source> sources = const [],
}) => const ClaimCheck.checking(_claim).verified(
  VerificationResult(
    claimId: 'c1',
    verdict: Verdict.misleading,
    explanation: 'Crime fell overall.',
    sources: sources,
    confidence: 64,
    politicalBias: politicalBias,
    fallacy: fallacy,
  ),
  _timings,
);

Future<void> _show(WidgetTester tester, ClaimCheck check) => tester.pumpWidget(
  MaterialApp(
    home: Scaffold(
      body: ClaimCardView(check: check, openLink: (_) async {}),
    ),
  ),
);

void main() {
  testWidgets('shows the political topic, lean and reason', (tester) async {
    await _show(
      tester,
      _verified(
        politicalBias: const PoliticalBias(
          topic: 'crime',
          lean: PoliticalLean.right,
          reason: 'Calls it a crime wave across every city.',
        ),
      ),
    );

    expect(find.text('Political topic: crime · Leans right'), findsOneWidget);
    expect(
      find.text('Calls it a crime wave across every city.'),
      findsOneWidget,
    );
  });

  testWidgets('shows the fallacy a claim was flagged for', (tester) async {
    await _show(
      tester,
      _verified(
        fallacy: const FallacyFlag(
          kind: Fallacy.hastyGeneralization,
          reason: 'Goes from a few cities to every city.',
        ),
      ),
    );

    expect(find.text('Possible fallacy: Hasty generalisation'), findsOneWidget);
    expect(find.text('Goes from a few cities to every city.'), findsOneWidget);
  });

  testWidgets('shows no political or fallacy note for other claims', (
    tester,
  ) async {
    await _show(tester, _verified());

    expect(find.textContaining('Political topic'), findsNothing);
    expect(find.textContaining('Possible fallacy'), findsNothing);
    expect(find.text('Crime fell overall.'), findsOneWidget);
  });

  testWidgets('labels each source by reliability, best rated first', (
    tester,
  ) async {
    await _show(
      tester,
      _verified(
        sources: const [
          Source(url: 'https://blog.example', title: 'Blog', snippet: '.'),
          Source(
            url: 'https://foxnews.com/x',
            title: 'Fox',
            snippet: '.',
            quality: 0.30,
          ),
          Source(
            url: 'https://apnews.com/x',
            title: 'AP',
            snippet: '.',
            quality: 0.95,
          ),
        ],
      ),
    );

    expect(find.text('Highly reliable'), findsOneWidget);
    expect(find.text('Questionable'), findsOneWidget);
    expect(find.text('?'), findsOneWidget);
    final top = [
      for (final title in ['AP', 'Fox', 'Blog'])
        tester.getTopLeft(find.text(title)).dy,
    ];
    expect(top, orderedEquals([...top]..sort()));
  });

  testWidgets('fades from Checking to the verdict', (tester) async {
    await _show(tester, const ClaimCheck.checking(_claim));
    expect(find.text('Checking…'), findsOneWidget);

    await _show(tester, _verified());
    await tester.pump(const Duration(milliseconds: 100));

    // Both are on screen mid-fade, then only the verdict.
    expect(find.text('Checking…'), findsOneWidget);
    expect(find.textContaining('Misleading'), findsOneWidget);

    await tester.pumpAndSettle();
    expect(find.text('Checking…'), findsNothing);
    expect(find.textContaining('Misleading'), findsOneWidget);
  });

  testWidgets('shows a confidence meter beside the confidence text', (
    tester,
  ) async {
    await _show(tester, _verified());

    expect(find.text('Misleading · 64% confident'), findsOneWidget);
    final meter = tester.widget<ConfidenceMeter>(find.byType(ConfidenceMeter));
    expect(meter.confidence, 64);
  });

  testWidgets('shows no meter for a check with no confidence', (tester) async {
    await _show(
      tester,
      const ClaimCheck.checking(_claim).verified(
        const VerificationResult(
          claimId: 'c1',
          verdict: Verdict.unverifiable,
          explanation: 'The search failed.',
        ),
        _timings,
      ),
    );

    expect(find.text('Unverifiable'), findsOneWidget);
    expect(find.byType(ConfidenceMeter), findsNothing);
  });
}
