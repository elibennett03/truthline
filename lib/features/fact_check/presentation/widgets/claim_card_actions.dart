import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:share_plus/share_plus.dart';
import 'package:truthline/features/fact_check/domain/claim_check.dart';

enum _CardAction { copy, share }

/// A finished card as plain text, for copying or sharing: the verdict, the
/// claim, the explanation and the sources. Null while it's still checking.
String? claimCardText(ClaimCheck check) {
  final result = check.result;
  if (result == null) return null;
  final confidence = result.confidence;
  final lines = [
    confidence == null
        ? result.verdict.label
        : '${result.verdict.label} ($confidence% confident)',
    '  ${check.claim.text}',
    '  ${result.explanation}',
    for (final source in result.sources)
      '  - ${source.title} (via ${source.url})',
  ];
  return lines.join('\n');
}

/// Shows a Copy / Share menu at [position] (global coordinates) for a
/// finished card. Does nothing for a card that's still checking.
Future<void> showClaimCardActions(
  BuildContext context,
  Offset position,
  ClaimCheck check,
) async {
  final text = claimCardText(check);
  if (text == null) return;
  final overlay = Overlay.of(context).context.findRenderObject()! as RenderBox;
  final at = position & const Size(1, 1);
  final action = await showMenu<_CardAction>(
    context: context,
    position: RelativeRect.fromRect(at, Offset.zero & overlay.size),
    items: const [
      PopupMenuItem(
        value: _CardAction.copy,
        child: ListTile(
          leading: Icon(Icons.copy),
          title: Text('Copy'),
          contentPadding: EdgeInsets.zero,
        ),
      ),
      PopupMenuItem(
        value: _CardAction.share,
        child: ListTile(
          leading: Icon(Icons.share),
          title: Text('Share'),
          contentPadding: EdgeInsets.zero,
        ),
      ),
    ],
  );
  if (!context.mounted) return;
  switch (action) {
    case _CardAction.copy:
      await Clipboard.setData(ClipboardData(text: text));
      if (!context.mounted) return;
      ScaffoldMessenger.maybeOf(context)
          ?.showSnackBar(const SnackBar(content: Text('Copied to clipboard')));
    case _CardAction.share:
      // iPads anchor the share sheet to a point on screen.
      await SharePlus.instance.share(
        ShareParams(text: text, sharePositionOrigin: at),
      );
    case null:
      break;
  }
}
