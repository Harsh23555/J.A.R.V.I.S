/**
 * cockpit_views.ts — Modular interactive views for all 8 JARVIS v3.0 pillars
 * plus quick access to Stocks, Trading, Data Analysis, and PPT Generator.
 */

export type ConfirmHandler = (title: string, onApprove: () => Promise<void>) => void;

async function api(path: string, method = "GET", body?: any): Promise<any> {
  const opts: RequestInit = { method, headers: { "Content-Type": "application/json" } };
  if (body !== undefined) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.json();
}

function esc(s: any): string {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

// ── 1. Local AI & Model Manager ──────────────────────────────────────────────
export async function renderLocalAI(container: HTMLElement): Promise<void> {
  container.innerHTML = `<div class="view-loading">Scanning local AI runtimes & hardware...</div>`;
  const [status, rec] = await Promise.all([api("/api/ai/status"), api("/api/ai/recommend")]);
  const hw = status.hardware || {};
  const cfg = status.config || {};
  const installed: any[] = status.ollama?.models || [];
  const recommended: any[] = rec.recommended || [];

  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Local AI Runtimes (Zero API Keys)</div>
        <div class="kv-row"><span>Ollama Server</span><span class="badge ${status.ollama?.running ? "badge-ok" : "badge-warn"}">${status.ollama?.running ? "RUNNING" : "OFFLINE"}</span></div>
        <div class="kv-row"><span>llama.cpp Server</span><span class="badge ${status.llamacpp?.running ? "badge-ok" : "badge-muted"}">${status.llamacpp?.running ? "RUNNING" : "STANDBY"}</span></div>
        <div class="kv-row"><span>Active Chat Model</span><span class="mono">${esc(cfg.active_model)}</span></div>
        <div class="kv-row"><span>Coding Model</span><span class="mono">${esc(cfg.coding_model)}</span></div>
        <div class="kv-row"><span>Hardware</span><span>${esc(hw.cpu_cores)} Cores · ${esc(hw.ram_total_gb)} GB RAM · ${esc(hw.acceleration)}</span></div>
        <div class="btn-row" style="margin-top:10px">
          <button class="j-btn j-btn-primary" id="ai-start-ollama">Start Ollama Server</button>
          <button class="j-btn" id="ai-refresh">Refresh</button>
        </div>
      </div>

      <div class="glass-card">
        <div class="card-title">Inference Configuration</div>
        <div class="form-grid">
          <label>Temperature <input id="ai-temp" type="number" step="0.1" min="0" max="2" value="${cfg.temperature ?? 0.4}" /></label>
          <label>Context Window <input id="ai-ctx" type="number" step="1024" min="1024" max="131072" value="${cfg.num_ctx ?? 8192}" /></label>
          <label>Active Model <input id="ai-active-in" type="text" value="${esc(cfg.active_model)}" /></label>
          <label>Coding Model <input id="ai-code-in" type="text" value="${esc(cfg.coding_model)}" /></label>
        </div>
        <button class="j-btn j-btn-primary" id="ai-save-cfg" style="margin-top:10px">Save Configuration</button>
        <div id="ai-cfg-msg" class="muted-note"></div>
      </div>
    </div>

    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Installed Local Models (${installed.length})</div>
      <div class="chip-list">
        ${installed.length ? installed.map((m) => `
          <div class="model-item">
            <div><strong>${esc(m.name)}</strong> <span class="muted">(${((m.size || 0) / 1e9).toFixed(2)} GB)</span></div>
            <div class="btn-row">
              <button class="j-btn j-btn-sm" data-switch="${esc(m.name)}">Use Chat</button>
              <button class="j-btn j-btn-sm" data-switch-code="${esc(m.name)}">Use Code</button>
              <button class="j-btn j-btn-sm j-btn-danger" data-del-model="${esc(m.name)}">Remove</button>
            </div>
          </div>`).join("") : `<div class="muted">No Ollama models detected yet. Pull a recommended model below.</div>`}
      </div>
    </div>

    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Recommended Models for Your Hardware</div>
      <div class="table-list">
        ${recommended.map((m) => `
          <div class="model-item">
            <div>
              <strong>${esc(m.name)}</strong> <span class="badge badge-accent">${esc(m.family)} · ${esc(m.params)} · ${esc(m.quant)}</span>
              <div class="muted">${esc(m.description)} (${m.size_gb} GB · ${m.compatibility})</div>
            </div>
            <button class="j-btn j-btn-sm j-btn-primary" data-pull="${esc(m.name)}">Pull Model</button>
          </div>`).join("")}
      </div>
    </div>
  `;

  container.querySelector("#ai-refresh")?.addEventListener("click", () => renderLocalAI(container));
  container.querySelector("#ai-start-ollama")?.addEventListener("click", async () => {
    const res = await api("/api/ai/start-ollama", "POST", {});
    (container.querySelector("#ai-cfg-msg") as HTMLElement).textContent = res.ok ? "Ollama started." : (res.error || "Failed");
    setTimeout(() => renderLocalAI(container), 800);
  });
  container.querySelector("#ai-save-cfg")?.addEventListener("click", async () => {
    await api("/api/ai/config", "POST", {
      temperature: parseFloat((container.querySelector("#ai-temp") as HTMLInputElement).value),
      num_ctx: parseInt((container.querySelector("#ai-ctx") as HTMLInputElement).value, 10),
      active_model: (container.querySelector("#ai-active-in") as HTMLInputElement).value,
      coding_model: (container.querySelector("#ai-code-in") as HTMLInputElement).value,
    });
    (container.querySelector("#ai-cfg-msg") as HTMLElement).textContent = "Configuration saved.";
  });
  container.querySelectorAll("[data-switch]").forEach((b) => b.addEventListener("click", async () => {
    await api("/api/ai/switch", "POST", { model: b.getAttribute("data-switch"), role: "active_model" });
    renderLocalAI(container);
  }));
  container.querySelectorAll("[data-switch-code]").forEach((b) => b.addEventListener("click", async () => {
    await api("/api/ai/switch", "POST", { model: b.getAttribute("data-switch-code"), role: "coding_model" });
    renderLocalAI(container);
  }));
  container.querySelectorAll("[data-del-model]").forEach((b) => b.addEventListener("click", async () => {
    await api("/api/ai/delete", "POST", { model: b.getAttribute("data-del-model") });
    renderLocalAI(container);
  }));
  container.querySelectorAll("[data-pull]").forEach((b) => b.addEventListener("click", async () => {
    const model = b.getAttribute("data-pull");
    (b as HTMLButtonElement).textContent = "Pulling...";
    await api("/api/ai/pull", "POST", { model });
    renderLocalAI(container);
  }));
}

// ── 2. Personal Assistant ─────────────────────────────────────────────────────
export async function renderAssistant(container: HTMLElement): Promise<void> {
  const [tasks, notes, reminders, events] = await Promise.all([
    api("/api/assistant/tasks"),
    api("/api/assistant/notes"),
    api("/api/assistant/reminders"),
    api("/api/assistant/calendar"),
  ]);

  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Tasks & To-Do List</div>
        <div class="inline-form">
          <input id="t-title" placeholder="New task..." />
          <select id="t-prio"><option value="medium">Medium</option><option value="high">High</option><option value="low">Low</option></select>
          <button class="j-btn j-btn-primary" id="t-add">Add</button>
        </div>
        <div class="scroll-list">
          ${tasks.map((t: any) => `
            <div class="list-row">
              <span class="${t.status === "completed" ? "strike" : ""}">[${esc(t.priority)}] ${esc(t.title)}</span>
              <div class="btn-row">
                <button class="j-btn j-btn-sm" data-done-task="${t.id}">✓</button>
                <button class="j-btn j-btn-sm j-btn-danger" data-del-task="${t.id}">✕</button>
              </div>
            </div>`).join("") || `<div class="muted">No tasks yet.</div>`}
        </div>
      </div>

      <div class="glass-card">
        <div class="card-title">Local Notes</div>
        <div class="inline-form">
          <input id="n-title" placeholder="Note title" />
          <input id="n-body" placeholder="Note content..." />
          <button class="j-btn j-btn-primary" id="n-add">Save</button>
        </div>
        <div class="scroll-list">
          ${notes.map((n: any) => `
            <div class="list-row">
              <div><strong>${esc(n.title)}</strong>: ${esc(n.body)}</div>
              <button class="j-btn j-btn-sm j-btn-danger" data-del-note="${n.id}">✕</button>
            </div>`).join("") || `<div class="muted">No notes yet.</div>`}
        </div>
      </div>

      <div class="glass-card">
        <div class="card-title">Calendar & Reminders</div>
        <div class="inline-form">
          <input id="e-title" placeholder="Event / Reminder title" />
          <input id="e-time" placeholder="YYYY-MM-DD HH:MM" />
          <button class="j-btn j-btn-primary" id="e-add">Schedule</button>
        </div>
        <div class="scroll-list">
          ${events.map((e: any) => `<div class="list-row"><span>📅 ${esc(e.start_time)} — <strong>${esc(e.title)}</strong></span></div>`).join("")}
          ${reminders.map((r: any) => `<div class="list-row"><span>⏰ ${esc(r.remind_at)} — ${esc(r.title)}</span></div>`).join("")}
        </div>
      </div>

      <div class="glass-card">
        <div class="card-title">AI Productivity Tools (Offline)</div>
        <div class="inline-form">
          <select id="p-tool">
            <option value="daily-plan">Generate Daily Plan</option>
            <option value="email-draft">Draft Email</option>
            <option value="summarize">Summarize Text</option>
            <option value="translate">Translate Text</option>
            <option value="research">Research & Decision Support</option>
          </select>
          <button class="j-btn j-btn-primary" id="p-run">Run</button>
        </div>
        <textarea id="p-input" rows="3" placeholder="Topic, text to summarize/translate, or email context..."></textarea>
        <pre id="p-output" class="code-out"></pre>
      </div>
    </div>
  `;

  container.querySelector("#t-add")?.addEventListener("click", async () => {
    const title = (container.querySelector("#t-title") as HTMLInputElement).value.trim();
    const priority = (container.querySelector("#t-prio") as HTMLSelectElement).value;
    if (title) { await api("/api/assistant/tasks", "POST", { title, priority }); renderAssistant(container); }
  });
  container.querySelectorAll("[data-done-task]").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/assistant/tasks/${b.getAttribute("data-done-task")}/status`, "POST", { status: "completed" });
    renderAssistant(container);
  }));
  container.querySelectorAll("[data-del-task]").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/assistant/tasks/${b.getAttribute("data-del-task")}`, "DELETE");
    renderAssistant(container);
  }));
  container.querySelector("#n-add")?.addEventListener("click", async () => {
    const title = (container.querySelector("#n-title") as HTMLInputElement).value.trim();
    const body = (container.querySelector("#n-body") as HTMLInputElement).value.trim();
    if (title && body) { await api("/api/assistant/notes", "POST", { title, body }); renderAssistant(container); }
  });
  container.querySelectorAll("[data-del-note]").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/assistant/notes/${b.getAttribute("data-del-note")}`, "DELETE");
    renderAssistant(container);
  }));
  container.querySelector("#e-add")?.addEventListener("click", async () => {
    const title = (container.querySelector("#e-title") as HTMLInputElement).value.trim();
    const start_time = (container.querySelector("#e-time") as HTMLInputElement).value.trim();
    if (title && start_time) {
      await api("/api/assistant/calendar", "POST", { title, start_time });
      await api("/api/assistant/reminders", "POST", { title, remind_at: start_time });
      renderAssistant(container);
    }
  });
  container.querySelector("#p-run")?.addEventListener("click", async () => {
    const tool = (container.querySelector("#p-tool") as HTMLSelectElement).value;
    const text = (container.querySelector("#p-input") as HTMLTextAreaElement).value;
    const out = container.querySelector("#p-output") as HTMLElement;
    out.textContent = "Thinking locally...";
    let res: any;
    if (tool === "daily-plan") res = await api("/api/assistant/daily-plan", "POST", {});
    else if (tool === "email-draft") res = await api("/api/assistant/email-draft", "POST", { recipient: "Recipient", subject: "Follow-up", context: text });
    else if (tool === "summarize") res = await api("/api/assistant/summarize", "POST", { text });
    else if (tool === "translate") res = await api("/api/assistant/translate", "POST", { text, target_language: "Spanish" });
    else res = await api("/api/assistant/research", "POST", { topic: text, mode: "decision" });
    out.textContent = res.plan || res.draft || res.summary || res.translation || res.result || JSON.stringify(res, null, 2);
  });
}

// ── 3. Personal Memory ────────────────────────────────────────────────────────
export async function renderMemory(container: HTMLElement): Promise<void> {
  const [memories, perms] = await Promise.all([api("/api/memory/list"), api("/api/memory/permissions")]);
  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Add & Search Local Memory</div>
        <div class="inline-form">
          <select id="m-scope">
            <option value="long_term">long_term</option><option value="short_term">short_term</option>
            <option value="project">project</option><option value="preference">preference</option>
            <option value="knowledge_base">knowledge_base</option>
          </select>
          <input id="m-title" placeholder="Title" />
          <input id="m-content" placeholder="Memory content..." />
          <button class="j-btn j-btn-primary" id="m-add">Save</button>
        </div>
        <div class="inline-form" style="margin-top:8px">
          <input id="m-search" placeholder="Search memories (FTS5)..." />
          <button class="j-btn" id="m-search-btn">Search</button>
          <button class="j-btn" id="m-backup-btn">Export Backup JSON</button>
        </div>
        <div class="scroll-list" id="m-list">
          ${memories.map((m: any) => `
            <div class="list-row">
              <div><span class="badge badge-accent">${esc(m.scope)}</span> <strong>${esc(m.title)}</strong>: ${esc(m.content)}</div>
              <button class="j-btn j-btn-sm j-btn-danger" data-del-mem="${m.id}">✕</button>
            </div>`).join("") || `<div class="muted">No memories stored yet.</div>`}
        </div>
      </div>

      <div class="glass-card">
        <div class="card-title">Memory Scope Permissions</div>
        <div class="table-list">
          ${perms.map((p: any) => `
            <div class="list-row">
              <span class="mono">${esc(p.scope)}</span>
              <div class="btn-row">
                <label><input type="checkbox" data-perm-r="${esc(p.scope)}" ${p.can_read ? "checked" : ""} /> Read</label>
                <label><input type="checkbox" data-perm-w="${esc(p.scope)}" ${p.can_write ? "checked" : ""} /> Write</label>
                <label><input type="checkbox" data-perm-a="${esc(p.scope)}" ${p.auto_save ? "checked" : ""} /> Auto</label>
              </div>
            </div>`).join("")}
        </div>
      </div>
    </div>
  `;

  container.querySelector("#m-add")?.addEventListener("click", async () => {
    const scope = (container.querySelector("#m-scope") as HTMLSelectElement).value;
    const title = (container.querySelector("#m-title") as HTMLInputElement).value;
    const content = (container.querySelector("#m-content") as HTMLInputElement).value;
    if (content.trim()) { await api("/api/memory/add", "POST", { scope, title, content }); renderMemory(container); }
  });
  container.querySelector("#m-search-btn")?.addEventListener("click", async () => {
    const q = (container.querySelector("#m-search") as HTMLInputElement).value;
    const hits = await api(`/api/memory/search?q=${encodeURIComponent(q)}`);
    const list = container.querySelector("#m-list") as HTMLElement;
    list.innerHTML = hits.map((m: any) => `<div class="list-row"><div><span class="badge badge-accent">${esc(m.scope)}</span> <strong>${esc(m.title)}</strong>: ${esc(m.content)}</div></div>`).join("") || `<div class="muted">No matches.</div>`;
  });
  container.querySelector("#m-backup-btn")?.addEventListener("click", async () => {
    const data = await api("/api/memory/backup");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `jarvis_memory_backup_${Date.now()}.json`;
    a.click();
  });
  container.querySelectorAll("[data-del-mem]").forEach((b) => b.addEventListener("click", async () => {
    await api(`/api/memory/${b.getAttribute("data-del-mem")}`, "DELETE");
    renderMemory(container);
  }));
  container.querySelectorAll("[data-perm-w]").forEach((cb) => cb.addEventListener("change", async () => {
    const scope = cb.getAttribute("data-perm-w")!;
    await api("/api/memory/permissions", "POST", { scope, can_write: (cb as HTMLInputElement).checked });
  }));
}

// ── 4. Voice Studio, Testing Center & Logs ────────────────────────────────────
export async function renderVoice(container: HTMLElement, audioMgr?: any): Promise<void> {
  const [caps, logs] = await Promise.all([api("/api/voice/capabilities"), api("/api/voice/logs?limit=30")]);
  const cfg = caps.config || {};
  const voices: any[] = caps.voices || [];
  const browserMics: Array<{ deviceId: string; label: string }> = audioMgr?.listBrowserInputDevices
    ? await audioMgr.listBrowserInputDevices()
    : [];
  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Offline Voice Assistant ("Hey Jarvis" · EN / HI)</div>
        <div class="form-grid">
          <label>Wake Word <input id="v-wake" value="${esc(cfg.wake_word || "hey jarvis")}" /></label>
          <label>Speech Rate (WPM) <input id="v-rate" type="number" min="100" max="300" value="${cfg.rate || 185}" /></label>
          <label>Volume (0-100) <input id="v-vol" type="number" min="0" max="100" value="${cfg.volume || 100}" /></label>
          <label>Microphone Device
            <select id="v-mic-dev">
              <option value="default">System Default Microphone</option>
              ${browserMics.map((m) => `<option value="${esc(m.deviceId)}" ${cfg.input_device === m.deviceId ? "selected" : ""}>${esc(m.label)}</option>`).join("")}
            </select>
          </label>
          <label>Recognition Language
            <select id="v-lang">
              <option value="auto" ${(cfg.stt_language || "auto") === "auto" ? "selected" : ""}>Auto Detect (EN / Indian EN / HI)</option>
              <option value="en-US" ${(cfg.stt_language || "").startsWith("en") ? "selected" : ""}>English (en-US)</option>
              <option value="hi-IN" ${(cfg.stt_language || "") === "hi-IN" || cfg.stt_language === "hi" ? "selected" : ""}>Hindi (hi-IN)</option>
            </select>
          </label>
          <label>TTS Voice (Male Piper / SAPI5)
            <select id="v-name">
              <option value="">Auto (Default Male Piper)</option>
              ${(caps.piper_models || []).map((m: any) => `<option value="${esc(m.name)}" ${cfg.voice_name === m.name ? "selected" : ""}>Piper: ${esc(m.label || m.name)}</option>`).join("")}
              ${voices.map((v) => `<option value="${esc(v.name)}" ${cfg.voice_name === v.name ? "selected" : ""}>${esc(v.name)} (${esc(v.culture)}, ${esc(v.gender || "")})</option>`).join("")}
            </select>
          </label>
          <label><input id="v-cont" type="checkbox" ${cfg.continuous_mode ? "checked" : ""} /> Conversational Listening Mode</label>
          <label><input id="v-wake-en" type="checkbox" ${cfg.wake_word_enabled ? "checked" : ""} /> Wake-Word Detection ("Hey Jarvis")</label>
          <label><input id="v-spoken" type="checkbox" ${cfg.spoken_responses !== false ? "checked" : ""} /> Spoken Responses Enabled</label>
          <label><input id="v-muted" type="checkbox" ${cfg.muted ? "checked" : ""} /> Mute Audio Output</label>
        </div>
        <div class="btn-row" style="margin-top:12px">
          <button class="j-btn j-btn-primary" id="v-save">Save Voice Settings</button>
          <button class="j-btn" id="v-test-mic">Test Microphone</button>
          <button class="j-btn" id="v-test">Test Offline TTS</button>
          <button class="j-btn j-btn-danger" id="v-stop">Emergency Stop</button>
        </div>
        <div id="v-mic-out" class="muted-note" style="margin-top:8px"></div>
      </div>

      <div class="glass-card">
        <div class="card-title">Voice Command Testing Center</div>
        <div class="btn-row" style="margin-bottom:8px">
          <button class="j-btn j-btn-primary" id="v-run-suite">Run All Voice System Tests</button>
          <button class="j-btn" id="v-refresh-logs">Refresh Logs</button>
          <button class="j-btn j-btn-danger" id="v-clear-logs">Clear Logs</button>
        </div>
        <div id="v-suite-summary" class="muted-note">Click "Run All Voice System Tests" to execute real diagnostics.</div>
        <div id="v-suite-results" class="scroll-list" style="margin-top:8px;max-height:240px"></div>
      </div>
    </div>

    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Voice Command Logs (${logs.length})</div>
      <div class="scroll-list" id="v-logs-list" style="max-height:220px">
        ${logs.map((l: any) => `
          <div class="list-row">
            <div>
              <span class="badge ${l.status === "completed" ? "badge-ok" : "badge-warn"}">${esc(l.status)}</span>
              <strong>${esc(l.selected_tool)}</strong> · "${esc(l.recognized_text)}"
              <div class="muted">${esc(l.intent)} · ${esc(l.verification_result || l.error)}</div>
            </div>
            <span class="muted mono">${new Date(l.timestamp * 1000).toLocaleTimeString()}</span>
          </div>`).join("") || `<div class="muted">No voice command logs recorded yet.</div>`}
      </div>
    </div>
  `;

  container.querySelector("#v-save")?.addEventListener("click", async () => {
    const lang = (container.querySelector("#v-lang") as HTMLSelectElement).value;
    const cont = (container.querySelector("#v-cont") as HTMLInputElement).checked;
    const wakeEn = (container.querySelector("#v-wake-en") as HTMLInputElement).checked;
    const wakeWord = (container.querySelector("#v-wake") as HTMLInputElement).value;
    const spoken = (container.querySelector("#v-spoken") as HTMLInputElement).checked;
    const muted = (container.querySelector("#v-muted") as HTMLInputElement).checked;
    const vol = parseInt((container.querySelector("#v-vol") as HTMLInputElement).value, 10);
    const micDev = (container.querySelector("#v-mic-dev") as HTMLSelectElement).value;
    await api("/api/voice/config", "POST", {
      wake_word: wakeWord,
      wake_word_enabled: wakeEn,
      spoken_responses: spoken,
      muted,
      rate: parseInt((container.querySelector("#v-rate") as HTMLInputElement).value, 10),
      volume: vol,
      input_device: micDev,
      stt_language: lang,
      voice_name: (container.querySelector("#v-name") as HTMLSelectElement).value,
      continuous_mode: cont,
    });
    if (audioMgr) {
      audioMgr.setLanguage(lang);
      audioMgr.continuousMode = cont;
      audioMgr.wakeWordEnabled = wakeEn;
      audioMgr.wakeWord = wakeWord.toLowerCase();
      audioMgr.spokenResponses = spoken;
      audioMgr.muted = muted;
      audioMgr.volume = vol;
      audioMgr.inputDeviceId = micDev;
    }
    (container.querySelector("#v-mic-out") as HTMLElement).textContent = "Voice settings saved and applied.";
  });

  container.querySelector("#v-test-mic")?.addEventListener("click", async () => {
    const out = container.querySelector("#v-mic-out") as HTMLElement;
    if (!audioMgr?.testMicrophone) {
      out.textContent = "AudioManager unavailable.";
      return;
    }
    out.textContent = "Sampling microphone input...";
    const res = await audioMgr.testMicrophone();
    out.textContent = res.ok ? `Microphone OK (input level: ${res.level})` : `Microphone FAIL: ${res.error}`;
  });

  container.querySelector("#v-test")?.addEventListener("click", async () => {
    const out = container.querySelector("#v-mic-out") as HTMLElement;
    out.textContent = "Synthesizing offline Piper voice...";
    const res = await api("/api/voice/speak", "POST", { text: "Jarvis offline male voice engine is ready." });
    if (res?.audio_base64 && audioMgr?.playAudio) {
      await audioMgr.playAudio(res.audio_base64);
      out.textContent = `Played offline ${res.engine || "piper"} voice.`;
    } else if (res?.ok) {
      out.textContent = "Played offline SAPI5 voice.";
    } else {
      out.textContent = `TTS FAIL: ${res?.error || "Unable to synthesize speech"}`;
    }
  });
  container.querySelector("#v-stop")?.addEventListener("click", () => api("/api/voice/emergency-stop", "POST", {}));

  const runSuite = async () => {
    const summary = container.querySelector("#v-suite-summary") as HTMLElement;
    const list = container.querySelector("#v-suite-results") as HTMLElement;
    summary.textContent = "Running real voice subsystem diagnostics...";
    const res = await api("/api/voice/test-center", "POST", {});
    summary.textContent = `Passed ${res.passed} / ${res.total} tests`;
    list.innerHTML = (res.results || []).map((t: any) => `
      <div class="list-row">
        <div>
          <span class="badge ${t.passed ? "badge-ok" : "badge-warn"}">${esc(t.status)}</span>
          <strong>${esc(t.name)}</strong> <span class="muted">(${t.execution_ms} ms)</span>
          <div class="muted">Speech: "${esc(t.recognized_speech)}" → Tool: ${esc(t.executed_action)} → ${esc(t.verification || t.error)}</div>
        </div>
        <button class="j-btn j-btn-sm v-retry-btn">Retry</button>
      </div>`).join("");
    list.querySelectorAll(".v-retry-btn").forEach((b) => b.addEventListener("click", runSuite));
  };

  container.querySelector("#v-run-suite")?.addEventListener("click", runSuite);
  container.querySelector("#v-refresh-logs")?.addEventListener("click", () => renderVoice(container, audioMgr));
  container.querySelector("#v-clear-logs")?.addEventListener("click", async () => {
    await api("/api/voice/logs", "DELETE");
    renderVoice(container, audioMgr);
  });
}

// ── 5. Windows Desktop Control & Advanced Application Automation ─────────────
export async function renderWindows(container: HTMLElement, confirmAction: ConfirmHandler): Promise<void> {
  const [statusRes, runningApps, wins, installedApps, logsRes, shotRes] = await Promise.all([
    api("/api/windows/status").catch(() => ({ ok: false, status: "idle", active_window: "Desktop", last_command: "None", last_status: "ready" })),
    api("/api/windows/running-apps").catch(() => []),
    api("/api/windows/list").catch(() => []),
    api("/api/windows/apps").catch(() => []),
    api("/api/windows/logs?limit=15").catch(() => []),
    api("/api/windows/latest-screenshot").catch(() => ({ ok: false })),
  ]);

  const activeApp = statusRes.active_window || (wins[0]?.title) || "None";
  const autoStatus = statusRes.status || "idle";
  const lastCmd = statusRes.last_command || "System Ready";
  const cmdStatus = statusRes.last_status || "ready";
  const isEstop = Boolean(statusRes.emergency_stop);

  const statusBadgeCls = isEstop
    ? "badge-warn"
    : autoStatus === "running"
    ? "badge-ok"
    : autoStatus === "cancelled"
    ? "badge-warn"
    : "badge-accent";

  const cmdBadgeCls = cmdStatus === "success" || cmdStatus === "ready"
    ? "badge-ok"
    : cmdStatus === "awaiting_confirmation"
    ? "badge-warn"
    : cmdStatus === "failed" || cmdStatus === "error"
    ? "badge-danger"
    : "badge-accent";

  const topApps = [
    "Antigravity", "Word", "Excel", "PowerPoint", "Chrome", "Edge",
    "VS Code", "WhatsApp", "Discord", "Android Studio", "GitHub Desktop",
    "VLC", "PowerShell", "Notepad", "Paint", "Calculator", "Snipping Tool", "Task Manager"
  ];

  container.innerHTML = `
    <!-- Top Windows Automation Control Bar -->
    <div class="glass-card" style="margin-bottom:12px; padding:12px 16px;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
        <div style="display:flex; align-items:center; gap:12px; flex-wrap:wrap;">
          <div>
            <span style="font-size:0.75rem; color:var(--muted); text-transform:uppercase; letter-spacing:0.5px;">Automation Engine</span>
            <div style="display:flex; align-items:center; gap:6px; margin-top:2px;">
              <span class="badge ${statusBadgeCls}" id="win-engine-status" style="font-size:0.8rem; text-transform:uppercase;">${esc(autoStatus)}</span>
              ${isEstop ? '<span class="badge badge-warn" style="font-size:0.75rem;">🛑 E-STOP ACTIVE</span>' : ''}
            </div>
          </div>
          <div style="border-left:1px solid var(--border); padding-left:12px;">
            <span style="font-size:0.75rem; color:var(--muted); text-transform:uppercase; letter-spacing:0.5px;">Currently Active Application</span>
            <div id="win-active-app" style="font-weight:600; font-size:0.9rem; color:var(--accent2); max-width:280px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">
              🪟 ${esc(activeApp)}
            </div>
          </div>
          <div style="border-left:1px solid var(--border); padding-left:12px;">
            <span style="font-size:0.75rem; color:var(--muted); text-transform:uppercase; letter-spacing:0.5px;">Last Command / Status</span>
            <div style="display:flex; align-items:center; gap:6px; margin-top:2px;">
              <span id="win-last-cmd" style="font-size:0.82rem; max-width:240px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(lastCmd)}</span>
              <span class="badge ${cmdBadgeCls}" id="win-cmd-status">${esc(cmdStatus)}</span>
            </div>
          </div>
        </div>

        <div class="btn-row" style="align-items:center;">
          <button class="j-btn" id="win-cancel-btn" title="Cancel currently running automation">⏹ Cancel Automation</button>
          <button class="j-btn j-btn-danger" id="win-estop-btn" style="font-weight:700;" title="Immediately halt all automation routines">🛑 Emergency Stop</button>
          <button class="j-btn" id="win-reset-estop-btn" title="Clear emergency stop and resume engine readiness">🔄 Reset Stop</button>
          <button class="j-btn" id="win-refresh-btn" title="Refresh live telemetry">🔃 Refresh</button>
        </div>
      </div>
    </div>

    <!-- Main Workspace Grid -->
    <div class="grid-2">
      <!-- Left Column: Applications & Windows Manager -->
      <div style="display:flex; flex-direction:column; gap:12px;">
        <!-- Running Applications -->
        <div class="glass-card">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <div class="card-title" style="margin:0;">Running Desktop Applications (${runningApps.length})</div>
            <input id="win-proc-filter" placeholder="Filter running apps..." style="max-width:160px; font-size:0.75rem; padding:3px 8px; border-radius:6px; border:1px solid var(--border); background:var(--surface);" />
          </div>
          <div class="scroll-list" id="win-running-list" style="max-height:210px;">
            ${runningApps.length ? runningApps.slice(0, 30).map((p: any) => `
              <div class="list-row win-app-row" data-name="${esc(p.name)}">
                <div>
                  <div style="font-weight:600; font-size:0.82rem;">${esc(p.name)}</div>
                  <div class="muted" style="font-size:0.7rem;">PID ${p.pid} · ${p.memory_mb} MB · CPU ${p.cpu_percent}%</div>
                </div>
                <div class="btn-row">
                  <button class="j-btn j-btn-sm" data-focus-app="${esc(p.name)}">Focus</button>
                  <button class="j-btn j-btn-sm j-btn-danger" data-close-app="${esc(p.name)}">Close</button>
                </div>
              </div>
            `).join("") : `<div class="muted" style="padding:10px 0;">No active background user applications detected.</div>`}
          </div>
        </div>

        <!-- Open Windows Manager -->
        <div class="glass-card">
          <div class="card-title">Desktop Window Manager (${wins.length})</div>
          <div class="scroll-list" style="max-height:190px;">
            ${wins.slice(0, 20).map((w: any) => `
              <div class="list-row">
                <div style="max-width:240px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; font-size:0.82rem;">
                  <span style="color:${w.title === activeApp ? 'var(--positive)' : 'var(--text)'};">●</span>
                  ${esc(w.title)}
                </div>
                <div class="btn-row">
                  <button class="j-btn j-btn-sm" data-wact="focus" data-wt="${esc(w.title)}">Focus</button>
                  <button class="j-btn j-btn-sm" data-wact="minimize" data-wt="${esc(w.title)}">Min</button>
                  <button class="j-btn j-btn-sm" data-wact="maximize" data-wt="${esc(w.title)}">Max</button>
                  <button class="j-btn j-btn-sm j-btn-danger" data-wact="close" data-wt="${esc(w.title)}">✕</button>
                </div>
              </div>
            `).join("")}
          </div>
        </div>

        <!-- Quick Application Launcher -->
        <div class="glass-card">
          <div class="card-title">Quick App Launcher (${installedApps.length || 'Discovered'} Apps)</div>
          <div class="btn-row" style="margin-bottom:10px;">
            ${topApps.map((a) => `<button class="j-btn j-btn-sm" data-launch-quick="${esc(a)}">${esc(a)}</button>`).join("")}
          </div>
          <div class="inline-form">
            <input id="w-app-name" placeholder="Type app name (e.g. word, excel, antigravity, code, cmd)..." />
            <button class="j-btn j-btn-primary" id="w-launch">Launch App</button>
          </div>
        </div>
      </div>

      <!-- Right Column: Screen Preview, Office & Automations -->
      <div style="display:flex; flex-direction:column; gap:12px;">
        <!-- Screen Capture & Vision AI Preview -->
        <div class="glass-card">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <div class="card-title" style="margin:0;">Desktop Screen &amp; Vision AI</div>
            <label style="display:flex; align-items:center; gap:6px; font-size:0.75rem; cursor:pointer;">
              <input type="checkbox" id="win-preview-toggle" checked /> Show Preview
            </label>
          </div>
          <div id="win-shot-container" style="background:#090d16; border:1px solid var(--border); border-radius:8px; overflow:hidden; min-height:160px; max-height:220px; display:flex; align-items:center; justify-content:center; position:relative;">
            ${shotRes?.image_base64
              ? `<img id="win-shot-img" src="data:image/png;base64,${shotRes.image_base64}" style="max-width:100%; max-height:220px; object-fit:contain; display:block;" />`
              : `<span class="muted" id="win-shot-placeholder">Click 'Capture Screen' to preview</span>`}
          </div>
          <div class="btn-row" style="margin-top:10px;">
            <button class="j-btn j-btn-primary" id="w-shot">📸 Capture Screen</button>
            <button class="j-btn j-btn-primary" id="w-analyze">🧠 Explain My Screen</button>
            <button class="j-btn" id="w-read-selected">📋 Read Selected File</button>
          </div>
          <div id="w-out" class="muted-note" style="margin-top:8px; max-height:110px; overflow-y:auto; font-family:monospace; font-size:0.78rem; line-height:1.4;"></div>
        </div>

        <!-- Office & Developer Automations -->
        <div class="glass-card">
          <div class="card-title">Office &amp; Developer Automations</div>
          <div style="display:grid; grid-template-columns:1fr 1fr; gap:8px;">
            <button class="j-btn" id="w-act-word">📝 Write Report in Word</button>
            <button class="j-btn" id="w-act-excel">📊 Create Excel Spreadsheet</button>
            <button class="j-btn" id="w-act-flutter-run">📱 Run Flutter Application</button>
            <button class="j-btn" id="w-act-flutter-err">🔍 Check Project Errors</button>
            <button class="j-btn" id="w-act-antigravity">⚡ Open Project in Antigravity</button>
            <button class="j-btn" id="w-act-search-google">🌐 Search Google</button>
            <button class="j-btn" id="w-act-open-folder">📁 Open Folder</button>
            <button class="j-btn" id="w-act-create-folder">🗂 Create Folder</button>
          </div>
        </div>

        <!-- System Hardware & Power Controls -->
        <div class="glass-card">
          <div class="card-title">System &amp; Power Controls</div>
          <div class="btn-row">
            <button class="j-btn j-btn-sm" data-vol="down">Vol -</button>
            <button class="j-btn j-btn-sm" data-vol="mute">Mute</button>
            <button class="j-btn j-btn-sm" data-vol="up">Vol +</button>
            <button class="j-btn j-btn-sm" data-setting="wifi">Wi-Fi</button>
            <button class="j-btn j-btn-sm" data-setting="bluetooth">Bluetooth</button>
            <button class="j-btn j-btn-sm" data-setting="display">Display</button>
            <button class="j-btn j-btn-sm" data-setting="power">Power</button>
            <button class="j-btn j-btn-sm" id="w-lock">🔒 Lock Windows</button>
            <button class="j-btn j-btn-sm j-btn-danger" id="w-sleep">Sleep</button>
            <button class="j-btn j-btn-sm j-btn-danger" id="w-restart">Restart</button>
            <button class="j-btn j-btn-sm j-btn-danger" id="w-shutdown">Shutdown</button>
          </div>
        </div>

        <!-- Automation Logs & Audit Feed -->
        <div class="glass-card">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <div class="card-title" style="margin:0;">Automation Audit Log</div>
            <button class="j-btn j-btn-sm" id="w-clear-logs">Clear Logs</button>
          </div>
          <div class="scroll-list" id="win-logs-list" style="max-height:130px; font-size:0.75rem;">
            ${logsRes.length ? logsRes.slice(0, 10).map((lg: any) => `
              <div class="list-row" style="padding:3px 6px;">
                <div>
                  <span style="font-weight:600; color:var(--text);">${esc(lg.action_type)}</span>
                  ${lg.application_name ? `<span class="muted">(${esc(lg.application_name)})</span>` : ''}
                  <div class="muted" style="font-size:0.68rem;">${esc(lg.details || '')}</div>
                </div>
                <div style="display:flex; align-items:center; gap:6px;">
                  <span class="muted" style="font-size:0.68rem;">${lg.duration_ms}ms</span>
                  <span class="badge ${lg.status === 'success' ? 'badge-ok' : 'badge-warn'}">${esc(lg.status)}</span>
                </div>
              </div>
            `).join("") : `<div class="muted" style="padding:6px 0;">No automation actions recorded yet.</div>`}
          </div>
        </div>
      </div>
    </div>
  `;

  const outEl = container.querySelector("#w-out") as HTMLElement;
  const setOut = (txt: string) => { if (outEl) outEl.textContent = txt; };

  // ── Event Handlers ──────────────────────────────────────────────────────────

  // Emergency Stop & Reset
  container.querySelector("#win-estop-btn")?.addEventListener("click", async () => {
    const res = await api("/api/windows/emergency-stop", "POST", {});
    setOut("🛑 EMERGENCY STOP TRIGGERED: All automation halted immediately.");
    renderWindows(container, confirmAction);
  });

  container.querySelector("#win-reset-estop-btn")?.addEventListener("click", async () => {
    const res = await api("/api/windows/reset-emergency-stop", "POST", {});
    setOut("Emergency stop cleared. Automation engine is ready.");
    renderWindows(container, confirmAction);
  });

  container.querySelector("#win-cancel-btn")?.addEventListener("click", async () => {
    const res = await api("/api/windows/cancel", "POST", {});
    setOut("Active automation task cancelled.");
    renderWindows(container, confirmAction);
  });

  container.querySelector("#win-refresh-btn")?.addEventListener("click", () => renderWindows(container, confirmAction));

  // Running Process Filter
  const procFilter = container.querySelector("#win-proc-filter") as HTMLInputElement;
  procFilter?.addEventListener("input", () => {
    const q = procFilter.value.toLowerCase().trim();
    container.querySelectorAll(".win-app-row").forEach((row) => {
      const name = (row.getAttribute("data-name") || "").toLowerCase();
      (row as HTMLElement).style.display = (!q || name.includes(q)) ? "flex" : "none";
    });
  });

  // Focus / Close Running Apps
  container.querySelectorAll("[data-focus-app]").forEach((b) => b.addEventListener("click", async () => {
    const appName = b.getAttribute("data-focus-app");
    if (appName) {
      const r = await api("/api/windows/window-action", "POST", { title: appName, action: "focus" });
      setOut(r.ok ? `Focused ${appName}` : (r.error || `Could not focus ${appName}`));
    }
  }));

  container.querySelectorAll("[data-close-app]").forEach((b) => b.addEventListener("click", () => {
    const appName = b.getAttribute("data-close-app");
    if (appName) {
      confirmAction(`Confirm closing application '${appName}'?`, async () => {
        const r = await api("/api/windows/close", "POST", { name: appName, confirmed: true });
        setOut(r.ok ? `Closed ${appName}` : (r.error || `Failed to close ${appName}`));
        setTimeout(() => renderWindows(container, confirmAction), 600);
      });
    }
  }));

  // Window Manager Actions
  container.querySelectorAll("[data-wact]").forEach((b) => b.addEventListener("click", async () => {
    const wt = b.getAttribute("data-wt");
    const act = b.getAttribute("data-wact");
    if (wt && act) {
      const r = await api("/api/windows/window-action", "POST", { title: wt, action: act });
      setOut(r.ok ? `Window ${act}: ${wt}` : r.error);
    }
  }));

  // Quick App Launchers
  container.querySelectorAll("[data-launch-quick]").forEach((b) => b.addEventListener("click", async () => {
    const app = b.getAttribute("data-launch-quick");
    if (app) {
      setOut(`Launching ${app}...`);
      const r = await api("/api/windows/launch", "POST", { name: app });
      setOut(r.ok ? `✓ Launched ${r.launched || app}` : (r.error || `Could not launch ${app}`));
      setTimeout(() => renderWindows(container, confirmAction), 1200);
    }
  }));

  // Custom App Launcher
  container.querySelector("#w-launch")?.addEventListener("click", async () => {
    const name = (container.querySelector("#w-app-name") as HTMLInputElement).value.trim();
    if (name) {
      setOut(`Launching ${name}...`);
      const r = await api("/api/windows/launch", "POST", { name });
      setOut(r.ok ? `✓ Launched ${r.launched || name}` : (r.error || `Could not launch ${name}`));
      setTimeout(() => renderWindows(container, confirmAction), 1200);
    }
  });

  // Screen Capture & Vision AI
  container.querySelector("#w-shot")?.addEventListener("click", async () => {
    setOut("Capturing desktop screen...");
    const r = await api("/api/windows/screenshot", "POST", {});
    if (r.ok && r.image_base64) {
      setOut(`✓ Screenshot saved: ${r.path} (${r.width}x${r.height})`);
      const containerEl = container.querySelector("#win-shot-container");
      if (containerEl) {
        containerEl.innerHTML = `<img id="win-shot-img" src="data:image/png;base64,${r.image_base64}" style="max-width:100%; max-height:220px; object-fit:contain; display:block;" />`;
      }
    } else {
      setOut(r.error || "Screenshot failed.");
    }
  });

  container.querySelector("#w-analyze")?.addEventListener("click", async () => {
    setOut("Analyzing active desktop screen with local Vision AI...");
    const r = await api("/api/windows/analyze-screen", "POST", { question: "Explain what is displayed on my screen in detail." });
    setOut(r.ok ? r.analysis : (r.error || "Vision AI analysis failed."));
  });

  container.querySelector("#w-read-selected")?.addEventListener("click", async () => {
    setOut("Reading currently selected file or text...");
    const r = await api("/api/windows/clipboard/read-selected", "POST", {});
    if (r.ok) {
      if (r.file_path) {
        setOut(`File: ${r.file_name} (${r.file_path})\n\n${r.content}`);
      } else {
        setOut(`Selected text: ${r.selected_text}`);
      }
    } else {
      setOut(r.error || "No file or text selected in current window.");
    }
  });

  // Office & Developer Automations
  container.querySelector("#w-act-word")?.addEventListener("click", async () => {
    setOut("Generating executive report in Microsoft Word...");
    const r = await api("/api/windows/office/word-report", "POST", { topic: "Project Performance & Autonomous Execution Summary" });
    setOut(r.ok ? `✓ Created and opened Word report: ${r.document_path}` : (r.error || "Word creation failed."));
  });

  container.querySelector("#w-act-excel")?.addEventListener("click", async () => {
    setOut("Creating formatted Excel spreadsheet with formulas and chart...");
    const r = await api("/api/windows/office/excel", "POST", {
      title: "Quarterly Budget & Automation Metrics",
      headers: ["Department", "Allocation", "Spent", "Remaining", "Efficiency"],
      rows: [
        ["Engineering", 85000, 72000, 13000, "92%"],
        ["Infrastructure", 42000, 39500, 2500, "88%"],
        ["Security & Compliance", 28000, 24000, 4000, "95%"],
        ["AI & Automation", 65000, 58000, 7000, "96%"],
      ],
      formulas: { "B": "=SUM(B2:B5)", "C": "=SUM(C2:C5)", "D": "=SUM(D2:D5)" },
      create_chart: true,
      chart_type: "bar",
    });
    setOut(r.ok ? `✓ Created and opened Excel spreadsheet: ${r.spreadsheet_path}` : (r.error || "Excel creation failed."));
  });

  container.querySelector("#w-act-flutter-run")?.addEventListener("click", async () => {
    setOut("Starting Flutter application...");
    const r = await api("/api/windows/developer/flutter-run", "POST", {});
    setOut(r.ok ? `✓ Flutter launched: ${r.command} (Path: ${r.project_path})` : (r.error || "Flutter start failed."));
  });

  container.querySelector("#w-act-flutter-err")?.addEventListener("click", async () => {
    setOut("Scanning project diagnostics and checking errors...");
    const r = await api("/api/windows/developer/check-errors", "POST", {});
    setOut(r.ok ? `Project Diagnostics (${r.project_type}):\n${r.diagnostics}` : (r.error || "Diagnostic check failed."));
  });

  container.querySelector("#w-act-antigravity")?.addEventListener("click", async () => {
    setOut("Opening project in Antigravity...");
    const r = await api("/api/windows/developer/open-ide", "POST", { ide: "antigravity" });
    setOut(r.ok ? `✓ Opened project in Antigravity (${r.launched})` : (r.error || "Antigravity open failed."));
  });

  container.querySelector("#w-act-search-google")?.addEventListener("click", async () => {
    const q = prompt("Enter Google search query:", "Windows application automation");
    if (q) {
      setOut(`Searching Google for '${q}'...`);
      const r = await api("/api/windows/browser/search", "POST", { query: q });
      setOut(r.ok ? `✓ Opened Google Search for '${q}'` : r.error);
    }
  });

  container.querySelector("#w-act-open-folder")?.addEventListener("click", async () => {
    const f = prompt("Folder to open (downloads, desktop, documents, or path):", "downloads");
    if (f) {
      const r = await api("/api/windows/folder/open", "POST", { folder: f });
      setOut(r.ok ? `✓ Opened folder: ${r.opened}` : r.error);
    }
  });

  container.querySelector("#w-act-create-folder")?.addEventListener("click", async () => {
    const f = prompt("Enter new folder name:", "JARVIS_Automation_Workspace");
    if (f) {
      const r = await api("/api/windows/folder/create", "POST", { folder_name: f });
      setOut(r.ok ? `✓ Created folder: ${r.created}` : r.error);
    }
  });

  // System & Volume & Power
  container.querySelectorAll("[data-vol]").forEach((b) => b.addEventListener("click", () => api("/api/windows/volume", "POST", { action: b.getAttribute("data-vol") })));
  container.querySelectorAll("[data-setting]").forEach((b) => b.addEventListener("click", () => api("/api/windows/settings", "POST", { section: b.getAttribute("data-setting") })));
  container.querySelector("#w-lock")?.addEventListener("click", () => api("/api/windows/power", "POST", { action: "lock" }));

  (["sleep", "restart", "shutdown"] as const).forEach((act) => {
    container.querySelector(`#w-${act}`)?.addEventListener("click", () => {
      confirmAction(`Confirm Windows ${act.toUpperCase()}?`, async () => {
        await api("/api/windows/power", "POST", { action: act, confirmed: true });
      });
    });
  });

  // Clear Logs
  container.querySelector("#w-clear-logs")?.addEventListener("click", async () => {
    await api("/api/windows/clear-logs", "POST", {});
    const listEl = container.querySelector("#win-logs-list");
    if (listEl) listEl.innerHTML = `<div class="muted" style="padding:6px 0;">Logs cleared.</div>`;
  });
}

// ── 6. File & Folder Manager ──────────────────────────────────────────────────
export async function renderFiles(container: HTMLElement, confirmAction: ConfirmHandler): Promise<void> {
  container.innerHTML = `
    <div class="glass-card">
      <div class="card-title">Local File & Document Manager</div>
      <div class="inline-form">
        <input id="f-root" placeholder="Folder path (e.g. C:\\Users\\...\\Desktop)" />
        <input id="f-query" placeholder="Search filename..." />
        <button class="j-btn j-btn-primary" id="f-search">Search</button>
        <button class="j-btn" id="f-dups">Find Duplicates</button>
        <button class="j-btn" id="f-index">Index Docs</button>
        <button class="j-btn j-btn-danger" id="f-org">Organize Folder</button>
      </div>
      <div id="f-results" class="scroll-list" style="margin-top:10px; max-height:420px"></div>
    </div>
  `;

  const resEl = container.querySelector("#f-results") as HTMLElement;
  container.querySelector("#f-search")?.addEventListener("click", async () => {
    const root = (container.querySelector("#f-root") as HTMLInputElement).value.trim() || ".";
    const q = (container.querySelector("#f-query") as HTMLInputElement).value.trim();
    const files = await api(`/api/files/search?root=${encodeURIComponent(root)}&q=${encodeURIComponent(q)}`);
    resEl.innerHTML = files.map((f: any) => `
      <div class="list-row">
        <div><span class="badge badge-accent">${esc(f.category)}</span> <strong>${esc(f.name)}</strong> <span class="muted">${esc(f.path)}</span></div>
        <button class="j-btn j-btn-sm j-btn-danger" data-fdel="${esc(f.path)}">Trash</button>
      </div>`).join("") || `<div class="muted">No files found.</div>`;
    resEl.querySelectorAll("[data-fdel]").forEach((b) => b.addEventListener("click", () => {
      const path = b.getAttribute("data-fdel")!;
      confirmAction(`Move '${path}' to Recycle Bin?`, async () => {
        await api("/api/files/delete", "POST", { path, permanent: false, confirmed: true });
        (container.querySelector("#f-search") as HTMLButtonElement).click();
      });
    }));
  });
  container.querySelector("#f-dups")?.addEventListener("click", async () => {
    const root = (container.querySelector("#f-root") as HTMLInputElement).value.trim() || ".";
    const r = await api("/api/files/duplicates", "POST", { folder: root });
    resEl.innerHTML = `<div class="muted">Found ${r.groups_count || 0} duplicate group(s).</div>` +
      (r.duplicate_groups || []).map((g: string[]) => `<div class="list-row mono">${g.map(esc).join(" == ")}</div>`).join("");
  });
  container.querySelector("#f-index")?.addEventListener("click", async () => {
    const root = (container.querySelector("#f-root") as HTMLInputElement).value.trim() || ".";
    const r = await api("/api/files/index", "POST", { folder: root });
    resEl.innerHTML = `<div class="muted">Indexed ${r.indexed || 0} documents into local FTS5 index.</div>`;
  });
  container.querySelector("#f-org")?.addEventListener("click", () => {
    const root = (container.querySelector("#f-root") as HTMLInputElement).value.trim();
    if (!root) return;
    confirmAction(`Organize all files in '${root}' into category subfolders?`, async () => {
      const r = await api("/api/files/organize", "POST", { folder: root, confirmed: true });
      resEl.innerHTML = `<div class="muted">Organized ${r.moved || 0} files.</div>`;
    });
  });
}

// ── 7. System Monitor ─────────────────────────────────────────────────────────
export async function renderMonitor(container: HTMLElement): Promise<void> {
  const [snap, procs, startup] = await Promise.all([
    api("/api/system/snapshot"),
    api("/api/system/processes?limit=15"),
    api("/api/system/startup"),
  ]);

  container.innerHTML = `
    <div class="grid-3">
      <div class="glass-card"><div class="card-title">CPU</div><div class="big-stat">${snap.cpu?.percent ?? 0}%</div><div class="muted">${snap.hardware?.cpu_cores_logical ?? 0} Threads · ${snap.cpu?.freq_mhz ?? 0} MHz</div></div>
      <div class="glass-card"><div class="card-title">RAM</div><div class="big-stat">${snap.ram?.percent ?? 0}%</div><div class="muted">${snap.ram?.used_gb ?? 0} / ${snap.ram?.total_gb ?? 0} GB</div></div>
      <div class="glass-card"><div class="card-title">Network & Battery</div><div class="big-stat">↓${snap.network?.download_kbps ?? 0} KB/s</div><div class="muted">↑${snap.network?.upload_kbps ?? 0} KB/s · ${snap.battery?.present ? `${snap.battery.percent}%` : "AC Power"}</div></div>
    </div>

    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Live Performance History (CPU / RAM)</div>
      <canvas id="sys-chart" width="800" height="140" style="width:100%;height:140px"></canvas>
    </div>

    <div class="grid-2" style="margin-top:12px">
      <div class="glass-card">
        <div class="card-title">Top Processes</div>
        <div class="scroll-list">
          ${procs.map((p: any) => `<div class="list-row"><span>${esc(p.name)} (${p.pid})</span><span class="mono">${p.memory_percent}% RAM · ${p.cpu_percent}% CPU</span></div>`).join("")}
        </div>
      </div>
      <div class="glass-card">
        <div class="card-title">Startup Applications (${startup.length})</div>
        <div class="scroll-list">
          ${startup.map((s: any) => `<div class="list-row"><strong>${esc(s.name)}</strong><span class="muted mono">${esc(s.command)}</span></div>`).join("") || `<div class="muted">None detected.</div>`}
        </div>
      </div>
    </div>
  `;

  const canvas = container.querySelector("#sys-chart") as HTMLCanvasElement;
  const hist: any[] = snap.history || [];
  if (canvas && hist.length > 1) {
    const ctx = canvas.getContext("2d")!;
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);
    const drawLine = (key: string, color: string) => {
      ctx.beginPath();
      ctx.strokeStyle = color;
      ctx.lineWidth = 2;
      hist.forEach((pt, idx) => {
        const x = (idx / (hist.length - 1)) * w;
        const y = h - ((pt[key] || 0) / 100) * (h - 10) - 5;
        if (idx === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      });
      ctx.stroke();
    };
    drawLine("cpu_pct", "#06b6d4");
    drawLine("ram_pct", "#7c3aed");
  }
}

// ── 8. AI Coding Studio ───────────────────────────────────────────────────────
export async function renderCoding(container: HTMLElement): Promise<void> {
  const langs = await api("/api/coding/languages");
  container.innerHTML = `
    <div class="glass-card">
      <div class="card-title">Local AI Coding Studio (18 Languages · Offline)</div>
      <div class="inline-form">
        <select id="c-lang">${(langs.languages || []).map((l: string) => `<option value="${esc(l)}">${esc(l)}</option>`).join("")}</select>
        <select id="c-task">
          <option value="generate">Generate Code</option><option value="complete">Complete Code</option>
          <option value="explain">Explain</option><option value="debug">Debug / Fix</option>
          <option value="refactor">Refactor</option><option value="optimize">Optimize</option>
          <option value="review">Code Review</option><option value="unit_test">Unit Tests</option>
          <option value="docs">Generate Docs</option><option value="readme">Generate README</option>
        </select>
        <button class="j-btn j-btn-primary" id="c-run">Run AI Task</button>
      </div>
      <textarea id="c-input" rows="6" placeholder="Paste code or describe what to build..."></textarea>
      <pre id="c-output" class="code-out"></pre>
    </div>

    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Inspect &amp; Edit Project File (Diff Preview)</div>
      <div class="inline-form">
        <input id="c-file-path" placeholder="Path to file (e.g. E:/project/AI/jarvis/README.md)" />
        <button class="j-btn" id="c-load-file">Load File</button>
        <button class="j-btn" id="c-diff-btn">Preview Diff</button>
        <button class="j-btn j-btn-primary" id="c-apply-btn">Apply Edit</button>
      </div>
      <textarea id="c-file-content" rows="6" class="mono" placeholder="Loaded file content..."></textarea>
      <pre id="c-diff-out" class="code-out"></pre>
    </div>

    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Repository, Git & Local Terminal / Compiler</div>
      <div class="inline-form">
        <input id="c-cmd" placeholder="Command (e.g. git status, python --version, pytest)..." />
        <input id="c-cwd" placeholder="Working directory (optional)" />
        <button class="j-btn j-btn-primary" id="c-exec">Run Command</button>
      </div>
      <pre id="c-term-out" class="code-out"></pre>
    </div>
  `;

  container.querySelector("#c-run")?.addEventListener("click", async () => {
    const out = container.querySelector("#c-output") as HTMLElement;
    out.textContent = "Running local coding model...";
    const res = await api("/api/coding/task", "POST", {
      language: (container.querySelector("#c-lang") as HTMLSelectElement).value,
      task: (container.querySelector("#c-task") as HTMLSelectElement).value,
      input: (container.querySelector("#c-input") as HTMLTextAreaElement).value,
    });
    out.textContent = res.ok ? res.output : (res.error || "Local coding model unavailable.");
  });
  container.querySelector("#c-load-file")?.addEventListener("click", async () => {
    const p = (container.querySelector("#c-file-path") as HTMLInputElement).value;
    const res = await api("/api/coding/read-file", "POST", { path: p });
    const ta = container.querySelector("#c-file-content") as HTMLTextAreaElement;
    const diffOut = container.querySelector("#c-diff-out") as HTMLElement;
    if (res.ok) {
      ta.value = res.content;
      diffOut.textContent = `Loaded ${res.path}`;
    } else {
      diffOut.textContent = res.error || "Failed to load file";
    }
  });
  container.querySelector("#c-diff-btn")?.addEventListener("click", async () => {
    const p = (container.querySelector("#c-file-path") as HTMLInputElement).value;
    const content = (container.querySelector("#c-file-content") as HTMLTextAreaElement).value;
    const res = await api("/api/coding/apply-edit", "POST", { path: p, content, confirmed: false });
    (container.querySelector("#c-diff-out") as HTMLElement).textContent = res.diff || "(No changes)";
  });
  container.querySelector("#c-apply-btn")?.addEventListener("click", async () => {
    const p = (container.querySelector("#c-file-path") as HTMLInputElement).value;
    const content = (container.querySelector("#c-file-content") as HTMLTextAreaElement).value;
    const res = await api("/api/coding/apply-edit", "POST", { path: p, content, confirmed: true });
    (container.querySelector("#c-diff-out") as HTMLElement).textContent = res.applied
      ? `✓ Saved changes to ${res.path}`
      : (res.error || "Failed to apply edit");
  });
  container.querySelector("#c-exec")?.addEventListener("click", async () => {
    const out = container.querySelector("#c-term-out") as HTMLElement;
    const res = await api("/api/coding/terminal", "POST", {
      command: (container.querySelector("#c-cmd") as HTMLInputElement).value,
      cwd: (container.querySelector("#c-cwd") as HTMLInputElement).value || null,
    });
    out.textContent = `${res.stdout || ""}${res.stderr ? "\n[STDERR]\n" + res.stderr : ""}` || res.error || "";
  });
}
