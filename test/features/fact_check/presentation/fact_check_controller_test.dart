import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/fact_check_exception.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/session_source.dart';
import 'package:truthline/features/fact_check/presentation/demo_script.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_controller.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';

import '../fake_fact_check_repository.dart';
import '../fake_session_history.dart';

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
    expect(
      controller.groundTruth?.planted,
      basicDemoScript.expectedClaims.length,
    );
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
    expect(repository.sentTexts, basicDemoScript.lines);
    expect(controller.sendingDemo, isFalse);
  });

  test('sendDemoScript does not open the microphone', () async {
    controller = FactCheckController(repository, demoLineGap: Duration.zero);

    await controller.sendDemoScript();

    expect(repository.usedMicrophone, isFalse);
    expect(controller.state, ListeningState.listening);
  });

  test('sendDemoScript sends and scores the script it is given', () async {
    controller = FactCheckController(repository, demoLineGap: Duration.zero);

    await controller.sendDemoScript(inDepthDemoScript);

    expect(repository.sentTexts, inDepthDemoScript.lines);
    expect(
      controller.groundTruth?.planted,
      inDepthDemoScript.expectedClaims.length,
    );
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

  group('history', () {
    late FakeSessionHistory history;

    setUp(() {
      history = FakeSessionHistory();
      repository = FakeFactCheckRepository(
        linkText: const LinkText(
          title: 'A page',
          text: 'Mars has two moons.',
          totalChars: 19,
        ),
      );
      controller = FactCheckController(repository, history: history);
    });

    test('saves after each verdict, with the claim still checking', () async {
      await controller.start();
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(detected('c2', 'Venus has one moon.'));
      repository.send(verified('c1', Verdict.true_, confidence: 80));
      await pumpEventQueue();

      final saved = history.sessions.single;
      expect(history.saves, 1);
      expect(saved.title, 'Mars has two moons.');
      expect(saved.claims[0].result?.confidence, 80);
      expect(saved.claims[1].result, isNull);
    });

    test('saves when the session ends, even with no claims', () async {
      await controller.start();
      repository.send(transcript('I love this city.'));
      await pumpEventQueue();
      expect(history.sessions, isEmpty);

      await repository.finish();
      await pumpEventQueue();

      expect(history.sessions.single.title, 'I love this city.');
      expect(history.sessions.single.transcript.single.text, contains('city'));
    });

    test('keeps one entry for one session, however often it saves', () async {
      await controller.start();
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(verified('c1', Verdict.true_));
      await pumpEventQueue();
      await repository.finish();
      await pumpEventQueue();

      expect(history.saves, 2);
      expect(history.sessions, hasLength(1));
    });

    test('a new session is a new entry', () async {
      await controller.start();
      repository.send(transcript('One.'));
      await pumpEventQueue();
      await repository.finish();
      await pumpEventQueue();

      await Future<void>.delayed(const Duration(milliseconds: 1));
      await controller.start();
      repository.send(transcript('Two.'));
      await pumpEventQueue();
      await repository.finish();
      await pumpEventQueue();

      expect(history.sessions, hasLength(2));
    });

    test('skips a session with nothing in it', () async {
      await controller.start();
      await repository.finish();
      await pumpEventQueue();

      expect(history.saves, 0);
    });

    test('saves what it has when the user stops waiting', () async {
      await controller.start();
      repository.send(detected('c1', 'Mars has two moons.'));
      await pumpEventQueue();
      await controller.stop();

      await controller.cancel();
      await pumpEventQueue();

      expect(history.sessions.single.claims.single.result, isNull);
    });

    test("a checked link is named after the page", () async {
      await controller.checkLink(Uri.parse('https://example.com/a'));
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(verified('c1', Verdict.true_));
      await pumpEventQueue();

      expect(history.sessions.single.title, 'A page');
    });

    test('records what each session checked', () async {
      Future<SessionSource> sourceOf(Future<void> Function() begin) async {
        history.sessions.clear();
        await begin();
        repository.send(transcript('Mars has two moons.'));
        await pumpEventQueue();
        await repository.finish();
        await pumpEventQueue();
        return history.sessions.single.source;
      }

      expect(await sourceOf(controller.start), SessionSource.recording);
      expect(
        await sourceOf(() => controller.checkText('Mars has two moons.')),
        SessionSource.text,
      );
      expect(
        await sourceOf(
          () => controller.checkLink(Uri.parse('https://example.com/a')),
        ),
        SessionSource.webPage,
      );
      expect(
        await sourceOf(
          () => controller.checkLink(Uri.parse('https://youtu.be/a')),
        ),
        SessionSource.video,
      );
    });

    test('names the running session until it ends', () async {
      expect(controller.activeSessionId, isNull);
      await controller.start();
      repository.send(transcript('Mars has two moons.'));
      await pumpEventQueue();
      await repository.finish();
      await pumpEventQueue();
      final id = history.sessions.single.id;
      expect(controller.activeSessionId, isNull);

      await controller.start();
      expect(controller.activeSessionId, isNotNull);
      expect(controller.activeSessionId, isNot(id));
    });

    test('a failed save does not disturb the session', () async {
      history.failWith = StateError('disk full');
      await controller.start();
      repository.send(detected('c1', 'Mars has two moons.'));
      repository.send(verified('c1', Verdict.true_));
      await pumpEventQueue();

      expect(controller.session.claims.single.result, isNotNull);
      expect(controller.error, isNull);
    });
  });

  group('newConversation', () {
    test('clears a finished session, its score and its messages', () async {
      await controller.start();
      repository.send(transcript('Mars has two moons.'));
      repository.send(const ErrorMessage('A problem.'));
      await pumpEventQueue();
      await repository.finish();
      await pumpEventQueue();
      expect(controller.canStartNewConversation, isTrue);

      controller.newConversation();

      expect(controller.session.isEmpty, isTrue);
      expect(controller.error, isNull);
      expect(controller.notice, isNull);
      expect(controller.groundTruth, isNull);
      expect(controller.canStartNewConversation, isFalse);
    });

    test('does nothing while a session is running', () async {
      await controller.start();
      repository.send(transcript('Mars has two moons.'));
      await pumpEventQueue();

      controller.newConversation();

      expect(controller.canStartNewConversation, isFalse);
      expect(controller.session.transcript, hasLength(1));
    });
  });
}
