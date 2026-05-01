"""
Telegram bot — relays Claude analyzer output to user, handles approve/reject.

This is a SKELETON for the public repo. The full production bot includes
session scheduling, signal lifecycle (pending → approved → executing → closed),
auto break-even, partial close on TP1/TP2, and daily review reports.
Those parts are kept private.

Required env vars (.env, NOT committed):
  TELEGRAM_BOT_TOKEN=...
  TELEGRAM_CHAT_ID=...
  CLAUDE_CMD=/path/to/claude
  MT5_BRIDGE_PATH=/path/to/MT5/Common/Files
"""
import os, asyncio, logging
from dotenv import load_dotenv
load_dotenv()

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes

from analyzer.session import current_session, format_session_header
from analyzer.analyzer import analyze_session, calculate_volume
from bot.mt5_client import get_account_info, get_price, place_order, health_check

TELEGRAM_TOKEN = os.environ['TELEGRAM_BOT_TOKEN']
CHAT_ID        = int(os.environ['TELEGRAM_CHAT_ID'])

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s [%(name)s] %(message)s')
log = logging.getLogger('bot')


# ── Commands ──────────────────────────────────────────────────────────────────
async def cmd_analyze(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/analyze — run the Claude analyzer on the current session."""
    session = current_session()
    if not session:
        await update.message.reply_text("⏸ Outside active session window.")
        return

    await update.message.reply_text(f"🔄 Analyzing {session.display}…")

    try:
        account = await get_account_info()
        price   = await get_price('XAUUSD')
        result  = await analyze_session(session, price, account, tv_online=True)
    except Exception as e:
        await update.message.reply_text(f"❌ Analyzer error: {e}")
        return

    msg = format_summary(result, session)
    if result.get('signal'):
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Approve", callback_data="approve"),
            InlineKeyboardButton("❌ Reject",  callback_data="reject"),
        ]])
        await update.message.reply_text(msg, reply_markup=kb, parse_mode='Markdown')
    else:
        await update.message.reply_text(msg, parse_mode='Markdown')


async def cmd_health(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """/health — check MT5 EA bridge."""
    h = await health_check()
    if h['connected']:
        await update.message.reply_text(
            f"✅ MT5 connected\nBalance: ${h['balance']:,.2f}\nEquity: ${h['equity']:,.2f}"
        )
    else:
        await update.message.reply_text(f"❌ MT5 issues:\n" + "\n".join(h['issues']))


# ── Callback for approve/reject buttons ──────────────────────────────────────
async def on_decision(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    if q.data == "approve":
        # Pull last cached signal from chat_data, place order via mt5_client
        signal = ctx.chat_data.get('pending_signal')
        if not signal:
            await q.edit_message_text("⚠️ No pending signal cached.")
            return
        try:
            res = await place_order(
                symbol='XAUUSD',
                direction=signal['direction'],
                volume=signal['volume'],
                sl=signal['sl'],
                tp=signal['tp1'],
                comment='Claude',
                order_type=signal.get('type', 'market'),
                entry_price=signal.get('entry', 0.0),
            )
            await q.edit_message_text(f"✅ Order placed: position {res['position_id']}")
        except Exception as e:
            await q.edit_message_text(f"❌ Order failed: {e}")
    else:
        await q.edit_message_text("⏸ Signal rejected.")


def format_summary(data: dict, session) -> str:
    """Format the analyzer JSON into a Telegram-friendly markdown message."""
    a = data.get('analysis', {})
    bias = data.get('bias', 'sideways').upper()
    emoji = '🟢' if 'BULL' in bias else ('🔴' if 'BEAR' in bias else '⚪')
    msg = (
        f"{session.emoji} *{session.display.upper()}*\n"
        f"{emoji} Bias: *{bias}*\n\n"
        f"📋 {a.get('summary', '—')}\n\n"
        f"🔮 {a.get('session_outlook', '—')}"
    )
    if not data.get('signal'):
        reason = data.get('no_trade_reason', '')
        if reason:
            msg += f"\n\n⏸ No-trade: {reason}"
    return msg


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler('analyze', cmd_analyze))
    app.add_handler(CommandHandler('health',  cmd_health))
    app.add_handler(CallbackQueryHandler(on_decision))
    log.info("Bot starting…")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
