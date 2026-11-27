import 'package:flutter/material.dart';

/// A small bar showing a verdict's confidence, in the verdict's colour.
///
/// It sits next to the "82% confident" text, which stays the main cue, so
/// screen readers skip it.
class ConfidenceMeter extends StatelessWidget {
  const ConfidenceMeter({
    super.key,
    required this.confidence,
    required this.color,
  });

  /// From 0 to 100. Anything outside that is clamped.
  final int confidence;
  final Color color;

  static const width = 48.0;

  @override
  Widget build(BuildContext context) {
    return ExcludeSemantics(
      child: SizedBox(
        width: width,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(3),
          child: LinearProgressIndicator(
            value: confidence.clamp(0, 100) / 100,
            minHeight: 6,
            color: color,
            backgroundColor: color.withValues(alpha: 0.2),
          ),
        ),
      ),
    );
  }
}
