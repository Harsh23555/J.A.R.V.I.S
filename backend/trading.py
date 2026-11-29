"""
trading.py — Paper trading engine backed by SQLite.
Virtual portfolio, order placement, P&L tracking.
Starting balance: $100,000 (configurable via PAPER_TRADING_BALANCE env var).
"""
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Dict

import yfinance as yf

DB_PATH         = Path(__file__).parent / "jarvis_trading.db"
STARTING_BALANCE = float(os.getenv("PAPER_TRADING_BALANCE", "100000"))


# ── DB init ──────────────────────────────────────────────────────────────────

def _init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS trades (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            ticker    TEXT    NOT NULL,
            action    TEXT    NOT NULL,
            qty       REAL    NOT NULL,
            price     REAL    NOT NULL,
            timestamp TEXT    NOT NULL
        );
        CREATE TABLE IF NOT EXISTS portfolio (
            ticker    TEXT PRIMARY KEY,
            qty       REAL NOT NULL,
            avg_price REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS balance (
            id   INTEGER PRIMARY KEY CHECK (id = 1),
            cash REAL    NOT NULL
        );
    """)
    conn.execute(
        "INSERT OR IGNORE INTO balance (id, cash) VALUES (1, ?)", (STARTING_BALANCE,)
    )
    conn.commit()
    conn.close()


_init_db()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _current_price(ticker: str) -> float:
    info = yf.Ticker(ticker).info
    return float(info.get("currentPrice") or info.get("regularMarketPrice") or 0)


def _portfolio_market_value(conn: sqlite3.Connection) -> float:
    rows = conn.execute("SELECT ticker, qty FROM portfolio").fetchall()
    total = 0.0
    for t, q in rows:
        try:
            total += _current_price(t) * q
        except Exception:
            pass
    return total


# ── Public API ────────────────────────────────────────────────────────────────

def place_order(action: str, ticker: str, qty: float) -> Dict:
    """Execute a paper BUY or SELL at the current market price."""
    ticker = ticker.upper()
    price  = _current_price(ticker)
    if not price:
        return {"error": f"Cannot fetch price for {ticker}"}

    conn = sqlite3.connect(DB_PATH)
    try:
        cash = conn.execute("SELECT cash FROM balance WHERE id=1").fetchone()[0]

        if action.upper() == "BUY":
            cost = price * qty
            if cost > cash:
                return {"error": f"Insufficient funds. Need ${cost:,.2f}, have ${cash:,.2f}"}
            conn.execute("UPDATE balance SET cash=? WHERE id=1", (cash - cost,))
            row = conn.execute(
                "SELECT qty, avg_price FROM portfolio WHERE ticker=?", (ticker,)
            ).fetchone()
            if row:
                new_qty = row[0] + qty
                new_avg = (row[0] * row[1] + qty * price) / new_qty
                conn.execute(
                    "UPDATE portfolio SET qty=?, avg_price=? WHERE ticker=?",
                    (new_qty, new_avg, ticker),
                )
            else:
                conn.execute(
                    "INSERT INTO portfolio (ticker, qty, avg_price) VALUES (?,?,?)",
                    (ticker, qty, price),
                )

        elif action.upper() == "SELL":
            row = conn.execute(
                "SELECT qty FROM portfolio WHERE ticker=?", (ticker,)
            ).fetchone()
            held = row[0] if row else 0
            if held < qty:
                return {"error": f"Insufficient shares. Holding {held}, want to sell {qty}"}
            proceeds = price * qty
            conn.execute("UPDATE balance SET cash=? WHERE id=1", (cash + proceeds,))
            new_qty = held - qty
            if new_qty <= 0:
                conn.execute("DELETE FROM portfolio WHERE ticker=?", (ticker,))
            else:
                conn.execute(
                    "UPDATE portfolio SET qty=? WHERE ticker=?", (new_qty, ticker)
                )
        else:
            return {"error": f"Unknown action '{action}'. Use BUY or SELL."}

        conn.execute(
            "INSERT INTO trades (ticker, action, qty, price, timestamp) VALUES (?,?,?,?,?)",
            (ticker, action.upper(), qty, price, datetime.now().isoformat()),
        )
        conn.commit()

        new_cash = conn.execute("SELECT cash FROM balance WHERE id=1").fetchone()[0]
        port_val = _portfolio_market_value(conn)
        return {
            "success":         True,
            "action":          action.upper(),
            "ticker":          ticker,
            "qty":             qty,
            "price":           round(price, 2),
            "cash":            round(new_cash, 2),
            "portfolio_value": round(new_cash + port_val, 2),
        }
    finally:
        conn.close()


def get_portfolio() -> Dict:
    """Return current holdings with live P&L."""
    conn = sqlite3.connect(DB_PATH)
    try:
        cash     = conn.execute("SELECT cash FROM balance WHERE id=1").fetchone()[0]
        holdings = conn.execute(
            "SELECT ticker, qty, avg_price FROM portfolio"
        ).fetchall()

        positions        = []
        total_mkt_value  = 0.0
        total_cost_basis = 0.0

        for ticker, qty, avg_price in holdings:
            cur_price   = _current_price(ticker)
            mkt_value   = cur_price * qty
            cost_basis  = avg_price * qty
            pnl         = mkt_value - cost_basis
            pnl_pct     = (pnl / cost_basis * 100) if cost_basis else 0
            positions.append({
                "ticker":        ticker,
                "qty":           qty,
                "avg_price":     round(avg_price, 2),
                "current_price": round(cur_price, 2),
                "market_value":  round(mkt_value, 2),
                "pnl":           round(pnl, 2),
                "pnl_pct":       round(pnl_pct, 2),
            })
            total_mkt_value  += mkt_value
            total_cost_basis += cost_basis

        total_value = cash + total_mkt_value
        total_pnl   = total_value - STARTING_BALANCE
        return {
            "cash":              round(cash, 2),
            "positions":         positions,
            "total_market_value":round(total_mkt_value, 2),
            "total_value":       round(total_value, 2),
            "total_pnl":         round(total_pnl, 2),
            "total_pnl_pct":     round(total_pnl / STARTING_BALANCE * 100, 2),
            "starting_balance":  STARTING_BALANCE,
        }
    finally:
        conn.close()


def get_trade_history(limit: int = 20) -> Dict:
    """Return the last N trades."""
    conn = sqlite3.connect(DB_PATH)
    try:
        rows = conn.execute(
            "SELECT ticker, action, qty, price, timestamp FROM trades ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return {
            "trades": [
                {
                    "ticker":    r[0],
                    "action":    r[1],
                    "qty":       r[2],
                    "price":     round(r[3], 2),
                    "value":     round(r[2] * r[3], 2),
                    "timestamp": r[4],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


def get_pnl_summary() -> Dict:
    """High-level P&L summary."""
    port = get_portfolio()
    return {
        "total_value":     port["total_value"],
        "total_pnl":       port["total_pnl"],
        "total_pnl_pct":   port["total_pnl_pct"],
        "cash":            port["cash"],
        "starting_balance":STARTING_BALANCE,
    }
