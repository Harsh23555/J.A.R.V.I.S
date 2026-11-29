"""
technical_analysis_service.py — Quantitative Technical Analysis Engine for JARVIS.
Computes RSI(14), MACD(12,26,9), EMA(20/50/200), SMA(20/50/200), VWAP,
volume trends, ATR(14) & historical volatility, Bollinger Bands, trend direction,
support/resistance zones, and data-grounded risk/reward scenarios.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd


def _safe_float(val: Any) -> Optional[float]:
    try:
        f = float(val)
        return None if (np.isnan(f) or np.isinf(f)) else round(f, 2)
    except Exception:
        return None


def _compute_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)


def _find_swing_levels(df: pd.DataFrame, price: float) -> Dict[str, List[float]]:
    """Identify local swing highs (resistance) and swing lows (support) from OHLCV."""
    window = min(len(df), 60)
    sub = df.tail(window)
    highs = sub["High"].values
    lows = sub["Low"].values

    raw_res: List[float] = []
    raw_sup: List[float] = []
    for i in range(2, len(sub) - 2):
        if highs[i] >= highs[i - 1] and highs[i] >= highs[i - 2] and highs[i] >= highs[i + 1] and highs[i] >= highs[i + 2]:
            if highs[i] > price * 0.995:
                raw_res.append(float(highs[i]))
        if lows[i] <= lows[i - 1] and lows[i] <= lows[i - 2] and lows[i] <= lows[i + 1] and lows[i] <= lows[i + 2]:
            if lows[i] < price * 1.005:
                raw_sup.append(float(lows[i]))

    # Cluster nearby levels within 1.2%
    def _cluster(levels: List[float], ascending: bool) -> List[float]:
        if not levels:
            return []
        levels = sorted(levels, reverse=not ascending)
        clustered: List[float] = []
        for lv in levels:
            if not clustered or abs(lv - clustered[-1]) / max(lv, 1e-6) > 0.012:
                clustered.append(round(lv, 2))
        return clustered[:3]

    supports = _cluster([lv for lv in raw_sup if lv <= price], ascending=False)
    resistances = _cluster([lv for lv in raw_res if lv >= price], ascending=True)
    return {"supports": supports, "resistances": resistances}


def compute_indicators(df: pd.DataFrame, ticker: str = "", currency: str = "INR") -> Dict[str, Any]:
    """Compute full technical indicator suite and chart series from OHLCV DataFrame."""
    if df is None or df.empty or len(df) < 5:
        return {
            "ok": False,
            "error": "Insufficient OHLCV bars to compute technical indicators (need at least 5 bars).",
        }

    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    volume = df["Volume"].astype(float) if "Volume" in df.columns else pd.Series(0.0, index=df.index)

    price = float(close.iloc[-1])
    bars = len(df)

    # Moving Averages
    ema20_s = close.ewm(span=20, adjust=False).mean()
    ema50_s = close.ewm(span=50, adjust=False).mean()
    ema200_s = close.ewm(span=200, adjust=False).mean() if bars >= 100 else pd.Series(np.nan, index=df.index)
    sma20_s = close.rolling(20).mean()
    sma50_s = close.rolling(50).mean()
    sma200_s = close.rolling(200).mean() if bars >= 200 else pd.Series(np.nan, index=df.index)

    # RSI(14)
    rsi_s = _compute_rsi(close, 14)
    rsi_val = _safe_float(rsi_s.iloc[-1]) or 50.0
    if rsi_val >= 70:
        rsi_signal = "Overbought (>=70)"
    elif rsi_val >= 55:
        rsi_signal = "Bullish Momentum (55-70)"
    elif rsi_val <= 30:
        rsi_signal = "Oversold (<=30)"
    elif rsi_val <= 45:
        rsi_signal = "Bearish Momentum (30-45)"
    else:
        rsi_signal = "Neutral (45-55)"

    # MACD (12, 26, 9)
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd_line = ema12 - ema26
    macd_signal_line = macd_line.ewm(span=9, adjust=False).mean()
    macd_hist = macd_line - macd_signal_line

    m_val = _safe_float(macd_line.iloc[-1]) or 0.0
    ms_val = _safe_float(macd_signal_line.iloc[-1]) or 0.0
    mh_val = _safe_float(macd_hist.iloc[-1]) or 0.0
    prev_mh = _safe_float(macd_hist.iloc[-2]) if bars >= 2 else mh_val
    if m_val > ms_val and (prev_mh is not None and prev_mh <= 0 < mh_val):
        macd_state = "Fresh Bullish Crossover"
    elif m_val < ms_val and (prev_mh is not None and prev_mh >= 0 > mh_val):
        macd_state = "Fresh Bearish Crossover"
    elif m_val > ms_val:
        macd_state = "Bullish (MACD > Signal)"
    else:
        macd_state = "Bearish (MACD < Signal)"

    # Bollinger Bands (20, 2)
    bb_mid = sma20_s
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + 2.0 * bb_std
    bb_lower = bb_mid - 2.0 * bb_std

    # VWAP (rolling 20-bar VWAP when volume > 0)
    total_vol = float(volume.sum())
    if total_vol > 0:
        typical = (high + low + close) / 3.0
        vwap_s = (typical * volume).rolling(20).sum() / volume.rolling(20).sum().replace(0, np.nan)
        vwap_val = _safe_float(vwap_s.iloc[-1])
        vwap_note = "20-bar rolling VWAP"
    else:
        vwap_val = None
        vwap_note = "Unavailable (zero reported volume for this instrument)"

    # Volume Trend
    latest_vol = int(volume.iloc[-1]) if total_vol > 0 else 0
    avg_vol_20 = _safe_float(volume.rolling(20).mean().iloc[-1]) if total_vol > 0 else None
    if avg_vol_20 and avg_vol_20 > 0:
        vol_ratio = round(latest_vol / avg_vol_20, 2)
        if vol_ratio >= 1.5:
            vol_trend = f"High Volume Spike ({vol_ratio}x 20D avg)"
        elif vol_ratio >= 1.05:
            vol_trend = f"Above Average ({vol_ratio}x 20D avg)"
        elif vol_ratio >= 0.65:
            vol_trend = f"Normal ({vol_ratio}x 20D avg)"
        else:
            vol_trend = f"Low / Dry Volume ({vol_ratio}x 20D avg)"
    else:
        vol_ratio = None
        vol_trend = "Unavailable (no volume data)"

    # Volatility: ATR(14) & 20D Annualized Volatility
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    atr_s = tr.rolling(14).mean()
    atr_val = _safe_float(atr_s.iloc[-1])
    atr_pct = round((atr_val / price) * 100.0, 2) if atr_val and price else None

    log_ret = np.log(close / close.shift(1)).dropna()
    ann_vol = round(float(log_ret.tail(20).std() * np.sqrt(252) * 100.0), 2) if len(log_ret) >= 5 else None

    # Trend Direction
    e20 = _safe_float(ema20_s.iloc[-1]) or price
    e50 = _safe_float(ema50_s.iloc[-1]) or price
    e200 = _safe_float(ema200_s.iloc[-1])

    bull_score = 0
    if price > e20:
        bull_score += 1
    if e20 > e50:
        bull_score += 1
    if m_val > ms_val:
        bull_score += 1
    if rsi_val > 52:
        bull_score += 1
    if e200 and price > e200:
        bull_score += 1

    max_score = 5 if e200 else 4
    if bull_score >= max_score - 1:
        trend_direction = "Bullish / Uptrend"
    elif bull_score <= 1:
        trend_direction = "Bearish / Downtrend"
    else:
        trend_direction = "Sideways / Neutral Consolidation"

    # Support & Resistance (Classic Pivot + Swing Levels)
    last_bar = df.iloc[-1]
    pivot = (float(last_bar["High"]) + float(last_bar["Low"]) + float(last_bar["Close"])) / 3.0
    r1 = 2 * pivot - float(last_bar["Low"])
    s1 = 2 * pivot - float(last_bar["High"])
    r2 = pivot + (float(last_bar["High"]) - float(last_bar["Low"]))
    s2 = pivot - (float(last_bar["High"]) - float(last_bar["Low"]))

    swings = _find_swing_levels(df, price)
    supports = swings["supports"] or [round(s1, 2), round(s2, 2)]
    resistances = swings["resistances"] or [round(r1, 2), round(r2, 2)]

    # Data-grounded Risk/Reward Scenario (only if ATR & S/R are valid)
    scenarios: Dict[str, Any] = {"available": False}
    if bars >= 20 and atr_val and supports and resistances:
        nearest_sup = supports[0]
        nearest_res = resistances[0]
        invalidation = round(nearest_sup - 0.5 * atr_val, 2)
        risk = max(price - invalidation, 0.01)
        reward = max(nearest_res - price, 0.0)
        rr = round(reward / risk, 2) if reward > 0 else 0.0
        scenarios = {
            "available": True,
            "potential_entry_zone": f"{round(nearest_sup, 2)} – {round(min(price, nearest_sup + 0.6 * atr_val), 2)}",
            "invalidation_level": invalidation,
            "target_zone": f"{nearest_res} – {resistances[1] if len(resistances) > 1 else round(nearest_res + atr_val, 2)}",
            "risk_reward_ratio": f"1:{rr}" if rr > 0 else "Unfavorable (<1:1 at current resistance)",
            "note": "Derived strictly from historical swing support/resistance and ATR(14); not investment advice.",
        }

    # Build compact chart series (last 90 bars) for interactive HUD chart
    tail_n = min(bars, 90)
    tail_idx = df.index[-tail_n:]
    chart_series = {
        "labels": [idx.strftime("%Y-%m-%d") for idx in tail_idx],
        "close": [_safe_float(v) for v in close.tail(tail_n)],
        "ema20": [_safe_float(v) for v in ema20_s.tail(tail_n)],
        "ema50": [_safe_float(v) for v in ema50_s.tail(tail_n)],
        "bb_upper": [_safe_float(v) for v in bb_upper.tail(tail_n)],
        "bb_lower": [_safe_float(v) for v in bb_lower.tail(tail_n)],
        "rsi14": [_safe_float(v) for v in rsi_s.tail(tail_n)],
        "macd": [_safe_float(v) for v in macd_line.tail(tail_n)],
        "macd_signal": [_safe_float(v) for v in macd_signal_line.tail(tail_n)],
        "macd_hist": [_safe_float(v) for v in macd_hist.tail(tail_n)],
    }

    return {
        "ok": True,
        "ticker": ticker,
        "currency": currency,
        "bars_analyzed": bars,
        "price": round(price, 2),
        "trend_direction": trend_direction,
        "momentum_score": f"{bull_score}/{max_score}",
        "indicators": {
            "rsi_14": rsi_val,
            "rsi_signal": rsi_signal,
            "macd": m_val,
            "macd_signal": ms_val,
            "macd_hist": mh_val,
            "macd_state": macd_state,
            "ema_20": e20,
            "ema_50": e50,
            "ema_200": e200,
            "sma_20": _safe_float(sma20_s.iloc[-1]),
            "sma_50": _safe_float(sma50_s.iloc[-1]),
            "sma_200": _safe_float(sma200_s.iloc[-1]),
            "vwap": vwap_val,
            "vwap_note": vwap_note,
            "bb_upper": _safe_float(bb_upper.iloc[-1]),
            "bb_lower": _safe_float(bb_lower.iloc[-1]),
            "atr_14": atr_val,
            "atr_pct": atr_pct,
            "annualized_volatility_pct": ann_vol,
            "volume_latest": latest_vol,
            "volume_avg_20": avg_vol_20,
            "volume_ratio": vol_ratio,
            "volume_trend": vol_trend,
        },
        "support_resistance": {
            "supports": supports,
            "resistances": resistances,
            "pivot": round(pivot, 2),
            "r1": round(r1, 2),
            "r2": round(r2, 2),
            "s1": round(s1, 2),
            "s2": round(s2, 2),
        },
        "scenarios": scenarios,
        "chart_series": chart_series,
    }
