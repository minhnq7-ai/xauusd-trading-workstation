#!/usr/bin/env python3
"""
TradingView / Market Data MCP Server
Lấy OHLCV qua yfinance + tính indicators (EMA, RSI, MACD, ATR, BB)
Compatible: Python 3.9+

Symbols XAUUSD:
  - yfinance: "GC=F" (Gold Futures CME) hoặc "XAUUSD=X" (Spot Forex)
  - Gợi ý dùng "GC=F" vì data đầy đủ hơn
"""

import json
import sys
import traceback


# ──────────────────────────────────────────────────────────────────────────────
# Minimal MCP stdio server (Python 3.9+, không cần package mcp)
# ──────────────────────────────────────────────────────────────────────────────

class MCPServer:
    def __init__(self, name: str):
        self.name = name
        self._tools: dict = {}

    def tool(self, description: str = "", params: dict = None):
        def decorator(func):
            self._tools[func.__name__] = {
                "func": func,
                "description": description or (func.__doc__ or ""),
                "params": params or {}
            }
            return func
        return decorator

    def _send(self, obj: dict):
        print(json.dumps(obj, ensure_ascii=False), flush=True)

    def run(self):
        while True:
            try:
                line = sys.stdin.readline()
                if not line:
                    break
                msg = json.loads(line.strip())
            except (json.JSONDecodeError, EOFError):
                continue
            except Exception:
                continue

            method = msg.get("method", "")
            msg_id = msg.get("id")
            params = msg.get("params", {})

            if method == "initialize":
                self._send({
                    "jsonrpc": "2.0", "id": msg_id,
                    "result": {
                        "protocolVersion": "2024-11-05",
                        "serverInfo": {"name": self.name, "version": "1.0.0"},
                        "capabilities": {"tools": {}}
                    }
                })
            elif method == "notifications/initialized":
                pass
            elif method == "tools/list":
                tools_list = [
                    {
                        "name": name,
                        "description": t["description"],
                        "inputSchema": {
                            "type": "object",
                            "properties": t["params"],
                            "required": []
                        }
                    }
                    for name, t in self._tools.items()
                ]
                self._send({"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools_list}})
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments", {})
                if tool_name not in self._tools:
                    self._send({
                        "jsonrpc": "2.0", "id": msg_id,
                        "error": {"code": -32601, "message": f"Tool not found: {tool_name}"}
                    })
                else:
                    try:
                        result = self._tools[tool_name]["func"](**tool_args)
                        self._send({
                            "jsonrpc": "2.0", "id": msg_id,
                            "result": {
                                "content": [{"type": "text", "text": str(result)}],
                                "isError": False
                            }
                        })
                    except Exception as e:
                        self._send({
                            "jsonrpc": "2.0", "id": msg_id,
                            "result": {
                                "content": [{"type": "text", "text": f"Error: {e}\n{traceback.format_exc()}"}],
                                "isError": True
                            }
                        })
            elif msg_id is not None:
                self._send({
                    "jsonrpc": "2.0", "id": msg_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"}
                })


# ──────────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────────

# Mapping interval -> (yfinance period, yfinance interval, pandas resample rule)
# yfinance không có 4h native → resample từ 1h
INTERVAL_MAP = {
    "1m":  ("1d",   "1m",  None),
    "5m":  ("5d",   "5m",  None),
    "15m": ("5d",   "15m", None),
    "30m": ("5d",   "30m", None),
    "1h":  ("30d",  "1h",  None),
    "4h":  ("60d",  "1h",  "4h"),   # resample 1h → 4h
    "1D":  ("1y",   "1d",  None),
    "1W":  ("5y",   "1wk", None),
}

def fetch_ohlcv(symbol: str, interval: str, bars: int):
    """Lấy OHLCV từ yfinance, trả về pandas DataFrame với cột: open,high,low,close,volume"""
    import yfinance as yf
    import pandas as pd

    if interval not in INTERVAL_MAP:
        raise ValueError(f"Interval không hợp lệ: {interval}. Chọn: {list(INTERVAL_MAP.keys())}")

    period, yf_interval, resample_rule = INTERVAL_MAP[interval]

    df = yf.download(symbol, period=period, interval=yf_interval,
                     auto_adjust=True, progress=False, threads=False)

    if df.empty:
        raise RuntimeError(f"Không có data cho {symbol} interval={interval}")

    df.columns = [c[0].lower() if isinstance(c, tuple) else c.lower() for c in df.columns]

    # Resample nếu cần (4h)
    if resample_rule:
        df = df.resample(resample_rule).agg({
            "open":   "first",
            "high":   "max",
            "low":    "min",
            "close":  "last",
            "volume": "sum"
        }).dropna()

    # Lấy n bars gần nhất
    return df.tail(bars)

def calc_indicators(df):
    """Tính EMA9/21/50/200, RSI14, MACD(12,26,9), ATR14, BB(20,2)"""
    import pandas as pd

    close = df["close"]
    high  = df["high"]
    low   = df["low"]

    ema9   = close.ewm(span=9,   adjust=False).mean()
    ema21  = close.ewm(span=21,  adjust=False).mean()
    ema50  = close.ewm(span=50,  adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()

    delta = close.diff()
    gain  = delta.clip(lower=0).ewm(com=13, adjust=False).mean()
    loss  = (-delta.clip(upper=0)).ewm(com=13, adjust=False).mean()
    rsi   = 100 - (100 / (1 + gain / loss.replace(0, 1e-10)))

    ema12     = close.ewm(span=12, adjust=False).mean()
    ema26     = close.ewm(span=26, adjust=False).mean()
    macd      = ema12 - ema26
    macd_sig  = macd.ewm(span=9, adjust=False).mean()
    macd_hist = macd - macd_sig

    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low  - close.shift(1)).abs()
    ], axis=1).max(axis=1)
    atr = tr.ewm(com=13, adjust=False).mean()

    sma20    = close.rolling(20).mean()
    std20    = close.rolling(20).std()
    bb_upper = sma20 + 2 * std20
    bb_lower = sma20 - 2 * std20

    return {
        "ema9": ema9, "ema21": ema21, "ema50": ema50, "ema200": ema200,
        "rsi": rsi, "macd": macd, "macd_sig": macd_sig, "macd_hist": macd_hist,
        "atr": atr, "bb_upper": bb_upper, "bb_lower": bb_lower, "sma20": sma20
    }

def r(v, n=2):
    try:
        return round(float(v), n)
    except Exception:
        return None


# ──────────────────────────────────────────────────────────────────────────────
# Tool definitions
# ──────────────────────────────────────────────────────────────────────────────

server = MCPServer("Market Data (yfinance)")

@server.tool(
    description=(
        "Lấy dữ liệu OHLCV. "
        "Symbol XAUUSD → dùng 'GC=F' (Gold Futures) hoặc 'XAUUSD=X'. "
        "Intervals: 1m,5m,15m,30m,1h,4h,1D,1W"
    ),
    params={
        "symbol":   {"type": "string",  "description": "GC=F hoặc XAUUSD=X cho vàng"},
        "interval": {"type": "string",  "description": "1m,5m,15m,30m,1h,4h,1D,1W"},
        "bars":     {"type": "integer", "description": "Số nến muốn lấy (mặc định 100)"}
    }
)
def tv_get_ohlcv(symbol: str = "GC=F", interval: str = "1h", bars: int = 100) -> str:
    try:
        df = fetch_ohlcv(symbol, interval, bars)
        records = []
        for ts, row in df.iterrows():
            records.append({
                "time":   str(ts)[:19],
                "open":   r(row["open"]),
                "high":   r(row["high"]),
                "low":    r(row["low"]),
                "close":  r(row["close"]),
                "volume": r(row.get("volume", 0), 0)
            })
        latest = records[-1] if records else None
        return json.dumps({
            "symbol": symbol, "interval": interval,
            "bars": len(records),
            "latest": latest,
            "data": records[-50:]
        }, indent=2, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e)})


@server.tool(
    description="Lấy các chỉ báo kỹ thuật: EMA9/21/50/200, RSI14, MACD, ATR14, Bollinger Bands",
    params={
        "symbol":   {"type": "string", "description": "GC=F cho vàng XAUUSD"},
        "interval": {"type": "string", "description": "1h,4h,1D"}
    }
)
def tv_get_indicators(symbol: str = "GC=F", interval: str = "1h") -> str:
    try:
        df  = fetch_ohlcv(symbol, interval, 300)
        ind = calc_indicators(df)

        cur  = float(df["close"].iloc[-1])
        prev = float(df["close"].iloc[-2])

        rsi_v    = r(ind["rsi"].iloc[-1])
        hist_v   = r(ind["macd_hist"].iloc[-1], 4)
        ema9_v   = r(ind["ema9"].iloc[-1])
        ema21_v  = r(ind["ema21"].iloc[-1])
        ema50_v  = r(ind["ema50"].iloc[-1])
        ema200_v = r(ind["ema200"].iloc[-1])
        atr_v    = r(ind["atr"].iloc[-1])
        bb_up    = r(ind["bb_upper"].iloc[-1])
        bb_mid   = r(ind["sma20"].iloc[-1])
        bb_low   = r(ind["bb_lower"].iloc[-1])

        return json.dumps({
            "symbol": symbol, "interval": interval,
            "price": r(cur), "change": r(cur - prev),
            "EMA": {"9": ema9_v, "21": ema21_v, "50": ema50_v, "200": ema200_v},
            "RSI14": rsi_v,
            "MACD": {
                "line":      r(ind["macd"].iloc[-1],     4),
                "signal":    r(ind["macd_sig"].iloc[-1], 4),
                "histogram": hist_v,
                "bullish":   hist_v > 0 if hist_v is not None else None
            },
            "ATR14": atr_v,
            "BB": {
                "upper": bb_up, "mid": bb_mid, "lower": bb_low,
                "width": r(bb_up - bb_low) if bb_up and bb_low else None
            },
            "analysis": {
                "above_ema50":         cur > ema50_v  if ema50_v  else None,
                "above_ema200":        cur > ema200_v if ema200_v else None,
                "ema9_above_ema21":    ema9_v > ema21_v if (ema9_v and ema21_v) else None,
                "rsi_zone":   ("overbought" if rsi_v > 70 else "oversold" if rsi_v < 30 else "neutral") if rsi_v else None,
                "macd_cross": "bullish" if (hist_v and hist_v > 0) else "bearish",
                "bb_position": (
                    "above_upper" if cur > bb_up
                    else "below_lower" if cur < bb_low
                    else "inside"
                ) if (bb_up and bb_low) else None
            }
        }, indent=2, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "trace": traceback.format_exc()})


@server.tool(
    description="Tính vùng Support/Resistance từ swing highs/lows",
    params={
        "symbol":   {"type": "string",  "description": "GC=F cho vàng"},
        "interval": {"type": "string",  "description": "4h hoặc 1D"},
        "bars":     {"type": "integer", "description": "Số nến dùng để tính S/R (mặc định 200)"}
    }
)
def tv_get_support_resistance(symbol: str = "GC=F", interval: str = "4h", bars: int = 200) -> str:
    try:
        df = fetch_ohlcv(symbol, interval, bars)
        highs  = df["high"].values
        lows   = df["low"].values
        cur    = float(df["close"].iloc[-1])

        window = 5
        swing_highs, swing_lows = [], []
        for i in range(window, len(highs) - window):
            if highs[i] == max(highs[i-window:i+window+1]):
                swing_highs.append(round(float(highs[i]), 2))
            if lows[i] == min(lows[i-window:i+window+1]):
                swing_lows.append(round(float(lows[i]), 2))

        def cluster(levels, pct=0.003):
            if not levels: return []
            lvls = sorted(set(levels))
            out, grp = [], [lvls[0]]
            for l in lvls[1:]:
                if (l - grp[0]) / grp[0] < pct:
                    grp.append(l)
                else:
                    out.append(round(sum(grp)/len(grp), 2))
                    grp = [l]
            out.append(round(sum(grp)/len(grp), 2))
            return out

        resistances = sorted([l for l in cluster(swing_highs) if l > cur])[:5]
        supports    = sorted([l for l in cluster(swing_lows)  if l < cur], reverse=True)[:5]

        nr = resistances[0] if resistances else None
        ns = supports[0]    if supports    else None
        rr = round((nr - cur) / (cur - ns), 2) if (nr and ns and cur != ns) else None

        # Asian range (last 16 bars on 1h ≈ 16h, or last 4 on 4h ≈ Asian session)
        recent = min(16, len(highs))
        recent_high = round(float(max(highs[-recent:])), 2)
        recent_low  = round(float(min(lows[-recent:])),  2)

        return json.dumps({
            "symbol": symbol, "interval": interval,
            "price": round(cur, 2),
            "resistance": resistances,
            "support":    supports,
            "nearest_resistance": nr,
            "nearest_support":    ns,
            "rr_to_nearest": rr,
            "recent_range": {
                "high":   recent_high,
                "low":    recent_low,
                "range":  round((recent_high - recent_low) * 10, 1),
                "mid":    round((recent_high + recent_low) / 2, 2)
            }
        }, indent=2, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e)})


@server.tool(
    description="Phân tích đa khung XAUUSD (H1 + H4 + D1): bias, indicators, S/R tổng hợp trong 1 lần gọi",
    params={
        "symbol": {"type": "string", "description": "GC=F cho vàng (mặc định)"}
    }
)
def tv_multi_timeframe_analysis(symbol: str = "GC=F") -> str:
    try:
        import pandas as pd

        result = {"symbol": symbol, "timeframes": {}}

        for tf in ["1h", "4h", "1D"]:
            try:
                df  = fetch_ohlcv(symbol, tf, 250)
                ind = calc_indicators(df)
                cur = float(df["close"].iloc[-1])

                rsi_v  = r(ind["rsi"].iloc[-1])
                hist_v = r(ind["macd_hist"].iloc[-1], 4)

                bull_signals = sum([
                    cur > float(ind["ema50"].iloc[-1]),
                    cur > float(ind["ema200"].iloc[-1]),
                    float(ind["ema9"].iloc[-1]) > float(ind["ema21"].iloc[-1]),
                    (rsi_v or 0) > 50,
                    (hist_v or 0) > 0
                ])
                bias = "BULLISH" if bull_signals >= 4 else ("BEARISH" if bull_signals <= 1 else "NEUTRAL")

                result["timeframes"][tf] = {
                    "price":    r(cur),
                    "EMA50":    r(ind["ema50"].iloc[-1]),
                    "EMA200":   r(ind["ema200"].iloc[-1]),
                    "RSI14":    rsi_v,
                    "MACD_hist": hist_v,
                    "ATR14":    r(ind["atr"].iloc[-1]),
                    "bias":     bias,
                    "bull_signals": f"{bull_signals}/5"
                }
            except Exception as e2:
                result["timeframes"][tf] = {"error": str(e2)}

        biases     = [v.get("bias", "") for v in result["timeframes"].values() if "bias" in v]
        bull_count = biases.count("BULLISH")
        bear_count = biases.count("BEARISH")
        result["overall_bias"] = (
            "BULLISH" if bull_count >= 2 else
            "BEARISH" if bear_count >= 2 else
            "NEUTRAL/MIXED"
        )

        return json.dumps(result, indent=2, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": str(e), "trace": traceback.format_exc()})


if __name__ == "__main__":
    sys.stderr.write("[Market Data MCP] Starting... (yfinance backend)\n")
    server.run()
