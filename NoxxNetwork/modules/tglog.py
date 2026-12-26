"""Trade / Gift / Give / Market ke logs aur daily summary, ek alag group mein. Env: LOGGER_INFO_CHAT_ID (group ki ID, -100...)."""
import asyncio
import os
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from html import escape

from NoxxNetwork import LOGGER, db, user_collection

events_col = db["transfer_logs"]            # summary isi se banti hai
sent_col = db["transfer_summary_sent"]      # ek din ki summary ek hi baar
IST = timezone(timedelta(hours=5, minutes=30))
REPEAT_LIMIT = 3                            # ek hi user -> ek hi user itni baar = flag

LOG_CHAT = os.getenv("LOGGER_INFO_CHAT_ID", "-1004454997629").strip()


def who(uid, name=None, username=None) -> str:
    text = f'<a href="tg://user?id={uid}">{escape(str(name or "User"))}</a> (<code>{uid}</code>)'
    return text + (f" @{escape(username)}" if username else "")


def char(c) -> str:
    return (f"<b>{escape(str(c.get('name', 'Unknown')))}</b> (ID <code>{escape(str(c.get('id')))}</code>)\n"
            f"{escape(str(c.get('anime', 'Unknown')))} | {escape(str(c.get('rarity', 'Unknown')))}")


async def send_log(bot, text: str) -> bool:
    """Log fail ho to trade/gift par asar nahi padna chahiye."""
    if not LOG_CHAT:
        return False
    try:
        await bot.send_message(chat_id=int(LOG_CHAT), text=text, parse_mode="HTML")
        return True
    except Exception as exc:
        LOGGER.warning("[tglog] send failed: %s", exc)
        return False


async def log_event(bot, kind: str, from_id: int, to_id: int, text: str, amount: int = 0) -> None:
    try:
        await events_col.insert_one({"kind": kind, "from": from_id, "to": to_id,
                                     "amount": amount, "ts": int(time.time())})
    except Exception as exc:
        LOGGER.warning("[tglog] save failed: %s", exc)
    await send_log(bot, text)


async def log_sale(bot, buyer_id, seller_id, char_name, char_id, price, tax, txn, source) -> None:
    try:
        names = {d["id"]: d async for d in user_collection.find(
            {"id": {"$in": [buyer_id, seller_id]}}, {"id": 1, "first_name": 1, "username": 1})}
    except Exception:
        names = {}
    s, b = names.get(seller_id, {}), names.get(buyer_id, {})
    await log_event(bot, "MARKET", seller_id, buyer_id, (
        f"🛒 <b>MARKET SALE</b> ({source})\n\n"
        f"Seller: {who(seller_id, s.get('first_name'), s.get('username'))}\n"
        f"Buyer: {who(buyer_id, b.get('first_name'), b.get('username'))}\n\n"
        f"<b>{escape(str(char_name))}</b> (ID <code>{escape(str(char_id))}</code>)\n"
        f"Price: {price:,} | Tax: {tax:,}\nTxn: <code>{txn}</code>"), amount=price)


async def summary_text(day) -> str:
    """day = IST date."""
    start = int(datetime(day.year, day.month, day.day, tzinfo=IST).timestamp())
    rows = await events_col.find({"ts": {"$gte": start, "$lt": start + 86400}}).to_list(length=None)
    kinds = Counter(r["kind"] for r in rows)
    volume = sum(r.get("amount", 0) for r in rows if r["kind"] == "MARKET")
    pairs = Counter((r["from"], r["to"]) for r in rows if r["kind"] != "GIVE")
    text = (f"📊 <b>SUMMARY {day:%d-%m-%Y}</b>\n\n"
            f"🤝 Trade: {kinds['TRADE']}\n🎁 Gift: {kinds['GIFT']}\n👑 Give: {kinds['GIVE']}\n"
            f"🛒 Market sales: {kinds['MARKET']} ({volume:,} Edollers)")
    flagged = [(p, n) for p, n in pairs.most_common(10) if n >= REPEAT_LIMIT]
    if flagged:
        text += "\n\n⚠️ <b>Baar-baar same jodi (alt check karo)</b>\n" + "\n".join(
            f"<code>{a}</code> → <code>{b}</code>: {n} baar" for (a, b), n in flagged)
    return text


async def send_due_summary(bot, now=None) -> bool:
    """Kal ki summary, agar abhi tak nahi gayi."""
    day = (now or datetime.now(IST)).date() - timedelta(days=1)
    try:
        await sent_col.insert_one({"_id": day.isoformat()})
    except Exception:                       # pehle hi ja chuki
        return False
    if await send_log(bot, await summary_text(day)):
        return True
    await sent_col.delete_one({"_id": day.isoformat()})     # agle round mein phir try
    return False


async def daily_summary_loop(bot) -> None:
    """Raat 12 baje (IST) ke kuch minute andar; bot band tha to start hote hi."""
    while LOG_CHAT:
        try:
            await send_due_summary(bot)
        except Exception as exc:
            LOGGER.warning("[tglog] summary failed: %s", exc)
        await asyncio.sleep(300)


async def summary_cmd(update, context) -> None:
    """/summary: aaj ab tak ka hisaab (owner / sudo)."""
    from NoxxNetwork import OWNER_ID, sudo_users
    uid = update.effective_user.id
    if uid != OWNER_ID and str(uid) not in sudo_users:
        return
    await update.effective_message.reply_text(await summary_text(datetime.now(IST).date()), parse_mode="HTML")
