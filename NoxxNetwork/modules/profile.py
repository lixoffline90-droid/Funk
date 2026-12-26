import re
from html import escape
from types import SimpleNamespace

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CommandHandler, CallbackContext

from NoxxNetwork import (
    application,
    user_collection,
    collection,
    db,
    PHOTO_URL,
    group_user_totals_collection,
)

banned_users_col = db['banned_users']
coins_collection = db['user_coins']


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _fmt(number: int) -> str:
    return f"{int(number):,}"


def _progress_bar(percent: float, length: int = 20) -> str:
    """Return a unicode progress bar like: ██████░░░░░░░░░░░░░░ 30%"""
    filled = int(round(length * percent / 100))
    filled = max(0, min(length, filled))
    bar = "█" * filled + "░" * (length - filled)
    return bar


async def _get_ban_status(user_id: int) -> str:
    doc = await banned_users_col.find_one({'user_id': user_id})
    if doc:
        return "🚫 Banned"
    return "✅ Not Banned"


async def _get_coins(user_id: int) -> int:
    doc = await coins_collection.find_one({'user_id': user_id})
    return int(doc.get('coins', 0)) if doc else 0


async def _find_known(query: dict):
    """Bot API username se user nahi dhundta, isliye apne database mein dekhte hain."""
    q = dict(query)
    by_uid = {('user_id' if k == 'id' else k): v for k, v in q.items()}
    for col, flt, key in ((user_collection, q, 'id'), (group_user_totals_collection, by_uid, 'user_id'),
                          (db['webapp_users'], by_uid, 'user_id')):
        d = await col.find_one(flt)
        if d:
            return SimpleNamespace(id=d[key], first_name=d.get('first_name') or d.get('name') or 'User',
                                   username=d.get('username'))
    return None


# ---------------------------------------------------------------------------
# /profile [user_id | @username | mention]  —  shows your profile or someone else's
# ---------------------------------------------------------------------------
async def profile(update: Update, context: CallbackContext) -> None:
    message = update.effective_message

    # ─── Determine target user ─────────────────────────────────────
    # Order: mention / @username / ID, phir reply, phir khud
    target = None
    mention = next((e for e in (message.entities or []) if e.type == "text_mention" and e.user), None)

    if mention:                                   # bina username wale ka mention
        target = mention.user
    elif context.args:
        arg = context.args[0].strip()
        if arg.lstrip("-").isdigit():
            try:
                target = (await context.bot.get_chat_member(update.effective_chat.id, int(arg))).user
            except Exception:
                target = await _find_known({'id': int(arg)}) or SimpleNamespace(
                    id=int(arg), first_name=f"User {arg}", username=None)
        else:
            name = arg.lstrip("@")
            target = await _find_known(
                {'username': {'$regex': f"^{re.escape(name)}$", '$options': 'i'}}) if name else None
            if not target:
                await message.reply_text("❌ Yeh username bot ko nahi pata. Uske message par reply karo ya ID do.")
                return
    elif message.reply_to_message and message.reply_to_message.from_user:
        target = message.reply_to_message.from_user
    else:
        target = update.effective_user

    if not target:
        await message.reply_text("❌ Cᴏᴜʟᴅ ɴᴏᴛ ʀᴇsᴏʟᴠᴇ ᴛʜᴇ ᴜsᴇʀ.")
        return

    user_id = target.id
    first_name = escape(target.first_name or "User")
    username_display = f"@{target.username}" if target.username else "—"

    # ─── Fetch data ────────────────────────────────────────────────
    user_doc = await user_collection.find_one({'id': user_id})
    owned_chars = user_doc.get('characters', []) if user_doc else []
    owned_count = len(owned_chars)

    total_chars = await collection.count_documents({})

    if total_chars > 0:
        percent = (owned_count / total_chars) * 100
    else:
        percent = 0.0

    ban_status = await _get_ban_status(user_id)
    coins = await _get_coins(user_id)

    progress_bar = _progress_bar(percent)

    # ─── Caption ───────────────────────────────────────────────────
    caption = (
        f"🌌✨ <b>{first_name}'s Profile</b> ✨🌌\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"📜 <b>Name:</b> {first_name}\n"
        f"📛 <b>Username:</b> {escape(username_display)}\n"
        f"🔒 <b>Status:</b> {ban_status}\n"
        f"💵 <b>ED:</b> {_fmt(coins)}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"⚔️ <b>Collection:</b> {owned_count}/{total_chars}\n"
        f"[{percent:.2f}%]\n"
        f"📊 <b>Progress:</b>\n"
        f"<code>{progress_bar}</code>"
    )

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(
            f"📚 Sᴇᴇ Cᴏʟʟᴇᴄᴛɪᴏɴ",
            switch_inline_query_current_chat=f"collection.{user_id}",
        )]
    ])

    # ─── Image (use first photo from PHOTO_URL if available) ───────
    image_url = None
    try:
        if PHOTO_URL:
            import random as _r
            image_url = _r.choice(PHOTO_URL)
    except Exception:
        image_url = None

    if image_url:
        try:
            await message.reply_photo(
                photo=image_url,
                caption=caption,
                parse_mode='HTML',
                reply_markup=keyboard,
            )
            return
        except Exception:
            pass

    await message.reply_text(
        caption,
        parse_mode='HTML',
        reply_markup=keyboard,
    )


# ---------------------------------------------------------------------------
# Handler registration
# ---------------------------------------------------------------------------
application.add_handler(
    CommandHandler(["profile", "me", "myprofile"], profile, block=False)
)
