import 'package:flutter/material.dart';
import 'package:truthline/features/fact_check/presentation/listening_state.dart';

/// Starts and stops listening, and says what's happening in between.
class MicButton extends StatelessWidget {
  const MicButton({
    super.key,
    required this.state,
    required this.onStart,
    required this.onStop,
  });

  final ListeningState state;
  final VoidCallback onStart;
  final VoidCallback onStop;

  @override
  Widget build(BuildContext context) {
    return switch (state) {
      ListeningState.idle => FloatingActionButton.extended(
        onPressed: onStart,
        icon: const Icon(Icons.mic),
        label: const Text('Start listening'),
      ),
      ListeningState.starting => const FloatingActionButton.extended(
        onPressed: null,
        icon: _Spinner(),
        label: Text('Connecting…'),
      ),
      ListeningState.listening => FloatingActionButton.extended(
        onPressed: onStop,
        icon: const Icon(Icons.stop),
        label: const Text('Stop'),
      ),
      ListeningState.finishing => const FloatingActionButton.extended(
        onPressed: null,
        icon: _Spinner(),
        label: Text('Finishing checks…'),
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
