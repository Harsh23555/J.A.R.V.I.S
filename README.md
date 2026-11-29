# JARVIS — Voice AI Assistant v2.0

> **J**ust **A** **R**ather **V**ery **I**ntelligent **S**ystem  
> Claude Haiku · ElevenLabs TTS · Three.js Orb · 6 Feature Modules

---

## Feature Modules

| Module | Voice Command Example | Tag |
|---|---|---|
| **Stocks** | "JARVIS, what is Apple stock today?" | `[STOCK: AAPL]` |
| **Market** | "JARVIS, show me market overview" | `[MARKET_OVERVIEW]` |
| **Trading** | "JARVIS, buy 10 Tesla shares" | `[TRADE: BUY TSLA 10]` |
| **Portfolio** | "JARVIS, show my portfolio" | `[PORTFOLIO]` |
| **Data Analysis** | "JARVIS, analyze this CSV" | `[ANALYZE_FILE: path]` |
| **Create PPT** | "JARVIS, make a 8-slide deck about AI" | `[CREATE_PPT: AI \| 8 \| dark]` |
| **Build Project** | "JARVIS, build a Flask API for todo app" | `[BUILD_PROJECT: flask \| todo app]` |
| **WhatsApp** | "JARVIS, send WhatsApp to John: Hello!" | `[WHATSAPP: John \| Hello!]` |
| **Calendar** | "JARVIS, what's on my calendar?" | `[CHECK_CALENDAR]` |
| **Mail** | "JARVIS, check my emails" | `[CHECK_MAIL]` |
| **Notes** | "JARVIS, create a note: Meeting \| call at 3pm" | `[CREATE_NOTE: title \| body]` |
| **Browse** | "JARVIS, browse github.com" | `[BROWSE: url]` |
| **Terminal** | "JARVIS, run ls -la" | `[RUN: command]` |

---

## Project Structure

```
jarvis/
  backend/
    main.py                  # FastAPI + WebSocket + action router
    memory.py                # SQLite FTS5 conversation memory
    stock_market.py          # yfinance real-time stock data
    trading.py               # Paper trading engine
    data_analysis.py         # pandas + matplotlib analysis
    ppt_generator.py         # Spawns Node pptxgenjs
    claude_code_session.py   # Async project builder
    whatsapp_bridge.py       # Playwright WhatsApp Web
    calendar_bridge.py       # AppleScript calendar (macOS)
    mail_bridge.py           # AppleScript mail (macOS)
    notes_bridge.py          # AppleScript notes (macOS)
    system_actions.py        # Shell command runner
    web_browser.py           # httpx + BeautifulSoup
    requirements.txt
  frontend/
    index.html
    src/
      main.ts                # App entry, state machine, WS routing
      orb.ts                 # Three.js particle orb
      audio.ts               # Web Speech API + ElevenLabs playback
      ws.ts                  # WebSocket client with auto-reconnect
      panels/
        stock_panel.ts       # Stock card overlay
        portfolio_panel.ts   # Trading portfolio table
        analysis_panel.ts    # Chart viewer
        build_panel.ts       # Live build log terminal
    vite.config.ts
    tsconfig.json
    package.json
  scripts/
    create_ppt.js            # Node.js pptxgenjs renderer
    package.json
  .env.example
  README.md
```

---

## Setup

### 1. Clone & configure
```bash
cd jarvis
cp .env.example .env
# Fill in your API keys in .env
```

### 2. Python backend
```bash
cd backend
python -m venv venv

# macOS/Linux
source venv/bin/activate
# Windows
venv\Scripts\activate

pip install -r requirements.txt

# Install Playwright browsers (for WhatsApp)
playwright install chromium
```

### 3. Node.js PPT renderer
```bash
cd ../scripts
npm install
```

### 4. Frontend
```bash
cd ../frontend
npm install
```

---

## Running

### Start backend (terminal 1)
```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Start frontend (terminal 2)
```bash
cd frontend
npm run dev
```

Open **http://localhost:3000** in Chrome/Edge (required for Web Speech API).

---

## Environment Variables

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `ELEVENLABS_API_KEY` | ElevenLabs API key (optional — text fallback if missing) |
| `ELEVENLABS_VOICE_ID` | Voice ID (default: Rachel) |
| `WHATSAPP_SESSION_PATH` | Path to save WhatsApp session cookies |
| `PAPER_TRADING_BALANCE` | Starting virtual balance (default: 100000) |
| `DEFAULT_MARKET` | `NSE` for Indian stocks, `NYSE` for US |

---

## Paper Trading

- Starting balance: **$100,000 virtual**
- Uses real-time yfinance prices
- Stored in `backend/jarvis_trading.db`
- **No real money, no brokerage connection**

---

## Stock Markets Supported

| Market | Example Ticker |
|---|---|
| NSE India | `RELIANCE.NS`, `TCS.NS`, `INFY.NS` |
| BSE India | `RELIANCE.BO` |
| US NYSE/NASDAQ | `AAPL`, `TSLA`, `GOOGL` |
| Indices | `^NSEI` (NIFTY), `^BSESN` (SENSEX), `^GSPC` (S&P 500) |

---

## Notes

- **macOS only**: Calendar, Mail, Notes features use AppleScript — no-op on Windows/Linux
- **Chrome/Edge only**: Web Speech API not supported in Firefox/Safari
- **WhatsApp**: First run opens browser for QR scan; subsequent runs are headless
- **Model**: Claude Haiku only (`claude-haiku-4-5`) — never Sonnet
- **Storage**: SQLite only — no external databases
- **File outputs**: All saved to `~/Desktop/JARVIS_*/`

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `WS` | `/ws/{session_id}` | Main real-time channel |
| `POST` | `/api/analyze` | Upload CSV/Excel for analysis |
| `POST` | `/api/ppt` | Create PowerPoint |
| `GET` | `/api/stock/{ticker}` | Stock price + chart |
| `GET` | `/api/market` | All major indices |
| `GET` | `/api/portfolio` | Paper portfolio |
| `GET` | `/api/trades` | Trade history |
| `POST` | `/api/trade` | Place paper trade |
| `GET` | `/api/health` | Health check |

---

Built by JARVIS ✦ Powered by Claude Haiku + ElevenLabs + Three.js
