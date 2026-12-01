# Demo checklist

How to demo Truthline live: the backend on a laptop, the app on a phone or
emulator (AGENTS.md 2.1). First-time setup is in [`setup.md`](setup.md); this
page is only what to do on the day.

## The day before

- [ ] Pull `main`, then run `uv sync` in `backend/` and `flutter pub get` at the root.
- [ ] `backend/.env` has `GROQ_API_KEY` and `TAVILY_API_KEY` (setup.md section 2).
- [ ] Do a full run of the script below on the device you'll demo with.
- [ ] Don't use the keys heavily that day. The free Groq tier covers about
      1–1.5 hours of conversation a day per key.

## Right before the demo (5 minutes)

1. Join the laptop and phone to the same network, or plug the Android phone in over USB.
2. Start the backend from `backend/`:

   ```bash
   uv run uvicorn truthline_backend.api.app:app --host 0.0.0.0 --port 8000
   ```

3. Open `http://localhost:8000/health`. It should say `{"status":"ok"}`.
4. Connect the device and start the app with the right `BACKEND_URL`
   (the table in setup.md section 4):
   - Android over USB: `adb reverse tcp:8000 tcp:8000`, then
     `flutter run --dart-define=BACKEND_URL=http://127.0.0.1:8000`
   - Android emulator: `flutter run` (it uses `10.0.2.2:8000`). Turn on
     Microphone → "Virtual microphone uses host audio input".
   - iOS simulator: `flutter run --dart-define=BACKEND_URL=http://127.0.0.1:8000`
5. Keep the backend terminal visible. It logs every stage as it happens.

## Script

Tap **Start listening** and read this aloud, pausing briefly between sentences.
No working mic (on a simulator, say)? Tap the **▷ button** at the top right
instead and pick **Basic facts**: it starts a session and sends these
sentences for you, 2 seconds apart, skipping speech-to-text. The microphone
stays off, so room noise and talking over it add nothing. Then tap **Stop**.

A ▷ run also scores itself against the known answers in `demo_script.dart`.
Each card shows the expected verdict with a ✓ or ✗, and a banner shows the
total, such as "2 of 3 verdicts correct (67%)", with claims missed and extra
claims found once the session ends. A spoken run shows no scores.

> "Did you know the Eiffel Tower was built for the 1889 World's Fair?
> Apparently it's about five hundred metres tall.
> Mars has two moons, Phobos and Deimos.
> Honestly, I think Paris is the best city in the world.
> My brother went there last summer and loved it."

Tap **Stop**. What to point out:

| Line | Expect | Shows |
|---|---|---|
| Eiffel Tower, 1889 World's Fair | True | A verified claim with sources |
| "About five hundred metres tall" | False (it's 330 m) | "it" resolved to the Eiffel Tower from context |
| Mars has two moons | True | |
| Paris is the best city | No card | Opinions are skipped |
| My brother went there | No card | Personal anecdotes are skipped |

### Trickier claims

The ▷ menu's second script, **Trickier claims**, shows the verdicts between
true and false, and the bias and fallacy notes. Its claims are worded as in the evaluation set, so it can be
read aloud too:

> "Christopher Columbus discovered America in 1492.
> And Henry Ford invented the assembly line.
> Electric cars produce zero emissions, so that's the climate sorted.
> China already has the biggest economy in the world.
> Amelia Earhart's plane came down at Nikumaroro in the Pacific.
> Gas prices went up because the president cancelled the Keystone pipeline.
> Honestly, I think history was the best subject at school."

| Line | Expect | Shows |
|---|---|---|
| Columbus discovered America | Misleading | Right date, wrong framing: people already lived there |
| Ford invented the assembly line | Misleading | He made the moving line famous but didn't invent it |
| Electric cars, zero emissions | Misleading | True at the tailpipe, not for building and charging them |
| China has the biggest economy | Misleading | It depends on the measure used |
| Earhart's plane at Nikumaroro | Unverifiable | A real theory that nobody has settled |
| Keystone pipeline raised gas prices | False, with a political-lean note and a false-cause fallacy note | The bias and fallacy notes, which are separate from the verdict. Open the card to see them |
| History was the best subject | No card | Opinions are skipped |

Misleading and Unverifiable are the verdicts the pipeline gets wrong most
often (it tends to say False), so expect a ✗ or two and rehearse this script
before relying on it.

If the app says the usage limit has been reached, the key's daily Groq tokens
are used up, and every check will fail. It refills at only about 8,000 tokens an
hour, so put a teammate's `GROQ_API_KEY` in `backend/.env` and restart the backend.

Verdicts come from a live LLM and web search, so they can vary between
runs. Tap a source link to show the evidence behind a verdict.

## If something goes wrong

| Problem | What to do |
|---|---|
| App can't reach the server | Check `/health`, redo `adb reverse`, check `BACKEND_URL` |
| Stuck on "Finishing checks…" | Tap it to stop waiting (it also gives up after 30 s) |
| Verdicts say the web search failed | Tavily key or credits; see setup.md section 6 |
| Claims are slow | Free-tier rate limits; the log shows "rate limited, waiting…" |
| The mic picks nothing up | Tap the ▷ button at the top right to send a script without speaking |
| Live audio won't work at all | Fall back to the text pipeline (below) |

Fallback without the app or mic (runs the same pipeline on a written
conversation and prints claims, verdicts and timings):

```bash
uv run --project backend python evaluation/scripts/check_transcript.py evaluation/datasets/travel_chat.json --verbose
```
