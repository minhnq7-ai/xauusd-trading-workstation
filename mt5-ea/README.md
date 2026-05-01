# TradingBridge.mq5 — MT5 Expert Advisor

This EA is the bridge between Python and MetaTrader 5. It polls `pt_signals.txt` in MT5 `Common/Files` for commands from the Python bot, executes them via `OrderSend` / `OrderModify` / `OrderDelete`, and continuously writes account state, positions, and quotes back as text files for Python to read.

## Install

1. Open MetaEditor (F4 from MT5).
2. **File → New → Expert Advisor (template)** → name it `TradingBridge`.
3. Paste the contents of `TradingBridge.mq5` (in this directory) into the editor.
4. Compile (F7). Should report `0 errors`.
5. Drag the EA onto an XAUUSD chart in MT5.
6. In the EA settings dialog, enable **Allow algorithmic trading** and **Allow modification of Signals settings**.
7. Verify it's running: a smiley face appears top-right of the chart.

## Verify the bridge

Once the EA is running, MT5 will create files like:
```
~/Library/Application Support/net.metaquotes.wine.metatrader5
   /drive_c/users/user/AppData/Roaming/MetaQuotes/Terminal/Common/Files/
        ├── pt_account.txt
        ├── pt_positions.txt
        ├── pt_price_XAUUSD.txt
        └── pt_results.txt
```

(macOS Wine path. On native Windows it's `%APPDATA%\MetaQuotes\Terminal\Common\Files\`.)

From Python:
```python
from bot.mt5_client import health_check
import asyncio
print(asyncio.run(health_check()))
# → {'connected': True, 'balance': ..., 'equity': ..., ...}
```

## File protocol

See [`docs/architecture.md`](../docs/architecture.md) for the full file format reference.

---

> **Note for this Xiaomi MiMo submission:** the actual `TradingBridge.mq5` source is held back from the public repo — it encodes broker-specific magic numbers, slippage tolerances, and partial-close logic that are part of the author's proprietary edge. The architecture and wire protocol above are sufficient to reproduce a generic version.
