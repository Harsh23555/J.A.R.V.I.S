"""
market_data_service.py — Modular Financial Market Data Retrieval Service for JARVIS.
Supports Indian (NSE/BSE indices, stocks, ETFs) and Global markets via yfinance
and Yahoo Finance public endpoints. Explicitly tracks data source, retrieval time,
market status, delays, and data limitations. Never fabricates live prices.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pandas as pd
import yfinance as yf

IST = timezone(timedelta(hours=5, minutes=30))

# Canonical symbol resolution map for natural-language & voice queries
SYMBOL_ALIASES: Dict[str, Tuple[str, str]] = {
    # Indian Indices
    "nifty": ("^NSEI", "NIFTY 50"),
    "nifty 50": ("^NSEI", "NIFTY 50"),
    "nifty50": ("^NSEI", "NIFTY 50"),
    "^nsei": ("^NSEI", "NIFTY 50"),
    "bank nifty": ("^NSEBANK", "NIFTY BANK"),
    "banknifty": ("^NSEBANK", "NIFTY BANK"),
    "nifty bank": ("^NSEBANK", "NIFTY BANK"),
    "^nsebank": ("^NSEBANK", "NIFTY BANK"),
    "sensex": ("^BSESN", "BSE SENSEX"),
    "bse sensex": ("^BSESN", "BSE SENSEX"),
    "^bsesn": ("^BSESN", "BSE SENSEX"),
    "nifty it": ("^CNXIT", "NIFTY IT"),
    "india vix": ("^INDIAVIX", "INDIA VIX"),
    # Global Indices
    "s&p 500": ("^GSPC", "S&P 500"),
    "sp500": ("^GSPC", "S&P 500"),
    "s&p": ("^GSPC", "S&P 500"),
    "^gspc": ("^GSPC", "S&P 500"),
    "nasdaq": ("^IXIC", "NASDAQ Composite"),
    "^ixic": ("^IXIC", "NASDAQ Composite"),
    "dow jones": ("^DJI", "Dow Jones Industrial Average"),
    "dow": ("^DJI", "Dow Jones Industrial Average"),
    "^dji": ("^DJI", "Dow Jones Industrial Average"),
    "ftse": ("^FTSE", "FTSE 100"),
    "ftse 100": ("^FTSE", "FTSE 100"),
    "nikkei": ("^N225", "Nikkei 225"),
    "nikkei 225": ("^N225", "Nikkei 225"),
    # Major Indian Stocks & ETFs
    "reliance": ("RELIANCE.NS", "Reliance Industries Ltd"),
    "reliance industries": ("RELIANCE.NS", "Reliance Industries Ltd"),
    "tcs": ("TCS.NS", "Tata Consultancy Services"),
    "tata consultancy": ("TCS.NS", "Tata Consultancy Services"),
    "infy": ("INFY.NS", "Infosys Ltd"),
    "infosys": ("INFY.NS", "Infosys Ltd"),
    "hdfc": ("HDFCBANK.NS", "HDFC Bank Ltd"),
    "hdfc bank": ("HDFCBANK.NS", "HDFC Bank Ltd"),
    "hdfcbank": ("HDFCBANK.NS", "HDFC Bank Ltd"),
    "icici": ("ICICIBANK.NS", "ICICI Bank Ltd"),
    "icici bank": ("ICICIBANK.NS", "ICICI Bank Ltd"),
    "sbi": ("SBIN.NS", "State Bank of India"),
    "sbin": ("SBIN.NS", "State Bank of India"),
    "tata motors": ("TATAMOTORS.NS", "Tata Motors Ltd"),
    "tatamotors": ("TATAMOTORS.NS", "Tata Motors Ltd"),
    "mahindra": ("M&M.NS", "Mahindra & Mahindra Ltd"),
    "mahindra and mahindra": ("M&M.NS", "Mahindra & Mahindra Ltd"),
    "m&m": ("M&M.NS", "Mahindra & Mahindra Ltd"),
    "itc": ("ITC.NS", "ITC Ltd"),
    "lt": ("LT.NS", "Larsen & Toubro Ltd"),
    "l&t": ("LT.NS", "Larsen & Toubro Ltd"),
    "airtel": ("BHARTIARTL.NS", "Bharti Airtel Ltd"),
    "bharti airtel": ("BHARTIARTL.NS", "Bharti Airtel Ltd"),
    "wipro": ("WIPRO.NS", "Wipro Ltd"),
    "adani": ("ADANIENT.NS", "Adani Enterprises Ltd"),
    "adani enterprises": ("ADANIENT.NS", "Adani Enterprises Ltd"),
    "bajaj finance": ("BAJFINANCE.NS", "Bajaj Finance Ltd"),
    "maruti": ("MARUTI.NS", "Maruti Suzuki India Ltd"),
    "sun pharma": ("SUNPHARMA.NS", "Sun Pharmaceutical Industries"),
    "axis bank": ("AXISBANK.NS", "Axis Bank Ltd"),
    "kotak bank": ("KOTAKBANK.NS", "Kotak Mahindra Bank Ltd"),
    "hul": ("HINDUNILVR.NS", "Hindustan Unilever Ltd"),
    "niftybees": ("NIFTYBEES.NS", "Nippon India ETF Nifty 50 BeES"),
    "bankbees": ("BANKBEES.NS", "Nippon India ETF Bank BeES"),
    "goldbees": ("GOLDBEES.NS", "Nippon India ETF Gold BeES"),
    # Major Global Stocks & ETFs
    "apple": ("AAPL", "Apple Inc."),
    "microsoft": ("MSFT", "Microsoft Corporation"),
    "nvidia": ("NVDA", "NVIDIA Corporation"),
    "google": ("GOOGL", "Alphabet Inc."),
    "alphabet": ("GOOGL", "Alphabet Inc."),
    "amazon": ("AMZN", "Amazon.com Inc."),
    "tesla": ("TSLA", "Tesla Inc."),
    "meta": ("META", "Meta Platforms Inc."),
    "spy": ("SPY", "SPDR S&P 500 ETF Trust"),
    "qqq": ("QQQ", "Invesco QQQ Trust"),
    "gold": ("GC=F", "Gold Futures"),
    "crude oil": ("CL=F", "Crude Oil Futures"),
}

DEFAULT_WATCHLIST: List[str] = [
    "^NSEI",
    "^NSEBANK",
    "^BSESN",
    "RELIANCE.NS",
    "TCS.NS",
    "TATAMOTORS.NS",
    "M&M.NS",
    "^GSPC",
    "^IXIC",
]


def _now_ist_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST")


def resolve_symbol(query: str) -> Tuple[str, str]:
    """Resolve a natural-language stock/index name or ticker to (yfinance_ticker, display_name)."""
    raw = (query or "").strip()
    if not raw:
        return "^NSEI", "NIFTY 50"

    cleaned = raw.lower().strip(" .?!\"'")
    for suffix in (" stock", " share", " price", " index", " etf"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[: -len(suffix)].strip()

    if cleaned in SYMBOL_ALIASES:
        return SYMBOL_ALIASES[cleaned]

    upper = raw.upper().strip()
    if upper.endswith((".NS", ".BO", "=F", "=X")) or upper.startswith("^"):
        return upper, upper

    # Try Yahoo Finance public autocomplete if not an obvious US ticker
    if " " in raw or len(upper) > 5:
        try:
            resp = httpx.get(
                "https://query2.finance.yahoo.com/v1/finance/search",
                params={"q": raw, "quotesCount": 5, "newsCount": 0},
                headers={"User-Agent": "Mozilla/5.0"},
                timeout=5.0,
            )
            if resp.status_code == 200:
                quotes = resp.json().get("quotes") or []
                # Prefer NSE (.NS) or Index if Indian query, else first equity/index
                for q in quotes:
                    sym = q.get("symbol", "")
                    if sym.endswith(".NS") or sym.startswith("^"):
                        return sym, q.get("shortname") or q.get("longname") or sym
                if quotes:
                    q0 = quotes[0]
                    return q0.get("symbol", upper), q0.get("shortname") or q0.get("longname") or upper
        except Exception:
            pass

    return upper, upper


def _infer_market_status(info: Dict[str, Any], ticker: str) -> Tuple[str, bool]:
    """Infer market status and whether data is delayed."""
    state = str(info.get("marketState") or "").upper()
    if state in ("REGULAR", "OPEN"):
        return "OPEN (Live/Near-Real-Time)", False
    if state in ("PRE", "PREPRE"):
        return "PRE-MARKET", True
    if state in ("POST", "POSTPOST", "CLOSED"):
        return "CLOSED (Latest Close)", True

    # Fallback heuristic for IST NSE hours (09:15 - 15:30 Mon-Fri)
    if ticker.endswith((".NS", ".BO")) or ticker in ("^NSEI", "^NSEBANK", "^BSESN"):
        now_ist = datetime.now(IST)
        if now_ist.weekday() < 5:
            hm = now_ist.hour * 60 + now_ist.minute
            if 9 * 60 + 15 <= hm <= 15 * 60 + 30:
                return "NSE/BSE HOURS (Yahoo feed may be delayed ~15m)", True
        return "CLOSED (Latest Available Session)", True

    return "DELAYED / LATEST AVAILABLE", True


def get_quote(symbol_or_query: str) -> Dict[str, Any]:
    """Fetch current or latest available quote + fundamentals with provenance metadata."""
    ticker, resolved_name = resolve_symbol(symbol_or_query)
    retrieved_at = _now_ist_str()
    limitations: List[str] = []

    try:
        tk = yf.Ticker(ticker)
        info: Dict[str, Any] = {}
        try:
            info = tk.info or {}
        except Exception:
            info = {}

        # Fallback to fast_info / recent history if .info is sparse or rate-limited
        price = info.get("currentPrice") or info.get("regularMarketPrice")
        prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose")
        day_high = info.get("dayHigh") or info.get("regularMarketDayHigh")
        day_low = info.get("dayLow") or info.get("regularMarketDayLow")
        day_open = info.get("open") or info.get("regularMarketOpen")
        volume = info.get("volume") or info.get("regularMarketVolume")

        if price is None:
            hist = tk.history(period="5d", interval="1d")
            if not hist.empty:
                last_row = hist.iloc[-1]
                price = float(last_row["Close"])
                day_open = float(last_row["Open"])
                day_high = float(last_row["High"])
                day_low = float(last_row["Low"])
                volume = int(last_row.get("Volume", 0) or 0)
                if len(hist) >= 2:
                    prev_close = float(hist.iloc[-2]["Close"])
                limitations.append("Live quote endpoint sparse; price derived from latest daily OHLCV bar.")

        if price is None:
            return {
                "ok": False,
                "ticker": ticker,
                "name": resolved_name,
                "market_status": "UNAVAILABLE",
                "data_source": "Yahoo Finance (yfinance)",
                "retrieved_at": retrieved_at,
                "is_delayed": True,
                "error": f"No price data available for '{ticker}'. Market feed may be unavailable or symbol invalid.",
                "data_limitations": [
                    "Quote data could not be retrieved from Yahoo Finance.",
                    "Verify the ticker symbol (use .NS for NSE or .BO for BSE).",
                ],
            }

        price_f = float(price)
        prev_f = float(prev_close) if prev_close else price_f
        change = price_f - prev_f
        change_pct = (change / prev_f * 100.0) if prev_f else 0.0
        market_status, is_delayed = _infer_market_status(info, ticker)

        currency = info.get("currency")
        if not currency:
            currency = "INR" if (ticker.endswith((".NS", ".BO")) or ticker in ("^NSEI", "^NSEBANK", "^BSESN", "^CNXIT")) else "USD"

        if is_delayed:
            limitations.append("Yahoo Finance feed may be delayed (typically up to 15 min) or showing last market close.")
        if not volume:
            limitations.append("Volume is 0 or unreported (standard for several cash indices).")

        return {
            "ok": True,
            "ticker": ticker,
            "name": info.get("longName") or info.get("shortName") or resolved_name,
            "price": round(price_f, 2),
            "prev_close": round(prev_f, 2),
            "change": round(change, 2),
            "change_pct": round(change_pct, 2),
            "open": round(float(day_open or price_f), 2),
            "high": round(float(day_high or price_f), 2),
            "low": round(float(day_low or price_f), 2),
            "volume": int(volume or 0),
            "market_cap": info.get("marketCap") or 0,
            "currency": currency,
            "exchange": info.get("exchange") or ("NSE" if ticker.endswith(".NS") else "BSE" if ticker.endswith(".BO") else "INDEX/GLOBAL"),
            "market_status": market_status,
            "is_delayed": is_delayed,
            "data_source": "Yahoo Finance (yfinance)",
            "retrieved_at": retrieved_at,
            "fundamentals": {
                "pe_ratio": info.get("trailingPE"),
                "forward_pe": info.get("forwardPE"),
                "week_52_high": info.get("fiftyTwoWeekHigh"),
                "week_52_low": info.get("fiftyTwoWeekLow"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "dividend_yield": info.get("dividendYield"),
                "beta": info.get("beta"),
            },
            "data_limitations": limitations,
        }
    except Exception as exc:
        return {
            "ok": False,
            "ticker": ticker,
            "name": resolved_name,
            "market_status": "UNAVAILABLE",
            "data_source": "Yahoo Finance (yfinance)",
            "retrieved_at": retrieved_at,
            "is_delayed": True,
            "error": str(exc),
            "data_limitations": [f"Data retrieval failed: {exc}"],
        }


def get_ohlcv(
    symbol_or_query: str,
    period: str = "6mo",
    interval: str = "1d",
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Retrieve historical OHLCV DataFrame and serialized candle metadata."""
    ticker, resolved_name = resolve_symbol(symbol_or_query)
    retrieved_at = _now_ist_str()

    valid_periods = {"5d", "1mo", "3mo", "6mo", "1y", "2y", "5y"}
    if period not in valid_periods:
        period = "6mo"

    try:
        hist = yf.Ticker(ticker).history(period=period, interval=interval)
        if hist is None or hist.empty:
            return pd.DataFrame(), {
                "ok": False,
                "ticker": ticker,
                "name": resolved_name,
                "period": period,
                "interval": interval,
                "bars_count": 0,
                "candles": [],
                "data_source": "Yahoo Finance (yfinance)",
                "retrieved_at": retrieved_at,
                "error": f"No historical OHLCV data returned for {ticker}.",
            }

        hist = hist.dropna(subset=["Close"]).copy()
        candles = []
        for idx, row in hist.iterrows():
            ts = idx.strftime("%Y-%m-%d %H:%M") if interval in ("5m", "15m", "30m", "1h") else idx.strftime("%Y-%m-%d")
            candles.append({
                "time": ts,
                "open": round(float(row["Open"]), 2),
                "high": round(float(row["High"]), 2),
                "low": round(float(row["Low"]), 2),
                "close": round(float(row["Close"]), 2),
                "volume": int(row.get("Volume", 0) or 0),
            })

        return hist, {
            "ok": True,
            "ticker": ticker,
            "name": resolved_name,
            "period": period,
            "interval": interval,
            "bars_count": len(candles),
            "candles": candles,
            "data_source": "Yahoo Finance (yfinance)",
            "retrieved_at": retrieved_at,
        }
    except Exception as exc:
        return pd.DataFrame(), {
            "ok": False,
            "ticker": ticker,
            "name": resolved_name,
            "period": period,
            "interval": interval,
            "bars_count": 0,
            "candles": [],
            "data_source": "Yahoo Finance (yfinance)",
            "retrieved_at": retrieved_at,
            "error": str(exc),
        }


async def get_watchlist_snapshot(tickers: Optional[List[str]] = None) -> Dict[str, Any]:
    """Fetch quotes for watchlist symbols concurrently."""
    items = tickers or DEFAULT_WATCHLIST
    loop = asyncio.get_event_loop()
    tasks = [loop.run_in_executor(None, get_quote, sym) for sym in items]
    results = await asyncio.gather(*tasks)
    return {
        "ok": True,
        "retrieved_at": _now_ist_str(),
        "data_source": "Yahoo Finance (yfinance)",
        "watchlist": results,
    }
