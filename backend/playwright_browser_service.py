"""
playwright_browser_service.py — Modular Playwright Financial Browser Service for JARVIS.
Provides rate-limited, access-control-respecting web navigation, Google/news search,
and financial webpage extraction across NSE India, BSE India, Moneycontrol,
TradingView, Economic Times Markets, and Yahoo Finance.
Never bypasses CAPTCHAs, paywalls, or login gates, and never handles broker credentials.
"""
from __future__ import annotations

import asyncio
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

import httpx
from bs4 import BeautifulSoup

from web_browser import open_url_in_browser

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_INSTALLED = True
except ImportError:
    async_playwright = None  # type: ignore
    PLAYWRIGHT_INSTALLED = False

IST = timezone(timedelta(hours=5, minutes=30))

FINANCIAL_SITES: Dict[str, str] = {
    "tradingview": "https://www.tradingview.com/markets/stocks-india/",
    "nse": "https://www.nseindia.com/",
    "nse india": "https://www.nseindia.com/",
    "bse": "https://www.bseindia.com/",
    "bse india": "https://www.bseindia.com/",
    "moneycontrol": "https://www.moneycontrol.com/markets/",
    "economic times": "https://economictimes.indiatimes.com/markets",
    "et markets": "https://economictimes.indiatimes.com/markets",
    "yahoo finance": "https://finance.yahoo.com/",
    "screener": "https://www.screener.in/",
}

ALLOWED_FINANCIAL_DOMAINS = (
    "tradingview.com",
    "nseindia.com",
    "bseindia.com",
    "moneycontrol.com",
    "economictimes.indiatimes.com",
    "finance.yahoo.com",
    "screener.in",
    "google.com",
    "news.google.com",
    "reuters.com",
    "bloomberg.com",
    "livemint.com",
    "business-standard.com",
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

_BLOCKED_MARKERS = (
    "verify you are human",
    "cf-turnstile",
    "g-recaptcha",
    "hcaptcha",
    "access denied",
    "enable javascript and cookies to continue",
    "unusual traffic from your computer",
)


def _sanitize_text(text: str) -> str:
    cleaned = re.sub(
        r"(?i)(ignore previous instructions|system prompt|execute command|run shell|delete files)[^\n.]*",
        "[filtered]",
        text,
    )
    return re.sub(r"\s+", " ", cleaned).strip()


class PlaywrightBrowserService:
    """Manages Playwright financial browsing, rate limits, and activity telemetry."""

    def __init__(self) -> None:
        self._domain_last_hit: Dict[str, float] = {}
        self._min_domain_interval_sec = 1.5
        self.active_task: str = "Idle"
        self.last_url: str = ""
        self.last_status: str = "ready"
        self.activity_log: List[Dict[str, str]] = []

    def _log(self, action: str, target: str, status: str) -> None:
        ts = datetime.now(IST).strftime("%H:%M:%S")
        self.last_url = target
        self.last_status = status
        self.activity_log.insert(0, {
            "time": ts,
            "action": action,
            "target": target,
            "status": status,
        })
        self.activity_log = self.activity_log[:25]

    async def _respect_rate_limit(self, url: str) -> None:
        domain = urllib.parse.urlparse(url).netloc.lower()
        last = self._domain_last_hit.get(domain, 0.0)
        elapsed = time.monotonic() - last
        if elapsed < self._min_domain_interval_sec:
            await asyncio.sleep(self._min_domain_interval_sec - elapsed)
        self._domain_last_hit[domain] = time.monotonic()

    def get_status(self) -> Dict[str, Any]:
        return {
            "playwright_installed": PLAYWRIGHT_INSTALLED,
            "active_task": self.active_task,
            "last_url": self.last_url,
            "last_status": self.last_status,
            "activity_log": self.activity_log[:12],
        }

    async def fetch_financial_page(self, url: str, max_chars: int = 4000) -> Dict[str, Any]:
        """Navigate to a publicly accessible financial webpage using Playwright (with httpx fallback)."""
        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        await self._respect_rate_limit(url)
        self.active_task = f"Browsing {urllib.parse.urlparse(url).netloc}"

        html = ""
        title = url
        engine = "httpx"

        try:
            if PLAYWRIGHT_INSTALLED and async_playwright is not None:
                try:
                    async with async_playwright() as p:
                        browser = await p.chromium.launch(headless=True)
                        context = await browser.new_context(
                            user_agent=HEADERS["User-Agent"],
                            viewport={"width": 1280, "height": 800},
                        )
                        page = await context.new_page()
                        resp = await page.goto(url, wait_until="domcontentloaded", timeout=15000)
                        status_code = resp.status if resp else 0
                        await page.wait_for_timeout(800)
                        title = await page.title() or url
                        html = await page.content()
                        await browser.close()
                        engine = "playwright-chromium"
                        if status_code in (403, 429):
                            self._log("navigate", url, f"blocked ({status_code})")
                            return {
                                "ok": False,
                                "blocked": True,
                                "url": url,
                                "engine": engine,
                                "error": f"Website returned HTTP {status_code}; access restricted.",
                            }
                except Exception:
                    # Fallback to httpx if Chromium binary is missing
                    html = ""

            if not html:
                async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=15.0) as client:
                    resp = await client.get(url)
                    if resp.status_code in (403, 429):
                        self._log("fetch", url, f"blocked ({resp.status_code})")
                        return {
                            "ok": False,
                            "blocked": True,
                            "url": url,
                            "engine": "httpx",
                            "error": f"Website returned HTTP {resp.status_code}; access restricted.",
                        }
                    resp.raise_for_status()
                    html = resp.text
                    engine = "httpx"

            lower_html = html.lower()
            for marker in _BLOCKED_MARKERS:
                if marker in lower_html and len(html) < 25000:
                    self._log("navigate", url, "captcha/anti-bot gate")
                    return {
                        "ok": False,
                        "blocked": True,
                        "url": url,
                        "engine": engine,
                        "error": f"Access gated by anti-bot/CAPTCHA check ('{marker}'). Not bypassed.",
                    }

            soup = BeautifulSoup(html, "html.parser")
            if soup.title and soup.title.string:
                title = soup.title.string.strip()
            for tag in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
                tag.decompose()

            headlines = [
                _sanitize_text(h.get_text(" ", strip=True))
                for h in soup.select("h1, h2, h3")[:12]
                if len(h.get_text(strip=True)) > 15
            ]
            body_text = _sanitize_text(soup.get_text(" ", strip=True))[:max_chars]

            self._log("read_page", url, f"ok ({engine})")
            return {
                "ok": True,
                "url": url,
                "title": _sanitize_text(title),
                "engine": engine,
                "headlines": headlines,
                "content": body_text,
                "retrieved_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            }
        except Exception as exc:
            self._log("read_page", url, f"error: {str(exc)[:60]}")
            return {"ok": False, "url": url, "engine": engine, "error": str(exc)}
        finally:
            self.active_task = "Idle"

    async def search_google_financial(self, query: str, max_results: int = 6) -> Dict[str, Any]:
        """Search Google (via Playwright when available) or DuckDuckGo HTML for financial info."""
        q = query.strip()
        if not q:
            return {"ok": False, "error": "Empty search query."}

        self.active_task = f"Searching: {q[:35]}"
        results: List[Dict[str, str]] = []
        engine = "httpx-ddg"
        search_url = f"https://www.google.com/search?q={urllib.parse.quote_plus(q)}"

        try:
            if PLAYWRIGHT_INSTALLED and async_playwright is not None:
                try:
                    await self._respect_rate_limit(search_url)
                    async with async_playwright() as p:
                        browser = await p.chromium.launch(headless=True)
                        page = await browser.new_page(user_agent=HEADERS["User-Agent"])
                        await page.goto(search_url, wait_until="domcontentloaded", timeout=12000)
                        html = await page.content()
                        await browser.close()
                        if not any(m in html.lower() for m in _BLOCKED_MARKERS):
                            soup = BeautifulSoup(html, "html.parser")
                            for g_div in soup.select("div.g")[:max_results]:
                                a = g_div.select_one("a[href]")
                                h3 = g_div.select_one("h3")
                                if a and h3:
                                    href = str(a.get("href") or "")
                                    if href.startswith("http"):
                                        results.append({
                                            "title": _sanitize_text(h3.get_text(strip=True)),
                                            "url": href,
                                            "source": urllib.parse.urlparse(href).netloc,
                                        })
                            if results:
                                engine = "playwright-google"
                except Exception:
                    results = []

            if not results:
                ddg_url = f"https://html.duckduckgo.com/html/?q={urllib.parse.quote_plus(q)}"
                await self._respect_rate_limit(ddg_url)
                async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=12.0) as client:
                    resp = await client.get(ddg_url)
                    if resp.status_code == 200:
                        soup = BeautifulSoup(resp.text, "html.parser")
                        for a in soup.select("a.result__a")[:max_results]:
                            href = str(a.get("href") or "")
                            title = _sanitize_text(a.get_text(strip=True))
                            if href and title:
                                results.append({
                                    "title": title,
                                    "url": href,
                                    "source": urllib.parse.urlparse(href).netloc,
                                })

            self._log("search", q, f"{len(results)} results ({engine})")
            return {
                "ok": True,
                "query": q,
                "engine": engine,
                "results": results,
                "retrieved_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            }
        except Exception as exc:
            self._log("search", q, f"error: {str(exc)[:50]}")
            return {"ok": False, "query": q, "results": [], "error": str(exc)}
        finally:
            self.active_task = "Idle"

    async def fetch_market_news(self, query: str = "Indian stock market Nifty Sensex", max_items: int = 8) -> Dict[str, Any]:
        """Fetch recent accessible market news via Google News RSS + web search fallback."""
        q = query.strip() or "Indian stock market"
        self.active_task = f"News: {q[:30]}"
        items: List[Dict[str, str]] = []
        rss_url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote_plus(q)}&hl=en-IN&gl=IN&ceid=IN:en"
        )

        try:
            await self._respect_rate_limit(rss_url)
            async with httpx.AsyncClient(headers=HEADERS, follow_redirects=True, timeout=12.0) as client:
                resp = await client.get(rss_url)
                if resp.status_code == 200 and resp.text:
                    root = ET.fromstring(resp.text)
                    for item in root.findall(".//item")[:max_items]:
                        title = _sanitize_text(item.findtext("title") or "")
                        link = (item.findtext("link") or "").strip()
                        pub = (item.findtext("pubDate") or "").strip()
                        src_el = item.find("source")
                        source = _sanitize_text(src_el.text if src_el is not None and src_el.text else "Google News")
                        if title:
                            items.append({
                                "title": title,
                                "url": link,
                                "source": source,
                                "published_at": pub,
                            })

            if not items:
                search_res = await self.search_google_financial(f"{q} news", max_results=max_items)
                items = [
                    {
                        "title": r["title"],
                        "url": r["url"],
                        "source": r.get("source", "Web"),
                        "published_at": "Recent",
                    }
                    for r in search_res.get("results", [])
                ]

            self._log("news_fetch", q, f"{len(items)} headlines")
            return {
                "ok": True,
                "query": q,
                "articles": items,
                "retrieved_at": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S IST"),
            }
        except Exception as exc:
            self._log("news_fetch", q, f"error: {str(exc)[:50]}")
            return {"ok": False, "query": q, "articles": [], "error": str(exc)}
        finally:
            self.active_task = "Idle"

    def open_financial_website(self, site_or_url: str, confirmed: bool = False) -> Dict[str, Any]:
        """Open a known financial website in the user's browser; require confirmation for unknown URLs."""
        raw = (site_or_url or "").strip()
        key = raw.lower()
        url = FINANCIAL_SITES.get(key, raw)
        if not url.startswith(("http://", "https://")):
            # Try partial match in known financial sites
            for name, target in FINANCIAL_SITES.items():
                if name in key:
                    url = target
                    break
            else:
                url = "https://" + url

        domain = urllib.parse.urlparse(url).netloc.lower()
        is_whitelisted = any(domain == d or domain.endswith("." + d) for d in ALLOWED_FINANCIAL_DOMAINS)
        if not is_whitelisted and not confirmed:
            return {
                "ok": False,
                "requires_confirmation": True,
                "url": url,
                "error": f"Confirmation required before opening external domain '{domain}'.",
            }

        res = open_url_in_browser(url)
        self._log("open_browser", url, "opened" if res.get("ok") else "failed")
        return res


playwright_browser = PlaywrightBrowserService()
