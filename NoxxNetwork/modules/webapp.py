"""
Waifu Hub Mini App backend (command: /shop).

* aiohttp API (Telegram initData verified) + static hosting of /webapp/index.html
* Reuses your collections: user_coins, user_collection, anime_characters_lol
* Shop items live in a new collection: webshop_items
* Only OWNER_ID and SUDO_USERS can add / remove shop items
* Started from __main__.runner() via start_webapp()

Env:
    WEBAPP_URL       public https URL of this server (used by the /shop button)
    PORT             port to listen on (Heroku sets this automatically)
    WEBAPP_SHORT_NAME  short name of the Mini App made with BotFather /newapp (enables /shop in groups)
    SHOP_IMAGE_URL   image shown with the /shop message (optional)
    SHOP_MAX_PRICE   highest price an admin can set (default 10,000,000)
"""
import asyncio
import hashlib
import hmac
import json
import os
import re
import time
from urllib.parse import parse_qsl

from aiohttp import web
from pymongo import ReturnDocument
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update, WebAppInfo
from telegram.ext import CallbackContext, CommandHandler

from NoxxNetwork import (
    BOT_USERNAME,
    LOGGER,
    OWNER_ID,
    TOKEN,
    application,
    collection,
    db,
    sudo_users,
    user_collection,
)
from NoxxNetwork.modules.coin import coins_collection, get_balance
from NoxxNetwork.modules.moderation import is_user_banned

shop_items = db["webshop_items"]
WEBROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "webapp"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
MAX_PRICE = int(os.getenv("SHOP_MAX_PRICE", "10000000"))
PAGE_SIZE = 20
LOCKS: dict = {}  # uid -> asyncio.Lock (prevents double purchase)


# ── Telegram initData verification ────────────────────────────────────
def verify_init_data(init_data: str, max_age: int = 86400):
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        got = pairs.pop("hash", None)
        if not got or not TOKEN:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got):
            return None
        if time.time() - int(pairs.get("auth_date", 0)) > max_age:
            return None
        return json.loads(pairs["user"])
    except Exception:
        return None


def is_admin(uid: int) -> bool:
    return uid == OWNER_ID or str(uid) in {str(s) for s in (sudo_users or [])}


@web.middleware
async def auth_mw(request: web.Request, handler):
    if request.path.startswith("/api/"):
        user = verify_init_data(request.headers.get("X-Init-Data", ""))
        if not user:
            return web.json_response({"error": "Please reopen the app from Telegram."}, status=401)
        if await is_user_banned(user["id"]):
            return web.json_response({"error": "Your account is restricted."}, status=403)
        request["user"] = user
        request["admin"] = is_admin(user["id"])
    return await handler(request)


def _err(msg: str, status: int = 400):
    return web.json_response({"error": msg}, status=status)


async def _body(request: web.Request) -> dict:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _view(c: dict) -> dict:
    return {
        "id": str(c.get("id", c.get("waifu_id", ""))),
        "name": c.get("name", "Unknown"),
        "anime": c.get("anime", ""),
        "rarity": c.get("rarity", ""),
        "img": c.get("img_url", ""),
    }


# ── profile ───────────────────────────────────────────────────────────
async def api_me(request: web.Request):
    u = request["user"]
    uid = u["id"]
    doc = await user_collection.find_one({"id": uid}, {"characters": 1}) or {}
    bal = await get_balance(uid)
    return web.json_response({
        "name": u.get("first_name", "Collector"),
        "balance": bal,
        "waifus": len(doc.get("characters", [])),
        "rank": await coins_collection.count_documents({"coins": {"$gt": bal}}) + 1,
        "admin": request["admin"],
    })


# ── leaderboard ───────────────────────────────────────────────────────
async def api_leaderboard(request: web.Request):
    uid = request["user"]["id"]
    kind = request.query.get("kind", "coins")

    if kind == "waifus":
        rows = await user_collection.aggregate([
            {"$project": {"id": 1, "first_name": 1, "n": {"$size": {"$ifNull": ["$characters", []]}}}},
            {"$sort": {"n": -1}},
            {"$limit": 20},
        ]).to_list(20)
        top = [{"name": r.get("first_name") or "Collector", "score": r["n"], "me": r["id"] == uid} for r in rows]
        return web.json_response({"kind": kind, "top": top})

    rows = await coins_collection.find({}, {"user_id": 1, "coins": 1}).sort("coins", -1).limit(20).to_list(20)
    ids = [r["user_id"] for r in rows]
    names = {}
    async for d in user_collection.find({"id": {"$in": ids}}, {"id": 1, "first_name": 1}):
        names[d["id"]] = d.get("first_name") or "Collector"
    top = [{"name": names.get(r["user_id"], "Collector"), "score": int(r.get("coins", 0)),
            "me": r["user_id"] == uid} for r in rows]
    return web.json_response({"kind": kind, "top": top})


# ── shop (everyone) ───────────────────────────────────────────────────
async def api_shop(request: web.Request):
    uid = request["user"]["id"]
    try:
        page = max(1, int(request.query.get("page", "1")))
    except ValueError:
        page = 1
    q = request.query.get("q", "").strip()[:40]
    flt: dict = {"active": True}
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        flt["$or"] = [{"name": rx}, {"anime": rx}]

    total = await shop_items.count_documents(flt)
    rows = await (shop_items.find(flt).sort("created_at", -1)
                  .skip((page - 1) * PAGE_SIZE).limit(PAGE_SIZE).to_list(PAGE_SIZE))
    ids = [r["waifu_id"] for r in rows]

    owned: set = set()
    if ids:
        agg = await user_collection.aggregate([
            {"$match": {"id": uid}},
            {"$project": {"_id": 0, "o": {"$map": {
                "input": {"$filter": {"input": {"$ifNull": ["$characters", []]}, "as": "c",
                                      "cond": {"$in": ["$$c.id", ids]}}},
                "as": "c", "in": "$$c.id"}}}},
        ]).to_list(1)
        owned = set(agg[0]["o"]) if agg else set()

    items = [{**_view(r), "price": int(r.get("price", 0)), "owned": r["waifu_id"] in owned} for r in rows]
    return web.json_response({
        "items": items, "page": page, "total": total,
        "pages": max(1, -(-total // PAGE_SIZE)),
    })


async def api_shop_buy(request: web.Request):
    u = request["user"]
    uid = u["id"]
    wid = str((await _body(request)).get("id", ""))
    item = await shop_items.find_one({"waifu_id": wid, "active": True})
    if not item:
        return _err("This waifu is no longer in the shop.", 404)

    lock = LOCKS.setdefault(uid, asyncio.Lock())
    async with lock:
        if await user_collection.find_one({"id": uid, "characters.id": wid}, {"_id": 1}):
            return _err("You already own this waifu.", 409)
        char = await collection.find_one({"id": wid})
        if not char:
            return _err("This waifu is no longer available.", 404)

        price = int(item["price"])
        paid = await coins_collection.find_one_and_update(
            {"user_id": uid, "coins": {"$gte": price}},
            {"$inc": {"coins": -price}},
            return_document=ReturnDocument.AFTER,
        )
        if not paid:
            return _err("Not enough Edollers.", 402)
        try:
            await user_collection.update_one(
                {"id": uid},
                {"$push": {"characters": char},
                 "$setOnInsert": {"username": u.get("username"), "first_name": u.get("first_name")}},
                upsert=True,
            )
        except Exception as exc:
            LOGGER.error("[webapp] delivery failed, refunding %s: %s", uid, exc)
            await coins_collection.update_one({"user_id": uid}, {"$inc": {"coins": price}})
            return _err("Purchase failed. You were not charged.", 500)

    return web.json_response({"balance": int(paid.get("coins", 0)), "id": wid})


# ── shop (owner / sudo only) ──────────────────────────────────────────
async def api_admin_catalog(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    q = request.query.get("q", "").strip()[:40]
    if len(q) < 2:
        return web.json_response({"items": []})
    rx = {"$regex": re.escape(q), "$options": "i"}
    rows = await collection.find({"$or": [{"name": rx}, {"anime": rx}, {"id": q}]}).limit(12).to_list(12)
    ids = [str(r.get("id")) for r in rows]
    in_shop = {r["waifu_id"]: int(r.get("price", 0)) async for r in
               shop_items.find({"waifu_id": {"$in": ids}, "active": True})}
    return web.json_response({"items": [
        {**_view(r), "in_shop": str(r.get("id")) in in_shop, "price": in_shop.get(str(r.get("id")))}
        for r in rows
    ]})


async def api_shop_add(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    body = await _body(request)
    wid = str(body.get("id", ""))
    try:
        price = int(body.get("price", 0))
    except (TypeError, ValueError):
        return _err("Enter a valid price.")
    if not 1 <= price <= MAX_PRICE:
        return _err(f"Price must be between 1 and {MAX_PRICE:,}.")
    char = await collection.find_one({"id": wid})
    if not char:
        return _err("Waifu not found.", 404)
    await shop_items.update_one(
        {"waifu_id": wid},
        {"$set": {"waifu_id": wid, "name": char.get("name"), "anime": char.get("anime"),
                  "rarity": char.get("rarity"), "img_url": char.get("img_url"),
                  "price": price, "active": True, "added_by": request["user"]["id"]},
         "$setOnInsert": {"created_at": int(time.time())}},
        upsert=True,
    )
    return web.json_response({"ok": True})


async def api_shop_remove(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    wid = str((await _body(request)).get("id", ""))
    res = await shop_items.delete_one({"waifu_id": wid})
    return web.json_response({"ok": bool(res.deleted_count)})


# ── static ────────────────────────────────────────────────────────────
async def index(request: web.Request):
    return web.FileResponse(os.path.join(WEBROOT, "index.html"), headers={"Cache-Control": "no-cache"})


async def health(request: web.Request):
    return web.Response(text="ok")


_runner = None


async def start_webapp() -> None:
    global _runner
    if _runner:
        return
    try:
        await shop_items.create_index("waifu_id", unique=True)
    except Exception as exc:
        LOGGER.warning("[webapp] shop index: %s", exc)
    app = web.Application(middlewares=[auth_mw])
    app.add_routes([
        web.get("/", index),
        web.get("/health", health),
        web.get("/api/me", api_me),
        web.get("/api/leaderboard", api_leaderboard),
        web.get("/api/shop", api_shop),
        web.post("/api/shop/buy", api_shop_buy),
        web.get("/api/admin/catalog", api_admin_catalog),
        web.post("/api/shop/add", api_shop_add),
        web.post("/api/shop/remove", api_shop_remove),
    ])
    _runner = web.AppRunner(app)
    await _runner.setup()
    port = int(os.getenv("PORT", "8080"))
    await web.TCPSite(_runner, "0.0.0.0", port).start()
    LOGGER.info("Mini App server listening on :%s", port)


# ── /shop command ─────────────────────────────────────────────────────
# Paste your image link here (or set the SHOP_IMAGE_URL env). Leave empty for text only.
SHOP_IMAGE_URL = os.getenv("SHOP_IMAGE_URL", "").strip()


# Short name of the Mini App you create in @BotFather with /newapp (for example: shop).
# It makes a direct link (t.me/<bot>/<short_name>) that also works inside groups.
SHOP_SHORT_NAME = os.getenv("WEBAPP_SHORT_NAME", "").strip().strip("/")


def _direct_link():
    uname = (BOT_USERNAME or "").lstrip("@")
    return f"https://t.me/{uname}/{SHOP_SHORT_NAME}" if uname and SHOP_SHORT_NAME else None


async def shop_cmd(update: Update, context: CallbackContext) -> None:
    msg = update.effective_message
    if not WEBAPP_URL:
        await msg.reply_text("The Mini App is not configured yet (WEBAPP_URL is missing).")
        return
    text = ("<b>Waifu Shop</b>\n"
            "Browse characters, spend your Edollers and check the leaderboard.")
    link = _direct_link()
    if update.effective_chat.type == "private":
        btn = InlineKeyboardButton("Open Shop", web_app=WebAppInfo(url=WEBAPP_URL))
    elif link:
        btn = InlineKeyboardButton("Open Shop", url=link)  # opens inside the group
    else:
        await msg.reply_text(
            "Group access is not set up yet. Add the env WEBAPP_SHORT_NAME with the "
            "short name of your Mini App (see /myapps in @BotFather)."
        )
        return
    kb = InlineKeyboardMarkup([[btn]])

    if SHOP_IMAGE_URL:
        try:
            await msg.reply_photo(photo=SHOP_IMAGE_URL, caption=text, parse_mode="HTML", reply_markup=kb)
            return
        except Exception as exc:
            LOGGER.warning("[webapp] shop image failed, sending text instead: %s", exc)
    await msg.reply_text(text, parse_mode="HTML", reply_markup=kb)


application.add_handler(CommandHandler("shop", shop_cmd, block=False))
