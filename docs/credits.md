# Credits & Attribution

## Integrated as-is

### TradingView MCP
- **Repo:** [LewisWJackson/tradingview-mcp-jackson](https://github.com/LewisWJackson/tradingview-mcp-jackson)
- **Original:** [tradesdontlie/tradingview-mcp](https://github.com/tradesdontlie/tradingview-mcp) by [@tradesdontlie](https://github.com/tradesdontlie)
- **Role in this project:** drives my live TradingView Desktop chart via Chrome DevTools Protocol. Provides 78+ tools: chart state, OHLCV, indicator values, Pine drawing extraction, screenshots, replay, alerts.
- **Used unchanged.** I did not author this server. Full credit to the upstream authors. Star their repos.
- **License:** MIT (their repo).

## Authored by me (vngminhnq7)

### MT5 Bridge MCP
- File: `mcp-servers/mt5-bridge/server.py`
- Written from scratch in Python with a hand-rolled stdio MCP framework (no `mcp` pip package). 6 tools: account info, positions, quotes, history, orders, ping.
- Talks to my MT5 EA via files in MT5 `Common/Files`.

### Market-Data MCP
- File: `mcp-servers/market-data/server.py`
- Python + `yfinance` + `pandas`. Computes EMA / RSI / MACD / ATR / Bollinger Bands locally. Used as fallback when TradingView CDP is offline.

### MT5 EA `TradingBridge.mq5`
- Custom MQL5 Expert Advisor. Polls `pt_signals.txt` every tick; executes `OrderSend`/`OrderModify`/`OrderDelete`; writes account, positions, quotes, history snapshots back as text files. See [`mt5-ea/README.md`](../mt5-ea/README.md) for install instructions and the source.

### Analyzer + bot
- `analyzer/analyzer.py`, `analyzer/session.py`, `bot/bot.py`, `bot/mt5_client.py`
- All hand-written. The system prompt's trading rules are redacted as proprietary methodology.

## Tools I rely on (no code reuse)

- **Claude Code CLI** by Anthropic — the reasoning engine. https://docs.claude.com/claude-code
- **Telegram Bot API** + `python-telegram-bot` library
- **MetaQuotes MT5** terminal + MQL5 language
