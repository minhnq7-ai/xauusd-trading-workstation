"""
MT5 File Bridge Client
Giao tiếp với TradingBridge EA qua file trong thư mục Common/Files của MT5
"""
import os, asyncio, time
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '../.env'))

# ── Bridge path (MT5 Common/Files qua Wine) ───────────────────────────────────
_DEFAULT_BRIDGE = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5"
    "/drive_c/users/user/AppData/Roaming/MetaQuotes/Terminal/Common/Files"
)
BRIDGE_PATH = Path(os.getenv('MT5_BRIDGE_PATH') or _DEFAULT_BRIDGE)

SIGNAL_FILE    = BRIDGE_PATH / 'pt_signals.txt'
RESULT_FILE    = BRIDGE_PATH / 'pt_results.txt'
POSITIONS_FILE = BRIDGE_PATH / 'pt_positions.txt'
ACCOUNT_FILE   = BRIDGE_PATH / 'pt_account.txt'
ORDERS_FILE    = BRIDGE_PATH / 'pt_orders.txt'
PRICE_PREFIX   = 'pt_price_'

RESULT_TIMEOUT = 10.0   # giây chờ EA xử lý

# ── Helpers ───────────────────────────────────────────────────────────────────
def _sig_id() -> str:
    return f"sig_{int(time.time() * 1000)}"


def _write_signal(line: str):
    BRIDGE_PATH.mkdir(parents=True, exist_ok=True)
    with open(SIGNAL_FILE, 'a', encoding='utf-8') as f:
        f.write(line + '\n')


async def _wait_result(sig_id: str, timeout: float = RESULT_TIMEOUT) -> dict:
    """Poll result file cho đến khi thấy sig_id hoặc timeout."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        await asyncio.sleep(0.3)
        if not RESULT_FILE.exists():
            continue
        with open(RESULT_FILE, 'r', encoding='utf-8') as f:
            lines = f.readlines()
        for line in lines:
            parts = line.strip().split('|')
            if len(parts) >= 3 and parts[0] == sig_id:
                if parts[1] == 'ok':
                    return {'position_id': parts[2], 'message': parts[3] if len(parts) > 3 else ''}
                else:
                    raise RuntimeError(parts[3] if len(parts) > 3 else 'EA error')
    raise TimeoutError(
        f'EA không phản hồi trong {timeout}s. '
        'Kiểm tra TradingBridge EA đã chạy chưa.'
    )


def _check_bridge():
    if not RESULT_FILE.exists():
        # Check nếu file bridge directory tồn tại nhưng EA chưa tạo file
        if not BRIDGE_PATH.exists():
            raise RuntimeError(
                'Bridge path không tồn tại. MT5 chưa mở hoặc EA chưa chạy.'
            )
    # Kiểm tra EA health: init result phải có trong file
    if RESULT_FILE.exists():
        with open(RESULT_FILE, 'r') as f:
            content = f.read()
        if 'init|ok' not in content and 'started' not in content:
            pass  # Không block, EA có thể chưa write init


# ── API ───────────────────────────────────────────────────────────────────────
async def get_account_info() -> dict:
    if not ACCOUNT_FILE.exists():
        raise RuntimeError('EA chưa ghi account info. Kiểm tra TradingBridge EA đang chạy.')
    with open(ACCOUNT_FILE, 'r', encoding='utf-8') as f:
        line = f.readline().strip()
    parts = line.split('|')
    if len(parts) < 5:
        raise RuntimeError(f'Account file format lỗi: {line}')
    return {
        'balance':     float(parts[0]),
        'equity':      float(parts[1]),
        'free_margin': float(parts[2]),
        'leverage':    int(parts[3]),
        'currency':    parts[4],
    }


async def get_price(symbol: str = 'XAUUSD') -> dict:
    price_file = BRIDGE_PATH / f'{PRICE_PREFIX}{symbol}.txt'
    if not price_file.exists():
        raise RuntimeError(f'Chưa có giá {symbol}. Kiểm tra symbol đang hiện trên chart MT5.')
    with open(price_file, 'r', encoding='utf-8') as f:
        line = f.readline().strip()
    parts = line.split('|')
    if len(parts) < 3:
        raise RuntimeError(f'Price file format lỗi: {line}')
    return {
        'symbol': symbol,
        'bid':    float(parts[0]),
        'ask':    float(parts[1]),
        'spread': round(float(parts[2]), 2),
    }


async def get_positions() -> list:
    if not POSITIONS_FILE.exists():
        return []
    positions = []
    with open(POSITIONS_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split('|')
            if len(parts) < 9:
                continue
            sl_val = float(parts[6])
            tp_val = float(parts[7])
            positions.append({
                'id':            parts[0],
                'symbol':        parts[1],
                'type':          parts[2],       # BUY / SELL
                'volume':        float(parts[3]),
                'open_price':    float(parts[4]),
                'current_price': float(parts[5]),
                'sl':            sl_val if sl_val > 0 else None,
                'tp':            tp_val if tp_val > 0 else None,
                'profit':        float(parts[8]),
                'comment':       parts[9] if len(parts) > 9 else '',
            })
    return positions


async def get_orders() -> list:
    """Lấy danh sách pending orders từ file pt_orders.txt (EA ghi mỗi tick)."""
    if not ORDERS_FILE.exists():
        return []
    orders = []
    with open(ORDERS_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = line.split('|')
            if len(parts) < 7:
                continue
            # Format: ticket|symbol|type|volume|price|sl|tp|comment
            sl_val = float(parts[5])
            tp_val = float(parts[6])
            type_str = parts[2]  # e.g. ORDER_TYPE_BUY_LIMIT
            # Simplify type name
            direction = 'BUY' if 'BUY' in type_str else 'SELL'
            order_type = 'LIMIT' if 'LIMIT' in type_str else 'STOP'
            orders.append({
                'ticket':    parts[0],
                'symbol':    parts[1],
                'type':      type_str,
                'direction': direction,
                'order_type': order_type,
                'volume':    float(parts[3]),
                'price':     float(parts[4]),
                'sl':        sl_val if sl_val > 0 else None,
                'tp':        tp_val if tp_val > 0 else None,
                'comment':   parts[7] if len(parts) > 7 else '',
            })
    return orders


HISTORY_FILE = BRIDGE_PATH / 'pt_history.txt'

async def get_closed_trades(days: int = 7):
    """Gửi lệnh history → EA ghi pt_history.txt → parse kết quả."""
    sig_id = _sig_id()
    _write_signal(f"{sig_id}|history|{days}")
    await _wait_result(sig_id)

    trades = []
    if not HISTORY_FILE.exists():
        return trades
    with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
        for line in f:
            parts = line.strip().split('|')
            if len(parts) < 10:
                continue
            # Format: ticket|symbol|type|entry|volume|price|profit|commission|swap|time|comment
            profit = float(parts[6])
            commission = float(parts[7])
            swap = float(parts[8])
            trades.append({
                'ticket':     parts[0],
                'symbol':     parts[1],
                'type':       parts[2],        # BUY/SELL
                'entry_type': parts[3],        # IN/OUT/INOUT
                'volume':     float(parts[4]),
                'price':      float(parts[5]),
                'profit':     profit,
                'commission': commission,
                'swap':       swap,
                'net_pnl':    round(profit + commission + swap, 2),
                'time':       parts[9],
                'comment':    parts[10] if len(parts) > 10 else '',
            })
    return trades

async def place_order(symbol: str, direction: str, volume: float,
                      sl: float, tp: float, comment: str = 'Claude',
                      order_type: str = 'market', entry_price: float = 0.0) -> dict:
    sig_id = _sig_id()
    d = direction.lower()  # EA expects lowercase 'buy'/'sell'
    if order_type == 'limit' and entry_price > 0:
        # format: sig_id|limit|symbol|direction|volume|entry_price|sl|tp|comment
        sig_line = f"{sig_id}|limit|{symbol}|{d}|{volume:.2f}|{entry_price:.2f}|{sl:.2f}|{tp:.2f}|{comment}"
    else:
        sig_line = f"{sig_id}|open|{symbol}|{d}|{volume:.2f}|{sl:.2f}|{tp:.2f}|{comment}"
    import logging
    logging.getLogger('mt5_client').info(f"place_order signal: {sig_line}")
    _write_signal(sig_line)
    result = await _wait_result(sig_id)
    return {
        'position_id': result['position_id'],
        'direction':   direction,
        'symbol':      symbol,
        'volume':      volume,
        'sl':          sl,
        'tp':          tp,
        'order_type':  order_type,
        'entry_price': entry_price,
    }


async def cancel_order(ticket: str) -> dict:
    """Huỷ pending limit order chưa fill. EA dùng OrderDelete."""
    sig_id = _sig_id()
    _write_signal(f"{sig_id}|cancel_order|{ticket}")
    await _wait_result(sig_id)
    return {'ticket': ticket, 'cancelled': True}


async def close_position(position_id: str) -> dict:
    sig_id = _sig_id()
    _write_signal(f"{sig_id}|close|{position_id}")
    await _wait_result(sig_id)
    return {'position_id': position_id, 'closed': True, 'result': 'ok'}


async def close_partial(position_id: str, volume: float) -> dict:
    sig_id = _sig_id()
    _write_signal(f"{sig_id}|close_partial|{position_id}|{volume:.2f}")
    await _wait_result(sig_id)
    return {'position_id': position_id, 'volume_closed': volume}


async def modify_position(position_id: str, sl: float = None, tp: float = None) -> dict:
    # Lấy giá trị hiện tại nếu không truyền vào
    if sl is None or tp is None:
        positions = await get_positions()
        pos = next((p for p in positions if p['id'] == position_id), None)
        if pos:
            sl = sl if sl is not None else (pos['sl'] or 0.0)
            tp = tp if tp is not None else (pos['tp'] or 0.0)
    sig_id = _sig_id()
    _write_signal(f"{sig_id}|modify|{position_id}|{sl:.2f}|{tp:.2f}")
    await _wait_result(sig_id)
    return {'position_id': position_id, 'sl': sl, 'tp': tp}


async def move_to_breakeven(position_id: str, open_price: float, direction: str,
                             buffer_pts: float = 2.0) -> dict:
    new_sl = open_price + buffer_pts if direction == 'buy' else open_price - buffer_pts
    # Giữ TP cũ
    positions = await get_positions()
    pos = next((p for p in positions if p['id'] == position_id), None)
    tp = pos['tp'] if pos and pos['tp'] else 0.0
    await modify_position(position_id, sl=new_sl, tp=tp)
    return {'position_id': position_id, 'new_sl': new_sl, 'breakeven': True}


async def health_check() -> dict:
    """Kiểm tra EA đang chạy hay không."""
    issues = []
    if not BRIDGE_PATH.exists():
        issues.append('Bridge directory không tồn tại')
    if not ACCOUNT_FILE.exists():
        issues.append('pt_account.txt chưa có (EA chưa chạy?)')
    if not POSITIONS_FILE.exists():
        issues.append('pt_positions.txt chưa có')

    if issues:
        return {'connected': False, 'issues': issues}

    info = await get_account_info()
    return {
        'connected': True,
        'balance':   info['balance'],
        'equity':    info['equity'],
        'currency':  info['currency'],
        'leverage':  info['leverage'],
    }
