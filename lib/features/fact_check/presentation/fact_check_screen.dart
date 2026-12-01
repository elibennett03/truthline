import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_repository.dart';
import 'package:truthline/features/fact_check/domain/link_input.dart';
import 'package:truthline/features/fact_check/domain/session_history.dart';
import 'package:truthline/features/fact_check/presentation/demo_script.dart';
import 'package:truthline/features/fact_check/presentation/fact_check_controller.dart';
import 'package:truthline/features/fact_check/presentation/history_screen.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_card_view.dart';
import 'package:truthline/features/fact_check/presentation/widgets/claim_list.dart';
import 'package:truthline/features/fact_check/presentation/widgets/error_banner.dart';
import 'package:truthline/features/fact_check/presentation/widgets/ground_truth_summary.dart';
import 'package:truthline/features/fact_check/presentation/widgets/mic_button.dart';
import 'package:truthline/features/fact_check/presentation/widgets/notice_bar.dart';
import 'package:truthline/features/fact_check/presentation/widgets/text_input_sheet.dart';
import 'package:truthline/features/fact_check/presentation/widgets/transcript_strip.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_counts_bar.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_filter_bar.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_guide_sheet.dart';
import 'package:url_launcher/url_launcher.dart';

/// Opens a source in the phone's browser.
Future<void> openInBrowser(Uri url) async {
  await launchUrl(url, mode: LaunchMode.externalApplication);
}

/// The live fact-checking screen: a start/stop button, the transcript as it
/// comes in, and a card per claim that updates from "checking" to its verdict.
class FactCheckScreen extends StatefulWidget {
  const FactCheckScreen({
    super.key,
    required this.repository,
    required this.history,
    this.openLink = openInBrowser,
    this.extraActions = const [],
  });

  final FactCheckRepository repository;
  final SessionHistory history;
  final LinkOpener openLink;

  /// Buttons the app adds to the app bar, such as the theme menu.
  final List<Widget> extraActions;

  @override
  State<FactCheckScreen> createState() => _FactCheckScreenState();
}

class _FactCheckScreenState extends State<FactCheckScreen> {
  late final _controller = FactCheckController(
    widget.repository,
    history: widget.history,
  );

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  Future<void> _askForText() async {
    final text = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      builder: (context) => const TextInputSheet(),
    );
    if (text == null) return;
    if (parseLink(text) case final link?) {
      await _controller.checkLink(link);
    } else {
      await _controller.checkText(text);
    }
  }

  void _openHistory() {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (context) => HistoryScreen(
          history: widget.history,
          openLink: widget.openLink,
          activeSessionId: _controller.activeSessionId,
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return ListenableBuilder(
      listenable: _controller,
      builder: (context, _) {
        final state = _controller.state;
        final session = _controller.session;
        final groundTruth = _controller.groundTruth;
        return Scaffold(
          appBar: AppBar(
            title: const Text('Truthline'),
            actions: [
              IconButton(
                tooltip: 'Past fact checks',
                icon: const Icon(Icons.history),
                onPressed: _openHistory,
              ),
              IconButton(
                tooltip: 'Check text or a link',
                icon: const Icon(Icons.edit_note),
                onPressed: state == ListeningState.idle ? _askForText : null,
              ),
              PopupMenuButton<DemoScript>(
                tooltip: 'Send a demo script',
                icon: const Icon(Icons.play_circle_outline),
                enabled:
                    !_controller.sendingDemo &&
                    (state == ListeningState.idle ||
                        state == ListeningState.listening),
                onSelected: _controller.sendDemoScript,
                itemBuilder: (context) => [
                  for (final script in demoScripts)
                    PopupMenuItem(value: script, child: Text(script.name)),
                ],
              ),
              IconButton(
                tooltip: 'What do the verdicts mean?',
                icon: const Icon(Icons.info_outline),
                onPressed: () => VerdictGuideSheet.show(context),
              ),
              ...widget.extraActions,
            ],
          ),
          body: Column(
            children: [
              if (_controller.error case final error?)
                ErrorBanner(
                  message: error,
                  onDismiss: _controller.dismissError,
                ),
              if (_controller.notice case final notice?)
                NoticeBar(message: notice),
              TranscriptStrip(
                segments: session.transcript,
                listening: state == ListeningState.listening,
              ),
              if (groundTruth != null)
                GroundTruthSummary(
                  score: groundTruth,
                  finished: state == ListeningState.idle,
                ),
              VerdictCountsBar(claims: session.claims),
              if (session.claims.isNotEmpty)
                VerdictFilterBar(
                  selected: _controller.selectedFilters,
                  onToggle: _controller.toggleFilter,
                ),
              Expanded(
                child: ClaimList(
                  claims: _controller.filteredClaims,
                  groundTruth: groundTruth,
                  state: state,
                  heardSomething: session.transcript.isNotEmpty,
                  openLink: widget.openLink,
                  filtered: _controller.selectedFilters.isNotEmpty,
                  onClearFilters: _controller.clearFilters,
                ),
              ),
            ],
          ),
          floatingActionButtonLocation:
              FloatingActionButtonLocation.centerFloat,
          floatingActionButton: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (_controller.canStartNewConversation) ...[
                FilledButton.tonalIcon(
                  onPressed: _controller.newConversation,
                  icon: const Icon(Icons.add_comment_outlined),
                  label: const Text('New conversation'),
                ),
                const SizedBox(height: 8),
              ],
              Pulse(
                enabled: state == ListeningState.listening,
                minOpacity: 0.3,
                maxOpacity: 0.7,
                borderRadius: BorderRadius.circular(16),
                child: MicButton(
                  state: state,
                  onStart: _controller.start,
                  onStop: _controller.stop,
                  onCancel: _controller.cancel,
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
