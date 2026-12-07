/**
 * main.ts — JARVIS v3.0 Cockpit Entry Point.
 */

import { JarvisWS } from "./ws";
import { AudioManager } from "./audio";
import { ParticleOrb } from "./orb";
import { StockPanel } from "./panels/stock_panel";
import { StockDashboard } from "./panels/stock_dashboard";
import { PortfolioPanel } from "./panels/portfolio_panel";
import { AnalysisPanel } from "./panels/analysis_panel";
import {
  renderAssistant,
  renderCoding,
  renderFiles,
  renderLocalAI,
  renderMemory,
  renderMonitor,
  renderVoice,
  renderWindows,
} from "./panels/cockpit_views";
import {
  renderDataAnalysis,
  renderImageStudio,
  renderProjects,
  renderResearch,
  renderTaskPlanner,
} from "./panels/agent_workspaces";

type AppState = "idle" | "listening" | "thinking" | "speaking" | "error";

function generateSessionUUID(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  if (typeof globalThis.crypto?.getRandomValues === "function") {
    const bytes = new Uint8Array(16);
    globalThis.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  }
  return `jarvis-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

const SESSION_ID = generateSessionUUID();
let appState: AppState = "idle";

// ── DOM refs ──────────────────────────────────────────────────────────────────
const orbCanvas = document.getElementById("orb-canvas") as HTMLCanvasElement;
const voiceViz = document.getElementById("voice-viz") as HTMLCanvasElement;
const micBtn = document.getElementById("mic-btn") as HTMLButtonElement;
const micLabel = document.getElementById("mic-label") as HTMLElement;
const wakeToggleBtn = document.getElementById("wake-toggle-btn") as HTMLButtonElement;
const voiceErrorBanner = document.getElementById("voice-error-banner") as HTMLElement;
const muteBtn = document.getElementById("mute-btn") as HTMLButtonElement;
const interruptBtn = document.getElementById("interrupt-btn") as HTMLButtonElement;
const micIcon = document.getElementById("mic-icon") as HTMLElement;
const statusLabel = document.getElementById("status-label") as HTMLElement;
const transcriptEl = document.getElementById("transcript") as HTMLElement;
const chatInput = document.getElementById("chat-input") as HTMLInputElement;
const sendBtn = document.getElementById("send-btn") as HTMLButtonElement;
const brainStepsEl = document.getElementById("brain-steps") as HTMLElement;
const dropZone = document.getElementById("drop-zone") as HTMLElement;
const fileInput = document.getElementById("file-input") as HTMLInputElement;

const wCpu = document.getElementById("w-cpu") as HTMLElement;
const wRam = document.getElementById("w-ram") as HTMLElement;
const wModel = document.getElementById("w-model") as HTMLElement;
const wModelSelect = document.getElementById("w-model-select") as HTMLSelectElement;
const wOffline = document.getElementById("w-offline") as HTMLElement;

const confirmModal = document.getElementById("confirm-modal") as HTMLElement;
const confirmText = document.getElementById("confirm-text") as HTMLElement;
const confirmYes = document.getElementById("confirm-yes") as HTMLButtonElement;
const confirmNo = document.getElementById("confirm-no") as HTMLButtonElement;

// ── Modules ───────────────────────────────────────────────────────────────────
const orb = new ParticleOrb(orbCanvas);
const ws = new JarvisWS(SESSION_ID);
const stockP = new StockPanel();
const stockDash = new StockDashboard();
const portfolioP = new PortfolioPanel();
const analysisP = new AnalysisPanel();

let pendingConfirmAction: (() => Promise<void>) | null = null;

function openConfirm(title: string, onApprove: () => Promise<void>): void {
  confirmText.textContent = title;
  pendingConfirmAction = onApprove;
  confirmModal.classList.add("open");
}

confirmNo.addEventListener("click", () => {
  confirmModal.classList.remove("open");
  pendingConfirmAction = null;
});

confirmYes.addEventListener("click", async () => {
  confirmModal.classList.remove("open");
  const fn = pendingConfirmAction;
  pendingConfirmAction = null;
  if (fn) await fn();
});

const audio = new AudioManager((text, isFinal) => {
  if (isFinal) {
    sendUserPrompt(text, "speech");
  }
});

function drawVoiceViz(level: number, state: AppState): void {
  if (!voiceViz) return;
  const ctx = voiceViz.getContext("2d");
  if (!ctx) return;
  const w = voiceViz.width;
  const h = voiceViz.height;
  ctx.clearRect(0, 0, w, h);
  const bars = 28;
  const gap = w / bars;
  const color =
    state === "listening" ? "#06b6d4" :
    state === "speaking" ? "#00ff88" :
    state === "thinking" ? "#f59e0b" :
    state === "error" ? "#ff4466" : "rgba(56,189,248,0.28)";
  ctx.fillStyle = color;
  const t = performance.now() * 0.008;
  for (let i = 0; i < bars; i++) {
    const wave = state === "idle" ? 0.12 : (Math.sin(t + i * 0.45) * 0.5 + 0.5);
    const amp = state === "listening" ? Math.max(0.18, level / 100) : wave;
    const bh = Math.max(3, amp * (h - 6));
    ctx.fillRect(i * gap + 2, (h - bh) / 2, Math.max(2, gap - 4), bh);
  }
}

let vizAnimId = 0;

function stopVizAnim(): void {
  if (vizAnimId) {
    cancelAnimationFrame(vizAnimId);
    vizAnimId = 0;
  }
}

function startVizAnim(state: AppState): void {
  stopVizAnim();
  const tick = () => {
    if (appState !== state) return;
    drawVoiceViz(state === "speaking" ? 72 : 45, state);
    vizAnimId = requestAnimationFrame(tick);
  };
  vizAnimId = requestAnimationFrame(tick);
}

function setState(state: AppState, detail = ""): void {
  appState = state;
  orb.setState(state === "error" ? "idle" : state);
  const wakeHint = audio.wakeWordEnabled ? `Say "${audio.wakeWord}"` : "Hands-free ready";
  const labels: Record<AppState, string> = {
    idle: `Idle · Click Mic to listen (${wakeHint})`,
    listening: audio.wakeWordEnabled ? `Listening for "${audio.wakeWord}"…` : "Listening (Speak naturally)…",
    thinking: "Thinking (Ollama + Tools)…",
    speaking: "Speaking (Local Piper Voice)…",
    error: detail ? `Voice Error: ${detail}` : "Voice Error",
  };
  statusLabel.textContent = labels[state];
  statusLabel.className = `status-label status-${state}`;
  micBtn.className = `mic-btn ${audio.handsFree ? "active" : ""} ${state === "listening" ? "mic-listening" : ""}`;
  micIcon.textContent = audio.handsFree ? "⏹" : "🎙";
  if (micLabel) {
    micLabel.textContent = audio.handsFree ? (state === "listening" ? "Listening…" : "Stop Mic") : "Listen";
  }
  if (voiceErrorBanner) {
    if (state === "error" && detail) {
      voiceErrorBanner.textContent = `⚠ ${detail}`;
      voiceErrorBanner.classList.add("visible");
    } else if (state !== "error") {
      voiceErrorBanner.textContent = "";
      voiceErrorBanner.classList.remove("visible");
    }
  }
  stockDash.setVoiceIndicator(state);
  if (state === "speaking" || state === "thinking") {
    startVizAnim(state);
  } else {
    stopVizAnim();
    drawVoiceViz(state === "idle" ? 8 : 30, state);
  }
}

function escHtml(str: string): string {
  return str.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

let streamingBubble: HTMLElement | null = null;
let streamingText = "";

function appendTranscript(role: "user" | "assistant", text: string): void {
  const row = document.createElement("div");
  row.className = `transcript-row transcript-${role}`;
  row.innerHTML = `<span class="t-avatar">${role === "user" ? "🎤" : "🤖"}</span><span class="t-text">${escHtml(text)}</span>`;
  transcriptEl.appendChild(row);
  transcriptEl.scrollTop = transcriptEl.scrollHeight;
}

function appendStreamChunk(delta: string): void {
  if (!streamingBubble) {
    streamingText = "";
    const row = document.createElement("div");
    row.className = "transcript-row transcript-assistant";
    row.innerHTML = `<span class="t-avatar">🤖</span><span class="t-text"></span>`;
    transcriptEl.appendChild(row);
    streamingBubble = row.querySelector(".t-text");
  }
  streamingText += delta;
  if (streamingBubble) {
    streamingBubble.textContent = streamingText;
  }
  transcriptEl.scrollTop = transcriptEl.scrollHeight;
}

function renderBrainSteps(steps: any[]): void {
  if (!steps || !steps.length) {
    brainStepsEl.innerHTML = `<span class="muted">Direct response (no external tools needed).</span>`;
    return;
  }
  brainStepsEl.innerHTML = steps
    .map((s) => {
      const cls =
        s.status === "completed" ? "badge-ok" : s.status === "failed" ? "badge-warn" : "badge-accent";
      return `<div class="list-row"><span>${escHtml(s.title)}</span><span class="badge ${cls}">${escHtml(s.status)}</span></div>`;
    })
    .join("");
}

function sendUserPrompt(text: string, mode: "chat" | "speech" = "chat"): void {
  const clean = text.trim();
  if (!clean) return;
  appendTranscript("user", clean);
  ws.send({ type: mode, text: clean, tts: true });
  setState("thinking");
}

// ── WebSocket Routing ─────────────────────────────────────────────────────────
ws.onMessage((msg) => {
  switch (msg.type) {
    case "connected":
      appendTranscript("assistant", "JARVIS v4.0 Offline Cockpit online. How can I assist you?");
      refreshHealthPill();
      break;
    case "state_change":
      if (["idle", "listening", "thinking", "speaking"].includes(msg.state)) {
        setState(msg.state as AppState);
      }
      break;
    case "brain_plan":
    case "brain_step":
      if (msg.steps) renderBrainSteps(msg.steps);
      break;
    case "confirmation_required":
      openConfirm(msg.step?.title || "Confirm sensitive action?", async () => {
        ws.send({ type: "confirm", token: msg.token, approved: true });
      });
      break;
    case "transcript_chunk":
      if (msg.delta) {
        appendStreamChunk(msg.delta);
      }
      break;
    case "transcript":
      if (msg.role === "user") {
        pttUserShown = true;
        appendTranscript("user", msg.text || "");
      } else if (msg.role === "assistant") {
        if (streamingBubble) {
          streamingBubble.textContent = msg.text;
          streamingBubble = null;
          streamingText = "";
        } else {
          appendTranscript("assistant", msg.text);
        }
        if (msg.steps) renderBrainSteps(msg.steps);
        if (msg.audio_base64) {
          setState("speaking");
          audio.playAudio(msg.audio_base64, () => setState("idle"));
        } else if (!audio.muted && audio.spokenResponses && msg.text) {
          setState("speaking");
          audio.speakFallback(msg.text, () => setState("idle"));
        } else {
          setState("idle");
        }
      }
      break;
    case "error":
      console.error("JARVIS WebSocket error:", msg.error);
      if (streamingBubble) {
        streamingBubble = null;
        streamingText = "";
      }
      appendTranscript("assistant", `⚠ ${msg.error || "An error occurred."}`);
      setState("error", msg.error || "Backend error");
      break;
    case "telemetry":
      if (msg.snapshot?.ok) {
        wCpu.textContent = `CPU: ${msg.snapshot.cpu?.percent ?? 0}%`;
        wRam.textContent = `RAM: ${msg.snapshot.ram?.percent ?? 0}%`;
      }
      if (Array.isArray(msg.due_reminders) && msg.due_reminders.length > 0) {
        msg.due_reminders.forEach((r: any) =>
          appendTranscript("assistant", `⏰ Reminder: ${r.title}`)
        );
      }
      break;
    case "stock_research_update":
      stockDash.applyLiveUpdate(msg);
      break;
  }
});

async function refreshHealthPill(): Promise<void> {
  try {
    const res = await fetch("/api/health").then((r) => r.json());
    const active = res.active_model || "qwen2.5:3b";
    const installed: string[] = Array.isArray(res.installed_models) ? res.installed_models : [];
    const avail = res.active_model_available !== false;

    wModel.textContent = `Model: ${active}${avail ? "" : " (missing)"}`;
    wOffline.textContent = res.ollama_running
      ? "Ollama: Connected"
      : res.local_ai_ready
      ? "Local AI: Ready"
      : "Ollama: Offline";
    wOffline.style.borderColor = res.ollama_running ? "rgba(0,255,136,0.45)" : "rgba(245,158,11,0.5)";

    if (wModelSelect) {
      const options = Array.from(new Set([active, ...installed]));
      wModelSelect.innerHTML = options
        .map((m) => `<option value="${escHtml(m)}" ${m === active ? "selected" : ""}>${escHtml(m)}${installed.includes(m) ? "" : " (not pulled)"}</option>`)
        .join("");
    }
  } catch {
    wOffline.textContent = "Ollama: Offline";
  }
  try {
    const vcap = await fetch("/api/voice/capabilities").then((r) => r.json());
    const cfg = vcap?.config;
    if (cfg) {
      audio.muted = Boolean(cfg.muted);
      audio.spokenResponses = cfg.spoken_responses !== false;
      audio.continuousMode = Boolean(cfg.continuous_mode);
      audio.wakeWord = cfg.wake_word || "hey jarvis";
      audio.wakeWordEnabled = Boolean(cfg.wake_word_enabled);
      audio.volume = Number(cfg.volume ?? 100);
      audio.inputDeviceId = cfg.input_device || "default";
      audio.setLanguage(cfg.stt_language || "auto");
      if (muteBtn) muteBtn.textContent = audio.muted ? "🔇" : "🔊";
      updateWakeToggleBtn();
      if (appState === "idle") setState("idle");
    }
  } catch {}
}

wModelSelect?.addEventListener("change", async () => {
  const model = wModelSelect.value;
  await fetch("/api/ai/switch", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ model, role: "active_model" }),
  });
  await refreshHealthPill();
});

// ── Navigation Dock ───────────────────────────────────────────────────────────
const navBtns = document.querySelectorAll<HTMLButtonElement>(".nav-btn");
const viewPanes = document.querySelectorAll<HTMLElement>(".view-pane");

async function switchView(view: string): Promise<void> {
  navBtns.forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  viewPanes.forEach((p) => p.classList.toggle("active", p.id === `view-${view}`));
  const target = document.getElementById(`view-${view}`);
  if (!target) return;

  if (view === "stocks") await stockDash.mount(target);
  else if (view === "ai") await renderLocalAI(target);
  else if (view === "assistant") await renderAssistant(target);
  else if (view === "memory") await renderMemory(target);
  else if (view === "voice") await renderVoice(target, audio);
  else if (view === "windows") await renderWindows(target, openConfirm);
  else if (view === "files") await renderFiles(target, openConfirm);
  else if (view === "monitor") await renderMonitor(target);
  else if (view === "coding") await renderCoding(target);
  else if (view === "data") await renderDataAnalysis(target);
  else if (view === "projects") await renderProjects(target);
  else if (view === "images") await renderImageStudio(target);
  else if (view === "research") await renderResearch(target);
  else if (view === "tasks") await renderTaskPlanner(target);
}

navBtns.forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view || "hud")));

// ── Input & Controls ──────────────────────────────────────────────────────────
sendBtn.addEventListener("click", () => {
  sendUserPrompt(chatInput.value);
  chatInput.value = "";
});
chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") {
    sendUserPrompt(chatInput.value);
    chatInput.value = "";
  }
});
function handleVoicePipelineResult(out: any, userAlreadyShown = false): void {
  if (!out?.ok) {
    if (out?.empty || out?.wake_word_missed || out?.suppressed) {
      if (audio.handsFree) audio.resumeHandsFreeAfterSpeech();
      else setState("idle");
      return;
    }
    setState("error", out?.error || "Voice processing failed");
    if (audio.handsFree) setTimeout(() => audio.resumeHandsFreeAfterSpeech(), 1200);
    return;
  }
  if (out.effective_text && !userAlreadyShown) {
    appendTranscript("user", out.effective_text);
  }
  if (out.response) {
    if (streamingBubble) {
      streamingBubble.textContent = out.response;
      streamingBubble = null;
      streamingText = "";
    } else {
      appendTranscript("assistant", out.response);
    }
  }
  if (out.steps) renderBrainSteps(out.steps);
  if (out.audio_base64) {
    setState("speaking");
    audio.playAudio(out.audio_base64, () => {
      if (!audio.handsFree) setState("idle");
    });
  } else if (!audio.muted && audio.spokenResponses && out.response) {
    setState("speaking");
    audio.speakFallback(out.response, () => {
      if (audio.handsFree) audio.resumeHandsFreeAfterSpeech();
      else setState("idle");
    });
  } else if (audio.handsFree) {
    audio.resumeHandsFreeAfterSpeech();
  } else {
    setState("idle");
  }
}

async function toggleHandsFreeMic(): Promise<void> {
  if (audio.handsFree) {
    audio.stopHandsFree();
    audio.stopListening();
    micBtn.classList.remove("active");
    setState("idle");
    return;
  }
  audio.stopAudio();
  const res = await audio.startHandsFree(SESSION_ID, {
    onLevel: (lvl) => drawVoiceViz(lvl, appState),
    onStateChange: (st, detail) => setState(st, detail),
    onResult: (out) => {
      handleVoicePipelineResult(out, pttUserShown);
      pttUserShown = false;
    },
  });
  if (res.ok) {
    micBtn.classList.add("active");
  } else {
    setState("error", res.error || "Microphone unavailable");
  }
}

function updateWakeToggleBtn(): void {
  if (!wakeToggleBtn) return;
  wakeToggleBtn.textContent = audio.wakeWordEnabled ? 'Wake: "Hey Jarvis"' : "Wake: Off";
  wakeToggleBtn.classList.toggle("wake-pill-active", audio.wakeWordEnabled);
}

wakeToggleBtn?.addEventListener("click", async () => {
  audio.wakeWordEnabled = !audio.wakeWordEnabled;
  updateWakeToggleBtn();
  await fetch("/api/voice/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ wake_word_enabled: audio.wakeWordEnabled }),
  }).catch(() => {});
  setState(appState);
});

let pttUserShown = false;

micBtn.addEventListener("click", () => {
  void toggleHandsFreeMic();
});

muteBtn?.addEventListener("click", async () => {
  audio.muted = !audio.muted;
  if (audio.muted) audio.stopAudio();
  muteBtn.textContent = audio.muted ? "🔇" : "🔊";
  await fetch("/api/voice/mute", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ muted: audio.muted }),
  }).catch(() => {});
});

interruptBtn?.addEventListener("click", async () => {
  audio.stopAudio();
  ws.send({ type: "stop_voice" });
  await fetch("/api/voice/interrupt", { method: "POST" }).catch(() => {});
  setState("idle");
});

// ── Legacy v2.0 Panels & File Drop ────────────────────────────────────────────
document.getElementById("pill-market")?.addEventListener("click", async () => {
  await switchView("stocks");
});
document.getElementById("pill-portfolio")?.addEventListener("click", async () => {
  const port = await fetch("/api/portfolio").then((r) => r.json());
  portfolioP.showPortfolio(port);
});
document.getElementById("pill-analyze")?.addEventListener("click", () => fileInput.click());
document.getElementById("pill-estop")?.addEventListener("click", () => {
  audio.stopHandsFree();
  audio.stopListening();
  audio.stopAudio();
  micBtn.classList.remove("active");
  fetch("/api/voice/emergency-stop", { method: "POST" });
  setState("idle");
});

dropZone.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", async () => {
  const file = fileInput.files?.[0];
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  const data = await fetch("/api/analyze", { method: "POST", body: fd }).then((r) => r.json());
  analysisP.showAnalysis(data);
  fileInput.value = "";
});

// ── Boot ──────────────────────────────────────────────────────────────────────
ws.connect();
setState("idle");
