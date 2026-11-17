import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/claim_similarity.dart';

/// Shared with `evaluation/tests/test_claim_similarity_fixture.py`, so the app
/// and the report can't drift apart.
final fixture = jsonDecode(
  File('evaluation/tests/fixtures/claim_similarity.json').readAsStringSync(),
) as Map<String, dynamic>;

void main() {
  test('uses the same thresholds as the report', () {
    expect(autoMatchSimilarity, fixture['autoMatch']);
    expect(clearMatchMargin, fixture['clearMargin']);
  });

  for (final pair in fixture['pairs'] as List<dynamic>) {
    final {'a': String a, 'b': String b, 'similarity': num similarity} =
        pair as Map<String, dynamic>;
    test('"$a" and "$b" are as alike as in the report', () {
      expect(claimSimilarity(a, b), closeTo(similarity, 1e-9));
    });
  }
}
