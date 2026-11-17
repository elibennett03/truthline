import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/link_input.dart';

void main() {
  for (final (input, expected) in const [
    ('https://example.com/a?b=1', 'https://example.com/a?b=1'),
    ('  http://example.com  \n', 'http://example.com'),
    ('https://youtu.be/abc', 'https://youtu.be/abc'),
    ('www.example.com/a', 'https://www.example.com/a'),
  ]) {
    test('"$input" is a link', () {
      expect(parseLink(input), Uri.parse(expected));
    });
  }

  for (final input in const [
    '',
    'Mars has two moons.',
    'Mars',
    'See https://example.com for more.',
    'ftp://example.com/a',
    'https://',
    'mailto:a@example.com',
  ]) {
    test('"$input" is not a link', () {
      expect(parseLink(input), isNull);
    });
  }

  test('tells videos from other links', () {
    for (final video in [
      'https://www.youtube.com/watch?v=x',
      'https://m.youtube.com/watch?v=x',
      'https://youtu.be/x',
      'https://WWW.YOUTUBE.COM/watch?v=x',
    ]) {
      expect(isVideoLink(Uri.parse(video)), isTrue, reason: video);
    }
    expect(isVideoLink(Uri.parse('https://example.com/youtube.com')), isFalse);
  });
}
