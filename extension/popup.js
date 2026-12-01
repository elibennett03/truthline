const DEFAULT_BACKEND_URL = "http://localhost:8000";

const elements = {
  mainView: document.querySelector("#mainView"),
  historyView: document.querySelector("#historyView"),
  settingsView: document.querySelector("#settingsView"),
  transcript: document.querySelector("#transcript"),
  claims: document.querySelector("#claims"),
  notice: document.querySelector("#notice"),
  error: document.querySelector("#error"),
  errorText: document.querySelector("#errorText"),
  listenButton: document.querySelector("#listenButton"),
  inputSource: document.querySelector("#inputSource"),
  textDialog: document.querySelector("#textDialog"),
  demoDialog: document.querySelector("#demoDialog"),
  textInput: document.querySelector("#textInput"),
  backendUrl: document.querySelector("#backendUrl"),
  theme: document.querySelector("#theme"),
  historyList: document.querySelector("#historyList"),
};

let backendUrl = DEFAULT_BACKEND_URL;
let socket = null;
let mediaStream = null;
let audioContext = null;
let processor = null;
let starting = false;
let listening = false;
let session = { transcript: [], claims: [] };
let startedAt = null;

const demoScripts = {
  basic: [
    "Did you know the Eiffel Tower was built for the 1889 World's Fair?",
    "Apparently it's about five hundred metres tall.",
    "Mars has two moons, Phobos and Deimos.",
  ],
  inDepth: [
    "Christopher Columbus discovered America in 1492.",
    "And Henry Ford invented the assembly line.",
    "Electric cars produce zero emissions, so that's the climate sorted.",
  ],
};

async function loadSettings() {
  const saved = await chrome.storage.local.get(["backendUrl", "theme", "history"]);
  backendUrl = saved.backendUrl || DEFAULT_BACKEND_URL;
  elements.backendUrl.value = backendUrl;
  elements.theme.value = saved.theme || "match";
  applyTheme(saved.theme || "match");
  renderHistory(saved.history || []);
}

function applyTheme(mode) {
  let theme = mode;
  if (mode === "match") {
    theme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.dataset.theme = theme;
}

function wsUrl(path) {
  const url = new URL(path, backendUrl);
  url.protocol = url.protocol === "https:" ? "wss:" : "ws:";
  return url.toString();
}

function httpUrl(path) {
  return new URL(path, backendUrl).toString();
}

function showError(message) {
  elements.errorText.textContent = message;
  elements.error.hidden = !message;
}

function setNotice(message) {
  elements.notice.textContent = message;
  elements.notice.hidden = !message;
}

function resetSession() {
  session = { transcript: [], claims: [] };
  startedAt = new Date();
  renderSession();
  showError("");
  setNotice("");
}

function renderSession() {
  if (session.transcript.length) {
    elements.transcript.textContent = session.transcript.map((item) => item.text).join("\n");
    elements.transcript.classList.toggle("live", listening);
  } else {
    elements.transcript.textContent = listening ? "Listening…" : "No transcript yet.";
  }
  elements.claims.replaceChildren();
  for (const claim of session.claims) {
    const card = document.createElement("article");
    const status = claim.result ? claim.result.verdict : "checking";
    card.className = `claim-card ${status}`;

    const claimText = document.createElement("div");
    claimText.className = "claim-text";
    claimText.textContent = claim.claim.text;
    card.append(claimText);

    if (!claim.result) {
      const checking = document.createElement("div");
      checking.className = "verdict unverifiable";
      checking.textContent = "Checking…";
      card.append(checking);
    } else {
      const result = claim.result;
      const verdict = document.createElement("div");
      verdict.className = `verdict ${result.verdict}`;
      verdict.textContent = result.verdict;
      if (result.confidence != null) verdict.textContent += ` · ${result.confidence}% confident`;
      card.append(verdict);

      const explanation = document.createElement("div");
      explanation.className = "explanation";
      explanation.textContent = result.explanation;
      card.append(explanation);

      if (result.sources?.length) {
        const sources = document.createElement("div");
        sources.className = "sources";
        for (const source of result.sources) {
          const link = document.createElement("a");
          link.href = source.url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          link.textContent = source.title || source.url;
          sources.append(link);
        }
        card.append(sources);
      }
    }
    elements.claims.append(card);
  }
}

function onStreamMessage(message) {
  if (message.type === "transcriptSegment") {
    session.transcript.push(message.segment);
  } else if (message.type === "claimDetected") {
    session.claims.push({ claim: message.claim, result: null });
  } else if (message.type === "claimVerified") {
    const claim = session.claims.find((item) => item.claim.id === message.result.claimId);
    if (claim) claim.result = message.result;
  } else if (message.type === "error") {
    showError(message.message);
  }
  renderSession();
  if (message.type === "claimVerified") saveSession();
}

async function saveSession() {
  if (!startedAt || (!session.transcript.length && !session.claims.length)) return;
  const saved = await chrome.storage.local.get(["history"]);
  const history = saved.history || [];
  const record = {
    id: startedAt.getTime().toString(),
    title: session.claims[0]?.claim.text || session.transcript[0]?.text || "Conversation",
    startedAt: startedAt.toISOString(),
    transcript: session.transcript,
    claims: session.claims,
  };
  const next = [record, ...history.filter((item) => item.id !== record.id)].slice(0, 50);
  await chrome.storage.local.set({ history: next });
  renderHistory(next);
}

function renderHistory(history) {
  elements.historyList.replaceChildren();
  if (!history.length) {
    const empty = document.createElement("p");
    empty.textContent = "No past fact checks.";
    elements.historyList.append(empty);
    return;
  }
  for (const record of history) {
    const button = document.createElement("button");
    button.className = "history-card";
    const strong = document.createElement("strong");
    strong.textContent = record.title;
    const small = document.createElement("small");
    const date = new Date(record.startedAt);
    small.textContent = `${date.toLocaleString()} · ${record.claims?.length || 0} claims`;
    button.append(strong, small);
    button.addEventListener("click", () => {
      session = {
        transcript: record.transcript || [],
        claims: (record.claims || []).map((item) => ({ claim: item.claim, result: item.result })),
      };
      showMainView();
      renderSession();
    });
    elements.historyList.append(button);
  }
}

function openSocket(onOpen) {
  resetSession();
  socket = new WebSocket(wsUrl("/ws/fact-check"));
  socket.onopen = onOpen;
  socket.onmessage = (event) => onStreamMessage(JSON.parse(event.data));
  socket.onclose = (event) => {
    if (starting || listening || mediaStream || audioContext) {
      stopListening(false);
    }
    if (event.code !== 1000 && event.code !== 1001 && elements.error.hidden) {
      const reason = event.reason ? `, reason: ${event.reason}` : "";
      showError(`The fact-check session disconnected (WebSocket code ${event.code}${reason}).`);
    }
  };
}

async function startListening() {
  if (starting || listening) return;
  const selectedSource = elements.inputSource.value;
  starting = true;
  elements.listenButton.disabled = true;
  elements.listenButton.textContent = "Starting…";
  elements.inputSource.disabled = true;

  try {
    const streamReady =
      selectedSource === "tab"
        ? captureBrowserTabAudio()
        : navigator.mediaDevices.getUserMedia({
            audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
          });
    audioContext = new AudioContext();
    const audioContextReady = audioContext.resume();
    mediaStream = await streamReady;
    await audioContextReady;
  } catch (error) {
    await stopListening(false);
    showError(error?.message || "Could not start audio capture.");
    return;
  }

  openSocket(() => {
    try {
      const source = audioContext.createMediaStreamSource(mediaStream);
      processor = audioContext.createScriptProcessor(4096, 1, 1);
      source.connect(processor);
      processor.connect(audioContext.destination);
      processor.onaudioprocess = (event) => {
        if (!listening || socket?.readyState !== WebSocket.OPEN) return;
        const pcm16 = downsampleToPcm16(event.inputBuffer.getChannelData(0), audioContext.sampleRate, 16000);
        socket.send(pcm16);
      };
      starting = false;
      listening = true;
      elements.listenButton.disabled = false;
      elements.listenButton.textContent = "Stop listening";
      renderSession();
    } catch (error) {
      showError(error?.message || "Could not start audio capture.");
      stopListening(false);
    }
  });
}

async function captureBrowserTabAudio() {
  const stream = await navigator.mediaDevices.getDisplayMedia({
    audio: true,
    video: { displaySurface: "browser" },
    preferCurrentTab: true,
  });
  if (!stream.getAudioTracks().length) {
    stream.getTracks().forEach((track) => track.stop());
    throw new Error("No tab audio was shared. Choose a browser tab and enable Share tab audio.");
  }
  stream.getVideoTracks().forEach((track) => track.stop());
  return stream;
}

function downsampleToPcm16(input, sourceRate, targetRate) {
  const ratio = sourceRate / targetRate;
  const length = Math.floor(input.length / ratio);
  const buffer = new ArrayBuffer(length * 2);
  const view = new DataView(buffer);
  for (let i = 0; i < length; i++) {
    const sample = Math.max(-1, Math.min(1, input[Math.floor(i * ratio)]));
    view.setInt16(i * 2, sample < 0 ? sample * 0x8000 : sample * 0x7fff, true);
  }
  return buffer;
}

async function stopListening(save = true) {
  const wasListening = listening;
  starting = false;
  listening = false;
  elements.listenButton.disabled = false;
  elements.inputSource.disabled = false;
  elements.listenButton.textContent = "Start listening";
  processor?.disconnect();
  processor = null;
  mediaStream?.getTracks().forEach((track) => track.stop());
  mediaStream = null;
  await audioContext?.close();
  audioContext = null;
  if (socket?.readyState === WebSocket.OPEN) {
    socket.send(JSON.stringify({ type: "stop" }));
  }
  if (save && wasListening) setTimeout(saveSession, 500);
}

async function checkText(text) {
  const trimmed = text.trim();
  if (!trimmed) return;
  resetSession();
  openSocket(() => {
    listening = true;
    splitTranscript(trimmed).forEach((sentence) => {
      socket.send(JSON.stringify({ type: "text", text: sentence }));
    });
    // Sent once the socket is open, after the text, however long connecting
    // takes. A timer could fire first and the session would never finish.
    socket.send(JSON.stringify({ type: "stop" }));
  });
  listening = false;
  elements.listenButton.textContent = "Start listening";
}

function splitTranscript(text) {
  return text.match(/[^.!?]+(?:[.!?]+|$)/g)?.map((item) => item.trim()).filter(Boolean) || [text];
}

async function checkLink(link) {
  resetSession();
  try {
    const response = await fetch(httpUrl("/link-text"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: link }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new Error(body.detail || "Could not read this link.");
    }
    const result = await response.json();
    if (result.text.length < result.totalChars) {
      setNotice(`Checking the start of "${result.title}" (${result.text.length} of ${result.totalChars} characters).`);
    }
    await checkText(result.text);
  } catch (error) {
    showError(error.message);
  }
}

async function sendDemo(name) {
  resetSession();
  openSocket(() => {
    listening = true;
    let index = 0;
    const timer = setInterval(() => {
      if (!listening || index >= demoScripts[name].length) {
        clearInterval(timer);
        if (listening) stopListening();
        return;
      }
      socket.send(JSON.stringify({ type: "text", text: demoScripts[name][index++] }));
    }, 1000);
  });
}

function showView(view) {
  elements.mainView.hidden = view !== "main";
  elements.historyView.hidden = view !== "history";
  elements.settingsView.hidden = view !== "settings";
}

function showMainView() {
  showView("main");
}

document.querySelector("#listenButton").addEventListener("click", () => {
  if (listening) stopListening();
  else startListening();
});
document.querySelector("#dismissError").addEventListener("click", () => showError(""));
document.querySelector("#textButton").addEventListener("click", () => elements.textDialog.showModal());
document.querySelector("#checkText").addEventListener("click", (event) => {
  event.preventDefault();
  const value = elements.textInput.value.trim();
  if (!value) return;
  elements.textDialog.close();
  if (/^https?:\/\//i.test(value)) checkLink(value);
  else checkText(value);
});
document.querySelector("#demoButton").addEventListener("click", () => elements.demoDialog.showModal());
document.querySelectorAll(".demo-choice").forEach((button) => {
  button.addEventListener("click", () => {
    elements.demoDialog.close();
    sendDemo(button.dataset.demo);
  });
});
document.querySelector("#closeDemo").addEventListener("click", () => elements.demoDialog.close());
document.querySelector("#historyButton").addEventListener("click", () => showView("history"));
document.querySelector("#historyBack").addEventListener("click", showMainView);
document.querySelector("#settingsButton").addEventListener("click", () => showView("settings"));
document.querySelector("#settingsBack").addEventListener("click", showMainView);
document.querySelector("#saveSettings").addEventListener("click", async () => {
  backendUrl = elements.backendUrl.value.trim().replace(/\/$/, "") || DEFAULT_BACKEND_URL;
  await chrome.storage.local.set({ backendUrl, theme: elements.theme.value });
  applyTheme(elements.theme.value);
  showMainView();
});

loadSettings();
