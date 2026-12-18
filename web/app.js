"use strict";

const $ = (id) => document.getElementById(id);
const authPanel = $("authPanel");
const workspace = $("workspace");
const authForm = $("authForm");
const password = $("password");
const authError = $("authError");
const authSubmit = $("authSubmit");
const recoveryInput = $("recoveryCodeInput");
const recoveryLabel = $("recoveryCodeLabel");
const recoveryPanel = $("recoveryPanel");
const recoveryValue = $("recoveryCodeValue");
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
  $("recoverTab").classList.toggle("active", mode === "recover");
  const recovering = mode === "recover";
  recoveryLabel.hidden = !recovering;
  recoveryInput.hidden = !recovering;
  recoveryInput.required = recovering;
  $("ownerPasswordLabel").textContent = recovering ? "New owner password" : "Owner password";
  $("authHint").textContent = mode === "setup"
    ? "Create your owner password. Use at least 12 characters."
    : recovering
      ? "Enter your saved recovery code and choose a new owner password."
      : "Enter your owner password.";
  password.autocomplete = mode === "setup" || recovering ? "new-password" : "current-password";
  authSubmit.textContent = mode === "setup"
    ? "Create owner account"
    : recovering ? "Recover password" : "Unlock Delta";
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
  recoveryInput.value = "";
  authForm.hidden = false;
  recoveryPanel.hidden = true;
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
    const model = await api("/api/v1/model/status");
    const modelLabel = model.status === "ready"
      ? "Model ready" + (model.model ? " (" + model.model + ")" : "")
      : "Model " + (model.status || "unknown");
    setStatus(true, "API available · " + modelLabel);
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
$("recoverTab").addEventListener("click", () => selectMode("recover"));

$("copyRecoveryCode").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(recoveryValue.textContent || "");
    $("copyRecoveryCode").textContent = "Copied";
  } catch {
    const selection = window.getSelection();
    const range = document.createRange();
    range.selectNodeContents(recoveryValue);
    selection.removeAllRanges();
    selection.addRange(range);
    $("copyRecoveryCode").textContent = "Select and copy the highlighted code";
  }
});

$("continueAfterRecovery").addEventListener("click", () => {
  recoveryPanel.hidden = true;
  authForm.hidden = false;
  selectMode("login");
  password.value = "";
});

authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  authError.textContent = "";
  authSubmit.disabled = true;
  try {
    if (authMode === "recover") {
      await api("/api/v1/security/password/recover", {
        method: "POST",
        body: JSON.stringify({
          recovery_code: recoveryInput.value,
          new_password: password.value
        })
      });
      recoveryInput.value = "";
      password.value = "";
      selectMode("login");
      authError.textContent = "Password recovered. Sign in with the new password.";
      return;
    }
    const route = authMode === "setup" ? "/api/v1/setup" : "/api/v1/login";
    const result = await api(route, {
      method: "POST",
      body: JSON.stringify({ password: password.value })
    });
    if (authMode === "setup") {
      recoveryValue.textContent = result.recovery_code || "";
      authForm.hidden = true;
      recoveryPanel.hidden = false;
      password.value = "";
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


const documentsPanel = $("documentsPanel");
const openDocumentsButton = $("openDocuments");
const learningReviewPanel = $("learningReviewPanel");
const openLearningReviewButton = $("openLearningReview");
const learningReviewItems = $("learningReviewItems");
const learningReviewStatus = $("learningReviewStatus");
const backToChatButton = $("backToChat");
const documentOutput = $("documentsOutput");
let currentDocumentHash = null;

function showDocumentResult(value) {
  if (documentOutput) {
    documentOutput.textContent = typeof value === "string"
      ? value
      : JSON.stringify(value, null, 2);
  }
}

function toggleDocuments(show) {
  if (documentsPanel) documentsPanel.hidden = !show;
  for (const id of ["voiceToolbar", "messages", "chatForm"]) {
    const element = $(id);
    if (element) element.hidden = show;
  }
  const disclaimer = document.querySelector(".disclaimer");
  if (disclaimer) disclaimer.hidden = show;
  if (openDocumentsButton) openDocumentsButton.hidden = show;
}

async function grantDocumentCapabilities(capabilities) {
  const result = await api("/api/v1/documents/permissions/grant", {
    method: "POST",
    body: JSON.stringify({ capabilities, expires_in_seconds: 900 })
  });
  showDocumentResult({
    permission_granted: result.capabilities,
    expires_in_seconds: result.expires_in_seconds
  });
}

async function runDocumentTask(toolId, argumentsObject, confirmationMessage) {
  const planned = await api("/api/v1/documents/tasks", {
    method: "POST",
    body: JSON.stringify({ tool_id: toolId, arguments: argumentsObject })
  });
  let confirmationToken;
  if (planned.requires_confirmation) {
    if (!window.confirm(confirmationMessage || "Confirm this file operation?")) {
      showDocumentResult("Operation cancelled. No file changes were made.");
      return null;
    }
    const ticket = await api(
      `/api/v1/documents/tasks/${encodeURIComponent(planned.task_id)}/confirm`,
      { method: "POST", body: "{}" }
    );
    confirmationToken = ticket.confirmation_token;
  }
  return api(
    `/api/v1/documents/tasks/${encodeURIComponent(planned.task_id)}/execute`,
    { method: "POST", body: JSON.stringify({ confirmation_token: confirmationToken }) }
  );
}

function toggleLearningReview(show) {
  if (learningReviewPanel) learningReviewPanel.hidden = !show;
  if (documentsPanel) documentsPanel.hidden = true;
  for (const id of ["voiceToolbar", "messages", "chatForm"]) {
    const element = $(id);
    if (element) element.hidden = show;
  }
  const disclaimer = document.querySelector(".disclaimer");
  if (disclaimer) disclaimer.hidden = show;
  if (openDocumentsButton) openDocumentsButton.hidden = show;
  if (openLearningReviewButton) openLearningReviewButton.hidden = show;
}

function renderLearningReview(items) {
  learningReviewItems.replaceChildren();
  if (!items.length) {
    learningReviewStatus.textContent = "No items require owner review.";
    return;
  }
  learningReviewStatus.textContent = items.length + " item(s) waiting for your decision.";
  for (const item of items) {
    const proposal = item.content && typeof item.content === "object" ? item.content : {};
    const card = document.createElement("article");
    card.className = "learning-review-card";
    const title = document.createElement("h3");
    title.textContent = String(proposal.proposed_category || item.category || "Proposed memory");
    const content = document.createElement("p");
    const proposedContent = proposal.content;
    content.textContent = typeof proposedContent === "string"
      ? proposedContent : JSON.stringify(proposedContent ?? "No proposal content");
    const evidence = document.createElement("p");
    evidence.className = "hint";
    evidence.textContent = "Evidence: " + String(proposal.evidence || "No evidence supplied");
    const confidence = document.createElement("p");
    confidence.className = "hint";
    confidence.textContent = "Confidence: " + (Number.isFinite(proposal.confidence)
      ? String(proposal.confidence) : "not reported");
    const actions = document.createElement("div");
    actions.className = "learning-review-actions";
    for (const decision of ["approve", "reject"]) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = decision === "approve" ? "primary" : "secondary";
      button.textContent = decision === "approve" ? "Approve memory" : "Reject";
      button.addEventListener("click", async () => {
        button.disabled = true;
        try {
          await api("/api/v1/learning/review/decision", {
            method: "POST",
            body: JSON.stringify({ memory_id: item.memory_id, decision })
          });
          await loadLearningReview();
        } catch (error) {
          learningReviewStatus.textContent = "Decision failed: " + error.message;
          button.disabled = false;
        }
      });
      actions.appendChild(button);
    }
    card.append(title, content, evidence, confidence, actions);
    learningReviewItems.appendChild(card);
  }
}

async function loadLearningReview() {
  learningReviewStatus.textContent = "Loading review items…";
  try {
    const data = await api("/api/v1/learning/review");
    renderLearningReview(Array.isArray(data.items) ? data.items : []);
  } catch (error) {
    learningReviewItems.replaceChildren();
    learningReviewStatus.textContent = "Unable to load review queue: " + error.message;
  }
}

openLearningReviewButton?.addEventListener("click", async () => {
  toggleLearningReview(true);
  await loadLearningReview();
});
$("refreshLearningReview")?.addEventListener("click", loadLearningReview);
$("backFromLearningReview")?.addEventListener("click", () => toggleLearningReview(false));

openDocumentsButton?.addEventListener("click", () => {
  if (learningReviewPanel) learningReviewPanel.hidden = true;
  if (openLearningReviewButton) openLearningReviewButton.hidden = false;
  toggleDocuments(true);
});
backToChatButton?.addEventListener("click", () => toggleDocuments(false));

$("grantDocumentRead")?.addEventListener("click", async () => {
  try {
    await grantDocumentCapabilities(["workspace.read", "documents.read"]);
  } catch (error) { showDocumentResult(error.message); }
});

$("grantDocumentWrite")?.addEventListener("click", async () => {
  try {
    await grantDocumentCapabilities(["workspace.write", "documents.write"]);
  } catch (error) { showDocumentResult(error.message); }
});

$("grantWebResearch")?.addEventListener("click", async () => {
  try {
    await grantDocumentCapabilities(["web.research"]);
  } catch (error) { showDocumentResult(error.message); }
});

$("revokeDocumentPermissions")?.addEventListener("click", async () => {
  try {
    const result = await api("/api/v1/documents/permissions/revoke", {
      method: "POST", body: "{}"
    });
    currentDocumentHash = null;
    showDocumentResult(result);
  } catch (error) { showDocumentResult(error.message); }
});

$("listDocumentFiles")?.addEventListener("click", async () => {
  try {
    const path = $("documentPath").value.trim();
    const result = await runDocumentTask("files.list", path ? { path, recursive: true } : { recursive: true });
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("readDocumentFile")?.addEventListener("click", async () => {
  try {
    const path = $("documentPath").value.trim();
    const result = await runDocumentTask("files.read", { path });
    const data = result?.result || result;
    currentDocumentHash = data.sha256 || null;
    $("documentContent").value = data.content || "";
    showDocumentResult({
      path: data.path, sha256: data.sha256,
      content_characters: (data.content || "").length
    });
  } catch (error) { currentDocumentHash = null; showDocumentResult(error.message); }
});

$("saveDocumentFile")?.addEventListener("click", async () => {
  try {
    const path = $("documentPath").value.trim();
    const content = $("documentContent").value;
    const result = await runDocumentTask(
      "files.write", { path, content },
      `Create ${path}? This requires owner confirmation. Existing files will not be overwritten.`
    );
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

async function readFileAsBase64(file) {
  const dataUrl = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error("Unable to read selected file."));
    reader.readAsDataURL(file);
  });
  return String(dataUrl).split(",", 2)[1] || "";
}

async function sha256File(file) {
  if (!crypto.subtle) throw new Error("Secure browser hashing is unavailable.");
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
}

$("uploadDocumentFile")?.addEventListener("click", async () => {
  try {
    const file = $("documentUpload").files?.[0];
    if (!file) throw new Error("Choose a file first.");
    if (file.size < 1 || file.size > 5 * 1024 * 1024) {
      throw new Error("File must be between 1 byte and 5 MiB.");
    }
    const path = $("documentPath").value.trim() || file.name;
    $("documentPath").value = path;
    const sha256 = await sha256File(file);
    const approved = await api("/api/v1/documents/uploads/prepare", {
      method: "POST",
      body: JSON.stringify({ path, size: file.size, sha256 })
    });
    if (!window.confirm(
      `Upload ${file.name} (${file.size} bytes) to ${path}? This creates a new file and will not overwrite an existing one.`
    )) {
      showDocumentResult("Upload cancelled. No file changes were made.");
      return;
    }
    const content_base64 = await readFileAsBase64(file);
    const result = await api("/api/v1/documents/uploads/commit", {
      method: "POST",
      body: JSON.stringify({
        path, size: file.size, sha256, content_base64,
        confirmation_token: approved.confirmation_token
      })
    });
    showDocumentResult(result);
  } catch (error) { showDocumentResult(error.message); }
});

$("moveDocumentFile")?.addEventListener("click", async () => {
  try {
    const source_path = $("documentPath").value.trim();
    const destination_path = $("documentDestination").value.trim();
    const result = await runDocumentTask(
      "files.move", { source_path, destination_path },
      `Move ${source_path} to ${destination_path}? The destination must not already exist.`
    );
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("updateDocumentFile")?.addEventListener("click", async () => {
  try {
    const path = $("documentPath").value.trim();
    if (!currentDocumentHash) throw new Error("Read the current file first so its version can be verified.");
    const content = $("documentContent").value;
    const result = await runDocumentTask(
      "files.update", { path, content, expected_sha256: currentDocumentHash },
      `Update ${path}? Delta will replace it only if the file still matches the version you read.`
    );
    const data = result?.result || result;
    if (data?.sha256) currentDocumentHash = data.sha256;
    showDocumentResult(data);
  } catch (error) { showDocumentResult(error.message); }
});

$("ingestDocumentFile")?.addEventListener("click", async () => {
  try {
    const path = $("documentPath").value.trim();
    const result = await runDocumentTask("documents.ingest", { path });
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("previewDuplicates")?.addEventListener("click", async () => {
  try {
    const result = await runDocumentTask("files.duplicates.preview", { max_files: 5000 });
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("searchDocuments")?.addEventListener("click", async () => {
  try {
    const query = $("documentQuery").value.trim();
    const result = await runDocumentTask("documents.search", { query, limit: 10 });
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("generateDocument")?.addEventListener("click", async () => {
  try {
    const path = $("documentPath").value.trim();
    const content = $("documentContent").value;
    const result = await runDocumentTask(
      "documents.generate", { path, content },
      `Generate ${path}? Existing files are protected; choose a new destination path.`
    );
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("searchWebResearch")?.addEventListener("click", async () => {
  try {
    const query = $("webResearchQuery").value.trim();
    const result = await runDocumentTask("web.search", { query, limit: 5 });
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

$("captureWebSource")?.addEventListener("click", async () => {
  try {
    const url = $("webResearchUrl").value.trim();
    const result = await runDocumentTask("web.fetch", { url });
    showDocumentResult(result?.result || result);
  } catch (error) { showDocumentResult(error.message); }
});

if ("serviceWorker" in navigator) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

checkSession();
