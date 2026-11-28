import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';
import 'package:truthline/features/fact_check/domain/claim_grade.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/presentation/widgets/verdict_style.dart';

/// Opens a source link. Passed in so tests don't launch a browser.
typedef LinkOpener = Future<void> Function(Uri url);

enum CardAction { copy, share }

/// One claim's card: "checking" until its verdict arrives, then the verdict,
/// a short explanation and links to the sources it relied on.
class ClaimCardView extends StatefulWidget {
  const ClaimCardView({
    super.key,
    required this.check,
    required this.openLink,
    this.grade,
    this.interrupted = false,
    this.onDelete,
  });

  final ClaimCheck check;
  final LinkOpener openLink;

  /// The known answer, in a run that has them.
  final ClaimGrade? grade;

  /// Whether this is a saved card, whose check won't finish if it hasn't yet.
  final bool interrupted;

  /// Deletes this claim, if it can be deleted here.
  final VoidCallback? onDelete;

  @override
  State<ClaimCardView> createState() => _ClaimCardViewState();
}

class _ClaimCardViewState extends State<ClaimCardView> {
  Offset _tapPosition = Offset.zero;

  String _clipboardText() {
    var res = widget.check.result;
    if (res != null) {
      var verdict = res.verdict.label;
      var confidence = res.confidence;

      final resultBuf = StringBuffer();
      for (final source in res.sources) {
        resultBuf.write("  - ${ source.title } (via ${source.url})\n");
      }

      return '''
$verdict ($confidence% confident)
  ${ widget.check.claim.text }
  ${ res.explanation }
${ resultBuf.toString().trimRight() }''';
    }

    return "waiting for verdict...";
  }

  Future<void> _showActionMenu() async {
    final overlay = Overlay.of(context).context.findRenderObject() as RenderBox;

    if (widget.check.result == null) {
      return;
    }

    final action = await showMenu<CardAction>(
      context: context,
      // Position the menu at the finger's location
      position: RelativeRect.fromRect(
        _tapPosition & const Size(1, 1),
        Offset.zero & overlay.size,
      ),
      items: const [
        PopupMenuItem(
          value: CardAction.copy,
          child: ListTile(
            leading: Icon(Icons.copy),
            title: Text('Copy'),
            contentPadding: EdgeInsets.zero,
          ),
        ),
        PopupMenuItem(
          value: CardAction.share,
          child: ListTile(
            leading: Icon(Icons.share),
            title: Text('Share'),
            contentPadding: EdgeInsets.zero,
          ),
        ),
      ],
    );

    if (!mounted || action == null) return;

    switch (action) {
      case CardAction.copy:
        await Clipboard.setData(ClipboardData(text: _clipboardText()));
        // Android 13+ shows its own clipboard confirmation; a snackbar
        // is still helpful on older versions.
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Copied to clipboard')),
        );
        break;
      case CardAction.share:
        await Share.share(_clipboardText());
        break;
    }
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final result = widget.check.result;
    final style = result == null
        ? null
        : VerdictStyle.of(result.verdict, theme.brightness);

    return Card(
      clipBehavior: Clip.antiAlias,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(
          color: style?.color ?? theme.colorScheme.outlineVariant,
          width: 1.5,
        ),
      ),
      child: InkWell(
        onTapDown: (details) => _tapPosition = details.globalPosition,
        onLongPress: _showActionMenu,
        child: Stack(
          children: [
            Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  // Keeps the label clear of the delete button.
                  Padding(
                    padding: EdgeInsets.only(right: widget.onDelete == null ? 0 : 36),
                    child: result != null && style != null
                        ? _VerdictLabel(
                            verdict: result.verdict,
                            style: style,
                            confidence: result.confidence,
                          )
                        : widget.interrupted
                        ? const _NotFinishedLabel()
                        : const _CheckingLabel(),
                  ),
                  if (widget.grade case ClaimGrade(
                    :final expected,
                    correct: final bool correct,
                  )) ...[
                    const SizedBox(height: 4),
                    _GradeLabel(expected: expected, correct: correct),
                  ],
                  const SizedBox(height: 8),
                  Text(widget.check.claim.text, style: theme.textTheme.titleMedium),
                  if (result != null) ...[
                    const SizedBox(height: 8),
                    Text(result.explanation, style: theme.textTheme.bodyMedium),
                    for (final source in result.sources)
                      _SourceLink(source: source, openLink: widget.openLink),
                  ],
                  if (widget.check.timings case final timings?) ...[
                    const SizedBox(height: 8),
                    Text(
                      'Checked in ${(timings.totalMs / 1000).toStringAsFixed(1)} s',
                      style: theme.textTheme.labelSmall?.copyWith(
                        color: theme.colorScheme.onSurfaceVariant,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            if (widget.onDelete case final onDelete?)
              Positioned(
                top: 0,
                right: 0,
                child: IconButton(
                  tooltip: 'Delete this claim',
                  icon: const Icon(Icons.delete_outline),
                  color: theme.colorScheme.onSurfaceVariant,
                  onPressed: onDelete,
                ),
              ),
          ],
        ),
      )
    );
  }
}

class _VerdictLabel extends StatelessWidget {
  const _VerdictLabel({
    required this.verdict,
    required this.style,
    required this.confidence,
  });

  final Verdict verdict;
  final VerdictStyle style;
  final int? confidence;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Icon(style.icon, color: style.color, size: 20),
        const SizedBox(width: 6),
        Flexible(
          child: Text(
            switch (confidence) {
              final confidence? => '${verdict.label} · $confidence% confident',
              null => verdict.label,
            },
            style: Theme.of(context).textTheme.labelLarge
                ?.copyWith(color: style.color, fontWeight: FontWeight.bold),
          ),
        ),
      ],
    );
  }
}

class _GradeLabel extends StatelessWidget {
  const _GradeLabel({required this.expected, required this.correct});

  final Verdict expected;
  final bool correct;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = correct ? theme.colorScheme.primary : theme.colorScheme.error;
    return Text(
      '${correct ? '✓' : '✗'} Expected ${expected.label}',
      style: theme.textTheme.labelMedium?.copyWith(color: color),
    );
  }
}

class _CheckingLabel extends StatelessWidget {
  const _CheckingLabel();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      children: [
        const SizedBox.square(
          dimension: 16,
          child: CircularProgressIndicator(strokeWidth: 2),
        ),
        const SizedBox(width: 8),
        Text(
          'Checking…',
          style: theme.textTheme.labelLarge?.copyWith(
            color: theme.colorScheme.primary,
          ),
        ),
      ],
    );
  }
}

class _NotFinishedLabel extends StatelessWidget {
  const _NotFinishedLabel();

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = theme.colorScheme.onSurfaceVariant;
    return Row(
      children: [
        Icon(Icons.hourglass_disabled, size: 20, color: color),
        const SizedBox(width: 6),
        Text(
          'Not finished',
          style: theme.textTheme.labelLarge?.copyWith(color: color),
        ),
      ],
    );
  }
}

class _SourceLink extends StatelessWidget {
  const _SourceLink({required this.source, required this.openLink});

  final Source source;
  final LinkOpener openLink;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final url = Uri.tryParse(source.url);
    return InkWell(
      onTap: url == null ? null : () => openLink(url),
      child: Padding(
        padding: const EdgeInsets.only(top: 8),
        child: Row(
          children: [
            Icon(Icons.link, size: 18, color: theme.colorScheme.primary),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                source.title,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: theme.textTheme.bodyMedium?.copyWith(
                  color: theme.colorScheme.primary,
                  decoration: TextDecoration.underline,
                ),
              ),
            ),
            if (url != null) ...[
              const SizedBox(width: 6),
              Text(
                url.host.replaceFirst(RegExp(r'^www\.'), ''),
                style: theme.textTheme.labelSmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
