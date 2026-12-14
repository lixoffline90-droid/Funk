"""Admin: upload and edit characters (same data the bot's /upload and /update use). No delete here on purpose."""
import re

from pymongo import ReturnDocument

from .admin import log, need_admin
from .deps import CHARA_CHANNEL_ID, LOGGER, application, collection, sequences_col
from .tiers import card
from .util import ApiError, body, clean_str, clean_url, ok, page_arg, pages, text_arg, to_int

PAGE = 20


def _rarities() -> list[dict]:
    from NoxxNetwork.rarity import RARITIES, rarity_text
    return [{"n": n, "emoji": e, "name": nm, "text": rarity_text(n)} for n, (e, nm) in RARITIES.items()]


def _clear_cache():
    try:
        from NoxxNetwork.modules import inlinequery
        inlinequery.all_characters_cache.clear()
    except Exception:
        pass


def _caption(c: dict, who: str, verb: str) -> str:
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (f"<b>Character Name:</b> {esc(c['name'])}\n<b>Anime Name:</b> {esc(c['anime'])}\n"
            f"<b>Rarity:</b> {esc(c['rarity'])}\n<b>ID:</b> {c['id']}\n{verb} by {esc(who)}")


def _title(s: str) -> str:
    return re.sub(r"\s+", " ", str(s or "").replace("-", " ")).strip().title()


def _rarity_value(v) -> str:
    from NoxxNetwork.rarity import rarity_text
    n = to_int(v)
    try:
        return rarity_text(n)
    except Exception:
        raise ApiError("Pick a valid rarity.")


async def api_chars(request):
    need_admin(request)
    q = text_arg(request, "q")
    flt = {}
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        flt = {"$or": [{"name": rx}, {"anime": rx}, {"id": q}, {"id": q.zfill(2)}]}
    page = page_arg(request)
    total = await collection.count_documents(flt)
    rows = await collection.find(flt).sort("_id", -1).skip((page - 1) * PAGE).limit(PAGE).to_list(PAGE)
    return ok(items=[card(r) for r in rows], page=page, pages=pages(total, PAGE), total=total,
              rarities=_rarities() if page == 1 else None)


async def api_char_save(request):
    """Create (no id) or edit (id given)."""
    need_admin(request)
    d = await body(request)
    u = request["user"]
    who = clean_str(u.get("first_name"), 40) or "admin"
    cid = clean_str(d.get("id"), 20)
    img = clean_url(d.get("img"))
    if cid:                                                           # ── edit
        cur = await collection.find_one({"id": cid})
        if not cur:
            raise ApiError("Character not found.", 404)
        upd: dict = {}
        if d.get("name") is not None:
            upd["name"] = _title(clean_str(d["name"], 60))
        if d.get("anime") is not None:
            upd["anime"] = _title(clean_str(d["anime"], 80))
        if d.get("rarity") not in (None, ""):
            upd["rarity"] = _rarity_value(d["rarity"])
        if img:
            upd["img_url"] = img
        if any(k in upd and not upd[k] for k in ("name", "anime")):
            raise ApiError("Name and anime cannot be empty.")
        if not upd:
            raise ApiError("Nothing to change.")
        await collection.update_one({"id": cid}, {"$set": upd})
        new = {**cur, **upd}
        _clear_cache()
        await _update_channel(cur, new, who, "img_url" in upd)
        await log(request, "char.edit", f"{cid} {', '.join(upd)}")
        return ok(item=card(new))
    name, anime = _title(clean_str(d.get("name"), 60)), _title(clean_str(d.get("anime"), 80))       # ── create
    if not (name and anime and img):
        raise ApiError("Image link (https), name and anime are required.")
    rarity = _rarity_value(d.get("rarity"))
    seq = await sequences_col.find_one_and_update({"_id": "character_id"}, {"$inc": {"sequence_value": 1}},
                                                  return_document=ReturnDocument.AFTER)
    if not seq:
        try:
            await sequences_col.insert_one({"_id": "character_id", "sequence_value": 0})
            n = 0
        except Exception:
            seq = await sequences_col.find_one_and_update({"_id": "character_id"}, {"$inc": {"sequence_value": 1}},
                                                          return_document=ReturnDocument.AFTER)
            n = seq["sequence_value"]
    else:
        n = seq["sequence_value"]
    char = {"img_url": img, "name": name, "anime": anime, "rarity": rarity, "id": str(n).zfill(2)}
    posted = False
    try:
        msg = await application.bot.send_photo(chat_id=CHARA_CHANNEL_ID, photo=img, caption=_caption(char, who, "Added"), parse_mode="HTML")
        char["message_id"] = msg.message_id
        posted = True
    except Exception as exc:
        LOGGER.warning("[webapp] channel post failed, saving to DB only: %s", exc)
    await collection.insert_one(char)
    _clear_cache()
    await log(request, "char.add", f"{char['id']} {name}")
    return ok(item=card(char), channel=posted)


async def _update_channel(old: dict, new: dict, who: str, img_changed: bool):
    mid = old.get("message_id")
    if not mid:
        return
    try:
        bot = application.bot
        if img_changed:
            from telegram import InputMediaPhoto
            await bot.edit_message_media(chat_id=CHARA_CHANNEL_ID, message_id=mid,
                                         media=InputMediaPhoto(new["img_url"], caption=_caption(new, who, "Updated"), parse_mode="HTML"))
        else:
            await bot.edit_message_caption(chat_id=CHARA_CHANNEL_ID, message_id=mid, caption=_caption(new, who, "Updated"), parse_mode="HTML")
    except Exception as exc:
        LOGGER.warning("[webapp] channel update failed: %s", exc)
