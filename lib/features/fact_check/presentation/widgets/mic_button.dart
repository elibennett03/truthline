import 'dart:async';

import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';

class Pulse extends StatefulWidget {
  const Pulse({
    super.key,
    required this.child,
    this.enabled = true,
    this.color,
    this.maxScale = 1.3,
    this.minOpacity = 0.1,
    this.maxOpacity = 0.35,
    this.duration = const Duration(milliseconds: 1500),
    this.fadeDuration = const Duration(milliseconds: 400),
    this.borderRadius,
  });

  final Widget child;

  /// Turns the pulse on/off. Changes fade smoothly over [fadeDuration].
  final bool enabled;

  /// Halo color.
  final Color? color;

  /// How large the halo grows relative to the child (1.3 = 30% bigger).
  final double maxScale;

  /// Halo opacity at its most and least visible points.
  final double minOpacity;
  final double maxOpacity;

  /// Length of one pulse cycle (grow, then shrink).
  final Duration duration;

  /// Length of the fade when [enabled] changes.
  final Duration fadeDuration;

  /// Null = circular halo. Set this for rounded-rectangle children.
  final BorderRadius? borderRadius;

  @override
  State<Pulse> createState() => _PulseState();
}

class _PulseState extends State<Pulse> with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _curved;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: widget.duration);
    _curved = CurvedAnimation(parent: _controller, curve: Curves.easeInOut);
  }

  /// Whether the phone asks apps to cut down on motion (and widget tests,
  /// which can't wait for a pulse that never ends).
  bool get _reduceMotion =>
      MediaQuery.maybeDisableAnimationsOf(context) ?? false;

  /// Runs the loop while enabled, unless motion is reduced.
  void _syncLoop() {
    if (_reduceMotion) {
      _controller.stop();
    } else if (widget.enabled && !_controller.isAnimating) {
      _controller.repeat(reverse: true);
    }
    // Disabling: the controller keeps running until the fade-out ends (onEnd).
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _syncLoop();
  }

  @override
  void didUpdateWidget(Pulse oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.duration != oldWidget.duration) {
      _controller.duration = widget.duration;
    }
    // Re-enabled: restart the loop (the fade-in is handled by the tween below).
    _syncLoop();
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_reduceMotion) return widget.child;
    final theme = Theme.of(context);
    final haloColor =
        widget.color ??
        theme.floatingActionButtonTheme.backgroundColor ??
        (theme.useMaterial3
            ? theme
                  .colorScheme
                  .primaryContainer // M3 FAB default
            : theme.colorScheme.secondary); // M2 FAB default

    return TweenAnimationBuilder<double>(
      // Animates 0 <-> 1 whenever `enabled` changes.
      tween: Tween<double>(end: widget.enabled ? 1.0 : 0.0),
      duration: widget.fadeDuration,
      curve: Curves.easeInOut,
      onEnd: () {
        if (!widget.enabled) _controller.stop();
      },
      builder: (context, intensity, child) {
        return Stack(
          clipBehavior: Clip.none,
          children: [
            Positioned.fill(
              child: IgnorePointer(
                child: AnimatedBuilder(
                  animation: _curved,
                  builder: (context, _) {
                    final t = _curved.value;
                    final scale = 1.0 + (widget.maxScale - 1.0) * t * intensity;
                    final opacity =
                        (widget.maxOpacity +
                            (widget.minOpacity - widget.maxOpacity) * t) *
                        intensity;
                    return Transform.scale(
                      scale: scale,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          shape: widget.borderRadius == null
                              ? BoxShape.circle
                              : BoxShape.rectangle,
                          borderRadius: widget.borderRadius,
                          color: haloColor.withValues(alpha: opacity),
                        ),
                      ),
                    );
                  },
                ),
              ),
            ),
            child!, // the child sizes the Stack and handles its own taps
          ],
        );
      },
      child: widget.child,
    );
  }
}

/// Starts and stops listening, and says what's happening in between. While
/// the last checks finish, tapping it stops waiting for them.
class MicButton extends StatefulWidget {
  const MicButton({
    super.key,
    required this.state,
    required this.onStart,
    required this.onStop,
    required this.onCancel,
  });

  final ListeningState state;
  final VoidCallback onStart;
  final VoidCallback onStop;
  final VoidCallback onCancel;

  @override
  State<MicButton> createState() => _MicButtonState();
}

class _MicButtonState extends State<MicButton> {
  final _stopwatch = Stopwatch();
  Timer? _ticker;

  @override
  void initState() {
    super.initState();
    _applyState(widget.state);
  }

  @override
  void didUpdateWidget(covariant MicButton oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.state != widget.state) {
      _applyState(widget.state);
    }
  }

  void _applyState(ListeningState state) {
    switch (state) {
      case ListeningState.starting:
        _ticker?.cancel();
        _stopwatch
          ..stop()
          ..reset();
        break;

      case ListeningState.listening:
        _stopwatch.start();
        _ticker?.cancel();
        _ticker = Timer.periodic(
          const Duration(milliseconds: 200),
          (_) => setState(() {}), // rebuild to show new elapsed time
        );
        break;

      case ListeningState.finishing:
        _stopwatch.stop();
        _ticker?.cancel();
        break;

      default:
        break;
    }
  }

  String _format(Duration d) {
    final m = d.inMinutes.remainder(60).toString().padLeft(2, '0');
    final s = d.inSeconds.remainder(60).toString().padLeft(2, '0');
    return d.inHours > 0 ? '${d.inHours}:$m:$s' : '$m:$s';
  }

  @override
  void dispose() {
    _ticker?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return switch (widget.state) {
      ListeningState.idle => FloatingActionButton.extended(
        onPressed: widget.onStart,
        icon: const Icon(Icons.mic),
        label: const Text('Start listening'),
      ),
      ListeningState.starting => const FloatingActionButton.extended(
        onPressed: null,
        icon: _Spinner(),
        label: Text('Connecting…'),
      ),
      ListeningState.listening => FloatingActionButton.extended(
        onPressed: widget.onStop,
        icon: const Icon(Icons.stop),
        label: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('Stop'),
            const SizedBox(width: 8),
            Text(_format(_stopwatch.elapsed)),
          ],
        ),
      ),
      ListeningState.finishing => FloatingActionButton.extended(
        onPressed: widget.onCancel,
        tooltip: 'Stop waiting for the last checks',
        icon: const _Spinner(),
        label: const Text('Finishing checks…'),
      ),
    };
  }
}

class _Spinner extends StatelessWidget {
  const _Spinner();

  @override
  Widget build(BuildContext context) {
    return const SizedBox.square(
      dimension: 20,
      child: CircularProgressIndicator(strokeWidth: 2),
    );
  }
}
