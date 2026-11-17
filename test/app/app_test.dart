import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/app/app.dart';

import '../features/fact_check/fake_fact_check_repository.dart';
import '../features/fact_check/fake_session_history.dart';

void main() {
  testWidgets('opens on the fact-check screen', (tester) async {
    await tester.pumpWidget(
      TruthlineApp(
        repository: FakeFactCheckRepository(),
        history: FakeSessionHistory(),
      ),
    );

    expect(find.text('Truthline'), findsOneWidget);
    expect(find.text('Start listening'), findsOneWidget);
  });
}
