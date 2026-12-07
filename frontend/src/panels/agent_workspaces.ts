/**
 * agent_workspaces.ts — Data Analysis, Project Manager, Image Studio,
 * Web Research, and Task Planner workspaces for JARVIS v3.0.
 */

function esc(s: unknown): string {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function api(url: string, method = "GET", body?: any): Promise<any> {
  const opts: RequestInit = { method, headers: {} };
  if (body !== undefined) {
    opts.headers = { "Content-Type": "application/json" };
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(url, opts);
  return r.json();
}

// ── 1. Data Analysis Workspace ────────────────────────────────────────────────
let lastDataSummary = "";

export async function renderDataAnalysis(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Data Analysis Workspace (CSV, XLSX, XLS, JSON, TXT, PDF)</div>
        <div id="da-drop" style="border:1px dashed var(--border);padding:20px;border-radius:10px;text-align:center;cursor:pointer;margin-bottom:10px" class="muted">
          Drag &amp; drop a data file here, or click to select
        </div>
        <input id="da-file" type="file" accept=".csv,.xlsx,.xls,.json,.txt,.pdf" style="display:none" />
        <div class="btn-row" style="margin-bottom:8px">
          <button class="j-btn" id="da-clean-btn">Clean Dataset (Drop Dups + Fill Missing)</button>
          <button class="j-btn" id="da-dl-report">Download Report (.md)</button>
          <a class="j-btn" id="da-dl-csv" style="display:none" target="_blank">Download Cleaned CSV</a>
        </div>
        <div class="inline-form">
          <input id="da-qa-q" placeholder="Ask Ollama a question about the uploaded dataset..." />
          <button class="j-btn j-btn-primary" id="da-qa-btn">Ask AI</button>
        </div>
        <div id="da-qa-out" class="code-out" style="display:none"></div>
      </div>
      <div class="glass-card">
        <div class="card-title">Summary Statistics &amp; Insights</div>
        <div id="da-insights" class="muted">Upload a file to view rows, columns, duplicates, outliers, and statistics.</div>
      </div>
    </div>
    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Visualizations (Bar, Trend, Pie, Scatter, Histogram, Heatmap)</div>
      <div id="da-charts" class="grid-2"></div>
    </div>
    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Data Preview (First 15 Rows)</div>
      <div id="da-table" class="scroll-list" style="max-height:280px;overflow:auto"></div>
    </div>
  `;

  const fileInput = container.querySelector("#da-file") as HTMLInputElement;
  const dropZone = container.querySelector("#da-drop") as HTMLElement;
  let lastFile: File | null = null;
  let lastReportMd = "";

  const renderAnalysisData = (data: any) => {
    const ins = container.querySelector("#da-insights") as HTMLElement;
    lastReportMd = data.report || "";
    lastDataSummary = JSON.stringify({
      rows: data.rows,
      columns: data.columns,
      duplicates: data.duplicates,
      column_names: data.column_names,
      summary_stats: data.summary_stats,
      insights: data.insights,
      anomalies: data.anomalies,
      forecast: data.forecast,
      preview: (data.preview || []).slice(0, 5),
    });

    const fc = data.forecast && data.forecast.column
      ? `<div class="kv-row"><span>Forecast (${esc(data.forecast.column)})</span><strong>${esc(data.forecast.direction)} · next: ${esc((data.forecast.predictions || []).slice(0, 3).join(", "))}</strong></div>`
      : "";
    const cleanInfo = data.cleaning_summary
      ? `<div class="badge badge-ok" style="margin-bottom:6px">Cleaned: ${data.cleaning_summary.original_rows} → ${data.cleaning_summary.cleaned_rows} rows, ${data.cleaning_summary.remaining_nulls} nulls</div>`
      : "";

    ins.innerHTML = `
      ${cleanInfo}
      <div class="kv-row"><span>Rows / Columns</span><strong>${data.rows} / ${data.columns}</strong></div>
      <div class="kv-row"><span>Duplicate Rows</span><strong>${data.duplicates ?? 0}</strong></div>
      ${fc}
      <div style="margin-top:8px">${(data.insights || []).map((i: string) => `<div>• ${esc(i)}</div>`).join("")}</div>
      ${(data.anomalies || []).length ? `<div style="margin-top:8px;color:var(--warn)"><strong>Outliers:</strong><br>${data.anomalies.map((a: string) => `• ${esc(a)}`).join("<br>")}</div>` : ""}
    `;

    const chartsEl = container.querySelector("#da-charts") as HTMLElement;
    chartsEl.innerHTML = (data.charts || []).map((c: any) => `
      <div>
        <div class="muted" style="margin-bottom:4px;text-transform:uppercase">${esc(c.type)}</div>
        <img src="data:image/png;base64,${c.data}" style="width:100%;border-radius:8px;border:1px solid var(--border)" />
      </div>
    `).join("") || `<div class="muted">No numeric/categorical charts available for this file.</div>`;

    const tblEl = container.querySelector("#da-table") as HTMLElement;
    const rows: any[] = data.preview || [];
    const cols: string[] = data.column_names || [];
    if (rows.length && cols.length) {
      tblEl.innerHTML = `
        <table style="width:100%;border-collapse:collapse;font-size:.78rem">
          <thead><tr>${cols.map((c) => `<th style="text-align:left;padding:6px;border-bottom:1px solid var(--border);color:var(--accent2)">${esc(c)}</th>`).join("")}</tr></thead>
          <tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td style="padding:5px 6px;border-bottom:1px solid rgba(255,255,255,0.04)">${esc(r[c])}</td>`).join("")}</tr>`).join("")}</tbody>
        </table>`;
    } else {
      tblEl.innerHTML = `<div class="muted">No preview rows.</div>`;
    }
  };

  const processFile = async (file: File) => {
    lastFile = file;
    const ins = container.querySelector("#da-insights") as HTMLElement;
    ins.textContent = `Analyzing ${file.name}...`;
    const fd = new FormData();
    fd.append("file", file);
    const data = await fetch("/api/analyze", { method: "POST", body: fd }).then((r) => r.json());
    if (data.detail || data.error) {
      ins.textContent = `Error: ${data.detail || data.error}`;
      return;
    }
    renderAnalysisData(data);
  };

  container.querySelector("#da-clean-btn")?.addEventListener("click", async () => {
    const ins = container.querySelector("#da-insights") as HTMLElement;
    if (!lastFile) { ins.textContent = "Upload a dataset first before cleaning."; return; }
    ins.textContent = `Cleaning ${lastFile.name}...`;
    const fd = new FormData();
    fd.append("file", lastFile);
    const res = await fetch("/api/data/clean?drop_duplicates=true&fill_missing=median&trim_strings=true", { method: "POST", body: fd }).then((r) => r.json());
    if (!res.ok) { ins.textContent = res.error || "Cleaning failed."; return; }
    renderAnalysisData(res);
    const dl = container.querySelector("#da-dl-csv") as HTMLAnchorElement;
    if (res.download_url && dl) {
      dl.href = res.download_url;
      dl.style.display = "inline-flex";
    }
  });

  container.querySelector("#da-dl-report")?.addEventListener("click", () => {
    if (!lastReportMd) return;
    const blob = new Blob([lastReportMd], { type: "text/markdown;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "jarvis_data_report.md";
    a.click();
  });

  dropZone.addEventListener("click", () => fileInput.click());
  dropZone.addEventListener("dragover", (e) => { e.preventDefault(); });
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    const f = e.dataTransfer?.files?.[0];
    if (f) void processFile(f);
  });
  fileInput.addEventListener("change", () => {
    const f = fileInput.files?.[0];
    if (f) void processFile(f);
  });

  container.querySelector("#da-qa-btn")?.addEventListener("click", async () => {
    const q = (container.querySelector("#da-qa-q") as HTMLInputElement).value.trim();
    const out = container.querySelector("#da-qa-out") as HTMLElement;
    if (!q || !lastDataSummary) {
      out.style.display = "block";
      out.textContent = "Upload a dataset first and enter a question.";
      return;
    }
    out.style.display = "block";
    out.textContent = "Analyzing with Ollama...";
    const res = await api("/api/data/qa", "POST", { question: q, summary: lastDataSummary });
    out.textContent = res.answer || res.error || "No response.";
  });
}

// ── 2. Project Manager Workspace ──────────────────────────────────────────────
export async function renderProjects(container: HTMLElement): Promise<void> {
  const listRes = await api("/api/projects/list");
  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Project Scanner &amp; Dashboard</div>
        <div class="inline-form">
          <input id="pm-path" value="${esc(listRes.workspace || ".")}" placeholder="Project folder path" />
          <button class="j-btn j-btn-primary" id="pm-scan">Scan Project</button>
          <button class="j-btn" id="pm-arch">Architecture</button>
          <button class="j-btn" id="pm-rep">Report</button>
        </div>
        <div class="inline-form" style="margin-top:8px">
          <input id="pm-new-name" placeholder="New project name (e.g. my_api)" />
          <select id="pm-new-tpl">
            <option value="python">Python</option>
            <option value="fastapi">FastAPI</option>
            <option value="react">React</option>
            <option value="node">Node.js</option>
          </select>
          <button class="j-btn" id="pm-create">Create Project</button>
        </div>
        <div class="muted" style="margin-top:8px">Desktop Projects (${(listRes.projects || []).length}): ${(listRes.projects || []).map((p: any) => `<button class="j-btn j-btn-sm pm-pick" data-path="${esc(p.path)}">${esc(p.name)}</button>`).join(" ") || "None yet"}</div>
      </div>
      <div class="glass-card">
        <div class="card-title">Detected Languages, Dependencies &amp; Metrics</div>
        <div id="pm-summary" class="muted">Select or enter a project path and click Scan Project.</div>
      </div>
    </div>
    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">AI Architecture, Bugs &amp; Recommendations</div>
      <div id="pm-ai-out" class="code-out">Waiting for project scan...</div>
    </div>
  `;

  const runScan = async (endpoint: string) => {
    const path = (container.querySelector("#pm-path") as HTMLInputElement).value.trim() || ".";
    const sum = container.querySelector("#pm-summary") as HTMLElement;
    const aiOut = container.querySelector("#pm-ai-out") as HTMLElement;
    aiOut.textContent = "Analyzing project locally...";
    const res = await api(endpoint, "POST", { path, with_ai: true });
    const scan = res.scan || res;
    if (!scan.ok) {
      aiOut.textContent = scan.error || "Project scan failed.";
      return;
    }
    const langs = Object.entries(scan.extensions || scan.languages || {}).map(([k, v]) => `${k}: ${v}`).join(", ");
    const depObj = scan.dependencies || {};
    const depStr = Array.isArray(depObj)
      ? depObj.slice(0, 12).join(", ")
      : Object.keys(depObj).map((k) => `${k} (${Array.isArray(depObj[k]) ? depObj[k].length : "detected"})`).join(", ");
    const fws = (scan.frameworks || []).join(", ") || "None detected";
    const secCount = (scan.security_warnings || []).length;
    sum.innerHTML = `
      <div class="kv-row"><span>Path</span><span class="mono">${esc(scan.root || scan.path || "")}</span></div>
      <div class="kv-row"><span>Total Files</span><strong>${scan.total_files ?? 0}</strong></div>
      <div class="kv-row"><span>Frameworks</span><strong>${esc(fws)}</strong></div>
      <div class="kv-row"><span>Extensions</span><span>${esc(langs || "N/A")}</span></div>
      <div class="kv-row"><span>Dependencies</span><span>${esc(depStr || "None detected")}</span></div>
      <div class="kv-row"><span>Security Warnings</span><strong style="color:${secCount ? "var(--warn)" : "var(--positive)"}">${secCount}</strong></div>
      ${scan.git_status ? `<div class="kv-row"><span>Git</span><span class="mono">${esc(scan.git_status.split("\n")[0])}</span></div>` : ""}
    `;
    aiOut.textContent = res.ai_recommendations || res.diagram || res.report || JSON.stringify(scan, null, 2);
  };

  container.querySelector("#pm-scan")?.addEventListener("click", () => runScan("/api/projects/scan"));
  container.querySelector("#pm-arch")?.addEventListener("click", () => runScan("/api/projects/architecture"));
  container.querySelector("#pm-rep")?.addEventListener("click", () => runScan("/api/projects/report"));
  container.querySelectorAll(".pm-pick").forEach((btn) =>
    btn.addEventListener("click", () => {
      (container.querySelector("#pm-path") as HTMLInputElement).value = (btn as HTMLElement).dataset.path || ".";
      void runScan("/api/projects/scan");
    })
  );
  container.querySelector("#pm-create")?.addEventListener("click", async () => {
    const name = (container.querySelector("#pm-new-name") as HTMLInputElement).value.trim() || "jarvis_app";
    const template = (container.querySelector("#pm-new-tpl") as HTMLSelectElement).value;
    const res = await api("/api/coding/scaffold", "POST", { name, template });
    (container.querySelector("#pm-ai-out") as HTMLElement).textContent = JSON.stringify(res, null, 2);
  });
}

// ── 3. Image Studio Workspace ─────────────────────────────────────────────────
export async function renderImageStudio(container: HTMLElement): Promise<void> {
  const [status, histRes] = await Promise.all([api("/api/images/status"), api("/api/images/history")]);
  const history: any[] = histRes.history || [];
  container.innerHTML = `
    <div class="grid-2">
      <div class="glass-card">
        <div class="card-title">Image Analysis &amp; OCR (Local Ollama Vision)</div>
        <div class="kv-row"><span>Vision Models</span><span>${status.vision_ready ? esc(status.vision_models.join(", ")) : "None installed (pull llava:7b in Local AI Models)"}</span></div>
        <input id="im-file" type="file" accept="image/*" style="margin:10px 0" />
        <input id="im-prompt" value="Describe this image in detail, list objects, and extract any readable text (OCR)." />
        <div class="btn-row" style="margin-top:8px">
          <button class="j-btn j-btn-primary" id="im-analyze">Analyze Image</button>
        </div>
        <img id="im-preview" style="display:none;max-width:100%;max-height:220px;margin-top:10px;border-radius:8px;border:1px solid var(--border)" />
      </div>
      <div class="glass-card">
        <div class="card-title">Image Comparison &amp; Local Generation</div>
        <div class="inline-form">
          <input id="im-cmp-a" type="file" accept="image/*" />
          <input id="im-cmp-b" type="file" accept="image/*" />
          <button class="j-btn" id="im-cmp-btn">Compare Images</button>
        </div>
        <div class="muted" style="margin-top:8px">${esc(status.generation_note)}</div>
        <div class="inline-form" style="margin-top:8px">
          <input id="im-gen-prompt" placeholder="Image generation prompt..." />
          <button class="j-btn" id="im-gen-btn">Generate</button>
        </div>
        <div id="im-out" class="code-out">Upload an image to inspect analysis &amp; OCR output.</div>
      </div>
    </div>
    <div class="glass-card" style="margin-top:12px">
      <div class="card-title">Image Analysis History (${history.length})</div>
      <div class="scroll-list" style="max-height:200px">
        ${history.map((h: any) => `<div class="list-row"><div><strong>${esc(h.filename)}</strong> <span class="muted">(${esc(h.model)})</span><div class="muted">${esc((h.analysis || "").slice(0, 160))}</div></div></div>`).join("") || `<div class="muted">No image analyses recorded yet.</div>`}
      </div>
    </div>
  `;

  const fileEl = container.querySelector("#im-file") as HTMLInputElement;
  const prevEl = container.querySelector("#im-preview") as HTMLImageElement;
  fileEl.addEventListener("change", () => {
    const f = fileEl.files?.[0];
    if (f) {
      prevEl.src = URL.createObjectURL(f);
      prevEl.style.display = "block";
    }
  });

  container.querySelector("#im-analyze")?.addEventListener("click", async () => {
    const f = fileEl.files?.[0];
    const out = container.querySelector("#im-out") as HTMLElement;
    if (!f) { out.textContent = "Please select an image first."; return; }
    out.textContent = "Analyzing image with local Ollama vision model...";
    const fd = new FormData();
    fd.append("file", f);
    const prompt = (container.querySelector("#im-prompt") as HTMLInputElement).value;
    const res = await fetch(`/api/images/analyze?prompt=${encodeURIComponent(prompt)}`, { method: "POST", body: fd }).then((r) => r.json());
    out.textContent = res.ok ? res.analysis : (res.error || "Image analysis failed.");
  });

  container.querySelector("#im-cmp-btn")?.addEventListener("click", async () => {
    const fa = (container.querySelector("#im-cmp-a") as HTMLInputElement).files?.[0];
    const fb = (container.querySelector("#im-cmp-b") as HTMLInputElement).files?.[0];
    const out = container.querySelector("#im-out") as HTMLElement;
    if (!fa || !fb) { out.textContent = "Select both Image A and Image B to compare."; return; }
    out.textContent = "Comparing images...";
    const fd = new FormData();
    fd.append("file_a", fa);
    fd.append("file_b", fb);
    const res = await fetch("/api/images/compare", { method: "POST", body: fd }).then((r) => r.json());
    out.textContent = res.comparison || res.error || JSON.stringify(res, null, 2);
  });

  container.querySelector("#im-gen-btn")?.addEventListener("click", async () => {
    const out = container.querySelector("#im-out") as HTMLElement;
    const res = await api("/api/images/generate", "POST", { prompt: (container.querySelector("#im-gen-prompt") as HTMLInputElement).value });
    out.textContent = res.error || JSON.stringify(res, null, 2);
  });
}

// ── 4. Web Research Workspace ─────────────────────────────────────────────────
export async function renderResearch(container: HTMLElement): Promise<void> {
  container.innerHTML = `
    <div class="glass-card">
      <div class="card-title">Web Research &amp; Source Summarization</div>
      <div class="inline-form">
        <input id="rs-q" placeholder="Search topic, news, technical docs..." />
        <button class="j-btn j-btn-primary" id="rs-go">Search &amp; Summarize</button>
      </div>
      <div id="rs-summary" class="code-out">Enter a query to fetch real search results and summarize them with Ollama.</div>
      <div id="rs-links" class="scroll-list" style="margin-top:10px"></div>
    </div>
  `;

  container.querySelector("#rs-go")?.addEventListener("click", async () => {
    const query = (container.querySelector("#rs-q") as HTMLInputElement).value.trim();
    const sum = container.querySelector("#rs-summary") as HTMLElement;
    const links = container.querySelector("#rs-links") as HTMLElement;
    if (!query) return;
    sum.textContent = "Searching and summarizing...";
    const res = await api("/api/research/query", "POST", { query });
    sum.textContent = res.summary || res.error || "No summary.";
    links.innerHTML = (res.results || []).map((r: any) => `
      <div class="list-row">
        <div>
          <strong>${esc(r.title || r.url)}</strong>
          <div class="muted">${esc(r.snippet || "")}</div>
        </div>
        ${r.url ? `<a class="j-btn j-btn-sm" href="${esc(r.url)}" target="_blank">Open</a>` : ""}
      </div>`).join("");
  });
}

// ── 5. Task Planner Workspace ─────────────────────────────────────────────────
export async function renderTaskPlanner(container: HTMLElement): Promise<void> {
  const data = await api("/api/brain/tasks");
  const tasks: any[] = data.tasks || [];
  const pending: any[] = data.pending_confirmations || [];
  container.innerHTML = `
    <div class="glass-card">
      <div class="card-title">Autonomous Task Planner &amp; Execution Engine</div>
      <div class="inline-form">
        <input id="tp-goal" placeholder="Enter a multi-step goal (e.g. Check CPU and RAM and open Downloads)..." />
        <button class="j-btn j-btn-primary" id="tp-run">Plan &amp; Execute</button>
        <button class="j-btn" id="tp-refresh">Refresh</button>
      </div>
      ${pending.length ? `
        <div style="margin:10px 0">
          <strong>Pending Confirmations (${pending.length}):</strong>
          ${pending.map((p) => `
            <div class="list-row">
              <span>${esc(p.title)} (${esc(p.tool)})</span>
              <div class="btn-row">
                <button class="j-btn j-btn-sm j-btn-primary tp-conf" data-tok="${esc(p.token)}" data-ok="1">Approve</button>
                <button class="j-btn j-btn-sm j-btn-danger tp-conf" data-tok="${esc(p.token)}" data-ok="0">Deny</button>
              </div>
            </div>`).join("")}
        </div>` : ""}
      <div class="scroll-list" style="max-height:380px;margin-top:10px">
        ${tasks.slice().reverse().map((t) => `
          <div class="list-row">
            <div>
              <span class="badge ${t.status === "completed" ? "badge-ok" : t.status === "failed" ? "badge-warn" : "badge-accent"}">${esc(t.status)}</span>
              <strong>${esc(t.goal)}</strong> <span class="muted">(${t.steps_count} steps)</span>
              <div class="muted">${(t.steps || []).map((s: any) => `[${esc(s.status)}] ${esc(s.title)}`).join(" → ")}</div>
            </div>
            ${t.status === "running" || t.status === "planning" ? `<button class="j-btn j-btn-sm j-btn-danger tp-cancel" data-id="${esc(t.task_id)}">Cancel</button>` : ""}
          </div>`).join("") || `<div class="muted">No tasks executed yet.</div>`}
      </div>
    </div>
  `;

  container.querySelector("#tp-run")?.addEventListener("click", async () => {
    const goal = (container.querySelector("#tp-goal") as HTMLInputElement).value.trim();
    if (!goal) return;
    await api("/api/brain/execute", "POST", { goal });
    void renderTaskPlanner(container);
  });
  container.querySelector("#tp-refresh")?.addEventListener("click", () => renderTaskPlanner(container));
  container.querySelectorAll(".tp-cancel").forEach((b) =>
    b.addEventListener("click", async () => {
      await api(`/api/brain/tasks/${(b as HTMLElement).dataset.id}/cancel`, "POST", {});
      void renderTaskPlanner(container);
    })
  );
  container.querySelectorAll(".tp-conf").forEach((b) =>
    b.addEventListener("click", async () => {
      const el = b as HTMLElement;
      await api("/api/brain/confirm", "POST", { token: el.dataset.tok, approved: el.dataset.ok === "1" });
      void renderTaskPlanner(container);
    })
  );
}
