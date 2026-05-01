# XAUUSD Trading Workstation

A Claude Code–orchestrated XAUUSD (gold) trading workstation. Two custom MCP servers and a Telegram-driven analyzer let Claude reason over live TradingView, MT5, and market-data tools in a single long-chain turn, then emit a structured JSON signal for human approval and MT5 execution.

> **Submitted as proof-of-usage for the Xiaomi MiMo developer program.**
> Built by [@vngminhnq7](https://github.com/vngminhnq7).

---

## ⚠️ Disclaimers

- **Personal, educational, and research use only.** Trading XAUUSD carries substantial risk.
- **Not financial advice.** The author is not a licensed advisor.
- **Proprietary trading rules are redacted.** The `analyzer/analyzer.py` system prompt has the bias/volume/TP rulebook replaced with `[REDACTED]` blocks. The architecture is fully shown; the edge is private.
- **Not affiliated** with TradingView Inc., MetaQuotes, Telegram, or Anthropic.

---

## Architecture

```mermaid
flowchart LR
    User((User))
    Telegram[Telegram Bot]
    Scheduler[Session Scheduler]
    Analyzer[Claude CLI Analyzer]
    Claude[Claude Code CLI<br/>claude-sonnet-4-6]

    subgraph MCP_Servers ["MCP Servers (callable by Claude)"]
        TV[TradingView MCP<br/>Node.js + CDP<br/>integrated, see Credits]
        MT5MCP[MT5 Bridge MCP<br/>Python, mine]
        MD[Market-Data MCP<br/>Python yfinance, mine]
    end

    EA[MT5 EA<br/>TradingBridge.mq5<br/>mine, MQL5]
    MT5Term[MetaTrader 5 Desktop]
    TVDesktop[TradingView Desktop]

    User -->|/analyze| Telegram
    Telegram --> Scheduler
    Scheduler --> Analyzer
    Analyzer -->|spawn subprocess| Claude
    Claude -.->|tool calls| TV
    Claude -.->|tool calls| MT5MCP
    Claude -.->|fallback| MD
    TV --> TVDesktop
    MT5MCP -->|file bridge| EA
    EA --> MT5Term
    Analyzer -->|JSON verdict| Telegram
    Telegram -->|approve| EA
```

### Core loop

```
scheduled trigger (Asia / EU / US session open)
  → fetch MT5 account + price snapshot
  → spawn Claude CLI with structured prompt
  → Claude long-chain reasoning over MCP tools
      ├─ pull HTF/LTF chart state from TradingView (CDP)
      ├─ read indicator values, Pine drawings (S/R lines, labels, zones)
      ├─ cross-check with MT5 account context
      └─ apply rulebook → emit JSON signal
  → Telegram bot posts verdict to user
  → user taps Approve/Reject
  → on approve: bot.mt5_client.place_order() → EA executes on MT5
```

---

## Tech stack

| Layer | Tech |
|---|---|
| Reasoning engine | Claude Code CLI (`claude-sonnet-4-6`, Pro subscription — **no API key**) |
| Custom MCP servers (mine) | Python 3.9+ stdio MCP — minimal hand-written framework, no `mcp` pip package |
| Integrated MCP server | TradingView MCP (Node.js, Chrome DevTools Protocol) — see [Credits](docs/credits.md) |
| MT5 bridge | Custom MQL5 EA (`TradingBridge.mq5`) reading/writing pipe-delimited text files in MT5 `Common/Files` |
| Bot interface | Python `python-telegram-bot` v21+ |
| Scheduling | Python `asyncio` + custom session calendar (Asia / EU / US in VN time) |
| Charting data | TradingView Desktop via CDP (primary) + `yfinance` (fallback when TV offline) |

---

## Repo layout

```
xauusd-trading-workstation/
├── README.md                        ← you are here
├── LICENSE                          ← MIT
├── .gitignore                       ← blocks .env, *.log, state files
├── .env.example                     ← template for required env vars
│
├── mcp-servers/
│   ├── mt5-bridge/server.py         ← MCP server: account, positions, quotes, history
│   └── market-data/server.py        ← MCP server: OHLCV + indicators (yfinance fallback)
│
├── analyzer/
│   ├── analyzer.py                  ← spawns Claude CLI; SYSTEM_PROMPT has [REDACTED] rulebook
│   └── session.py                   ← Asia/EU/US session timing in VN timezone
│
├── bot/
│   ├── bot.py                       ← Telegram interface skeleton (commands + approve/reject)
│   └── mt5_client.py                ← async client over the MT5 file bridge
│
├── mt5-ea/
│   └── README.md                    ← how to install TradingBridge.mq5 in MT5
│
└── docs/
    ├── architecture.md              ← deeper architecture notes + Mermaid
    └── credits.md                   ← upstream MCP servers and inspirations
```

---

## What's redacted vs what's open

| Component | Status | Why |
|---|---|---|
| MCP server source (MT5 + market-data) | ✅ Open | These are infrastructure, no edge |
| MT5 EA wire protocol | ✅ Open | File schema, no secret |
| Bot skeleton (Telegram commands) | ✅ Open | Standard interface |
| Session timing (Asia/EU/US) | ✅ Open | Public market hours |
| `analyzer.py` orchestration | ✅ Open | Shows how Claude is invoked |
| `SYSTEM_PROMPT` analyst role + rules | 🚫 Redacted | Proprietary trading methodology |
| Specific bias/entry/SL/TP thresholds | 🚫 Redacted | Author's edge |
| Telegram tokens, MT5 account numbers, broker name | 🚫 Excluded via `.gitignore` | Personal credentials |

---

## Quick start

> This repo is a public reference for the architecture. To run end-to-end you also need: Claude Code installed, a TradingView Desktop subscription, MT5 with a custom EA, a Telegram bot, and your own rulebook.

```bash
# 1. Clone
git clone https://github.com/vngminhnq7/xauusd-trading-workstation.git
cd xauusd-trading-workstation

# 2. Set env
cp .env.example .env
# edit .env with your Telegram bot token, chat ID, MT5 bridge path

# 3. Python deps
pip install python-telegram-bot python-dotenv pytz pyyaml yfinance pandas

# 4. Install the TradingView MCP (external dependency — see docs/credits.md)
git clone https://github.com/LewisWJackson/tradingview-mcp-jackson ~/tradingview-mcp-jackson
cd ~/tradingview-mcp-jackson && npm install

# 5. Register all three MCPs with Claude Code (~/.claude/.mcp.json)
#    See docs/architecture.md for the JSON block.

# 6. Install the MT5 EA — see mt5-ea/README.md

# 7. Replace [REDACTED] in analyzer/analyzer.py SYSTEM_PROMPT with your own rulebook

# 8. Run the bot
python -m bot.bot
```

---

## Reported impact (personal use)

- **Decision time per setup**: ~25 min manual → ~3 min with the workstation
- **Skip rate**: ~60% of triggered analyses end with `signal: null` (the analyzer respects "quality over quantity")
- **Trade frequency**: down from 12–15/week (manual, FOMO-prone) to 4–6/week (filtered)

These are personal observations during dogfooding; not a backtest.

---

## Credits

- TradingView MCP server — [LewisWJackson/tradingview-mcp-jackson](https://github.com/LewisWJackson/tradingview-mcp-jackson), itself a fork of [tradesdontlie/tradingview-mcp](https://github.com/tradesdontlie/tradingview-mcp). Used as-is, not modified.
- Claude Code CLI — [Anthropic](https://docs.claude.com/claude-code).
- See [docs/credits.md](docs/credits.md) for full attribution.

## License

MIT — see [LICENSE](LICENSE).
