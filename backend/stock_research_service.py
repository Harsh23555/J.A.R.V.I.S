"""
stock_research_service.py — Ollama-Powered Stock Market Research & Synthesis Service.
Combines verified market data, quantitative technical indicators, and accessible
financial news into a structured 11-section analysis that clearly separates
factual data from AI interpretation and never fabricates prices or guarantees returns.
"""
from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional

from local_ai import local_ai
from market_data_service import get_ohlcv, get_quote, resolve_symbol
from playwright_browser_service import playwright_browser
from technical_analysis_service import compute_indicators


RESEARCH_SYSTEM_PROMPT = """You are JARVIS Financial Research Analyst running on a local LLM.
CRITICAL RULES:
1. NEVER fabricate prices, indicators, dates, or news. Use ONLY the factual JSON provided below.
2. Clearly distinguish **Factual Data** from **AI Interpretation**.
3. NEVER guarantee returns, promise profits, or present predictions as certain.
4. This is a research assistant, NOT a trading bot. Do not recommend placing live orders.
5. Format your response cleanly with these EXACT 11 numbered sections:
1. Stock or Index Name
2. Data Source and Retrieval Time
3. Current or Latest Available Price and Market Status
4. Trend Direction
5. Technical Indicator Summary
6. Support and Resistance Estimates
7. News and Fundamental Factors
8. Bullish Scenario
9. Bearish Scenario
10. Risk Assessment
11. Data Limitations"""


def _build_deterministic_report(
    quote: Dict[str, Any],
    tech: Dict[str, Any],
    news: List[Dict[str, str]],
    llm_note: str = "",
) -> str:
    """Fallback 11-section structured report when Ollama is offline."""
    sym = quote.get("ticker", "N/A")
    name = quote.get("name", sym)
    cur = "₹" if quote.get("currency") == "INR" else "$"
    ind = tech.get("indicators", {})
    sr = tech.get("support_resistance", {})
    sc = tech.get("scenarios", {})
    fund = quote.get("fundamentals", {})
    limitations = list(quote.get("data_limitations", []))
    if llm_note:
        limitations.append(llm_note)

    news_lines = "\n".join(
        f"- {a.get('title')} ({a.get('source', 'News')})" for a in news[:5]
    ) or "- No recent accessible news headlines retrieved."

    sup_str = ", ".join(f"{cur}{s}" for s in sr.get("supports", [])) or "N/A"
    res_str = ", ".join(f"{cur}{r}" for r in sr.get("resistances", [])) or "N/A"

    return f"""### 1. Stock or Index Name
**{name}** (`{sym}`) — Exchange: {quote.get('exchange', 'N/A')}

### 2. Data Source and Retrieval Time
- **Source:** {quote.get('data_source', 'Yahoo Finance (yfinance)')}
- **Retrieved At:** {quote.get('retrieved_at', 'N/A')}

### 3. Current or Latest Available Price and Market Status
- **Factual Price:** {cur}{quote.get('price', 'N/A')} ({'+' if quote.get('change', 0) >= 0 else ''}{quote.get('change', 0)} / {quote.get('change_pct', 0)}%)
- **Day Range:** {cur}{quote.get('low', 'N/A')} – {cur}{quote.get('high', 'N/A')} | **Prev Close:** {cur}{quote.get('prev_close', 'N/A')}
- **Market Status:** {quote.get('market_status', 'UNKNOWN')}

### 4. Trend Direction
- **Factual Structure:** {tech.get('trend_direction', 'Unavailable')} (Momentum score: {tech.get('momentum_score', 'N/A')})

### 5. Technical Indicator Summary
- **RSI (14):** {ind.get('rsi_14', 'N/A')} — {ind.get('rsi_signal', 'N/A')}
- **MACD (12,26,9):** {ind.get('macd', 'N/A')} | Signal: {ind.get('macd_signal', 'N/A')} ({ind.get('macd_state', 'N/A')})
- **EMAs:** EMA20={ind.get('ema_20', 'N/A')}, EMA50={ind.get('ema_50', 'N/A')}, EMA200={ind.get('ema_200', 'N/A')}
- **SMAs:** SMA20={ind.get('sma_20', 'N/A')}, SMA50={ind.get('sma_50', 'N/A')}, SMA200={ind.get('sma_200', 'N/A')}
- **VWAP:** {ind.get('vwap', 'N/A')} ({ind.get('vwap_note', '')})
- **Volume Trend:** {ind.get('volume_trend', 'N/A')}
- **Volatility:** ATR(14) = {ind.get('atr_14', 'N/A')} ({ind.get('atr_pct', 'N/A')}%), 20D Ann. Vol = {ind.get('annualized_volatility_pct', 'N/A')}%

### 6. Support and Resistance Estimates
- **Swing Support Zones:** {sup_str} (Pivot S1: {cur}{sr.get('s1', 'N/A')}, S2: {cur}{sr.get('s2', 'N/A')})
- **Swing Resistance Zones:** {res_str} (Pivot R1: {cur}{sr.get('r1', 'N/A')}, R2: {cur}{sr.get('r2', 'N/A')})

### 7. News and Fundamental Factors
- **Fundamentals:** P/E: {fund.get('pe_ratio', 'N/A')} | 52W Range: {fund.get('week_52_low', 'N/A')} – {fund.get('week_52_high', 'N/A')} | Sector: {fund.get('sector', 'N/A')}
{news_lines}

### 8. Bullish Scenario *(AI/Technical Interpretation)*
- Sustained hold above support ({sup_str}) with RSI > 55 and MACD above signal could target resistance at {res_str}.
- Reference zone (if supported): Entry {sc.get('potential_entry_zone', 'N/A')} | Target {sc.get('target_zone', 'N/A')}.

### 9. Bearish Scenario *(AI/Technical Interpretation)*
- Breakdown below {sup_str} or invalidation level ({cur}{sc.get('invalidation_level', 'N/A')}) weakens structure and exposes lower pivot {cur}{sr.get('s2', 'N/A')}.

### 10. Risk Assessment
- **Risk/Reward Reference:** {sc.get('risk_reward_ratio', 'Insufficient data')} | **ATR Risk:** ±{ind.get('atr_pct', 'N/A')}% daily average range.
- Market outcomes are uncertain; no scenario is guaranteed.

### 11. Data Limitations
""" + "\n".join(f"- {lim}" for lim in (limitations or ["Historical OHLCV from Yahoo Finance; not real-time exchange tick data."]))


async def analyze_stock(
    query: str,
    period: str = "6mo",
    horizon: str = "short-to-medium term",
    include_news: bool = True,
) -> Dict[str, Any]:
    """Run complete market data + technicals + news + Ollama 11-section analysis."""
    ticker, resolved_name = resolve_symbol(query)
    loop = asyncio.get_event_loop()

    quote_task = loop.run_in_executor(None, get_quote, ticker)
    ohlcv_task = loop.run_in_executor(None, get_ohlcv, ticker, period, "1d")
    news_task = (
        playwright_browser.fetch_market_news(f"{resolved_name} {ticker} stock market news", max_items=6)
        if include_news
        else asyncio.sleep(0, result={"ok": True, "articles": []})
    )

    quote, (df, ohlcv_meta), news_res = await asyncio.gather(quote_task, ohlcv_task, news_task)

    if not quote.get("ok"):
        return {
            "ok": False,
            "ticker": ticker,
            "name": resolved_name,
            "quote": quote,
            "error": quote.get("error", "Unable to retrieve market quote."),
            "analysis_markdown": (
                f"### Data Unavailable for {resolved_name} (`{ticker}`)\n"
                f"- **Retrieved At:** {quote.get('retrieved_at')}\n"
                f"- **Reason:** {quote.get('error')}\n"
                f"- **Data Limitations:** Prices were not fabricated."
            ),
            "browser_status": playwright_browser.get_status(),
        }

    tech = compute_indicators(df, ticker=ticker, currency=quote.get("currency", "INR"))
    articles = news_res.get("articles", []) if isinstance(news_res, dict) else []

    factual_payload = {
        "horizon": horizon,
        "quote": {
            k: quote.get(k)
            for k in (
                "ticker", "name", "price", "prev_close", "change", "change_pct",
                "open", "high", "low", "volume", "currency", "exchange",
                "market_status", "is_delayed", "data_source", "retrieved_at",
                "fundamentals", "data_limitations",
            )
        },
        "technicals": {
            "trend_direction": tech.get("trend_direction"),
            "momentum_score": tech.get("momentum_score"),
            "bars_analyzed": tech.get("bars_analyzed"),
            "indicators": tech.get("indicators"),
            "support_resistance": tech.get("support_resistance"),
            "scenarios": tech.get("scenarios"),
        },
        "news_headlines": articles[:6],
    }

    messages = [
        {"role": "system", "content": RESEARCH_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                f"Analyze {quote.get('name')} ({ticker}) for {horizon} using ONLY this verified data:\n"
                f"{json.dumps(factual_payload, default=str)}"
            ),
        },
    ]

    ai_res = await local_ai.chat(messages, temperature=0.25)
    if ai_res.get("ok") and ai_res.get("content") and ai_res.get("runtime") != "embedded":
        analysis_md = ai_res["content"]
    else:
        analysis_md = _build_deterministic_report(
            quote,
            tech,
            articles,
            llm_note="Ollama LLM was offline/unreachable; displaying deterministic quantitative summary.",
        )

    return {
        "ok": True,
        "ticker": ticker,
        "name": quote.get("name", resolved_name),
        "quote": quote,
        "ohlcv": ohlcv_meta,
        "technicals": tech,
        "news": articles,
        "analysis_markdown": analysis_md,
        "ai_model": ai_res.get("model", "deterministic"),
        "ai_runtime": ai_res.get("runtime", "deterministic"),
        "browser_status": playwright_browser.get_status(),
    }


async def compare_stocks(query_a: str, query_b: str, period: str = "6mo") -> Dict[str, Any]:
    """Compare two stocks or indices side-by-side with factual metrics + Ollama synthesis."""
    res_a, res_b = await asyncio.gather(
        analyze_stock(query_a, period=period, include_news=False),
        analyze_stock(query_b, period=period, include_news=False),
    )

    if not res_a.get("ok") or not res_b.get("ok"):
        return {
            "ok": False,
            "a": res_a,
            "b": res_b,
            "error": "Could not retrieve data for one or both symbols.",
        }

    qa, qb = res_a["quote"], res_b["quote"]
    ta, tb = res_a["technicals"], res_b["technicals"]
    ia, ib = ta.get("indicators", {}), tb.get("indicators", {})

    comp_payload = {
        "stock_a": {
            "ticker": qa["ticker"], "name": qa["name"], "price": qa["price"],
            "change_pct": qa["change_pct"], "currency": qa["currency"],
            "trend": ta.get("trend_direction"), "rsi_14": ia.get("rsi_14"),
            "macd_state": ia.get("macd_state"), "atr_pct": ia.get("atr_pct"),
            "pe_ratio": qa.get("fundamentals", {}).get("pe_ratio"),
        },
        "stock_b": {
            "ticker": qb["ticker"], "name": qb["name"], "price": qb["price"],
            "change_pct": qb["change_pct"], "currency": qb["currency"],
            "trend": tb.get("trend_direction"), "rsi_14": ib.get("rsi_14"),
            "macd_state": ib.get("macd_state"), "atr_pct": ib.get("atr_pct"),
            "pe_ratio": qb.get("fundamentals", {}).get("pe_ratio"),
        },
    }

    ai_res = await local_ai.chat(
        [
            {
                "role": "system",
                "content": (
                    "You are JARVIS Financial Analyst. Compare these two assets using ONLY the provided factual JSON. "
                    "Separate Factual Comparison from AI Interpretation. Never guarantee returns."
                ),
            },
            {"role": "user", "content": f"Compare:\n{json.dumps(comp_payload, default=str)}"},
        ],
        temperature=0.25,
    )

    if ai_res.get("ok") and ai_res.get("content") and ai_res.get("runtime") != "embedded":
        summary = ai_res["content"]
    else:
        summary = (
            f"### Comparison: {qa['name']} ({qa['ticker']}) vs {qb['name']} ({qb['ticker']})\n"
            f"- **{qa['ticker']}:** {qa['price']} ({qa['change_pct']}%) | Trend: {ta.get('trend_direction')} | RSI: {ia.get('rsi_14')} | {ia.get('macd_state')}\n"
            f"- **{qb['ticker']}:** {qb['price']} ({qb['change_pct']}%) | Trend: {tb.get('trend_direction')} | RSI: {ib.get('rsi_14')} | {ib.get('macd_state')}\n"
            f"- *Data Source:* {qa.get('data_source')} at {qa.get('retrieved_at')}"
        )

    return {
        "ok": True,
        "a": res_a,
        "b": res_b,
        "comparison_markdown": summary,
        "ai_model": ai_res.get("model", "deterministic"),
    }


async def answer_market_question(question: str, symbol: str = "") -> Dict[str, Any]:
    """Answer targeted questions (e.g. RSI explanation, S&R levels, tomorrow outlook)."""
    target = symbol.strip() or question
    res = await analyze_stock(target, period="6mo", include_news=True)
    if not res.get("ok"):
        return res

    qa = res["quote"]
    ta = res["technicals"]
    ai_res = await local_ai.chat(
        [
            {"role": "system", "content": RESEARCH_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"User Question: {question}\n\n"
                    f"Verified Data:\n{json.dumps({'quote': qa, 'technicals': {k: v for k, v in ta.items() if k != 'chart_series'}, 'news': res.get('news', [])[:4]}, default=str)}"
                ),
            },
        ],
        temperature=0.25,
    )
    if ai_res.get("ok") and ai_res.get("content") and ai_res.get("runtime") != "embedded":
        res["analysis_markdown"] = ai_res["content"]
    return res
