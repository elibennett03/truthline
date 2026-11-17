import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/transcript_splitter.dart';

void main() {
  test('a single claim stays whole', () {
    expect(splitTranscript('  Mars has two moons. '), ['Mars has two moons.']);
  });

  test('splits at sentence ends and line breaks', () {
    expect(
      splitTranscript(
        'Is it true? Yes! It opened in 1889.\nAlice: no\n\nBob: yes',
      ),
      ['Is it true?', 'Yes!', 'It opened in 1889.', 'Alice: no', 'Bob: yes'],
    );
  });

  test('keeps decimals and URLs in one piece', () {
    expect(splitTranscript('It is 3.5 metres, see a.com/b today.'), [
      'It is 3.5 metres, see a.com/b today.',
    ]);
  });

  test('blank text has nothing to check', () {
    expect(splitTranscript(' \n\n  '), isEmpty);
  });

  test('cuts a long sentence between words, keeping every word', () {
    final words = List.generate(50, (i) => 'word$i');

    final pieces = splitTranscript(words.join(' '), maxLength: 40);

    expect(pieces.every((piece) => piece.length <= 40), isTrue);
    expect(pieces.join(' '), words.join(' '));
  });

  test('cuts a single word over the limit', () {
    expect(splitTranscript('abcdefgh ij', maxLength: 3), [
      'abc',
      'def',
      'gh',
      'ij',
    ]);
  });
}
