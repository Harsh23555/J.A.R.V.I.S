"""
stock_market.py — Real-time stock data via yfinance.
Supports Indian (NSE/BSE) and US markets.
"""
import io
import base64
from typing import List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import yfinance as yf

# Major global indices
INDICES = {
    "NIFTY 50":   "^NSEI",
    "SENSEX":     "^BSESN",
    "S&P 500":    "^GSPC",
    "NASDAQ":     "^IXIC",
    "DOW JONES":  "^DJI",
}

CHART_BG   = "#0a0a1a"
CHART_GRID = "#1a1a2e"


def _fetch_info(ticker: str) -> dict:
    stock = yf.Ticker(ticker)
    return stock.info


def get_stock(ticker: str) -> dict:
    """Return price, change, high, low, volume, market_cap for a ticker."""
    try:
        info = _fetch_info(ticker)
        price      = info.get("currentPrice") or info.get("regularMarketPrice") or 0
        prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose") or 0
        change     = price - prev_close
        change_pct = (change / prev_close * 100) if prev_close else 0
        return {
            "ticker":     ticker.upper(),
            "name":       info.get("longName", ticker),
            "price":      round(price, 2),
            "change":     round(change, 2),
            "change_pct": round(change_pct, 2),
            "high":       round(info.get("dayHigh") or 0, 2),
            "low":        round(info.get("dayLow") or 0, 2),
            "volume":     info.get("volume") or 0,
            "market_cap": info.get("marketCap") or 0,
            "currency":   info.get("currency", "USD"),
        }
    except Exception as exc:
        return {"error": str(exc), "ticker": ticker}


def get_portfolio_summary(tickers: List[str]) -> dict:
    """Aggregate stock data for a list of tickers."""
    stocks = [get_stock(t) for t in tickers]
    return {"stocks": [s for s in stocks if "error" not in s], "count": len(tickers)}


def get_market_overview() -> dict:
    """Return live data for the five major global indices."""
    results = []
    for display_name, symbol in INDICES.items():
        data = get_stock(symbol)
        if "error" not in data:
            data["display_name"] = display_name
            results.append(data)
    return {"indices": results}


def get_stock_chart(ticker: str, period: str = "1mo") -> str:
    """Generate a dark-themed stock chart; return as base64 PNG string."""
    try:
        hist = yf.Ticker(ticker).history(period=period)
        if hist.empty:
            return ""

        up = hist["Close"].iloc[-1] >= hist["Close"].iloc[0]
        color = "#00ff88" if up else "#ff4466"

        fig, ax = plt.subplots(figsize=(10, 3.5), facecolor=CHART_BG)
        ax.set_facecolor(CHART_BG)
        ax.plot(hist.index, hist["Close"], color=color, linewidth=2)
        ax.fill_between(hist.index, hist["Close"], alpha=0.12, color=color)
        ax.set_title(f"{ticker.upper()}  ·  {period}", color="#ffffff", fontsize=11, pad=8)
        ax.tick_params(colors="#666688", labelsize=8)
        for spine in ax.spines.values():
            spine.set_color(CHART_GRID)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
        ax.grid(color=CHART_GRID, linewidth=0.5, linestyle="--")
        plt.tight_layout()

        buf = io.BytesIO()
        plt.savefig(buf, format="png", dpi=110, bbox_inches="tight")
        buf.seek(0)
        chart_b64 = base64.b64encode(buf.read()).decode()
        plt.close(fig)
        return chart_b64
    except Exception:
        return ""
