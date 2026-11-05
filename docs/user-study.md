# User study protocol

A small study of how useful and how distracting Truthline is during a real
conversation (AGENTS.md section 6, issue #20). It answers two questions:

1. Do people find the claim cards useful?
2. How much do the cards distract them from the conversation?

**This is a proposal.** The team still has to settle the items under
[Decisions for the team](#decisions-for-the-team).

With this few people, the results describe what participants said. They don't
support claims about people in general, so the report shouldn't include
significance tests.

## Participants

- 8 to 10 people, in pairs. Each pair talks to each other, so the session is 2
  people and one phone.
- Nobody from the team, and nobody who has used Truthline.
- Adults who are comfortable holding a casual conversation in English, because
  speech-to-text is set to English.

## Before the session

- [ ] Run the checklist in [`demo.md`](demo.md), on the phone you'll use.
- [ ] Don't run evaluations on the same Groq key that day. The free tier covers
      about 1 to 1.5 hours of conversation a day, so plan for at most 4 pairs a
      day per key.
- [ ] Print a consent form per person (below), the topic cards and the
      questionnaire.

## Session (about 25 minutes per pair)

| Step | Time | What happens |
|---|---|---|
| Consent | 3 min | Read the consent points below, and sign |
| Introduction | 2 min | Show the screen. Say: "It listens, picks out factual claims and checks them. A check can take a while. It can be wrong." Don't demonstrate it, so nobody has seen its accuracy first |
| Conversation | 10 min | The pair chats, with the phone on the table between them and a topic card to start from |
| Questionnaire | 5 min | Each person fills it in alone, without discussing it |
| Debrief | 5 min | Ask the interview questions below, then explain which claims were planted |

The facilitator takes notes but stays out of the conversation, and only steps
in if the app fails. Note any failure and when it happened.

### Topic cards

Give each pair one card, in rotation, so that topics are spread evenly. Each
card has conversation starters that tend to bring up facts people half
remember.

- **Food and health:** Does sugar make kids hyper? Do you need 8 glasses of water a day? Does cracking your knuckles do any harm?
- **Animals:** Are bats blind? Do goldfish really have short memories? Do ostriches bury their heads?
- **History:** Who invented the light bulb? Did Vikings really wear horned helmets? How short was Napoleon?
- **Space and geography:** Can you see the Great Wall from space? What's the biggest desert? Why do we have seasons?

The pair doesn't have to stick to the card. Claims they make up themselves are
what we want to see.

## Consent points

The form must say the following. The first two are the easiest to miss:

- **Their voices leave the laptop.** Audio goes to Groq for transcription, and
  the text goes to Groq and to Tavily for fact checking. Those services are
  outside the university's control, so participants shouldn't say anything
  private.
- **What gets kept.** Truthline doesn't save audio or transcripts to disk, and
  the study won't either, but the backend's terminal shows the claims during
  the session, so close it afterwards without saving its output. Groq's and
  Tavily's own retention terms apply to what they receive. Only the questionnaire
  and the notes are kept, with no names on them.
- Taking part is voluntary, and they can stop at any time without giving a reason.
- The app can be wrong. They shouldn't rely on its verdicts.

## Questionnaire

No name on the form, only a participant number.

**Rate each from 1 (strongly disagree) to 5 (strongly agree):**

| # | Measures | Statement |
|---|---|---|
| U1 | Usefulness | The claim cards told me something I wanted to know. |
| U2 | Usefulness | The explanations were easy to understand. |
| U3 | Usefulness | The sources made me more confident in the verdicts. |
| U4 | Usefulness | I would use this app in a real conversation. |
| D1 | Distraction | I looked at the phone more than I wanted to. |
| D2 | Distraction | The app made it harder to follow what my partner said. |
| D3 | Distraction | The app interrupted the flow of our conversation. |
| D4 | Distraction | I changed what I said because the app was listening. |
| T1 | Timing | Verdicts arrived soon enough to still be useful. |
| T2 | Trust | I trusted the verdicts the app gave. |

**In your own words:**

1. What was the most useful thing the app did?
2. What was the most annoying or distracting thing about it?
3. Did any verdict seem wrong to you? Which one, and why?
4. When, if ever, would you want to use something like this?

**About you (optional):** how often do you look up facts during conversations?
Never / Sometimes / Often.

## Debrief interview

1. When did you look at the phone? What made you look?
2. Did a verdict change what either of you said next?
3. Would it be better if verdicts appeared only after the conversation?

## Reporting results

- For each statement: the number of people who chose each answer, and the
  median. Show the counts, because a mean of 3 can hide a split between 1s and 5s.
- Usefulness and distraction scores: the median per person of U1 to U4, and of
  D1 to D3. D4 is left out because it measures self-censoring rather than
  attention. Report it separately.
- Group free-text answers into themes, and quote a few, without names.
- Report what could skew the results: how many sessions had app failures, the
  verdict delay on the free tier (in the baseline, a median of about a minute,
  mostly rate-limit waiting), and that participants were strangers to the app
  and knew they were being observed.

## Decisions for the team

- [ ] **Retention terms:** check what Groq and Tavily keep, and put it on the
      consent form.
- [ ] **Ethics:** ask the professor whether the study needs university ethics
      approval. Do this before recruiting, and before anyone's audio is sent to
      an outside service.
- [ ] **Size and recruiting:** who, and how many.
- [ ] **Comparison:** this protocol has no "without the app" condition, to keep
      it short. Adding one would show how much the app changes the conversation,
      but it doubles each session.
- [ ] **Latency:** whether to run the study on a paid Groq tier, so that free-tier
      waiting doesn't dominate what people say about timing.
