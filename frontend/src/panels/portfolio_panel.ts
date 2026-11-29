/** portfolio_panel.ts — Paper trading portfolio view */

export interface Position {
  ticker:        string;
  qty:           number;
  avg_price:     number;
  current_price: number;
  market_value:  number;
  pnl:           number;
  pnl_pct:       number;
}

export interface PortfolioData {
  cash:               number;
  positions:          Position[];
  total_market_value: number;
  total_value:        number;
  total_pnl:          number;
  total_pnl_pct:      number;
  starting_balance:   number;
}

export interface TradeResult {
  success?:        boolean;
  error?:          string;
  action:          string;
  ticker:          string;
  qty:             number;
  price:           number;
  portfolio_value: number;
}

export class PortfolioPanel {
  private panel: HTMLElement;
  private visible = false;

  constructor() {
    this.panel = document.createElement("div");
    this.panel.id = "portfolio-panel";
    this.panel.innerHTML = `
      <div class="panel-header">
        <span class="panel-icon">💹</span>
        <span class="panel-title">Portfolio</span>
        <button class="panel-close" id="port-close">✕</button>
      </div>
      <div id="port-summary" class="port-summary"></div>
      <div id="port-table-wrap" class="port-table-wrap"></div>
    `;
    document.body.appendChild(this.panel);
    document.getElementById("port-close")!.onclick = () => this.hide();
  }

  showPortfolio(data: PortfolioData): void {
    const up    = data.total_pnl >= 0;
    const arrow = up ? "▲" : "▼";
    const cls   = up ? "positive" : "negative";

    document.getElementById("port-summary")!.innerHTML = `
      <div class="port-stat">
        <div class="port-stat-label">Total Value</div>
        <div class="port-stat-value">$${data.total_value.toLocaleString(undefined, {minimumFractionDigits:2})}</div>
      </div>
      <div class="port-stat">
        <div class="port-stat-label">Cash</div>
        <div class="port-stat-value">$${data.cash.toLocaleString(undefined, {minimumFractionDigits:2})}</div>
      </div>
      <div class="port-stat">
        <div class="port-stat-label">P&L</div>
        <div class="port-stat-value ${cls}">${arrow} $${Math.abs(data.total_pnl).toFixed(2)} (${Math.abs(data.total_pnl_pct).toFixed(2)}%)</div>
      </div>
    `;

    const wrap = document.getElementById("port-table-wrap")!;
    if (data.positions.length === 0) {
      wrap.innerHTML = `<p class="empty-msg">No open positions.</p>`;
    } else {
      wrap.innerHTML = `
        <table class="port-table">
          <thead><tr>
            <th>Ticker</th><th>Qty</th><th>Avg</th><th>Current</th><th>Value</th><th>P&L</th>
          </tr></thead>
          <tbody>
            ${data.positions.map((p) => {
              const pu = p.pnl >= 0;
              return `<tr>
                <td class="ticker-cell">${p.ticker}</td>
                <td>${p.qty}</td>
                <td>$${p.avg_price.toFixed(2)}</td>
                <td>$${p.current_price.toFixed(2)}</td>
                <td>$${p.market_value.toFixed(2)}</td>
                <td class="${pu ? "positive" : "negative"}">${pu ? "+" : ""}$${p.pnl.toFixed(2)} (${p.pnl_pct.toFixed(1)}%)</td>
              </tr>`;
            }).join("")}
          </tbody>
        </table>
      `;
    }
    this.show();
  }

  showTradeResult(data: TradeResult): void {
    if (data.error) return;
    const toast = document.createElement("div");
    toast.className = "trade-toast";
    const up = data.action === "BUY";
    toast.innerHTML = `
      <span style="color:${up ? "#00ff88" : "#ff4466"}">${up ? "✅ BUY" : "❌ SELL"}</span>
      ${data.qty} <strong>${data.ticker}</strong> @ $${data.price.toFixed(2)}<br/>
      Portfolio: <strong>$${data.portfolio_value.toLocaleString()}</strong>
    `;
    document.body.appendChild(toast);
    setTimeout(() => { toast.classList.add("toast-exit"); setTimeout(() => toast.remove(), 500); }, 4000);
  }

  show(): void { this.panel.classList.add("panel-visible"); this.visible = true; }
  hide(): void { this.panel.classList.remove("panel-visible"); this.visible = false; }
  get isVisible(): boolean { return this.visible; }
}
