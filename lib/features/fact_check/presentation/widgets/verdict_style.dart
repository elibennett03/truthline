import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// How a verdict looks. Each has an icon and its label as well as a colour,
/// so the colour is never the only cue.
class VerdictStyle {
  const VerdictStyle._(this.color, this.icon);

  /// The style for [verdict], with colours that read well on [brightness].
  factory VerdictStyle.of(Verdict verdict, Brightness brightness) {
    final dark = brightness == Brightness.dark;
    return switch (verdict) {
      Verdict.true_ => VerdictStyle._(
        dark ? Colors.green.shade300 : Colors.green.shade800,
        Icons.check_circle,
      ),
      Verdict.false_ => VerdictStyle._(
        dark ? Colors.red.shade300 : Colors.red.shade800,
        Icons.cancel,
      ),
      Verdict.misleading => VerdictStyle._(
        dark ? Colors.orange.shade300 : Colors.deepOrange.shade900,
        Icons.warning_rounded,
      ),
      Verdict.unverifiable => VerdictStyle._(
        dark ? Colors.blueGrey.shade200 : Colors.blueGrey.shade600,
        Icons.help,
      ),
    };
  }

  final Color color;
  final IconData icon;
}
