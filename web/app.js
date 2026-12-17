"use strict";

const $ = (id) => document.getElementById(id);
const authPanel = $("authPanel");
const workspace = $("workspace");
const authForm = $("authForm");
const password = $("password");
const authError = $("authError");
const authSubmit = $("authSubmit");
const messages = $("messages");
const messageInput = $("messageInput");

let authMode = "login";
let conversationId = crypto.randomUUID();
let busy = false;
let personalityMode = "default";

// Browser voice integration with interruption-safe state handling.
const voiceStatus = $("voiceStatus");
const voiceLanguage = $("voiceLanguage");
const voiceInputButton = $("voiceInput");
const voiceOutputButton = $("voiceOutput");
const voiceStopButton = $("voiceStop");
const personalityPicker = $("personalityMode");

let voiceEnabled = true;
let isRecognizing = false;
let speechGeneration = 0;

const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;
let recognizer = null;

if (personalityPicker) {
  personalityPicker.value = personalityMode;
  personalityPicker.addEventListener("change", () => {
    personalityMode = personalityPicker.value;
    if (voiceStatus) voiceStatus.textContent = `Personality: ${personalityMode}`;
  });
}

if (SpeechRecognition) {
  recognizer = new SpeechRecognition();
  recognizer.interimResults = false;
  recognizer.maxAlternatives = 1;

  recognizer.onstart = () => {
    isRecognizing = true;
    if (voiceStatus) voiceStatus.textContent = "Listening…";
  };

  recognizer.onresult = (event) => {
    const transcript = event.results?.[0]?.[0]?.transcript || "";
    if (transcript) {
      messageInput.value = transcript;
      messageInput.focus();
      if (voiceStatus) voiceStatus.textContent = "Speech recognized. Review and send.";
    }
  };

  recognizer.onerror = (event) => {
    isRecognizing = false;
    if (voiceStatus) voiceStatus.textContent = `Voice input: ${event.error}`;
  };

  recognizer.onend = () => {
    isRecognizing = false;
    if (voiceStatus && voiceStatus.textContent === "Listening…") {
      voiceStatus.textContent = "Listening stopped.";
    }
  };
} else if (voiceInputButton) {
  voiceInputButton.disabled = true;
  if (voiceStatus) {
    voiceStatus.textContent = "Speech recognition unsupported in this browser.";
  }
}

voiceInputButton?.addEventListener("click", () => {
  if (!recognizer) return;

  // A second press stops the current recognition session.
  if (isRecognizing) {
    try { recognizer.abort(); } catch (_) {}
    isRecognizing = false;
    if (voiceStatus) voiceStatus.textContent = "Listening stopped.";
    return;
  }

  speechGeneration++;
  speechSynthesis?.cancel();

  try {
    recognizer.lang = voiceLanguage?.value === "banglish" ? "en-US" : (voiceLanguage?.value || "en-US");
    recognizer.start();
  } catch (_) {
    if (voiceStatus) voiceStatus.textContent = "Voice input is already active.";
  }
});

voiceOutputButton?.addEventListener("click", () => {
  voiceEnabled = !voiceEnabled;
  if (voiceOutputButton) {
    voiceOutputButton.textContent = voiceEnabled ? "🔊 Voice ON" : "🔇 Voice OFF";
  }
  if (!voiceEnabled) {
    speechGeneration++;
    speechSynthesis?.cancel();
  }
  if (voiceStatus) {
    voiceStatus.textContent = voiceEnabled
      ? "Voice output enabled."
      : "Voice output disabled.";
  }
});

voiceStopButton?.addEventListener("click", () => {
  speechGeneration++;
  try { recognizer?.abort(); } catch (_) {}
  isRecognizing = false;
  speechSynthesis?.cancel();
  if (voiceStatus) voiceStatus.textContent = "Voice stopped.";
});

function speakDelta(text) {
  if (!voiceEnabled || !("speechSynthesis" in window) || !text) return;

  // Assistant speech takes priority over microphone recognition.
  try { recognizer?.abort(); } catch (_) {}
  isRecognizing = false;

  const generation = ++speechGeneration;
  speechSynthesis.cancel();

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = voiceLanguage?.value === "banglish" ? "en-US" : (voiceLanguage?.value || "en-US");

  utterance.onstart = () => {
    if (generation === speechGeneration && voiceStatus) {
      voiceStatus.textContent = "Speaking…";
    }
  };
  utterance.onend = () => {
    if (generation === speechGeneration && voiceStatus) {
      voiceStatus.textContent = "Voice ready";
    }
  };
  utterance.onerror = () => {
    if (generation === speechGeneration && voiceStatus) {
      voiceStatus.textContent = "Speech output unavailable.";
    }
  };

  speechSynthesis.speak(utterance);
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    }
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || `Request failed (${response.status})`);
  return data;
}

function setStatus(online, text) {
  $("statusDot").classList.toggle("online", online);
  $("statusText").textContent = text;
}

function selectMode(mode) {
  authMode = mode;
  $("loginTab").classList.toggle("active", mode === "login");
  $("setupTab").classList.toggle("active", mode === "setup");
  $("authHint").textContent = mode === "setup"
    ? "Create your owner password. Use at least 12 characters."
    : "Enter your owner password.";
  password.autocomplete = mode === "setup" ? "new-password" : "current-password";
  authSubmit.textContent = mode === "setup" ? "Create owner account" : "Unlock Delta";
  authError.textContent = "";
}

function showWorkspace() {
  authPanel.hidden = true;
  workspace.hidden = false;
  messageInput.focus();
}

function showAuth() {
  workspace.hidden = true;
  authPanel.hidden = false;
  password.value = "";
  authError.textContent = "";
}

async function loadConversation() {
  const data = await api(
    `/api/v1/conversation?id=${encodeURIComponent(conversationId)}`
  );
  messages.replaceChildren();
  if (!data.messages.length) {
    messages.innerHTML = '<div class="welcome"><div class="welcome-mark">Δ</div><h1>Welcome back</h1><p>Your Delta workspace is ready.</p></div>';
    return;
  }
  for (const item of data.messages) {
    addMessage(item.role, item.content);
  }
}

function addMessage(role, content) {
  const welcome = messages.querySelector(".welcome");
  if (welcome) welcome.remove();

  const item = document.createElement("div");
  item.className = `message ${role}`;
  const label = document.createElement("span");
  label.className = "message-label";
  label.textContent = role === "user" ? "YOU" : "DELTA";
  const body = document.createElement("div");
  body.textContent = content;
  item.append(label, body);
  messages.appendChild(item);
  messages.scrollTop = messages.scrollHeight;
  return body;
}

async function checkSession() {
  try {
    await api("/api/v1/health");
    setStatus(true, "API available");
    const state = await api("/api/v1/session");
    if (state.authenticated) {
      await loadConversation();
      showWorkspace();
    } else showAuth();
  } catch {
    setStatus(false, "API unavailable");
    showAuth();
    authError.textContent = "Delta API is unavailable. Start the local application server.";
  }
}

$("loginTab").addEventListener("click", () => selectMode("login"));
$("setupTab").addEventListener("click", () => selectMode("setup"));

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  authError.textContent = "";
  authSubmit.disabled = true;
  try {
    const route = authMode === "setup" ? "/api/v1/setup" : "/api/v1/login";
    await api(route, {
      method: "POST",
      body: JSON.stringify({ password: password.value })
    });
    if (authMode === "setup") {
      selectMode("login");
      password.value = "";
      authError.textContent = "Owner created. Please log in.";
      return;
    }
    await loadConversation();
    showWorkspace();
  } catch (error) {
    authError.textContent = error.message;
  } finally {
    authSubmit.disabled = false;
  }
});

$("logout").addEventListener("click", async () => {
  try { await api("/api/v1/logout", { method: "POST", body: "{}" }); }
  catch {}
  messages.replaceChildren();
  conversationId = crypto.randomUUID();
  showAuth();
});

$("newChat").addEventListener("click", () => {
  conversationId = crypto.randomUUID();
  messages.innerHTML = '<div class="welcome"><div class="welcome-mark">Δ</div><h1>New conversation</h1><p>Start a new conversation with Delta.</p></div>';
  messageInput.focus();
});

$("chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const message = messageInput.value.trim();
  if (!message || busy) return;

  busy = true;
  $("sendButton").disabled = true;
  messageInput.value = "";
  addMessage("user", message);
  const responseBody = addMessage("assistant", "Thinking…");

  try {
    const data = await api("/api/v1/chat", {
      method: "POST",
      body: JSON.stringify({ message, conversation_id: conversationId, personality_mode: personalityMode, response_language: voiceLanguage?.value || "auto" })
    });
    responseBody.textContent = data.message.content;
    speakDelta(data.message.content);
  } catch (error) {
    responseBody.textContent = `Request failed: ${error.message}`;
  } finally {
    busy = false;
    $("sendButton").disabled = false;
    messageInput.focus();
  }
});

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

checkSession();
