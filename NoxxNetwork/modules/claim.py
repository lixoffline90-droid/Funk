"""
Claim Command — /claim (character reward, main group only)
Daily Command — /daily (500 Edollers, DM only)

/claim:
  • Only works in MAIN_CHAT_ID
  • Gives a random character (image + details)
  • Only 3 rarities: ⚪ Normal, 🟣 Rare, 🟡 Legendary

/daily:
  • Only works in private DM
  • Gives 500 Edollers
  • Resets at midnight IST
"""
from datetime import datetime, timezone, timedelta
import random

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.ext import CommandHandler, CallbackContext

from NoxxNetwork import (
    application,
    collection,
    user_collection,
    db,
    LOGGER,
    MAIN_CHAT_ID,
    BOT_USERNAME,
)
from NoxxNetwork.modules.coin import (
    add_coins,
    get_balance,
    CURRENCY,
    CURRENCY_SYMBOL,
    _fmt,
)
from NoxxNetwork.rarity import rarity_id_from_value


# ─────────────────────────────────────────────────────────────
# Config
# ─────────────────────────────────────────────────────────────
CLAIM_AMOUNT = 500                      # Edollers from /daily
coins_collection = db['user_coins']
claim_cooldown_col = db['claim_cooldowns']   # optional per-user cooldown for /claim

# Allowed rarity IDs for /claim
#   1  = ⚪ Common      → shown as "Normal"
#   15 = 🟣 Rare
#   13 = 🟡 Legendary
ALLOWED_RARITY_IDS = {1: "Common", 15: "Rare", 13: "Legendary", 14: "Medium"}

# Optional claim cooldown for /claim (set to 0 to disable)
CLAIM_COOLDOWN_SECONDS = 0

# IST timezone (UTC + 5:30)
IST = timezone(timedelta(hours=5, minutes=30))


# ─────────────────────────────────────────────────────────────
# /claim — character reward (main group only)
# ─────────────────────────────────────────────────────────────
async def claim(update: Update, context: CallbackContext) -> None:
    chat_id = update.effective_chat.id

    # 🚫 Only allow in MAIN_CHAT_ID
    if chat_id != MAIN_CHAT_ID:
        await update.message.reply_text(
            "⚠️ Please use /claim only in the Main chat!"
        )
        return

    user = update.effective_user
    user_id = user.id

    # Optional cooldown
    if CLAIM_COOLDOWN_SECONDS > 0:
        import time
        now_ts = int(time.time())
        doc = await claim_cooldown_col.find_one({'user_id': user_id}) or {}
        last = int(doc.get('last_claim_ts', 0))
        remaining = CLAIM_COOLDOWN_SECONDS - (now_ts - last)
        if remaining > 0:
            await update.message.reply_text(
                f"⏳ Pʟᴇᴀsᴇ ᴡᴀɪᴛ <b>{remaining}s</b> ʙᴇғᴏʀᴇ ᴄʟᴀɪᴍɪɴɢ ᴀɢᴀɪɴ.",
                parse_mode='HTML',
            )
            return

    # ── Pick a random character from the 3 allowed rarities ──
    all_chars = await collection.find({}).to_list(length=None)

    eligible = []
    for c in all_chars:
        rid = rarity_id_from_value(c.get('rarity'))
        if rid in ALLOWED_RARITY_IDS:
            eligible.append((c, ALLOWED_RARITY_IDS[rid]))

    if not eligible:
        await update.message.reply_text(
            "😔 Nᴏ ᴄʜᴀʀᴀᴄᴛᴇʀs ᴀʀᴇ ᴀᴠᴀɪʟᴀʙʟᴇ ғᴏʀ ᴄʟᴀɪᴍ ʀɪɢʜᴛ ɴᴏᴡ. Tʀʏ ʟᴀᴛᴇʀ!",
            parse_mode='HTML',
        )
        return

    character, rarity_label = random.choice(eligible)

    # ── Add to user's harem ──
    user_doc = await user_collection.find_one({'id': user_id})
    if user_doc:
        await user_collection.update_one(
            {'id': user_id},
            {'$push': {'characters': character}},
        )
        update_fields = {}
        if user.username and user_doc.get('username') != user.username:
            update_fields['username'] = user.username
        if user.first_name and user_doc.get('first_name') != user.first_name:
            update_fields['first_name'] = user.first_name
        if update_fields:
            await user_collection.update_one({'id': user_id}, {'$set': update_fields})
    else:
        await user_collection.insert_one({
            'id': user_id,
            'username': user.username,
            'first_name': user.first_name,
            'characters': [character],
        })

    # ── Save cooldown ──
    if CLAIM_COOLDOWN_SECONDS > 0:
        import time
        await claim_cooldown_col.update_one(
            {'user_id': user_id},
            {'$set': {'last_claim_ts': int(time.time())}},
            upsert=True,
        )

    # ── Build caption ──
    char_name = str(character.get('name', 'Unknown'))
    anime_name = str(character.get('anime', 'Unknown'))
    emoji = str(character.get('emoji') or '').strip()
    display_name = f"{char_name} ({emoji})" if emoji else char_name
    img_url = (
        character.get('img_url')
        or character.get('image')
        or character.get('img')
    )

    caption = (
        "🎁 <b>Cʟᴀɪᴍ Sᴜᴄᴄᴇssғᴜʟ!</b>\n\n"
        f"🎴 <b>Cʜᴀʀᴀᴄᴛᴇʀ:</b> {display_name}\n"
        f"🌸 <b>Aɴɪᴍᴇ:</b> {anime_name}\n"
        f"⭐ <b>Rᴀʀɪᴛʏ:</b> {rarity_emoji} {rarity_label}\n"
        f"🆔 <b>ID:</b> <code>{character.get('id')}</code>\n\n"
        f"ᴀᴅᴅᴇᴅ ᴛᴏ ʏᴏᴜʀ /harem!"
    )

    if img_url:
        try:
            await update.message.reply_photo(
                photo=img_url,
                caption=caption,
                parse_mode='HTML',
            )
            return
        except Exception as e:
            LOGGER.warning(f"[claim] photo send failed: {e}")

    await update.message.reply_text(caption, parse_mode='HTML')


# ─────────────────────────────────────────────────────────────
# /daily — 500 Edollers (DM only)
# ─────────────────────────────────────────────────────────────
async def daily(update: Update, context: CallbackContext) -> None:
    chat = update.effective_chat

    # 🚫 Only allow in DM
    if chat.type != "private":
        bot_username = BOT_USERNAME or context.bot.username or ""
        dm_url = f"https://t.me/Waifu_CatcherRoBot?text=%2Fdaily" if bot_username else "https://t.me/"

        await update.message.reply_text(
            "🎁 You can claim your daily reward in DM only.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("Claim Daily", url=dm_url),
            ]]),
        )
        return

    user = update.effective_user
    user_id = user.id

    now_ist = datetime.now(IST)
    today_date = now_ist.strftime("%Y-%m-%d")

    doc = await coins_collection.find_one({'user_id': user_id}) or {}
    last_claim_date = doc.get('last_daily_claim_date')

    if last_claim_date == today_date:
        tomorrow = (now_ist + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        time_left = tomorrow - now_ist
        hours = time_left.seconds // 3600
        minutes = (time_left.seconds % 3600) // 60

        await update.message.reply_text(
            f"⏳ <b>You have already claimed your daily reward!</b>\n"
            f"Come back in <b>{hours}h {minutes}m</b>.",
            parse_mode='HTML',
        )
        return

    await add_coins(user_id, CLAIM_AMOUNT)
    new_balance = await get_balance(user_id)

    await coins_collection.update_one(
        {'user_id': user_id},
        {'$set': {'last_daily_claim_date': today_date}},
        upsert=True,
    )

    await update.message.reply_text(
        f"🎁 <b>Dᴀɪʟʏ Rᴇᴡᴀʀᴅ Cʟᴀɪᴍᴇᴅ!</b>\n\n"
        f"💰 <b>Rᴇᴄᴇɪᴠᴇᴅ:</b> {CURRENCY_SYMBOL}{_fmt(CLAIM_AMOUNT)} {CURRENCY}\n"
        f"🏦 <b>Nᴇᴡ Bᴀʟᴀɴᴄᴇ:</b> {CURRENCY_SYMBOL}{_fmt(new_balance)}",
        parse_mode='HTML',
    )


# ─────────────────────────────────────────────────────────────
# Handler registration
# ─────────────────────────────────────────────────────────────
application.add_handler(CommandHandler("claim", claim, block=False))
application.add_handler(CommandHandler("daily", daily, block=False))
