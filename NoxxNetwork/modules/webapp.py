"""Waifu Catcher Mini App launcher.

The real backend lives in ``NoxxNetwork/miniapp`` (started from ``__main__``).
Commands here only open the Mini App:
    /app, /shop  -> opens the app           /adminpanel -> opens the Admin tab (owner / sudo only)

Env: WEBAPP_URL (public https URL), WEBAPP_SHORT_NAME (BotFather /newapp short name, for groups),
     SHOP_IMAGE_URL (optional image). See .env.example for the rest.
"""
import os

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.ext import CallbackContext, CommandHandler

from NoxxNetwork import BOT_USERNAME, LOGGER, application
from NoxxNetwork.miniapp.deps import WEBAPP_URL, is_admin
from NoxxNetwork.miniapp.server import start_webapp  # noqa: F401  (used by __main__)

SHOP_IMAGE_URL = os.getenv("SHOP_IMAGE_URL", "https://ik.imagekit.io/klirlaxnf/52043_processed.jpg?updatedAt=1797075368953").strip()
SHORT_NAME = os.getenv("WEBAPP_SHORT_NAME", "").strip().strip("/")


def _direct_link(start: str = ""):
    uname = (BOT_USERNAME or "").lstrip("@")
    if not (uname and SHORT_NAME):
        return None
    return f"https://t.me/{uname}/{SHORT_NAME}" + (f"?startapp={start}" if start else "")


async def _open(update: Update, text: str, label: str, tab: str = "") -> None:
    msg = update.effective_message
    if not WEBAPP_URL:
        await msg.reply_text("The Mini App is not configured yet (WEBAPP_URL is missing).")
        return
    if update.effective_chat.type == "private":
        url = WEBAPP_URL + (f"/?tab={tab}" if tab else "")
        btn = InlineKeyboardButton(label, web_app=WebAppInfo(url=url))
    elif _direct_link(tab):
        btn = InlineKeyboardButton(label, url=_direct_link(tab))
    else:
        await msg.reply_text("Open me in a private chat, or set WEBAPP_SHORT_NAME to use the app inside groups.")
        return
    kb = InlineKeyboardMarkup([[btn]])
    if SHOP_IMAGE_URL and not tab == "admin":
        try:
            await msg.reply_photo(photo=SHOP_IMAGE_URL, caption=text, parse_mode="HTML", reply_markup=kb)
            return
        except Exception as exc:
            LOGGER.warning("[webapp] image failed, sending text: %s", exc)
    await msg.reply_text(text, parse_mode="HTML", reply_markup=kb)


async def app_cmd(update: Update, context: CallbackContext) -> None:
    await _open(update, "🌐 ᴛʜᴇ ᴏғғɪᴄɪᴀʟ ˹𝐖ᴀɪғᴜ 𝐂ᴀᴛᴄʜᴇʀ 𝐖ᴇʙ 𝐀ᴘᴘ˼ ɪs ɴᴏᴡ ʟɪᴠᴇ!\n ᴇxᴘʟᴏʀᴇ, ᴄᴏʟʟᴇᴄᴛ ᴀɴᴅ ᴍᴀɴᴀɢᴇ ʏᴏᴜʀ ᴡᴀɪғᴜs ᴡɪᴛʜ ᴀ sᴍᴏᴏᴛʜ ᴡᴇʙ ᴇxᴘᴇʀɪᴇɴᴄᴇ. 🍀",
                "Open Waifu Catcher")


async def adminpanel_cmd(update: Update, context: CallbackContext) -> None:
    if not update.effective_user or not is_admin(update.effective_user.id):
        return
    if update.effective_chat.type != "private":
        await update.effective_message.reply_text("Use /adminpanel in a private chat with me.")
        return
    await _open(update, "<b>Admin panel</b>\nThe admin tools now live in the Mini App.", "Open Admin Panel", "admin")


application.add_handler(CommandHandler(["app", "shop"], app_cmd, block=False))
application.add_handler(CommandHandler(["adminpanel", "adminhelp"], adminpanel_cmd, block=False))
