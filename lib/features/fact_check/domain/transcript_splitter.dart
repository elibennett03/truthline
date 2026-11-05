final _sentenceBreak = RegExp(r'(?<=[.!?])\s+|\s*\n\s*');
final _whitespace = RegExp(r'\s+');

/// Splits typed or pasted text into pieces to check one after another, like
/// the chunks of a live transcript: one per sentence or line, and none longer
/// than [maxLength].
///
/// A sentence over the limit (a transcript with no punctuation, say) is cut
/// between words. The claim detector completes a claim cut this way when the
/// rest of it arrives.
List<String> splitTranscript(String text, {int maxLength = 500}) => [
  for (final sentence in text.trim().split(_sentenceBreak))
    if (sentence.trim().isNotEmpty) ..._wrap(sentence.trim(), maxLength),
];

Iterable<String> _wrap(String sentence, int maxLength) sync* {
  var line = '';
  for (var word in sentence.split(_whitespace)) {
    if (line.isNotEmpty && line.length + 1 + word.length > maxLength) {
      yield line;
      line = '';
    }
    // A single word over the limit has nowhere to break but inside it.
    while (word.length > maxLength) {
      yield word.substring(0, maxLength);
      word = word.substring(maxLength);
    }
    line = line.isEmpty ? word : '$line $word';
  }
  if (line.isNotEmpty) yield line;
}
