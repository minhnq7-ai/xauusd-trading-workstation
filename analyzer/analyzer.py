"""
Claude CLI analyzer — XAUUSD session analysis.
Uses Claude Code CLI (Pro subscription), not the Anthropic API.

NOTE: The full SYSTEM_PROMPT (analyst role, bias criteria, volume rules,
TP rules) is REDACTED in this public repo as it encodes the author's
proprietary trading methodology. The skeleton below shows the integration
shape; replace [REDACTED] blocks with your own rulebook.
"""
import os, json, asyncio
from typing import Optional
from dotenv import load_dotenv
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), '../.env'))

from .session import Session

CLAUDE_CMD = os.getenv('CLAUDE_CMD', 'claude')


# ── Key levels loader ────────────────────────────────────────────────────────
def _load_key_levels(rules_path: str = '~/tradingview-mcp-jackson/rules.json') -> str:
    """Pull S/R + Fibonacci levels from the TradingView rules.json."""
    rules_path = os.path.expanduser(rules_path)
    try:
        with open(rules_path) as f:
            rules = json.load(f)
        levels = rules.get('key_levels', {})
        fib    = rules.get('fibonacci', {})
        lines  = []
        if isinstance(levels, dict):
            for k, v in levels.items():
                lines.append(f"  {k}: {v}")
        if isinstance(fib, dict):
            lines.append('  Fibonacci:')
            for k, v in fib.items():
                if isinstance(v, dict):
                    for kk, vv in v.items():
                        lines.append(f"    {kk}: {vv}")
        return '\n'.join(lines) if lines else '  (no data)'
    except Exception:
        return '  (rules.json unreadable)'


# ── Volume sizing helpers (math is generic; thresholds REDACTED) ─────────────
def calculate_volume(balance: float, sl_pts: float, tp_count: int = 2,
                     risk_pct: float = 0.10) -> float:
    """
    XAUUSD convention: 0.01 lot × 1 pt = $1.
    Volume must be a multiple of (0.01 × tp_count) so each partial close >= 0.01 lot.
    Round DOWN to never exceed risk_pct.
    """
    import math
    if sl_pts <= 0:
        return round(0.01 * tp_count, 2)
    unit     = 0.01 * tp_count
    max_risk = balance * risk_pct
    raw_max  = max_risk / (sl_pts * 100)
    vol      = math.floor(raw_max / unit) * unit
    vol      = max(vol, unit)
    return round(min(vol, 5.0), 2)


# ── System prompt (REDACTED) ─────────────────────────────────────────────────
SYSTEM_PROMPT = """[JSON API MODE]
You are a Trading Analyst JSON API. This is NOT a conversation.

OUTPUT RULE (absolute priority):
- Your response MUST be ONLY a valid JSON object. Nothing else.
- First character: { — Last character: }
- Do NOT greet. If a tool fails, note it inside JSON (analysis.summary).

# [REDACTED — proprietary trading rules]
# The full prompt defines:
#   - Analyst role (style, bias methodology, indicator stack)
#   - Required analysis steps (bias, S/R, structure, Fibonacci, outlook)
#   - Volume rule (max risk %, lot/pip math)
#   - TP rules (range thresholds, TP1/TP2/TP3 placement logic)
# Replace this block with your own rulebook before running.

OUTPUT JSON FORMAT:
{
  "session": "...",
  "timestamp": "HH:MM DD/MM/YYYY",
  "bias": "bullish|bearish|sideways",
  "bias_strength": "strong|moderate|weak",
  "analysis": {
    "summary": "2-3 sentence summary",
    "structure": "price structure description",
    "key_levels": {"resistance": [], "support": []},
    "ema_status": "...",
    "momentum": "...",
    "session_outlook": "..."
  },
  "signal": null,
  "no_trade_reason": "reason if no signal"
}

If signal exists, replace null with: type, direction, entry, sl, tp1, tp2, tp3, confidence, reasoning.
"""


# ── Main analysis function ───────────────────────────────────────────────────
async def analyze_session(session: Session, price_data: dict, account: dict,
                          tv_online: bool = True) -> dict:
    """
    Spawn Claude CLI with structured prompt; return parsed JSON.
    `tv_online`: caller checks CDP status first; passed in to make prompt explicit.
    """
    balance  = account.get('balance', 500)
    bid      = price_data.get('bid', 0)
    ask      = price_data.get('ask', 0)
    spread   = price_data.get('spread', 0)
    key_lvls = _load_key_levels()

    from .session import now_vn
    now_str = now_vn().strftime('%H:%M %d/%m/%Y')

    if tv_online:
        step1 = """**STEP 1 — Pull data from TradingView (via MCP tools):**
- `chart_get_state` → symbol, timeframe, list of visible indicators
- `data_get_study_values` → current values of ALL indicators
- `data_get_ohlcv` with summary=true → OHLCV summary of current TF"""
    else:
        step1 = """**STEP 1 — TradingView CDP OFFLINE:**
TradingView MCP tools unavailable. Skip this step.
Use `tv_get_indicators` and `tv_get_ohlcv` from market-data MCP (symbol="GC=F") instead.
Note "TV CDP offline — using market-data MCP" in analysis.summary."""

    full_prompt = f"""# {session.display} session — XAUUSD at {now_str} VN

{step1}

**STEP 2 — Combine with MT5 real-time data:**
- MT5 price: Bid={bid:.2f} | Ask={ask:.2f} | Spread={spread:.2f} pts
- Time: {now_str} VN | Session: {session.display} ({session.open.strftime('%H:%M')}–{session.close.strftime('%H:%M')})

**STEP 3 — Account context:**
Balance=${balance:,.2f} | Max risk 10% = ${balance * 0.10:,.2f}

Known key levels:
{key_lvls}

**STEP 4 — Analyze and emit JSON:**
Using all data from steps 1-3:
- Determine HTF bias (H4/H1) and LTF entry trigger (M15/M5)
- Find a setup if present (market or limit order)
- Size volume per balance and chosen SL

Output ENTIRELY as valid JSON per the format defined in system prompt. NO text outside JSON."""

    _append = (
        '\n\nFINAL REMINDER: You are in [JSON API MODE]. '
        'Response MUST be ONLY a valid JSON object. Start with { end with }.'
    )
    proc = await asyncio.create_subprocess_exec(
        CLAUDE_CMD, '--print', '--model', 'claude-sonnet-4-6',
        '--dangerously-skip-permissions',
        '--system-prompt', SYSTEM_PROMPT,
        '--append-system-prompt', _append,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await asyncio.wait_for(
        proc.communicate(input=full_prompt.encode()),
        timeout=300
    )
    raw = stdout.decode(errors='ignore').strip()
    if not raw:
        err = stderr.decode(errors='ignore')[:300]
        raise RuntimeError(f'Claude CLI returned empty: {err}')

    # Parse JSON — primary path + fallback for code-fence wrapper
    import re

    def _parse_json(text: str) -> Optional[dict]:
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        m = re.search(r'\{[\s\S]*\}', text)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        return None

    result = _parse_json(raw)
    if result is None:
        result = {
            'session': session.name,
            'bias': 'sideways',
            'analysis': {'summary': f'[JSON parse failed] Raw: {raw[:300]}'},
            'signal': None,
            'no_trade_reason': 'JSON parse failed'
        }

    result['_raw'] = raw
    return result
