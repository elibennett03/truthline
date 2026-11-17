import 'package:truthline/features/fact_check/domain/expected_claim.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// The demo script from `docs/demo.md`, sent as if spoken when the
/// microphone can't be used (such as on a simulator). Keep the two in sync.
const demoScript = [
  "Did you know the Eiffel Tower was built for the 1889 World's Fair?",
  "Apparently it's about five hundred metres tall.",
  'Napoleon was really short, like five foot two.',
  'Mars has two moons, Phobos and Deimos.',
  'Honestly, I think Paris is the best city in the world.',
  'My brother went there last summer and loved it.',
];

/// The claims in [demoScript] and their known answers, so a run of the script
/// can be scored. The last two lines are an opinion and an anecdote, which
/// shouldn't be found at all.
const demoExpectedClaims = [
  ExpectedClaim(
    text: "The Eiffel Tower was built for the 1889 World's Fair.",
    verdict: Verdict.true_,
  ),
  ExpectedClaim(
    text: 'The Eiffel Tower is about five hundred metres tall.',
    verdict: Verdict.false_,
  ),
  ExpectedClaim(
    text: 'Napoleon was about five foot two.',
    verdict: Verdict.misleading,
  ),
  ExpectedClaim(
    text: 'Mars has two moons, Phobos and Deimos.',
    verdict: Verdict.true_,
  ),
];
