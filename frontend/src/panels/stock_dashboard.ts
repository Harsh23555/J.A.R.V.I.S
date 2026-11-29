/**
 * stock_dashboard.ts — Futuristic Iron Man / J.A.R.V.I.S Stock Market Research &
 * Website Analysis Dashboard.
 * Includes: Stock search, Market watchlist, Live/latest prices, Interactive Canvas
 * price + RSI/MACD charts, Technical indicators, Market news panel, Ollama AI
 * 11-section analysis panel, Voice command indicator, Browser activity status,
 * and Data source / last updated time.
 */

export interface StockDashboardState {
  activeSymbol: string;
  period: string;
  subChart: "rsi" | "macd";
  voiceStatus: string;
  lastVoiceCommand: string;
  lastAnalysis: any | null;
  watchlist: any[];
}

function esc(s: any): string {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function formatMd(md: string): string {
  const safe = esc(md || "");
  return safe
    .replace(/^###\s+(.+)$/gm, `<h4 style="color:#06b6d4;margin:10px 0 4px;font-size:.86rem;letter-spacing:.04em">$1</h4>`)
    .replace(/\*\*(.+?)\*\*/g, `<strong style="color:#f8fafc">$1</strong>`)
    .replace(/\*(.+?)\*/g, `<em style="color:#cbd5e1">$1</em>`)
    .replace(/`([^`]+)`/g, `<code class="mono" style="background:rgba(6,182,212,0.12);padding:1px 5px;border-radius:4px">$1</code>`)
    .replace(/^- (.+)$/gm, `<div style="padding-left:10px;margin:2px 0">• $1</div>`)
    .replace(/\n/g, "<br/>");
}

export class StockDashboard {
  private container: HTMLElement | null = null;
  private state: StockDashboardState = {
    activeSymbol: "NIFTY 50",
    period: "6mo",
    subChart: "rsi",
    voiceStatus: "Standby",
    lastVoiceCommand: "None",
    lastAnalysis: null,
    watchlist: [],
  };

  async mount(container: HTMLElement): Promise<void> {
    this.container = container;
    this.renderShell();
    await Promise.all([
      this.loadWatchlist(),
      this.loadAnalysis(this.state.activeSymbol),
      this.loadBrowserStatus(),
    ]);
  }

  public setVoiceIndicator(status: string, command = ""): void {
    this.state.voiceStatus = status;
    if (command) this.state.lastVoiceCommand = command;
    const el = document.getElementById("sd-voice-badge");
    const cmdEl = document.getElementById("sd-voice-cmd");
    if (el) el.textContent = `Voice: ${this.state.voiceStatus}`;
    if (cmdEl && command) cmdEl.textContent = `Last: "${this.state.lastVoiceCommand}"`;
  }

  public applyLiveUpdate(payload: any): void {
    if (!payload) return;
    if (payload.voice_command) {
      this.setVoiceIndicator("Processed", payload.voice_command);
    }
    if (payload.data?.quote) {
      this.state.lastAnalysis = payload.data;
      this.state.activeSymbol = payload.data.ticker || this.state.activeSymbol;
      if (this.container) this.renderAnalysisData(payload.data);
    } else if (payload.data?.articles) {
      if (this.container) this.renderNews(payload.data.articles);
    }
    this.loadBrowserStatus();
  }

  private renderShell(): void {
    if (!this.container) return;
    this.container.innerHTML = `
      <div class="sd-wrap" style="display:flex;flex-direction:column;gap:12px;height:100%">
        <!-- Top Search & Telemetry Bar -->
        <div class="glass-card" style="padding:12px 14px">
          <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between">
            <div style="display:flex;gap:8px;align-items:center;flex:1;min-width:280px">
              <input id="sd-search-input" type="text" placeholder="Search stock or index (e.g. NIFTY 50, RELIANCE, TATAMOTORS, AAPL)..." value="${esc(this.state.activeSymbol)}" style="flex:1" />
              <select id="sd-period" style="width:90px">
                <option value="1mo">1M</option>
                <option value="3mo">3M</option>
                <option value="6mo" selected>6M</option>
                <option value="1y">1Y</option>
              </select>
              <button class="j-btn j-btn-primary" id="sd-analyze-btn">Analyze</button>
              <button class="j-btn" id="sd-compare-btn" title="Compare two stocks">Compare</button>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <span class="badge badge-accent" id="sd-voice-badge">Voice: ${esc(this.state.voiceStatus)}</span>
              <span class="muted mono" id="sd-voice-cmd" style="font-size:.72rem">Last: "${esc(this.state.lastVoiceCommand)}"</span>
              <span class="badge badge-ok" id="sd-browser-badge">Browser: Ready</span>
              <span class="muted mono" id="sd-updated-at" style="font-size:.72rem">Updated: --</span>
            </div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px;align-items:center">
            <span class="muted" style="font-size:.74rem">Quick Sources:</span>
            <button class="j-btn j-btn-sm sd-site-btn" data-site="tradingview">TradingView</button>
            <button class="j-btn j-btn-sm sd-site-btn" data-site="nse">NSE India</button>
            <button class="j-btn j-btn-sm sd-site-btn" data-site="bse">BSE India</button>
            <button class="j-btn j-btn-sm sd-site-btn" data-site="moneycontrol">Moneycontrol</button>
            <button class="j-btn j-btn-sm sd-site-btn" data-site="economic times">ET Markets</button>
          </div>
        </div>

        <!-- Main 3-Column Futuristic Grid -->
        <div style="display:grid;grid-template-columns:250px 1fr 370px;gap:12px;flex:1;min-height:0">
          <!-- Left: Watchlist + Browser Activity -->
          <div style="display:flex;flex-direction:column;gap:12px;min-height:0;overflow-y:auto">
            <div class="glass-card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <div class="card-title" style="margin:0">Market Watchlist</div>
                <button class="j-btn j-btn-sm" id="sd-wl-refresh">↻</button>
              </div>
              <div id="sd-watchlist" class="scroll-list" style="max-height:320px">Loading watchlist...</div>
            </div>

            <div class="glass-card">
              <div class="card-title">Browser Activity Status</div>
              <div id="sd-browser-status" class="muted" style="font-size:.76rem">Checking Playwright status...</div>
            </div>
          </div>

          <!-- Center: Price Hero + Interactive Chart + Technical Indicators -->
          <div style="display:flex;flex-direction:column;gap:12px;min-height:0;overflow-y:auto">
            <div class="glass-card" id="sd-quote-hero">
              <div class="muted">Select a stock or index to load live/latest quote &amp; technicals...</div>
            </div>

            <div class="glass-card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <div class="card-title" style="margin:0">Interactive Technical Chart (Close · EMA20 · EMA50 · S/R)</div>
                <div class="btn-row">
                  <button class="j-btn j-btn-sm j-btn-primary" id="sd-sub-rsi">RSI(14)</button>
                  <button class="j-btn j-btn-sm" id="sd-sub-macd">MACD</button>
                </div>
              </div>
              <div style="position:relative;width:100%;height:310px">
                <canvas id="sd-chart-canvas" style="width:100%;height:100%;display:block;border-radius:8px;background:rgba(4,6,17,0.75);border:1px solid rgba(56,189,248,0.12)"></canvas>
                <div id="sd-chart-tooltip" style="position:absolute;display:none;pointer-events:none;background:rgba(10,15,36,0.95);border:1px solid #06b6d4;border-radius:8px;padding:6px 10px;font-size:.72rem;font-family:'JetBrains Mono',monospace;z-index:10"></div>
              </div>
            </div>

            <div class="glass-card">
              <div class="card-title">Technical Indicators &amp; Risk Levels</div>
              <div id="sd-technicals" class="grid-3"></div>
            </div>
          </div>

          <!-- Right: Ollama AI Analysis + Market News -->
          <div style="display:flex;flex-direction:column;gap:12px;min-height:0;overflow-y:auto">
            <div class="glass-card" style="flex:1;min-height:280px;display:flex;flex-direction:column">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <div class="card-title" style="margin:0">JARVIS AI Analysis (Ollama)</div>
                <span class="badge badge-muted" id="sd-ai-model">--</span>
              </div>
              <div id="sd-ai-report" style="overflow-y:auto;flex:1;font-size:.8rem;line-height:1.5;padding-right:4px">
                Running market research...
              </div>
            </div>

            <div class="glass-card" style="max-height:260px;display:flex;flex-direction:column">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
                <div class="card-title" style="margin:0">Market News Panel</div>
                <button class="j-btn j-btn-sm" id="sd-news-refresh">↻</button>
              </div>
              <div id="sd-news-list" class="scroll-list" style="max-height:200px">Loading news...</div>
            </div>
          </div>
        </div>
      </div>
    `;

    // Event Bindings
    const searchIn = document.getElementById("sd-search-input") as HTMLInputElement;
    const periodSel = document.getElementById("sd-period") as HTMLSelectElement;
    periodSel.value = this.state.period;

    document.getElementById("sd-analyze-btn")!.onclick = () => {
      this.state.period = periodSel.value;
      this.loadAnalysis(searchIn.value.trim() || "NIFTY 50");
    };
    searchIn.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        this.state.period = periodSel.value;
        this.loadAnalysis(searchIn.value.trim() || "NIFTY 50");
      }
    });
    document.getElementById("sd-compare-btn")!.onclick = async () => {
      const a = searchIn.value.trim() || "Tata Motors";
      const b = prompt(`Compare ${a} with which stock/index?`, "Mahindra");
      if (b) await this.loadComparison(a, b);
    };
    document.getElementById("sd-wl-refresh")!.onclick = () => this.loadWatchlist();
    document.getElementById("sd-news-refresh")!.onclick = () => this.loadNews(searchIn.value.trim() || "Indian stock market");

    document.getElementById("sd-sub-rsi")!.onclick = () => {
      this.state.subChart = "rsi";
      if (this.state.lastAnalysis?.technicals) this.drawChart(this.state.lastAnalysis.technicals);
    };
    document.getElementById("sd-sub-macd")!.onclick = () => {
      this.state.subChart = "macd";
      if (this.state.lastAnalysis?.technicals) this.drawChart(this.state.lastAnalysis.technicals);
    };

    document.querySelectorAll<HTMLButtonElement>(".sd-site-btn").forEach((btn) => {
      btn.onclick = async () => {
        const site = btn.dataset.site || "tradingview";
        await fetch("/api/market/browser-open", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ site, confirmed: true }),
        });
        this.loadBrowserStatus();
      };
    });
  }

  private async loadWatchlist(): Promise<void> {
    const el = document.getElementById("sd-watchlist");
    if (!el) return;
    try {
      const res = await fetch("/api/market/watchlist").then((r) => r.json());
      const list = res.watchlist || [];
      this.state.watchlist = list;
      el.innerHTML = list
        .map((q: any) => {
          if (!q.ok) {
            return `<div class="kv-row"><span>${esc(q.ticker)}</span><span class="badge badge-warn">N/A</span></div>`;
          }
          const cur = q.currency === "INR" ? "₹" : "$";
          const up = (q.change_pct || 0) >= 0;
          const color = up ? "var(--positive)" : "var(--negative)";
          return `
            <div class="kv-row sd-wl-item" data-ticker="${esc(q.ticker)}" style="cursor:pointer">
              <div>
                <div style="font-weight:600;font-size:.8rem">${esc(q.ticker)}</div>
                <div class="muted" style="font-size:.68rem">${esc((q.name || "").slice(0, 20))}</div>
              </div>
              <div style="text-align:right">
                <div class="mono" style="font-size:.8rem">${cur}${Number(q.price).toLocaleString()}</div>
                <div class="mono" style="font-size:.7rem;color:${color}">${up ? "▲" : "▼"} ${Math.abs(q.change_pct).toFixed(2)}%</div>
              </div>
            </div>
          `;
        })
        .join("");
      el.querySelectorAll<HTMLElement>(".sd-wl-item").forEach((row) => {
        row.onclick = () => {
          const t = row.dataset.ticker || "NIFTY 50";
          const inp = document.getElementById("sd-search-input") as HTMLInputElement | null;
          if (inp) inp.value = t;
          this.loadAnalysis(t);
        };
      });
    } catch {
      el.innerHTML = `<span class="muted">Watchlist unavailable.</span>`;
    }
  }

  private async loadAnalysis(query: string): Promise<void> {
    this.state.activeSymbol = query;
    const reportEl = document.getElementById("sd-ai-report");
    if (reportEl) reportEl.innerHTML = `<span class="muted">Retrieving market data, computing indicators, and querying Ollama for ${esc(query)}...</span>`;

    try {
      const res = await fetch(`/api/market/analyze/${encodeURIComponent(query)}?period=${encodeURIComponent(this.state.period)}`).then((r) => r.json());
      this.state.lastAnalysis = res;
      this.renderAnalysisData(res);
      this.loadBrowserStatus();
    } catch (err) {
      if (reportEl) reportEl.innerHTML = `<span style="color:var(--negative)">Failed to analyze ${esc(query)}: ${esc(err)}</span>`;
    }
  }

  private async loadComparison(a: string, b: string): Promise<void> {
    const reportEl = document.getElementById("sd-ai-report");
    if (reportEl) reportEl.innerHTML = `<span class="muted">Comparing ${esc(a)} vs ${esc(b)} with Ollama...</span>`;
    try {
      const res = await fetch("/api/market/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ a, b, period: this.state.period }),
      }).then((r) => r.json());
      if (res.a) this.renderAnalysisData(res.a);
      if (reportEl && res.comparison_markdown) {
        reportEl.innerHTML = formatMd(res.comparison_markdown);
      }
    } catch (err) {
      if (reportEl) reportEl.innerHTML = `<span style="color:var(--negative)">Comparison failed: ${esc(err)}</span>`;
    }
  }

  private async loadNews(query: string): Promise<void> {
    const el = document.getElementById("sd-news-list");
    if (!el) return;
    try {
      const res = await fetch(`/api/market/news?q=${encodeURIComponent(query)}`).then((r) => r.json());
      this.renderNews(res.articles || []);
    } catch {
      el.innerHTML = `<span class="muted">News unavailable.</span>`;
    }
  }

  private renderNews(articles: any[]): void {
    const el = document.getElementById("sd-news-list");
    if (!el) return;
    if (!articles.length) {
      el.innerHTML = `<span class="muted">No accessible market news found.</span>`;
      return;
    }
    el.innerHTML = articles
      .map(
        (a) => `
      <div class="list-row" style="flex-direction:column;align-items:flex-start;gap:2px">
        <a href="${esc(a.url)}" target="_blank" rel="noopener noreferrer" style="color:var(--text);text-decoration:none;font-size:.78rem;line-height:1.35">${esc(a.title)}</a>
        <span class="muted" style="font-size:.68rem">${esc(a.source || "News")} · ${esc((a.published_at || "").slice(0, 22))}</span>
      </div>`
      )
      .join("");
  }

  private async loadBrowserStatus(): Promise<void> {
    const badge = document.getElementById("sd-browser-badge");
    const box = document.getElementById("sd-browser-status");
    try {
      const st = await fetch("/api/market/browser-status").then((r) => r.json());
      if (badge) {
        badge.textContent = `Browser: ${st.playwright_installed ? "Playwright" : "HTTP"} · ${st.active_task || "Idle"}`;
      }
      if (box) {
        const logs = (st.activity_log || []).slice(0, 5);
        box.innerHTML = `
          <div class="kv-row"><span>Engine</span><span class="mono">${st.playwright_installed ? "Playwright Chromium" : "HTTPX Fallback"}</span></div>
          <div class="kv-row"><span>State</span><span class="mono">${esc(st.active_task)}</span></div>
          <div style="margin-top:6px">
            ${logs.map((l: any) => `<div class="mono" style="font-size:.68rem;color:var(--muted)">[${esc(l.time)}] ${esc(l.action)}: ${esc(l.status)}</div>`).join("") || `<span class="muted">No recent browser activity.</span>`}
          </div>
        `;
      }
    } catch {}
  }

  private renderAnalysisData(res: any): void {
    const q = res.quote || {};
    const t = res.technicals || {};
    const ind = t.indicators || {};
    const sr = t.support_resistance || {};
    const sc = t.scenarios || {};

    const updatedEl = document.getElementById("sd-updated-at");
    if (updatedEl) updatedEl.textContent = `${q.data_source || "Yahoo"} · ${q.retrieved_at || "--"}`;

    const modelBadge = document.getElementById("sd-ai-model");
    if (modelBadge) modelBadge.textContent = res.ai_model || "local";

    const hero = document.getElementById("sd-quote-hero");
    if (hero) {
      if (!q.ok) {
        hero.innerHTML = `<div class="badge badge-warn">DATA UNAVAILABLE</div> <span class="muted">${esc(q.error)}</span>`;
      } else {
        const cur = q.currency === "INR" ? "₹" : "$";
        const up = (q.change_pct || 0) >= 0;
        const col = up ? "var(--positive)" : "var(--negative)";
        hero.innerHTML = `
          <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px">
            <div>
              <div style="display:flex;align-items:center;gap:8px">
                <span style="font-size:1.25rem;font-weight:700">${esc(q.name)}</span>
                <span class="badge badge-accent mono">${esc(q.ticker)}</span>
                <span class="badge ${q.is_delayed ? "badge-warn" : "badge-ok"}">${esc(q.market_status)}</span>
              </div>
              <div class="muted" style="font-size:.74rem;margin-top:2px">Source: ${esc(q.data_source)} · Retrieved: ${esc(q.retrieved_at)}</div>
            </div>
            <div style="text-align:right">
              <div class="big-stat mono" style="font-size:1.65rem">${cur}${Number(q.price).toLocaleString()}</div>
              <div class="mono" style="color:${col};font-size:.86rem">${up ? "▲" : "▼"} ${q.change >= 0 ? "+" : ""}${q.change} (${q.change_pct}%)</div>
            </div>
          </div>
          <div style="display:flex;gap:16px;flex-wrap:wrap;margin-top:8px;font-size:.76rem" class="mono muted">
            <span>Open: ${cur}${q.open}</span>
            <span>High: ${cur}${q.high}</span>
            <span>Low: ${cur}${q.low}</span>
            <span>Prev Close: ${cur}${q.prev_close}</span>
            <span>Vol: ${Number(q.volume || 0).toLocaleString()}</span>
            <span>Trend: <strong style="color:var(--accent2)">${esc(t.trend_direction || "N/A")}</strong></span>
          </div>
        `;
      }
    }

    const techEl = document.getElementById("sd-technicals");
    if (techEl && t.ok) {
      techEl.innerHTML = `
        <div class="kv-row"><span>RSI (14)</span><span class="mono">${ind.rsi_14 ?? "N/A"} (${esc(ind.rsi_signal)})</span></div>
        <div class="kv-row"><span>MACD (12,26,9)</span><span class="mono">${ind.macd ?? "N/A"} / ${ind.macd_signal ?? "N/A"}</span></div>
        <div class="kv-row"><span>MACD State</span><span class="mono">${esc(ind.macd_state)}</span></div>
        <div class="kv-row"><span>EMA 20 / 50 / 200</span><span class="mono">${ind.ema_20 ?? "-"} / ${ind.ema_50 ?? "-"} / ${ind.ema_200 ?? "-"}</span></div>
        <div class="kv-row"><span>SMA 20 / 50 / 200</span><span class="mono">${ind.sma_20 ?? "-"} / ${ind.sma_50 ?? "-"} / ${ind.sma_200 ?? "-"}</span></div>
        <div class="kv-row"><span>VWAP</span><span class="mono">${ind.vwap ?? "N/A"}</span></div>
        <div class="kv-row"><span>Volume Trend</span><span class="mono">${esc(ind.volume_trend)}</span></div>
        <div class="kv-row"><span>Volatility (ATR / Ann)</span><span class="mono">${ind.atr_14 ?? "-"} (${ind.atr_pct ?? "-"}%) · ${ind.annualized_volatility_pct ?? "-"}%</span></div>
        <div class="kv-row"><span>Support Zones</span><span class="mono" style="color:var(--positive)">${(sr.supports || []).join(", ") || "N/A"}</span></div>
        <div class="kv-row"><span>Resistance Zones</span><span class="mono" style="color:var(--negative)">${(sr.resistances || []).join(", ") || "N/A"}</span></div>
        <div class="kv-row"><span>Ref. Entry / Invalidation</span><span class="mono">${sc.available ? `${esc(sc.potential_entry_zone)} | SL: ${sc.invalidation_level}` : "Insufficient data"}</span></div>
        <div class="kv-row"><span>Ref. R:R Ratio</span><span class="mono">${sc.available ? esc(sc.risk_reward_ratio) : "N/A"}</span></div>
      `;
    }

    if (t.ok && t.chart_series) {
      this.drawChart(t);
    }

    const reportEl = document.getElementById("sd-ai-report");
    if (reportEl && res.analysis_markdown) {
      reportEl.innerHTML = formatMd(res.analysis_markdown);
    }

    if (Array.isArray(res.news)) {
      this.renderNews(res.news);
    }
  }

  private drawChart(tech: any): void {
    const canvas = document.getElementById("sd-chart-canvas") as HTMLCanvasElement | null;
    const tooltip = document.getElementById("sd-chart-tooltip") as HTMLElement | null;
    if (!canvas) return;
    const cs = tech.chart_series;
    if (!cs || !Array.isArray(cs.close) || cs.close.length < 2) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    const w = Math.max(rect.width, 320);
    const h = Math.max(rect.height, 260);
    canvas.width = w * dpr;
    canvas.height = h * dpr;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.scale(dpr, dpr);

    const padL = 54, padR = 14, padT = 16, padB = 20;
    const priceH = Math.floor((h - padT - padB) * 0.68);
    const subTop = padT + priceH + 14;
    const subH = h - subTop - padB;
    const plotW = w - padL - padR;

    const closes: number[] = cs.close.map((v: any) => Number(v));
    const ema20: (number | null)[] = cs.ema20 || [];
    const ema50: (number | null)[] = cs.ema50 || [];
    const n = closes.length;

    const minP = Math.min(...closes) * 0.995;
    const maxP = Math.max(...closes) * 1.005;
    const rangeP = Math.max(maxP - minP, 1e-6);

    const xAt = (i: number) => padL + (i / (n - 1)) * plotW;
    const yAt = (p: number) => padT + priceH - ((p - minP) / rangeP) * priceH;

    // Background grid
    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = "rgba(56,189,248,0.08)";
    ctx.lineWidth = 1;
    for (let g = 0; g <= 4; g++) {
      const gy = padT + (g / 4) * priceH;
      ctx.beginPath();
      ctx.moveTo(padL, gy);
      ctx.lineTo(w - padR, gy);
      ctx.stroke();
      const val = maxP - (g / 4) * rangeP;
      ctx.fillStyle = "#64748b";
      ctx.font = "10px JetBrains Mono, monospace";
      ctx.fillText(val.toFixed(0), 6, gy + 3);
    }

    // Support & Resistance dashed lines
    const sr = tech.support_resistance || {};
    (sr.supports || []).slice(0, 2).forEach((s: number) => {
      if (s >= minP && s <= maxP) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(0,255,136,0.45)";
        ctx.beginPath();
        ctx.moveTo(padL, yAt(s));
        ctx.lineTo(w - padR, yAt(s));
        ctx.stroke();
        ctx.restore();
      }
    });
    (sr.resistances || []).slice(0, 2).forEach((r: number) => {
      if (r >= minP && r <= maxP) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = "rgba(255,68,102,0.45)";
        ctx.beginPath();
        ctx.moveTo(padL, yAt(r));
        ctx.lineTo(w - padR, yAt(r));
        ctx.stroke();
        ctx.restore();
      }
    });

    // Area + Close line
    const up = closes[n - 1] >= closes[0];
    const lineCol = up ? "#00ff88" : "#ff4466";
    const grad = ctx.createLinearGradient(0, padT, 0, padT + priceH);
    grad.addColorStop(0, up ? "rgba(0,255,136,0.22)" : "rgba(255,68,102,0.22)");
    grad.addColorStop(1, "rgba(4,6,17,0.0)");

    ctx.beginPath();
    ctx.moveTo(xAt(0), yAt(closes[0]));
    for (let i = 1; i < n; i++) ctx.lineTo(xAt(i), yAt(closes[i]));
    ctx.lineTo(xAt(n - 1), padT + priceH);
    ctx.lineTo(xAt(0), padT + priceH);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    ctx.beginPath();
    ctx.moveTo(xAt(0), yAt(closes[0]));
    for (let i = 1; i < n; i++) ctx.lineTo(xAt(i), yAt(closes[i]));
    ctx.strokeStyle = lineCol;
    ctx.lineWidth = 2;
    ctx.stroke();

    // EMA20 & EMA50 overlays
    const drawOverlay = (arr: (number | null)[], color: string) => {
      ctx.beginPath();
      let started = false;
      for (let i = 0; i < n; i++) {
        const v = arr[i];
        if (v == null) continue;
        if (!started) { ctx.moveTo(xAt(i), yAt(v)); started = true; }
        else ctx.lineTo(xAt(i), yAt(v));
      }
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.2;
      ctx.stroke();
    };
    drawOverlay(ema20, "#06b6d4");
    drawOverlay(ema50, "#a78bfa");

    // Sub-chart (RSI or MACD)
    ctx.fillStyle = "#64748b";
    ctx.font = "10px JetBrains Mono, monospace";
    if (this.state.subChart === "rsi") {
      ctx.fillText("RSI(14)", 6, subTop + 10);
      const rsi: number[] = (cs.rsi14 || []).map((v: any) => Number(v ?? 50));
      const yRsi = (r: number) => subTop + subH - (Math.max(0, Math.min(100, r)) / 100) * subH;
      ctx.strokeStyle = "rgba(245,158,11,0.3)";
      ctx.beginPath(); ctx.moveTo(padL, yRsi(70)); ctx.lineTo(w - padR, yRsi(70)); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(padL, yRsi(30)); ctx.lineTo(w - padR, yRsi(30)); ctx.stroke();

      ctx.beginPath();
      for (let i = 0; i < n; i++) {
        if (i === 0) ctx.moveTo(xAt(i), yRsi(rsi[i]));
        else ctx.lineTo(xAt(i), yRsi(rsi[i]));
      }
      ctx.strokeStyle = "#38bdf8";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    } else {
      ctx.fillText("MACD", 6, subTop + 10);
      const hist: number[] = (cs.macd_hist || []).map((v: any) => Number(v ?? 0));
      const maxAbs = Math.max(...hist.map((v) => Math.abs(v)), 0.01);
      const midY = subTop + subH / 2;
      const barW = Math.max(2, plotW / n - 1);
      for (let i = 0; i < n; i++) {
        const bh = (hist[i] / maxAbs) * (subH / 2);
        ctx.fillStyle = hist[i] >= 0 ? "rgba(0,255,136,0.65)" : "rgba(255,68,102,0.65)";
        ctx.fillRect(xAt(i) - barW / 2, hist[i] >= 0 ? midY - bh : midY, barW, Math.abs(bh));
      }
    }

    // Hover tooltip
    canvas.onmousemove = (ev) => {
      if (!tooltip) return;
      const r = canvas.getBoundingClientRect();
      const mx = ev.clientX - r.left;
      const idx = Math.max(0, Math.min(n - 1, Math.round(((mx - padL) / plotW) * (n - 1))));
      tooltip.style.display = "block";
      tooltip.style.left = `${Math.min(mx + 12, r.width - 170)}px`;
      tooltip.style.top = "12px";
      tooltip.innerHTML = `
        <div><strong>${esc(cs.labels?.[idx] || "")}</strong></div>
        <div>Close: ${closes[idx]}</div>
        <div style="color:#06b6d4">EMA20: ${ema20[idx] ?? "-"}</div>
        <div style="color:#a78bfa">EMA50: ${ema50[idx] ?? "-"}</div>
        <div>RSI14: ${cs.rsi14?.[idx] ?? "-"}</div>
      `;
    };
    canvas.onmouseleave = () => {
      if (tooltip) tooltip.style.display = "none";
    };
  }
}
