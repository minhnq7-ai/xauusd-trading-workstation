#!/usr/bin/env python3
"""
MT5 MCP Server — File Bridge
Giao tiếp với MT5 EA (TradingBridge.mq5 v2.00) qua shared files
Compatible: Python 3.9+

Flow:
  Claude → mt5_mcp_server.py → cmd_*.json → MT5 EA → rsp_*.json → Python → Claude
"""

import json
import os
import sys
import time
import uuid
import traceback
from pathlib import Path

# ─── MT5 Common Files directory (Mac + Wine) ───────────────────────────────
MT5_COMMON_FILES = Path.home() / (
    "Library/Application Support/net.metaquotes.wine.metatrader5"
    "/drive_c/users/user/AppData/Roaming/MetaQuotes/Terminal/Common/Files"
)

def get_files_dir() -> Path:
    if MT5_COMMON_FILES.exists():
        return MT5_COMMON_FILES
    raise RuntimeError(
        f"MT5 Files directory not found: {MT5_COMMON_FILES}\n"
        "Please make sure MetaTrader 5 is running and TradingBridge EA is active."
    )

def send_command(command: dict, timeout: float = 5.0) -> dict:
    """Write command file, wait for response file from MT5 EA"""
    try:
        files_dir = get_files_dir()
        cmd_id = str(uuid.uuid4())[:8]
        cmd_file = files_dir / f"cmd_{cmd_id}.json"
        rsp_file = files_dir / f"rsp_{cmd_id}.json"

        cmd_file.write_text(json.dumps(command), encoding="utf-8")

        deadline = time.time() + timeout
        while time.time() < deadline:
            if rsp_file.exists():
                try:
                    data = json.loads(rsp_file.read_text(encoding="utf-8"))
                except Exception:
                    data = {"error": "Invalid JSON in response file"}
                rsp_file.unlink(missing_ok=True)
                cmd_file.unlink(missing_ok=True)
                return data
            time.sleep(0.15)

        cmd_file.unlink(missing_ok=True)
        return {
            "error": "TIMEOUT — MT5 EA không phản hồi sau 5 giây. "
                     "Hãy kiểm tra: 1) MT5 đang chạy, 2) EA TradingBridge đang active trên chart."
        }
    except Exception as e:
        return {"error": str(e)}


# ──────────────────────────────────────────────────────────────────────────────
# Minimal MCP stdio server (Python 3.9 compatible — không cần package mcp)
# ──────────────────────────────────────────────────────────────────────────────

class MCPServer:
    def __init__(self, name: str):
        self.name = name
        self._tools: dict = {}

    def tool(self, description: str = "", params: dict = None):
        """Decorator để đăng ký tool"""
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
                pass  # no response

            elif method == "tools/list":
                tools_list = []
                for name, tool in self._tools.items():
                    tools_list.append({
                        "name": name,
                        "description": tool["description"],
                        "inputSchema": {
                            "type": "object",
                            "properties": tool["params"],
                            "required": []
                        }
                    })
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
# Tool definitions
# ──────────────────────────────────────────────────────────────────────────────

server = MCPServer("MT5 Bridge")

@server.tool(
    description="Lấy thông tin tài khoản MT5: balance, equity, margin, profit, leverage",
)
def mt5_get_account_info() -> str:
    result = send_command({"action": "get_account_info"})
    return json.dumps(result, indent=2, ensure_ascii=False)

@server.tool(
    description="Lấy danh sách lệnh đang mở trên MT5 (positions)",
)
def mt5_get_positions() -> str:
    result = send_command({"action": "get_positions"})
    return json.dumps(result, indent=2, ensure_ascii=False)

@server.tool(
    description="Lấy giá bid/ask realtime từ MT5",
    params={
        "symbol": {"type": "string", "description": "Ví dụ: XAUUSD, EURUSD"}
    }
)
def mt5_get_quote(symbol: str = "XAUUSD") -> str:
    result = send_command({"action": "get_quote", "symbol": symbol})
    return json.dumps(result, indent=2, ensure_ascii=False)

@server.tool(
    description="Lấy dữ liệu OHLCV lịch sử từ MT5",
    params={
        "symbol":    {"type": "string", "description": "Ví dụ: XAUUSD"},
        "timeframe": {"type": "string", "description": "M1,M5,M15,M30,H1,H4,D1,W1"},
        "count":     {"type": "integer", "description": "Số nến (mặc định 100)"}
    }
)
def mt5_get_history(symbol: str = "XAUUSD", timeframe: str = "H1", count: int = 100) -> str:
    result = send_command({"action": "get_history", "symbol": symbol, "timeframe": timeframe, "count": count})
    return json.dumps(result, indent=2, ensure_ascii=False)

@server.tool(
    description="Lấy danh sách pending orders trên MT5",
)
def mt5_get_orders() -> str:
    result = send_command({"action": "get_orders"})
    return json.dumps(result, indent=2, ensure_ascii=False)

@server.tool(
    description="Lấy lịch sử giao dịch đã đóng từ MT5",
    params={
        "days": {"type": "integer", "description": "Số ngày lùi lại (mặc định 7)"}
    }
)
def mt5_get_closed_trades(days: int = 7) -> str:
    result = send_command({"action": "get_closed_trades", "days": days})
    return json.dumps(result, indent=2, ensure_ascii=False)

@server.tool(
    description="Kiểm tra kết nối MT5 Bridge có hoạt động không",
)
def mt5_ping() -> str:
    result = send_command({"action": "ping"}, timeout=3.0)
    if "error" in result:
        return json.dumps({"status": "DISCONNECTED", "detail": result["error"]})
    return json.dumps({"status": "CONNECTED", "detail": result})


if __name__ == "__main__":
    import sys
    sys.stderr.write(f"[MT5 MCP] Starting. Files dir: {MT5_COMMON_FILES}\n")
    server.run()
