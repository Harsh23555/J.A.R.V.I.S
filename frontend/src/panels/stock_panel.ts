/** stock_panel.ts — Stock card overlay with sparkline chart */

export interface StockData {
  ticker:     string;
  name:       string;
  price:      number;
  change:     number;
  change_pct: number;
  high:       number;
  low:        number;
  volume:     number;
  currency:   string;
  chart?:     string; // base64 PNG
}

export interface MarketOverview {
  indices: (StockData & { display_name: string })[];
}

export class StockPanel {
  private panel: HTMLElement;
  private visible = false;

  constructor() {
    this.panel = document.createElement("div");
    this.panel.id = "stock-panel";
    this.panel.innerHTML = `
      <div class="panel-header">
        <span class="panel-icon">📈</span>
        <span class="panel-title">Market Data</span>
        <button class="panel-close" id="stock-close">✕</button>
      </div>
      <div class="stock-cards" id="stock-cards"></div>
    `;
    document.body.appendChild(this.panel);

    document.getElementById("stock-close")!.onclick = () => this.hide();
  }

  showStock(data: StockData): void {
    const cards = document.getElementById("stock-cards")!;
    cards.innerHTML = this._renderCard(data) + (data.chart ? this._renderChart(data.chart) : "");
    this.show();
  }

  showMarket(data: MarketOverview): void {
    const cards = document.getElementById("stock-cards")!;
    cards.innerHTML = data.indices.map((s) => this._renderCard(s, s.display_name)).join("");
    this.show();
  }

  private _renderCard(data: StockData, label?: string): string {
    const up    = data.change_pct >= 0;
    const arrow = up ? "▲" : "▼";
    const cls   = up ? "positive" : "negative";
    return `
      <div class="stock-card">
        <div class="stock-card-header">
          <span class="stock-ticker">${label || data.ticker}</span>
          <span class="stock-name">${data.name || data.ticker}</span>
        </div>
        <div class="stock-card-price">
          <span class="stock-price">${data.currency === "INR" ? "₹" : "$"}${data.price.toLocaleString()}</span>
          <span class="stock-change ${cls}">${arrow} ${Math.abs(data.change_pct).toFixed(2)}%</span>
        </div>
        <div class="stock-meta">
          <span>H: ${data.high.toLocaleString()}</span>
          <span>L: ${data.low.toLocaleString()}</span>
          <span>Vol: ${(data.volume / 1e6).toFixed(1)}M</span>
        </div>
      </div>
    `;
  }

  private _renderChart(b64: string): string {
    return `<div class="stock-chart-wrap"><img src="data:image/png;base64,${b64}" alt="chart" /></div>`;
  }

  show(): void {
    this.panel.classList.add("panel-visible");
    this.visible = true;
  }

  hide(): void {
    this.panel.classList.remove("panel-visible");
    this.visible = false;
  }

  get isVisible(): boolean { return this.visible; }
}
