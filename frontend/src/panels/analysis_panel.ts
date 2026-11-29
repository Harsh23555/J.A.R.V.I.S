/** analysis_panel.ts — Data analysis chart viewer */

export interface AnalysisData {
  rows:          number;
  columns:       number;
  column_names:  string[];
  summary_stats: Record<string, any>;
  insights:      string[];
  anomalies:     string[];
  charts:        { type: string; data: string }[];
  report:        string;
}

export class AnalysisPanel {
  private panel: HTMLElement;
  private visible = false;

  constructor() {
    this.panel = document.createElement("div");
    this.panel.id = "analysis-panel";
    this.panel.innerHTML = `
      <div class="panel-header">
        <span class="panel-icon">📊</span>
        <span class="panel-title">Data Analysis</span>
        <button class="panel-close" id="analysis-close">✕</button>
      </div>
      <div id="analysis-body" class="analysis-body"></div>
    `;
    document.body.appendChild(this.panel);
    document.getElementById("analysis-close")!.onclick = () => this.hide();
  }

  showAnalysis(data: AnalysisData): void {
    const body = document.getElementById("analysis-body")!;
    const chartsHtml = data.charts
      .map((c) => `
        <div class="analysis-chart">
          <div class="chart-label">${c.type.toUpperCase()}</div>
          <img src="data:image/png;base64,${c.data}" alt="${c.type}" />
        </div>
      `)
      .join("");

    const insightsHtml = data.insights
      .map((i) => `<li>${i}</li>`)
      .join("");

    const anomaliesHtml = data.anomalies.length
      ? `<div class="anomaly-block">
          <h4>⚠️ Anomalies</h4>
          <ul>${data.anomalies.map((a) => `<li>${a}</li>`).join("")}</ul>
        </div>`
      : "";

    body.innerHTML = `
      <div class="analysis-meta">
        <span class="meta-badge">${data.rows.toLocaleString()} rows</span>
        <span class="meta-badge">${data.columns} columns</span>
        <span class="meta-badge">${data.column_names.slice(0, 4).join(", ")}${data.column_names.length > 4 ? "…" : ""}</span>
      </div>
      <div class="insights-list"><ul>${insightsHtml}</ul></div>
      ${anomaliesHtml}
      <div class="charts-grid">${chartsHtml}</div>
    `;
    this.show();
  }

  showLoading(): void {
    const body = document.getElementById("analysis-body")!;
    body.innerHTML = `<div class="analysis-loading">
      <div class="spinner"></div>
      <p>Analyzing data…</p>
    </div>`;
    this.show();
  }

  show(): void { this.panel.classList.add("panel-visible"); this.visible = true; }
  hide(): void { this.panel.classList.remove("panel-visible"); this.visible = false; }
  get isVisible(): boolean { return this.visible; }
}
