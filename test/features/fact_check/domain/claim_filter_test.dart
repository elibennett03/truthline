import 'package:flutter_test/flutter_test.dart';
import 'package:truthline/features/fact_check/domain/claim_filter.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';
import 'package:truthline/features/fact_check/domain/fact_check_session.dart';

import '../fake_fact_check_repository.dart';

void main() {
  final claims = const FactCheckSession()
      .apply(detected('t', 'True claim.'))
      .apply(detected('f', 'False claim.'))
      .apply(detected('m', 'Misleading claim.'))
      .apply(detected('u', 'Unverifiable claim.'))
      .apply(detected('c', 'Checking claim.'))
      .apply(verified('t', Verdict.true_))
      .apply(verified('f', Verdict.false_))
      .apply(verified('m', Verdict.misleading))
      .apply(verified('u', Verdict.unverifiable))
      .claims;

  test('empty selection returns all claims', () {
    expect(ClaimFilter.apply(claims, const {}), claims);
  });

  test('single verdict filter returns only matching claims', () {
    final result = ClaimFilter.apply(claims, {ClaimFilter.false_});
    expect(result.map((c) => c.claim.id), ['f']);
  });

  test('checking filter returns only claims without a verdict', () {
    final result = ClaimFilter.apply(claims, {ClaimFilter.checking});
    expect(result.map((c) => c.claim.id), ['c']);
  });

  test('multiple filters return matching claims in original order', () {
    final result = ClaimFilter.apply(claims, {
      ClaimFilter.false_,
      ClaimFilter.misleading,
    });
    expect(result.map((c) => c.claim.id), ['f', 'm']);
  });

  test('returns empty list when no claims match the selected filter', () {
    final onlyTrue = claims.where((c) => c.claim.id == 't').toList();
    expect(ClaimFilter.apply(onlyTrue, {ClaimFilter.false_}), isEmpty);
  });
}
