import 'package:flutter/material.dart';

/// Asks for what to check: a single claim, a pasted transcript or a link.
/// Closes with the text, or with nothing if the user backs out.
class TextInputSheet extends StatefulWidget {
  const TextInputSheet({super.key});

  /// About 5 minutes of conversation. Each claim uses thousands of tokens, so
  /// more than this would use up much of the free tier's daily limit at once.
  static const maxLength = 5000;

  @override
  State<TextInputSheet> createState() => _TextInputSheetState();
}

class _TextInputSheetState extends State<TextInputSheet> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      // Stay above the keyboard.
      padding: EdgeInsets.fromLTRB(
        16,
        16,
        16,
        16 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          TextField(
            controller: _text,
            autofocus: true,
            minLines: 3,
            maxLines: 8,
            maxLength: TextInputSheet.maxLength,
            decoration: const InputDecoration(
              labelText: 'Type a claim, or paste a transcript or link',
              border: OutlineInputBorder(),
            ),
          ),
          const SizedBox(height: 8),
          ListenableBuilder(
            listenable: _text,
            builder: (context, _) => FilledButton(
              onPressed: _text.text.trim().isEmpty
                  ? null
                  : () => Navigator.pop(context, _text.text),
              child: const Text('Check'),
            ),
          ),
        ],
      ),
    );
  }
}
