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
        dark ? const Color(0xFF81C784) : Colors.green.shade800,
        Icons.check_circle,
      ),
      Verdict.false_ => VerdictStyle._(
        dark ? const Color(0xFFE57373) : Colors.red.shade800,
        Icons.cancel,
      ),
      Verdict.misleading => VerdictStyle._(
        dark ? const Color(0xFFFFB74D) : Colors.deepOrange.shade900,
        Icons.warning_rounded,
      ),
      Verdict.unverifiable => VerdictStyle._(
        dark ? const Color(0xFFB0BEC5) : Colors.blueGrey.shade600,
        Icons.help,
      ),
    };
  }

  final Color color;
  final IconData icon;
}
