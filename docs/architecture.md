# Architecture

## End-to-end flow

```mermaid
sequenceDiagram
    autonumber
    participant U as User
    participant TG as Telegram Bot
    participant SCH as Session Scheduler
    participant AN as Analyzer
    participant CL as Claude CLI
    participant TV as TradingView MCP (CDP)
    participant MT as MT5 Bridge MCP
    participant MD as Market-Data MCP
    participant EA as MT5 EA
    participant MTT as MT5 Terminal

    Note over SCH: Session opens (Asia 08:00 / EU 15:00 / US 19:00 VN)
    SCH->>AN: trigger analyze_session(session)
    AN->>MT: get_account_info()
    MT->>EA: read pt_account.txt
    EA-->>MT: balance, equity, margin
    MT-->>AN: account dict
    AN->>MT: get_price("XAUUSD")
    MT-->>AN: bid/ask/spread
    AN->>CL: subprocess (system_prompt + user_prompt)
    activate CL
    CL->>TV: chart_get_state
    TV-->>CL: symbol, TF, indicator IDs
    CL->>TV: data_get_study_values
    TV-->>CL: RSI, MACD, EMA, BB
    CL->>TV: data_get_pine_lines / labels
    TV-->>CL: S/R lines, "PDH 24550" labels
    Note over CL,MD: If TV CDP offline, falls back to MD MCP (yfinance "GC=F")
    CL-->>AN: JSON {bias, signal?, no_trade_reason?}
    deactivate CL
    AN->>TG: format + post message
    TG->>U: 🟢 BUY signal (or ⏸ no-trade)
    alt signal present
        U->>TG: tap ✅ Approve
        TG->>MT: place_order(side, vol, sl, tp)
        MT->>EA: write pt_signals.txt
        EA->>MTT: OrderSend()
        MTT-->>EA: ticket
        EA-->>MT: ok|position_id
        MT-->>TG: position_id
        TG->>U: ✅ Order placed: position 123456
    else no signal
        U-->>TG: (no action)
    end
```

## MCP server registration

Add to `~/.claude/.mcp.json`:

```json
{
  "mcpServers": {
    "tradingview": {
      "command": "node",
      "args": ["/Users/YOUR_USER/tradingview-mcp-jackson/src/server.js"]
    },
    "mt5": {
      "command": "python3",
      "args": ["/Users/YOUR_USER/xauusd-trading-workstation/mcp-servers/mt5-bridge/server.py"]
    },
    "market-data": {
      "command": "python3",
      "args": ["/Users/YOUR_USER/xauusd-trading-workstation/mcp-servers/market-data/server.py"]
    }
  }
}
```

## MT5 file bridge protocol

The bot writes pipe-delimited command lines to `pt_signals.txt` in MT5 `Common/Files`. The EA polls every tick, executes via `OrderSend` / `OrderModify` / `OrderDelete`, and writes a result line to `pt_results.txt` keyed by `sig_id`. The bot polls `pt_results.txt` until it sees its `sig_id` or hits a 10s timeout.

| File | Direction | Format |
|---|---|---|
| `pt_signals.txt` | bot → EA | `sig_id\|cmd\|symbol\|side\|vol\|sl\|tp\|comment` |
| `pt_results.txt` | EA → bot | `sig_id\|ok\|position_id\|message` |
| `pt_account.txt` | EA → bot | `balance\|equity\|free_margin\|leverage\|currency` |
| `pt_positions.txt` | EA → bot | `id\|symbol\|side\|vol\|open\|current\|sl\|tp\|profit\|comment` |
| `pt_orders.txt` | EA → bot | pending limit/stop orders |
| `pt_price_<SYM>.txt` | EA → bot | `bid\|ask\|spread` per symbol |
| `pt_history.txt` | EA → bot | closed trades after `history` cmd |

## Why CLI subprocess instead of Anthropic API

The author runs Claude Pro subscription, not the Anthropic API. Spawning the `claude` CLI (`--print` mode, with `--system-prompt` + stdin user prompt) lets the same subscription quota cover both the chat UI and this automated pipeline. Tradeoff: no streaming, no fine-grained token control. Acceptable for once-per-session analysis.
