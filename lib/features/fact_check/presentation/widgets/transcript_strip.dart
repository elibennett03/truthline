import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// The latest few lines of the live transcript, newest at the bottom.
class TranscriptStrip extends StatelessWidget {
  const TranscriptStrip({
    super.key,
    required this.segments,
    required this.listening,
  });

  /// Only the end of a long transcript is shown.
  static const shownSegments = 8;

  final List<TranscriptSegment> segments;
  final bool listening;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final recent = segments.length > shownSegments
        ? segments.sublist(segments.length - shownSegments)
        : segments;
    final text = recent.map((segment) => segment.text).join(' ');
    return Material(
      color: theme.colorScheme.surfaceContainerHighest,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(
              listening ? Icons.mic : Icons.mic_none,
              color: listening
                  ? theme.colorScheme.primary
                  : theme.colorScheme.onSurfaceVariant,
            ),
            const SizedBox(width: 12),
            Expanded(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxHeight: 72),
                // Reversed, so it stays scrolled to the newest words.
                child: SingleChildScrollView(
                  reverse: true,
                  child: Text(
                    text.isEmpty
                        ? (listening
                              ? 'Listening…'
                              : 'The transcript shows here.')
                        : text,
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: text.isEmpty
                          ? theme.colorScheme.onSurfaceVariant
                          : theme.colorScheme.onSurface,
                    ),
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
