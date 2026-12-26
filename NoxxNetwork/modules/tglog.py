"""Trade / Gift / Give ke logs ek alag group mein. Env: LOGGER_INFO_CHAT_ID (group ki ID, -100...)."""
import os
from html import escape

from NoxxNetwork import LOGGER

LOG_CHAT = os.getenv("LOGGER_INFO_CHAT_ID", "-1004454997629").strip()


def who(uid, name=None, username=None) -> str:
    text = f'<a href="tg://user?id={uid}">{escape(str(name or "User"))}</a> (<code>{uid}</code>)'
    return text + (f" @{escape(username)}" if username else "")


def char(c) -> str:
    return (f"<b>{escape(str(c.get('name', 'Unknown')))}</b> (ID <code>{escape(str(c.get('id')))}</code>)\n"
            f"{escape(str(c.get('anime', 'Unknown')))} | {escape(str(c.get('rarity', 'Unknown')))}")


async def send_log(bot, text: str) -> None:
    """Log fail ho to trade/gift par asar nahi padna chahiye."""
    if not LOG_CHAT:
        return
    try:
        await bot.send_message(chat_id=int(LOG_CHAT), text=text, parse_mode="HTML")
    except Exception as exc:
        LOGGER.warning("[tglog] send failed: %s", exc)
