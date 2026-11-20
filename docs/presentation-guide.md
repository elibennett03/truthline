# Presentation guide: slide by slide

Companion to `truthline-presentation-draft.pptx`. Each section covers one slide:
what it says, how the thing works underneath, why we chose it, the caveats, and
the jargon. Read it so anyone on the team can field a question on any slide.

Sources for the facts below: `AGENTS.md`, `docs/mvp-decisions.md`, the code in
`backend/src/truthline_backend/pipeline/`, and the evaluation results in
`evaluation/results/`. All result numbers are from the **5 November baseline
run** (14 conversations, 85 claims) and are provisional.

**Contents**

1. [Title](#slide-1--title)
2. [The problem](#slide-2--the-problem)
3. [What Truthline does](#slide-3--what-truthline-does)
4. [Live demo](#slide-4--live-demo)
5. [How it works](#slide-5--how-it-works) (the big one)
6. [Why these services](#slide-6--why-these-services)
7. [Truthline as an agent](#slide-7--truthline-as-an-agent)
8. [Design decisions](#slide-8--design-decisions)
9. [Pretrained, then prompted](#slide-9--pretrained-then-prompted)
10. [Beyond the MVP](#slide-10--beyond-the-mvp)
11. [Confidence as a belief](#slide-11--confidence-as-a-belief)
12. [How we evaluated](#slide-12--how-we-evaluated)
13. [Detection finds every claim](#slide-13--detection-finds-every-claim)
14. [It catches 96% of wrong claims](#slide-14--it-catches-96-of-wrong-claims)
15. [Latency and limitations](#slide-15--latency-and-limitations)
16. [What's next](#slide-16--whats-next)
17. [Likely questions](#likely-questions-and-short-answers)
18. [Glossary](#glossary)

---

## Slide 1 · Title

**Pitch:** Truthline listens to a conversation and fact-checks it as it happens.

The two cards on the slide are mock-ups. The speaker notes say to swap in a real
phone screenshot before presenting.

---

## Slide 2 · The problem

**The hook:** "Napoleon was really short, like five foot two." Ask the room if
it's true. It's a good trick question. He was about 5'7" in modern units. The
"5'2"" figure is in *old French units* (pieds and pouces were longer than
English feet and inches), so the number is real but the conversion is wrong.
That is the point: a claim can sound right and be wrong.

**The three problems:**

- **Checking breaks the flow.** To verify something you leave the conversation,
  open a browser and read. So most people don't.
- **Most claims go unchecked.** Confident mistakes get repeated as fact.
- **Not just true or false.** Many claims are half right (Napoleon's height) or
  can't be settled at all. A binary true/false checker would be wrong a lot,
  which is why we have four verdicts.

---

## Slide 3 · What Truthline does

One sentence: it listens, picks out the *factual claims*, checks each against
the web, and shows a card.

**The four verdicts** (fixed by the team; never add or rename one):

| Verdict | Meaning |
|---|---|
| True | The evidence supports it |
| False | The evidence contradicts it, and no real part of the claim holds |
| Misleading | Partly right, or right but framed wrongly (exaggerated, missing context, cherry-picked, out of date) |
| Unverifiable | The evidence can't settle it (sources don't cover it, experts still dispute it, or it's too vague) |

**The example card** (Henry Ford and the assembly line) shows what a card has:
the claim *rewritten to stand alone*, the verdict, a short explanation (the
prompt caps it at two short sentences), tappable source links, and a
confidence figure.

**Caveats to know:**

- Opinions ("Paris is the best city"), small talk and personal anecdotes get
  **no card**. Only checkable factual claims do.
- The card says "confident", **not** "accurate", because the confidence isn't a
  measured accuracy (see slide 11).

---

## Slide 4 · Live demo

Two scripts, run from the app's demo-script button (text goes straight to the
pipeline and skips speech-to-text) or read aloud into the mic.

- **Basic facts:** should mostly be easy. Includes an opinion and an anecdote to
  show that *no card* appears.
- **Trickier claims:** Columbus, Ford, electric cars, China's economy are
  *Misleading*; Earhart's crash site is *Unverifiable*.

**Be ready for a miss.** Misleading and Unverifiable are exactly the verdicts
the pipeline gets wrong most (slide 14). If one comes out wrong, that's a
natural lead-in to the results. Have the backup recording ready.

**Practical notes:** the backend must be running (`uvicorn` on the laptop) and
the phone must reach it (LAN IP, or `adb reverse tcp:8000 tcp:8000` over USB).
Free-tier rate limits mean a verdict can take many seconds (slide 15), so
don't panic if a card sits on "checking".

---

## Slide 5 · How it works

The core slide. Read it left to right. The phone only *captures* and
*displays*. Everything clever runs on the Python backend.

### 5.1 Phone app and the three inputs

- **Microphone**: raw audio is streamed up to the backend.
- **Typed or pasted text**: sent as text, skipping speech-to-text.
- **Web or YouTube link**: the backend asks Tavily's *Extract* API to pull the
  page's text (the backend never fetches the URL itself), then the app sends
  that text like typed text.

Key design rule: **every input ends up as transcript text before claim
detection.** Stages after the transcriber don't care where the text came from.

### 5.2 The audio format: 16 kHz, mono, PCM16

- **PCM** (pulse-code modulation) is *raw, uncompressed* audio: just a list of
  numbers measuring the sound wave.
- **16 kHz** means 16,000 measurements ("samples") per second.
- **16-bit** means each sample is a 2-byte integer (signed, little-endian).
- **Mono** means one channel.
- Data rate: 16,000 × 2 bytes = **32 KB/s** (about 1.9 MB/min). Small enough for
  Wi-Fi, no compression needed.

**Why these settings:**

- **Whisper works at 16 kHz.** It resamples whatever it gets to 16 kHz, so
  sending more (44.1 or 48 kHz, as on a normal recording) would just waste
  bandwidth.
- **Human speech lives below about 8 kHz**, and by the Nyquist rule 16 kHz
  captures everything up to 8 kHz. Music would need more; speech doesn't.
- **The voice-activity detector (VAD) accepts it** (it supports 8, 16, 32 and
  48 kHz, in 10, 20 or 30 ms frames).
- **No encoding on the phone**: raw PCM means no codec to install or decode,
  no encoding delay and nothing to go wrong. The `record` Flutter package can
  output it directly. The cost is bandwidth, which doesn't matter on a LAN.
- **Mono** because there's one speaker's worth of signal; stereo would double
  the data for nothing.

### 5.3 The WebSocket

A **WebSocket** is a long-lived two-way connection between the app and the
backend, opened once and kept open. Normal HTTP is request→response: the client
asks, the server answers, done. We need the opposite:

- The app **streams audio up continuously** (binary frames).
- The backend **pushes results down whenever they're ready** (JSON text
  frames), without the app asking. Claims appear and update on their own.

HTTP polling would add delay and overhead and is clumsy for streaming audio.
WebSockets are built for exactly this and are supported natively by FastAPI and
by Dart's `web_socket_channel`.

**The protocol (`/ws/fact-check`):**

- App → backend: binary PCM16 frames, then `{"type": "stop"}`. Typed text goes
  as `{"type": "text", "text": "..."}`.
- Backend → app: JSON messages tagged by `type`: `transcriptSegment`,
  `claimDetected` (status "checking"), `claimVerified` (the verdict and
  timings), `error`.
- When every claim has a verdict, the backend closes with code **1000**
  (normal). A fatal error closes with **1011**. If the app disconnects early,
  all in-flight work is cancelled.
- Why the backend closes only after all claims have verdicts: stopping the mic
  must not lose the last few claims.

**Why a shared example file?** `backend/tests/fixtures/stream_messages.json`
holds one message of each kind. The backend tests check the Pydantic models
still write exactly that, and the Dart tests parse the same file. So if one
side changes the format without the other, a test fails.

### 5.4 Chunking, and why at pauses

Whisper takes **files**, not a live stream, so we must cut the stream into
pieces ("chunks") and transcribe each one. *Where* we cut matters:

- **Fixed-length cuts (say, every 5 s) slice through words and sentences.**
  Half a word becomes garbage, and a claim split across two chunks can't be
  detected cleanly.
- **Cutting at natural pauses** keeps sentences whole. It also means **silence
  is never sent for transcription**, which saves rate limit and avoids
  Whisper's known habit of hallucinating text from silence or noise.
- **A 10 s cap** guarantees that a speaker who never pauses still gets
  transcribed. The next chunk carries straight on. It also bounds latency: we
  never wait longer than 10 s for a chunk to close.

**How it's done (`pipeline/pause_chunker.py`):**

- **WebRTC VAD** (voice activity detection, the open-source detector from
  Google's WebRTC) classifies each 30 ms frame as speech or not. We use
  aggressiveness **3** (the strictest 0 to 3). On a real recording, lower
  settings missed the short gaps between sentences and fell back to 10 s cuts.
- A chunk **starts** when most of the last 300 ms is speech. That 300 ms
  "pre-roll" is kept so the first word isn't clipped.
- A chunk **ends** after **500 ms** of silence, or at 10 s.
- Chunks with under 250 ms of speech (coughs, clicks) are dropped.
- Each chunk is wrapped in a WAV header and sent to Whisper.

**Caveats:** VAD isn't perfect. Noisy rooms or someone talking without pauses
produce 10 s cuts, which can split a claim. The claim detector has a rule for
this: leave a sentence that a chunk cuts off for the next chunk.

### 5.5 Speech-to-text: Whisper large-v3

**Whisper** is OpenAI's open-source speech recognition model. `large-v3` is the
biggest, most accurate public version. We call it through Groq (see slide 6),
so there's nothing to host or train.

**Prompt trick:** each call passes the last **200 characters** of the transcript
so far as Whisper's `prompt`. This nudges it to spell names and terms
consistently across chunks (so "Phobos" doesn't become "Fobos" in chunk 4).

### 5.6 Claim detection (LLM, `gpt-oss-120b`)

An LLM is prompted to find *checkable factual claims* in each new transcript
segment. Details:

- **Context:** the previous **3 segments** are included so "it", "that year" or
  "its designer" can be resolved. The last 20 claims already found are included
  so it doesn't repeat itself.
- **Rewritten to stand alone:** "It was built in 1889" becomes "The Eiffel
  Tower was built in 1889". Each claim must make sense alone, because it's
  searched and verified in isolation.
- **Skips** opinions, small talk and anecdotes.
- **Repeats** (exact, ignoring case and punctuation) are dropped in code.
  There's **deliberately no fuzzy matching**: "built in 1889" and "built in
  1887" are 97% similar but are different claims.
- **Batching:** if segments queue up behind a slow call (rate limits), they're
  detected together, up to 2,000 characters. Otherwise detection would fall
  further and further behind live speech.

### 5.7 Search and verify, one task per claim

Each detected claim gets its **own async task** (Python `asyncio`), so claims
are checked in parallel and one slow claim doesn't block others.

1. **Search (Tavily):** up to 5 results per claim, each with the most relevant
   snippet already extracted (no scraping).
2. **Verify (`gpt-oss-120b`):** the LLM gets the claim and the numbered results
   and returns a verdict, a short explanation, **which result numbers it
   relied on**, and a 0–100 confidence.

Rules baked into the verifier prompt: judge *only* by the sources (general
knowledge may only be used to understand them); if they don't cover the claim,
the verdict is Unverifiable; a wrong number, date, name or place makes a claim
false (or misleading if it's close and the gist holds).

**Failures never leave a claim hanging.** If search fails, no sources are found,
or the LLM errors or returns junk, the claim gets an *Unverifiable* verdict
with the reason. If the LLM quota is used up (`LlmQuotaError`), one error
message is sent and the session stops making API calls.

### 5.8 The LLM settings (bottom bar of the slide)

#### What `openai/gpt-oss-120b` means

- **`gpt-oss`**: OpenAI's open-weight model family, released August 2025 under
  the permissive Apache 2.0 licence. "Open-weight" means the trained model
  files are public, so *anyone can host it*. That's why Groq can serve it.
- **`120b`**: roughly **120 billion parameters** (the learned numbers inside the
  network). It's a **mixture-of-experts** (MoE) Transformer: for each token only
  a small fraction (about 5 billion) of the parameters are active, so it's much
  faster and cheaper than a 120B "dense" model while keeping most of the
  quality.
- **A reasoning model**: it can "think" before answering. That's what the
  reasoning-effort setting controls.
- `openai/` in the ID is just Groq's naming for the publisher.
- The smaller sibling is `gpt-oss-20b`.

#### Why this model

From the 21 Oct prototype test on Groq's free tier (only three chat models were
available: `gpt-oss-120b`, `gpt-oss-20b`, `qwen3.8-27b`):

| Model | Result |
|---|---|
| gpt-oss-120b | Found every planted claim, resolved "it", skipped opinions, 3/3 verdicts correct, ~0.5–1.3 s per call |
| gpt-oss-20b | Listed an anecdote as a claim; one call failed with a JSON error even in strict mode |
| qwen3.8-27b | Found no claims at all |

All three had the same free limits, so quality decided it. One model serves
both LLM stages to keep the later provider comparison simple (each stage takes
its own `JsonLlm`, so detection could move to a different model if needed).

#### Why Groq instead of OpenAI's API directly

- **`gpt-oss` isn't an OpenAI API product.** Because the weights are open, you
  run it on a host. Groq is one such host, so asking "why not OpenAI directly" is
  slightly off: OpenAI's own API serves their closed GPT models, which we'd
  have to pay for.
- **Free, no credit card.** Groq's free tier covers both the LLM and Whisper
  on one key. This was a hard constraint (the team has no budget).
- **Fast.** Groq runs models on its own inference chips (LPUs), so calls took
  about a second. That matters for a live tool.
- **One vendor, one key** for LLM and speech-to-text.
- **The cost:** strict free-tier rate limits (slide 6), and we depend on a
  third-party host. The `JsonLlm` interface exists so another provider can be
  swapped in and compared after the MVP.

#### Temperature 0

**Temperature** controls how random the model's word choices are. At high
temperature it samples more adventurous words (creative writing). At **0** it
always picks the most likely next token ("greedy").

We want:

- **Consistency**: a fact checker shouldn't give different verdicts on
  different attempts.
- **Repeatable evaluation**: runs can be compared fairly after a prompt change.

**Caveat:** temperature 0 makes output *nearly* deterministic, not perfectly.
GPU maths and server-side batching can still cause small differences between
runs.

#### Reasoning effort: low

gpt-oss can spend extra "thinking" tokens working through a problem before it
answers. The setting is `low`, `medium` or `high`. We chose **low**:

- **Rate limits.** The free tier allows 8,000 tokens/min. Thinking tokens count,
  so more reasoning means fewer claims per minute and more waiting.
- **Latency.** Each call stays around a second.
- **We tested it.** Detection at `medium` fixed a few anecdote and pronoun slips,
  but added extras elsewhere, cost ~20% more tokens and ~0.4 s per call. No
  clear win, so both stages stay on `low`.
- The tasks are short and well-specified (extract claims; judge against
  provided snippets), so they don't need deep multi-step reasoning.

**Caveat:** a higher effort *might* help the verifier separate Misleading from
False. We haven't tested that on the evaluation set. It's a candidate for the
"tune the verifier" step.

#### Strict JSON-schema structured outputs

We need the model's reply to be **machine-readable**, not prose. So we hand the
API a **JSON schema** (a formal description of the allowed shape: field names,
types, allowed values such as the four verdicts) and set `strict: true`. The
provider then **constrains generation** so the output must match the schema.

- Without it, the model might add chatter, forget a field, or write "Mostly
  true" as a verdict. Each of those would crash parsing or break the UI.
- The schema is **generated from a Pydantic model** in the code, so the schema,
  parsing and validation are one definition (`AGENTS.md` section 2.2).
- Keeps the four verdicts a closed set at the model level.

**Caveats:** strict mode guarantees *shape*, not *truth*. The model can still be
wrong. Groq can also still reject a generation with a 400 error (we saw
`json_validate_failed` on the 20b model). We turn that into an `LlmError`, and
the claim becomes Unverifiable.

### 5.9 Rate limiting

Groq and Tavily's free tiers cap requests and tokens. A shared limiter per
API key and model (`rate_limit.py`) makes calls **wait instead of fail**. We use
**token buckets**, which refill continuously the way Groq does (an earlier
sliding-window limiter caused a 52 s stall in a smoke test; the bucket cut it
to 5.7 s). Tokens are estimated before each call as prompt characters ÷ 4 plus
120 for the reply.

---

## Slide 6 · Why these services

**Groq (LLM and speech-to-text)**

- Free with no card.
- Of the three chat models available, only `gpt-oss-120b` found every planted
  claim and gave correct verdicts (see the table in 5.8).

**Free limits, in plain terms:**

- `gpt-oss-120b`: 30 requests/min, 1,000/day, 8,000 tokens/min, 200,000
  tokens/day.
- Whisper: 20 requests/min, 2 hours of audio per hour, 8 hours/day.
- **Why 1,000 requests/day is "1–1.5 hours of conversation per key":** each
  detected claim costs one detection call plus one verification call, and dense
  speech produces many claims. Each teammate's key has its own quota.

**Tavily (web search)**

- **Built for LLM retrieval**: each result comes with the relevant snippet, so
  there's no scraping step.
- **Free, no card**: 1,000 credits a month (a basic search costs 1), 100
  requests/min.
- **Alternatives ruled out:** Bing Search API (retired Aug 2025), Brave (free
  tier needs a card), Google Programmable Search (whole-web option being
  withdrawn), DuckDuckGo (no official API), Serper/SerpAPI/Exa (one-off or tiny
  credit), Groq's built-in browser search (would fold retrieval into the
  verifier and break the swappable-stage design).

**Why the 66 s median?** "Calls over the limit wait instead of failing, and that
waiting is most of the 66 s median." The model itself answers in ~1 s. The
rest is the limiter holding calls back. This is a free-tier artefact, not a
compute limit. A paid tier would be much faster.

---

## Slide 7 · Truthline as an agent

Course link: *Intelligent Agents*. To design a rational agent you specify its
**task environment** with **PEAS**, then classify the environment.

| Letter | Truthline |
|---|---|
| **P**erformance measure | Claim detection precision and recall, verdict accuracy, time to verdict (the same measures the evaluation reports) |
| **E**nvironment | A live conversation plus whatever web sources search can reach |
| **A**ctuators | Claim cards: verdict, explanation, sources, confidence |
| **S**ensors | Microphone audio, or typed, pasted or linked text |

**Environment properties:**

- **Partially observable**: it only hears what's said, and search finds only
  part of what's known. (It can't see the speaker's context or all the evidence.)
- **Dynamic**: the conversation keeps going while a claim is checked, which is
  why latency matters (66 s median). A static environment would wait for us.
- **Mostly episodic**: each claim is checked on its own. "Mostly" because
  detection uses the last 3 transcript segments as context, so there's a small
  carry-over.

Be ready to say what we *didn't* claim: we don't call it a learning agent or
claim it plans ahead. It's a pipeline reacting to percepts.

---

## Slide 8 · Design decisions

1. **Keys stay on the backend.** Anything inside a mobile app binary can be
   extracted by anyone. So the app is a "thin client": it never calls an LLM,
   search or STT API itself. Keys live in a git-ignored `backend/.env`.
2. **Swappable stages.** Each stage (`Transcriber`, `ClaimDetector`,
   `EvidenceRetriever`, `ClaimVerifier`) is an abstract base class
   (`pipeline/stages.py`); the LLM goes through `JsonLlm`. A different model or
   provider is a new subclass, with no changes to the app or other stages. That's
   what makes the post-MVP comparisons cheap, and it lets the evaluation scripts
   run the pipeline headless.
3. **One full pipeline first.** Professor feedback: build one complete
   end-to-end solution with the top option at every stage, and only then
   compare alternatives. We did not build a second option for any stage.

Other decisions worth knowing: WebSocket transport, plain `ChangeNotifier` for
app state (no package), manual JSON serialization in Dart, demos run on a
laptop on the LAN.

---

## Slide 9 · Pretrained, then prompted

Course link: *Neural networks*.

- **Whisper** is an **encoder–decoder Transformer**: the encoder turns audio into
  a representation, the decoder writes the text. We use it as is and train
  nothing. (Note: that Whisper is encoder–decoder is outside knowledge, not
  from class.)
- **gpt-oss-120b** is a pretrained Transformer. We steer it with **prompts** and
  strict JSON schemas rather than **fine-tuning** (continuing training on our
  own data).
- Quote: "Prompting replaced fine-tuning for many uses." We had no labelled
  training data and no budget to fine-tune, and prompting got recall to 100%.
- **What we inherit:** language models can be *untruthful* (they can state wrong
  things confidently, which is why RLHF was introduced). Our mitigation is
  **grounding**: each verdict is based on retrieved search results, not on the
  model's memory. We still inherit its biases and weak spots: the verifier calls
  Misleading claims False (14 of 23).

**Jargon:** *Transformer* = the attention-based network architecture behind
modern LLMs. *Pretrained* = already trained on huge data by someone else.
*Fine-tuning* = further training for a specific task. *RLHF* = reinforcement
learning from human feedback, used to make models more helpful and truthful.

---

## Slide 10 · Beyond the MVP

Added after the live-audio pipeline worked end to end.

- **Text and links**: reuse the same pipeline after speech-to-text. Links go
  through Tavily Extract (`POST /link-text`).
- **Saved history**: past fact checks are kept in one JSON file on the phone
  (the newest 50 sessions), grouped by conversation. The backend keeps no
  history. This replaced the original "no persistence for the MVP" decision.
- **Verdict confidence**: the LLM's 0–100 number, reduced by up to 30% when the
  best cited source is low-rated, using the Lin et al. (2023) domain ratings.
  Details on slide 11.
- **Light and dark themes**: match the phone, or set it yourself.

---

## Slide 11 · Confidence as a belief

Course link: *Uncertainty*. In class, a probability expresses a **degree of
belief**, and such values can be verified by testing. **Practical ignorance**
(why pure logic fails) means the facts needed to decide aren't available.
"Unverifiable" is exactly that: the evidence to settle it isn't there.

**How the number is built:**

1. The LLM outputs its own 0–100 confidence.
2. **Weak evidence lowers it by up to 30%.** The factor is the *best cited site's*
   quality rating (Lin et al. 2023, a published dataset of domain
   credibility ratings; used because Ground News has no public API), and a bit
   lower when there's only one source. Good sources leave the number alone.
3. **Unverifiable keeps the LLM's number**, and a failed check shows none.

**Caveats (be upfront):**

- It is **a belief, not a measured probability.** The LLM's self-reported number
  isn't calibrated, and the 30% discount is a judgement call, not a fitted
  value.
- So the card says **"confident", not "accurate"**.
- `score_run.py` reports verdict accuracy broken down by confidence to test
  whether higher confidence really goes with being right.
- **Do not call it Bayesian.** We don't implement Bayes' rule.

---

## Slide 12 · How we evaluated

- **Set:** 14 conversations, chatbot-generated with mixed facts and evidence (the
  professor said that's acceptable), with **85 planted claims** and known
  answers: 22 true, 25 false, 23 misleading, 15 unverifiable.
- **Three measurements:**
  - *Detection:* does it find the planted claims, and only real claims?
    (**recall** and **precision**)
  - *Verdicts:* does each found claim get the right verdict?
  - *Latency:* time from a claim being said to its verdict.
- **Tune/held-out split:** prompts were tuned on 7 conversations; the other 7
  were kept back for reporting. This prevents fooling ourselves by tuning on
  the test data (**overfitting** to the evaluation).
- **How it runs:** the scripts call the backend pipeline directly on conversation
  text (no app, no HTTP). Scripts live in `evaluation/scripts/`.

**Caveats:** the labels were written by **one person** and not independently
reviewed. The conversations are scripted/generated, not real live speech. (A
later run on the held-out half exists in `evaluation/results/20261110T173132Z`,
but the slides use the 5 Nov baseline.)

---

## Slide 13 · Detection finds every claim

- **Recall 100%:** 85 of 85 planted claims were found. *Recall* = of the real
  claims, how many did we find.
- **Precision 92.4%:** 85 of 92 found claims were planted. *Precision* = of the
  claims we flagged, how many were real.
- **The 7 extras:** 3 were repeats of a claim already found, 4 were remarks that
  aren't claims. None was a false detection of a real *fact*.

Why this matters: a missed claim is silently unchecked, which is worse than an
extra card. The detector is tuned to lean towards finding things.

**Caveat:** the 95% confidence interval for recall is 96–100%. "100%" on 85
items doesn't prove perfection.

---

## Slide 14 · It catches 96% of wrong claims

Two ways to score the same run:

- **The user-facing measure (headline):** of the 48 False or Misleading claims,
  **46 were flagged** as False or Misleading (96%). **0 of 25** False claims were
  called True and **0 of 22** True claims were wrongly flagged. "Did the user
  get warned about a wrong claim?" is what the user cares about.
- **The strict measure:** the exact label out of four is **64.7%** (55 of 85,
  95% CI 54–74%).

**The gap:** mostly Misleading called False (14 of 23). The user is still told
the claim is wrong, with a correct explanation, but the label is too harsh.

**Confusion matrix** (rows = expected, columns = given; true / false /
misleading / unverifiable):

| Expected ↓ | True | False | Misleading | Unverifiable |
|---|---|---|---|---|
| True (22) | 22 | 0 | 0 | 0 |
| False (25) | 0 | 25 | 0 | 0 |
| Misleading (23) | 2 | 14 | 7 | 0 |
| Unverifiable (15) | 3 | 3 | 8 | 1 |

**The real weakness is open questions:** 14 of 15 Unverifiable claims got a firm
verdict. The model tends to give *an* answer rather than say "the evidence
can't settle this". The verifier prompt has since been changed to target
Misleading vs False and Unverifiable (the prompt now includes explicit rules for
both), but those changes are not reflected in the slide numbers.

**Don't oversell:** "96%" is a lenient measure. Lead with it, but say the strict
number too.

---

## Slide 15 · Latency and limitations

- **66 s median** from a claim to its verdict. The chart shows median seconds
  per stage. Verification dominates, and it is mostly *waiting on free-tier rate
  limits*, not compute (one LLM call is about a second). With paid limits, this
  would be far lower.
- Definition: `totalMs` runs from the claim's audio chunk ending (or the segment
  reaching detection in the evaluation) to its verdict. Per-stage timings
  (`transcriptionMs`, `detectionMs`, `retrievalMs`, `verificationMs`) are on
  every `claimVerified` message.

**Limitations (say them plainly):**

- **Labels written by one person**, not independently reviewed.
- **Android only**: never tested on iOS (it needs a Mac to build).
- **No user study**: dropped because the team lacks the time and people. So
  usefulness and distraction aren't measured.

Other limits worth knowing if asked: the free-tier quota (about 1–1.5 hours of
conversation per key per day), strict reliance on web snippets (not full page
reading), and the evaluation uses generated rather than real conversations.

---

## Slide 16 · What's next

1. **Tune the verifier**: teach it to tell Misleading from False and to say
   Unverifiable. Follows directly from slide 14.
2. **Test without web search**: does retrieval actually improve verdicts over the
   LLM alone? (The "LLM without retrieval" baseline in the proposal.)
3. **Try a second LLM**: compare another provider on the same evaluation set
   (made easy by `JsonLlm`).
4. **Bias and fallacies**: flag loaded framing and faulty reasoning *alongside*
   verdicts, as a separate output type (not new verdicts). This is the stretch
   goal.

---

## Likely questions and short answers

- **Why not train our own model?** No labelled data, no budget or GPUs, and
  prompting a strong pretrained model already got 100% detection recall.
- **Why not run Whisper on the phone?** Possible (and listed as an alternative),
  but the team decided one full pipeline first. Groq's hosted Whisper is the
  priority-1 option and it's fast and free.
- **Is it real-time?** Streaming, yes: cards appear as claims are detected and
  update in place. But verdicts take a median of 66 s on the free tier.
- **What about wrong or biased sources?** Confidence drops for low-rated
  domains, but the search is only as good as Tavily's results. It's a known
  limitation.
- **Can it be wrong?** Yes. 46 of 48 wrong claims were flagged, but exact labels
  were right 64.7% of the time. That's why cards show sources so people can check.
- **Why four verdicts rather than true/false?** Real claims are often half-true or
  unsettleable (slide 2).
- **What if the API quota runs out?** The session sends one error and stops
  making calls; claims already detected still get Unverifiable verdicts. It
  doesn't crash.
- **Could someone steal our API keys?** No: they're only on the backend, never
  in the app.
- **Privacy?** Audio and text go to Groq and Tavily to be processed. There's no
  backend history. Only the phone stores past sessions.

---

## Glossary

- **Async / asyncio**: Python's way of handling many waiting tasks (network
  calls) at once without threads.
- **Chunk**: a short piece of audio cut from the stream, sent to Whisper.
- **Confusion matrix**: a table of expected vs actual labels.
- **Fine-tuning**: further training of a pretrained model on specific data.
- **Grounding**: basing an LLM's answer on retrieved documents rather than its
  memory.
- **JSON schema**: a formal description of the allowed shape of a JSON
  document.
- **LPU**: Groq's custom inference chip.
- **Mixture-of-experts (MoE)**: a model that activates only part of its
  parameters for each token.
- **PCM16**: uncompressed audio with 16-bit samples.
- **Precision / recall**: of what we flagged, how much was right / of what was
  there, how much we found.
- **Pydantic**: Python library for typed data models and validation; the source
  of truth for our JSON formats.
- **Rate limit**: a cap on requests or tokens per minute/day.
- **Retrieval**: searching for external evidence to feed the model.
- **Token**: a chunk of text (about 4 English characters) that LLMs read and
  write; limits are measured in them.
- **Token bucket**: a rate limiter that refills continuously and lets you spend
  what's in the bucket.
- **Transformer**: the neural-network architecture behind modern LLMs and
  Whisper.
- **VAD**: voice activity detection, deciding if an audio frame contains speech.
- **WebSocket**: a persistent two-way connection between client and server.
