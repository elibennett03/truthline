# Setting up and running Truthline

Truthline has two parts. The **backend** (Python, in `backend/`) does the
speech-to-text, claim detection, web search and verification. The **app**
(Flutter, in the repo root) records the mic, streams it to the backend and
shows the claim cards. You run the backend on your computer, then run the app
on an emulator, simulator or phone that can reach it.

Jump to your setup:

- [1. Prerequisites](#1-prerequisites)
- [2. API keys](#2-api-keys)
- [3. Run the backend](#3-run-the-backend): macOS/Linux, Windows, WSL
- [4. Run the app](#4-run-the-app): Android emulator, Android phone, iOS
  simulator, iPhone
- [5. Try it](#5-try-it)
- [6. Troubleshooting](#6-troubleshooting)

## 1. Prerequisites

| What | Version | Notes |
|---|---|---|
| [Flutter](https://docs.flutter.dev/get-started/install) | 3.47.5 or newer (Dart 3.13.4+) | `flutter --version`; `flutter upgrade` if older |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | any recent | installs Python 3.12 for the backend by itself |
| Android Studio | recent | Android SDK 36 and **NDK 28.2.13676358** (see below) |
| Xcode (macOS only) | recent | only to run on an iPhone or the iOS simulator |

Install the NDK in Android Studio: Settings → Languages & Frameworks →
Android SDK → SDK Tools → tick *Show Package Details* → under *NDK (Side by
side)* tick **28.2.13676358** → Apply. Gradle tries to install it for you but
that can fail ("Package ndk not found").

You can't build for iPhone on Windows or Linux; that needs a Mac with Xcode.
Use the Android emulator instead.

## 2. API keys

Both are free. Create `backend/.env` (it's git-ignored, never commit it):

```
GROQ_API_KEY=gsk_...     # console.groq.com → API Keys
TAVILY_API_KEY=tvly-...  # app.tavily.com → API Keys (1,000 searches/month)
```

Everyone should use their own keys: the free quotas are per account
(roughly 1 to 1.5 hours of conversation a day on Groq).

## 3. Run the backend

The backend listens on port 8000 by default. If something else already uses
that port, pick another (for example `--port 8010`) and use the same port in
the app's `BACKEND_URL` below.

**macOS / Linux** (Terminal):

```bash
cd backend
uv sync
uv run uvicorn truthline_backend.api.app:app --host 0.0.0.0 --port 8000
```

**Windows** (PowerShell):

```powershell
cd backend
uv sync
uv run uvicorn truthline_backend.api.app:app --host 0.0.0.0 --port 8000
```

If Windows Firewall asks, allow Python on private networks (only needed for
a phone on Wi-Fi).

**WSL** (backend in WSL, Flutter on Windows): run the macOS/Linux commands
inside WSL. Windows reaches it at `localhost:8000`, so the emulator and USB
routes below work unchanged. A phone on Wi-Fi can't reach WSL by default
(WSL2 uses NAT); use the USB route, or WSL's mirrored networking.

Run the commands from `backend/`, not the repo root, or uv can't find
uvicorn. Check it's up: open <http://localhost:8000/health>, which should
show `{"status":"ok"}`.

## 4. Run the app

Clone the repo onto the same machine as Flutter, then from the repo root:

```bash
flutter pub get
```

`BACKEND_URL` tells the app where the backend is. Pick the row for your
device:

| Device | `BACKEND_URL` | Extra step |
|---|---|---|
| Android emulator | `http://10.0.2.2:8000` (the default) | turn on the emulator's mic, see below |
| Android phone on USB | `http://127.0.0.1:8000` | `adb reverse tcp:8000 tcp:8000` |
| Android phone on Wi-Fi | `http://<computer's LAN IP>:8000` | same Wi-Fi; firewall allows the port |
| iOS simulator (Mac) | `http://127.0.0.1:8000` | none |
| iPhone (Mac) | `http://<Mac's LAN IP>:8000` | same Wi-Fi; set a signing team, allow *Local Network* |

Then:

```bash
flutter devices                                        # find your device
flutter run --dart-define=BACKEND_URL=http://10.0.2.2:8000   # use your row's URL
```

Add `-d <device id>` if more than one device is listed. The first Android
build takes several minutes.

**Android emulator mic.** In the emulator: ⋯ (Extended controls) →
Microphone → turn on *Virtual microphone uses host audio input*. It switches
itself off when the emulator restarts.

**Android phone on USB.** Turn on Developer options → USB debugging, plug in,
accept the prompt on the phone, then run `adb reverse tcp:8000 tcp:8000`
before `flutter run`. Redo it after unplugging or restarting the emulator. On
Windows, adb is at `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe` if
it isn't on your PATH. The same trick works on an emulator, with
`BACKEND_URL=http://127.0.0.1:8000`.

**LAN IP.** macOS: `ipconfig getifaddr en0`. Windows: `ipconfig` (IPv4
Address of your Wi-Fi adapter). Linux: `hostname -I`.

**iPhone.** Open `ios/Runner.xcworkspace` in Xcode once, select the Runner
target → Signing & Capabilities → choose your Team (a free Apple ID works),
then `flutter run` with the phone plugged in. On first launch allow both the
microphone and *Local Network*, or the app can't reach the backend. (The iOS
build hasn't been tested yet; the Android one has.)

## 5. Try it

Tap **Start listening**, allow the microphone, and say, pausing between
sentences:

> "Did you know the Eiffel Tower was built for the 1889 World's Fair?
> Apparently it's about five hundred metres tall.
> And the Great Wall of China is the only man-made thing you can see from space.
> Mars has two moons, Phobos and Deimos.
> Honestly, I think Paris is the best city in the world."

Tap **Stop**. Expect four cards (True, False, False or Misleading, True) and
none for the opinion. Each card shows "Checking…" first, then its verdict,
an explanation and source links. The backend terminal logs each stage.

Without the app, the evaluation script checks a text conversation:

```bash
uv run --project backend python evaluation/scripts/check_transcript.py evaluation/datasets/travel_chat.json
```

## 6. Troubleshooting

| Problem | Fix |
|---|---|
| `Failed to spawn: uvicorn` | Run the backend command from `backend/` |
| `address already in use` | Another app has the port: use `--port 8010` and change `BACKEND_URL` |
| App: *Couldn't reach the Truthline server* | Check `/health` in a browser; redo `adb reverse` (USB or emulator); check the IP, port and firewall |
| App: error naming `TAVILY_API_KEY` or `GROQ_API_KEY` | Add the key to `backend/.env` and restart the backend |
| No transcript appears | Emulator: turn the host-mic setting on again. Phone: allow the mic in settings |
| Gradle: *did not install NDK 28.2.13676358* | Install the NDK in Android Studio (section 1) |
| `adb` not recognised (Windows) | Use the full path in section 4 |
| Verdicts say *the web search failed* | Check the backend log: wrong Tavily key, or the month's free credits are used up |
| Claims take a long time | Free-tier rate limits: the log shows "rate limited, waiting…". It catches up |
