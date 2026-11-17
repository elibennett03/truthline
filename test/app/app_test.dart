import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/app/app.dart';
import 'package:truthline/app/theme_mode_controller.dart';

import '../features/fact_check/fake_fact_check_repository.dart';
import '../features/fact_check/fake_session_history.dart';
import 'fake_theme_mode_store.dart';

void main() {
  Widget app(ThemeModeController themeMode) => TruthlineApp(
    repository: FakeFactCheckRepository(),
    history: FakeSessionHistory(),
    themeMode: themeMode,
  );

  testWidgets('opens on the fact-check screen', (tester) async {
    await tester.pumpWidget(app(ThemeModeController(FakeThemeModeStore())));

    expect(find.text('Truthline'), findsOneWidget);
    expect(find.text('Start listening'), findsOneWidget);
  });

  testWidgets('the theme menu switches to the dark theme and back', (
    tester,
  ) async {
    final store = FakeThemeModeStore();
    await tester.pumpWidget(app(ThemeModeController(store)));
    Brightness shown() =>
        Theme.of(tester.element(find.text('Start listening'))).brightness;
    expect(shown(), Brightness.light);

    await tester.tap(find.byTooltip('Theme'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Dark'));
    await tester.pumpAndSettle();
    expect(shown(), Brightness.dark);
    expect(store.saved, ThemeMode.dark);

    await tester.tap(find.byTooltip('Theme'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Light'));
    await tester.pumpAndSettle();
    expect(shown(), Brightness.light);
  });
}
