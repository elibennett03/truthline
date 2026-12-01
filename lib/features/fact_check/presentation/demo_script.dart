import 'package:truthline/features/fact_check/domain/expected_claim.dart';
import 'package:truthline/features/fact_check/domain/fact_check_models.dart';

/// A scripted conversation from `docs/demo.md`, sent as if spoken when the
/// microphone can't be used (such as on a simulator). Keep the two in sync.
class DemoScript {
  const DemoScript({
    required this.name,
    required this.lines,
    required this.expectedClaims,
  });

  /// What the demo menu calls it.
  final String name;

  /// The sentences, in the order they are sent.
  final List<String> lines;

  /// The claims in [lines] and their known answers, so a run can be scored.
  final List<ExpectedClaim> expectedClaims;
}

/// Every script on the demo menu, in order.
const demoScripts = [basicDemoScript, inDepthDemoScript];

/// Plain true and false facts. The last two lines are an opinion and an
/// anecdote, which shouldn't be found at all.
const basicDemoScript = DemoScript(
  name: 'Basic facts',
  lines: [
    "Did you know the Eiffel Tower was built for the 1889 World's Fair?",
    "Apparently it's about five hundred metres tall.",
    'Mars has two moons, Phobos and Deimos.',
    'Honestly, I think Paris is the best city in the world.',
    'My brother went there last summer and loved it.',
  ],
  expectedClaims: [
    ExpectedClaim(
      text: "The Eiffel Tower was built for the 1889 World's Fair.",
      verdict: Verdict.true_,
    ),
    ExpectedClaim(
      text: 'The Eiffel Tower is about five hundred metres tall.',
      verdict: Verdict.false_,
    ),
    ExpectedClaim(
      text: 'Mars has two moons, Phobos and Deimos.',
      verdict: Verdict.true_,
    ),
  ],
);

/// Claims that are partly right or can't be settled, worded as in the
/// evaluation set (`evaluation/datasets/ground_truth/`), plus a political
/// claim with faulty reasoning to show the bias and fallacy notes. The last
/// line is an opinion, which shouldn't be found at all.
const inDepthDemoScript = DemoScript(
  name: 'Trickier claims',
  lines: [
    'Christopher Columbus discovered America in 1492.',
    'And Henry Ford invented the assembly line.',
    "Electric cars produce zero emissions, so that's the climate sorted.",
    'China already has the biggest economy in the world.',
    "Amelia Earhart's plane came down at Nikumaroro in the Pacific.",
    'Gas prices went up because the president cancelled the Keystone pipeline.',
    'Honestly, I think history was the best subject at school.',
  ],
  expectedClaims: [
    ExpectedClaim(
      text: 'Christopher Columbus discovered America in 1492.',
      verdict: Verdict.misleading,
    ),
    ExpectedClaim(
      text: 'Henry Ford invented the assembly line.',
      verdict: Verdict.misleading,
    ),
    ExpectedClaim(
      text: 'Electric cars produce zero emissions.',
      verdict: Verdict.misleading,
    ),
    ExpectedClaim(
      text: 'China already has the biggest economy in the world.',
      verdict: Verdict.misleading,
    ),
    ExpectedClaim(
      text: "Amelia Earhart's plane came down at Nikumaroro in the Pacific.",
      verdict: Verdict.unverifiable,
    ),
    ExpectedClaim(
      text: 'Gas prices went up because the president cancelled the Keystone pipeline.',
      verdict: Verdict.false_,
    ),
  ],
);
