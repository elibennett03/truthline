import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/demo_script.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_controller.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';

import '../fake_fact_check_repository.dart';

void main() {
  late FakeFactCheckRepository repository;
  late FactCheckController controller;
  late List<ListeningState> states;

  void create({
    Object? startError,
    Duration finishTimeout = const Duration(seconds: 30),
  }) {
    repository = FakeFactCheckRepository(startError: startError);
    controller = FactCheckController(repository, finishTimeout: finishTimeout);
    states = [];
    controller.addListener(() {
      if (states.isEmpty || states.last != controller.state) {
        states.add(controller.state);
      }
    });
  }

  setUp(create);

  test('starts idle, with nothing to show', () {
    expect(controller.state, ListeningState.idle);
    expect(controller.session.claims, isEmpty);
    expect(controller.error, isNull);
  });

  test('start connects, then listens', () async {
    await controller.start();

    expect(states, [ListeningState.starting, ListeningState.listening]);
    expect(repository.starts, 1);
  });

  test('backend messages update the session', () async {
    await controller.start();

    repository.send(transcript('Mars has two moons.'));
    repository.send(detected('c1', 'Mars has two moons.'));
    repository.send(verified('c1', Verdict.true_));
    await pumpEventQueue();

    expect(controller.session.transcript.single.text, 'Mars has two moons.');
    expect(controller.session.claims.single.result!.verdict, Verdict.true_);
  });

  test('stop finishes the checks, then goes back to idle', () async {
    await controller.start();

    await controller.stop();
    expect(controller.state, ListeningState.finishing);
    expect(repository.stops, 1);

    await repository.finish();
    await pumpEventQueue();
    expect(controller.state, ListeningState.idle);
  });

  test('stops waiting if the backend never finishes after stop', () async {
    create(finishTimeout: const Duration(milliseconds: 10));
    await controller.start();
    repository.send(detected('c1', 'Mars has two moons.'));
    repository.send(verified('c1', Verdict.true_));

    await controller.stop();
    await Future<void>.delayed(const Duration(milliseconds: 20));

    expect(controller.state, ListeningState.idle);
    expect(controller.error, contains('took too long'));
    expect(repository.cancels, 1);
    expect(controller.session.claims.single.result!.verdict, Verdict.true_);
  });

  test('cancel stops waiting for the last checks', () async {
    await controller.start();
    repository.send(detected('c1', 'Mars has two moons.'));
    await controller.stop();

    await controller.cancel();

    expect(controller.state, ListeningState.idle);
    expect(controller.error, isNull);
    expect(repository.cancels, 1);
    expect(controller.session.claims, hasLength(1));
  });

  test('cancel does nothing unless finishing', () async {
    await controller.start();

    await controller.cancel();

    expect(controller.state, ListeningState.listening);
    expect(repository.cancels, 0);
  });

  test('sendText sends trimmed text only while listening', () async {
    await controller.sendText('Too early.');
    await controller.start();

    await controller.sendText('  Mars has two moons. ');
    await controller.sendText('   ');

    expect(repository.sentTexts, ['Mars has two moons.']);
  });

  test('only a demo script run has a ground-truth score', () async {
    controller = FactCheckController(repository, demoLineGap: Duration.zero);

    await controller.start();
    expect(controller.groundTruth, isNull);
    await controller.stop();
    repository.finish();
    await pumpEventQueue();

    await controller.sendDemoScript();
    expect(controller.groundTruth?.planted, demoExpectedClaims.length);
    await controller.stop();
    repository.finish();
    await pumpEventQueue();

    await controller.start();
    expect(controller.groundTruth, isNull);
  });

  test('sendDemoScript starts listening and sends every line', () async {
    controller = FactCheckController(repository, demoLineGap: Duration.zero);

    await controller.sendDemoScript();

    expect(controller.state, ListeningState.listening);
    expect(repository.sentTexts, demoScript);
    expect(controller.sendingDemo, isFalse);
  });

  test('a session that cannot start shows why and stays idle', () async {
    create(startError: const FactCheckException('No microphone access.'));

    await controller.start();

    expect(controller.state, ListeningState.idle);
    expect(controller.error, 'No microphone access.');
  });

  test('backend errors are shown without ending the session', () async {
    await controller.start();

    repository.send(const ErrorMessage("Couldn't look for claims."));
    await pumpEventQueue();

    expect(controller.error, "Couldn't look for claims.");
    expect(controller.state, ListeningState.listening);
  });

  test('a broken connection is shown, then the session ends', () async {
    await controller.start();

    repository.fail(const FactCheckException('The connection broke.'));
    await repository.finish();
    await pumpEventQueue();

    expect(controller.error, 'The connection broke.');
    expect(controller.state, ListeningState.idle);
  });

  test('a new session clears the last one and its error', () async {
    await controller.start();
    repository.send(detected('c1', 'Mars has two moons.'));
    repository.send(const ErrorMessage('Oops.'));
    await repository.finish();
    await pumpEventQueue();

    await controller.start();

    expect(controller.session.claims, isEmpty);
    expect(controller.error, isNull);
  });

  test('disposing while listening cancels the session', () async {
    await controller.start();

    controller.dispose();

    expect(repository.cancels, 1);
  });

  group('checkText', () {
    test('sends each sentence without the microphone, then stops', () async {
      create();

      await controller.checkText('Mars has two moons. Bats are blind.');

      expect(repository.usedMicrophone, isFalse);
      expect(repository.sentTexts, ['Mars has two moons.', 'Bats are blind.']);
      expect(repository.stops, 1);
      expect(controller.state, ListeningState.finishing);

      await repository.finish();
      await pumpEventQueue();
      expect(controller.state, ListeningState.idle);
    });

    test('does nothing for blank text', () async {
      create();

      await controller.checkText('  \n ');

      expect(repository.starts, 0);
      expect(controller.state, ListeningState.idle);
    });

    test('does nothing during another session', () async {
      create();
      await controller.start();

      await controller.checkText('Mars has two moons.');

      expect(repository.starts, 1);
      expect(repository.sentTexts, isEmpty);
      expect(controller.state, ListeningState.listening);
    });

    test('waits for textFinishTimeout, not finishTimeout', () async {
      repository = FakeFactCheckRepository();
      controller = FactCheckController(
        repository,
        finishTimeout: const Duration(milliseconds: 1),
        textFinishTimeout: const Duration(milliseconds: 150),
      );

      await controller.checkText('Mars has two moons.');
      await Future<void>.delayed(const Duration(milliseconds: 30));
      expect(controller.state, ListeningState.finishing);

      await Future<void>.delayed(const Duration(milliseconds: 200));
      expect(controller.state, ListeningState.idle);
      expect(controller.error, contains('took too long'));
    });
  });

  test('each message while finishing restarts the wait for the next', () async {
    create(finishTimeout: const Duration(milliseconds: 150));
    await controller.start();
    repository.send(detected('c1', 'Mars has two moons.'));
    await pumpEventQueue();
    await controller.stop();

    await Future<void>.delayed(const Duration(milliseconds: 100));
    repository.send(verified('c1', Verdict.true_));
    await Future<void>.delayed(const Duration(milliseconds: 100));
    expect(controller.state, ListeningState.finishing);

    await Future<void>.delayed(const Duration(milliseconds: 150));
    expect(controller.state, ListeningState.idle);
  });

  group('checkLink', () {
    final link = Uri.parse('https://example.com/a');

    void createWith({LinkText? linkText, Object? linkError}) {
      repository = FakeFactCheckRepository(
        linkText: linkText,
        linkError: linkError,
      );
      controller = FactCheckController(repository);
    }

    test('checks the text behind the link without the microphone', () async {
      createWith(
        linkText: const LinkText(
          title: 'A page',
          text: 'Mars has two moons. Bats are blind.',
          totalChars: 35,
        ),
      );

      await controller.checkLink(link);

      expect(repository.readLinks, [link]);
      expect(repository.usedMicrophone, isFalse);
      expect(repository.sentTexts, ['Mars has two moons.', 'Bats are blind.']);
      expect(controller.state, ListeningState.finishing);
      expect(controller.notice, isNull);
      await repository.finish();
    });

    test('says so when only the start of the page is checked', () async {
      createWith(
        linkText: const LinkText(
          title: 'A page',
          text: 'Mars has two moons.',
          totalChars: 4000,
        ),
      );

      await controller.checkLink(link);

      expect(controller.notice, contains('A page'));
      expect(controller.notice, contains('19 of 4000'));
      await repository.finish();
    });

    test('shows why a link could not be read, and starts nothing', () async {
      createWith(linkError: const FactCheckException('No transcript.'));

      await controller.checkLink(link);

      expect(controller.error, 'No transcript.');
      expect(controller.state, ListeningState.idle);
      expect(repository.starts, 0);
    });

    test('does nothing during another session', () async {
      createWith();
      await controller.start();

      await controller.checkLink(link);

      expect(repository.readLinks, isEmpty);
      expect(controller.state, ListeningState.listening);
    });

    test('a new session clears the notice', () async {
      createWith(
        linkText: const LinkText(title: 'A', text: 'B c d.', totalChars: 99),
      );
      await controller.checkLink(link);
      await repository.finish();
      await pumpEventQueue();

      await controller.start();

      expect(controller.notice, isNull);
    });
  });
}
