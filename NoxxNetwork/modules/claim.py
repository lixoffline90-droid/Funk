"""
Claim Command — /claim (character reward, main group only)
Daily Command — /daily (500 Edollers, DM only)
"""
from datetime import datetime, timezone, timedelta
import random
import time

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
from NoxxNetwork.rarity import rarity_id_from_value, rarity_symbol


# ─────────────────────────────────────────────────────────────
# Config
# ─────────────────────────────────────────────────────────────
CLAIM_AMOUNT = 500
coins_collection = db['user_coins']
claim_cooldown_col = db['claim_cooldowns']

# Allowed rarity IDs → (emoji, label)
#   1  = ⚪ Common    → "Normal"
#   15 = 🟣 Rare
#   13 = 🟡 Legendary
#   14 = 🟢 Medium    ← aapne add kiya hai, hataana ho to comment karo
ALLOWED_RARITIES = {
    1:  ("⚪", "Normal"),
    15: ("🟣", "Rare"),
    13: ("🟡", "Legendary"),
    14: ("🟢", "Medium"),
}

CLAIM_COOLDOWN_SECONDS = 0
IST = timezone(timedelta(hours=5, minutes=30))


# ─────────────────────────────────────────────────────────────
# /claim
# ─────────────────────────────────────────────────────────────
async def claim(update: Update, context: CallbackContext) -> None:
    chat_id = update.effective_chat.id

    if chat_id != MAIN_CHAT_ID:
        await update.message.reply_text(
            "⚠️ Please use /claim only in the Main chat!"
        )
        return

    user = update.effective_user
    user_id = user.id

    # Optional cooldown
    if CLAIM_COOLDOWN_SECONDS > 0:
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

    # ── Filter eligible characters ──
    all_chars = await collection.find({}).to_list(length=None)

    eligible = []
    for c in all_chars:
        rid = rarity_id_from_value(c.get('rarity'))
        if rid in ALLOWED_RARITIES:
            emoji, label = ALLOWED_RARITIES[rid]
            eligible.append((c, emoji, label))

    if not eligible:
        await update.message.reply_text(
            "😔 Nᴏ ᴄʜᴀʀᴀᴄᴛᴇʀs ᴀʀᴇ ᴀᴠᴀɪʟᴀʙʟᴇ ғᴏʀ ᴄʟᴀɪᴍ ʀɪɢʜᴛ ɴᴏᴡ. Tʀʏ ʟᴀᴛᴇʀ!",
            parse_mode='HTML',
        )
        return

    character, rarity_emoji, rarity_label = random.choice(eligible)

    # ── Add to harem ──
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

    # ── Cooldown save ──
    if CLAIM_COOLDOWN_SECONDS > 0:
        await claim_cooldown_col.update_one(
            {'user_id': user_id},
            {'$set': {'last_claim_ts': int(time.time())}},
            upsert=True,
        )

    # ── Caption ──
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
# /daily
# ─────────────────────────────────────────────────────────────
async def daily(update: Update, context: CallbackContext) -> None:
    chat = update.effective_chat

    if chat.type != "private":
        bot_username = context.bot.username or BOT_USERNAME or ""
        dm_url = (
            f"https://t.me/{bot_username}?text=%2Fdaily"
            if bot_username else "https://t.me/"
        )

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
