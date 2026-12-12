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
    MINES_EDGE / MINES_MIN_BET / MINES_MAX_BET / MINES_MAX_PAYOUT   Mines tuning (defaults 0.03 / 10 / 100000 / 5000000)
    PRIVACY_URL      optional external privacy policy link (otherwise the in-app text is shown)
    SHOP_IMAGE_URL   image shown with the /shop message (optional)
    SHOP_MAX_PRICE   highest price an admin can set (default 10,000,000)
"""
import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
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
    SUPPORT_CHAT,
    TOKEN,
    UPDATE_CHAT,
    application,
    collection,
    db,
    sudo_users,
    user_collection,
)
from NoxxNetwork.modules.coin import coins_collection, get_balance
from NoxxNetwork.modules.moderation import is_user_banned

shop_items = db["webshop_items"]
mines_col = db["webgames_mines"]
WEBROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "webapp"))
WEBAPP_URL = os.getenv("WEBAPP_URL", "").strip()
MAX_PRICE = int(os.getenv("SHOP_MAX_PRICE", "10000000"))
PAGE_SIZE = 20
LOCKS: dict = {}  # uid -> asyncio.Lock (prevents double purchase / double click)

# ── Mines settings (tune with env vars) ───────────────────────────────
GRID = 25
MODES = {"easy": 3, "medium": 5, "hard": 10}          # mode -> number of mines
EDGE = float(os.getenv("MINES_EDGE", "0.03"))          # house edge (0.03 = 3%)
MIN_BET = int(os.getenv("MINES_MIN_BET", "10"))
MAX_BET = int(os.getenv("MINES_MAX_BET", "100000"))
MAX_PAYOUT = int(os.getenv("MINES_MAX_PAYOUT", "5000000"))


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
        "username": u.get("username"),
        "bot": (BOT_USERNAME or "").lstrip("@"),
        "support": (SUPPORT_CHAT or "").lstrip("@"),
        "updates": (UPDATE_CHAT or "").lstrip("@"),
        "privacy_url": os.getenv("PRIVACY_URL", "").strip(),
        "mines": {"min": MIN_BET, "max": MAX_BET, "grid": GRID,
                  "modes": [{"id": k, "mines": v, "first": round(mines_mult(v, 1), 2)} for k, v in MODES.items()]},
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


# ── Mines (server decides everything; the client never sees mine positions) ──
def mines_mult(mines: int, k: int) -> float:
    """Fair multiplier after k safe picks, minus the house edge."""
    if k <= 0:
        return 1.0
    m = 1.0
    for i in range(k):
        m *= (GRID - i) / (GRID - mines - i)
    return m * (1 - EDGE)


def _payout(bet: int, mines: int, k: int) -> int:
    return min(int(bet * mines_mult(mines, k)), MAX_PAYOUT)


def _game_view(g: dict, reveal: bool = False) -> dict:
    k, mc = len(g["revealed"]), g["mines_count"]
    view = {
        "mode": g["mode"], "mines_count": mc, "bet": g["bet"], "status": g["status"],
        "revealed": g["revealed"], "mult": round(mines_mult(mc, k), 4),
        "cash": _payout(g["bet"], mc, k) if k else 0,
        "next_mult": round(mines_mult(mc, k + 1), 4) if k < GRID - mc else None,
    }
    if reveal:
        view["mines"] = g["mines"]
    return view


async def _active_game(uid: int):
    return await mines_col.find_one({"user_id": uid, "status": "active"})


async def api_mines_state(request: web.Request):
    g = await _active_game(request["user"]["id"])
    return web.json_response({"game": _game_view(g) if g else None})


async def api_mines_start(request: web.Request):
    uid = request["user"]["id"]
    body = await _body(request)
    mode = body.get("mode")
    try:
        bet = int(body.get("bet", 0))
    except (TypeError, ValueError):
        return _err("Enter a valid bet.")
    if mode not in MODES:
        return _err("Choose a difficulty.")
    if not MIN_BET <= bet <= MAX_BET:
        return _err(f"Bet must be between {MIN_BET:,} and {MAX_BET:,}.")

    async with LOCKS.setdefault(uid, asyncio.Lock()):
        if await _active_game(uid):
            return _err("You already have a game in progress.", 409)
        paid = await coins_collection.find_one_and_update(
            {"user_id": uid, "coins": {"$gte": bet}},
            {"$inc": {"coins": -bet}},
            return_document=ReturnDocument.AFTER,
        )
        if not paid:
            return _err("Not enough Edollers.", 402)
        mc = MODES[mode]
        game = {"user_id": uid, "mode": mode, "mines_count": mc, "bet": bet,
                "mines": sorted(secrets.SystemRandom().sample(range(GRID), mc)),
                "revealed": [], "status": "active", "created_at": int(time.time())}
        try:
            await mines_col.insert_one(game)
        except Exception as exc:
            LOGGER.error("[mines] could not start, refunding %s: %s", uid, exc)
            await coins_collection.update_one({"user_id": uid}, {"$inc": {"coins": bet}})
            return _err("Could not start the game. You were not charged.", 500)
    return web.json_response({"game": _game_view(game), "balance": int(paid.get("coins", 0))})


async def _settle(g: dict, status: str, pay: int, uid: int, extra: dict | None = None) -> bool:
    """Atomically close an active game, then credit the payout."""
    claimed = await mines_col.find_one_and_update(
        {"_id": g["_id"], "status": "active"},
        {"$set": {"status": status, "payout": pay, "ended_at": int(time.time()), **(extra or {})}},
    )
    if not claimed:
        return False
    if pay:
        try:
            await coins_collection.update_one({"user_id": uid}, {"$inc": {"coins": pay}}, upsert=True)
        except Exception as exc:
            LOGGER.error("[mines] payout failed for %s: %s", uid, exc)
            await mines_col.update_one({"_id": g["_id"]}, {"$set": {"status": "active"}})
            return False
    g["status"] = status
    return True


async def api_mines_reveal(request: web.Request):
    uid = request["user"]["id"]
    try:
        tile = int((await _body(request)).get("tile", -1))
    except (TypeError, ValueError):
        tile = -1
    if not 0 <= tile < GRID:
        return _err("Invalid tile.")

    async with LOCKS.setdefault(uid, asyncio.Lock()):
        g = await _active_game(uid)
        if not g:
            return _err("No active game.", 404)
        if tile in g["revealed"]:
            return _err("Tile already opened.", 409)

        if tile in g["mines"]:
            await _settle(g, "lost", 0, uid, {"picked": tile})
            return web.json_response({"boom": True, "tile": tile, "game": _game_view(g, True),
                                      "balance": await get_balance(uid)})

        g["revealed"].append(tile)
        await mines_col.update_one({"_id": g["_id"]}, {"$set": {"revealed": g["revealed"]}})
        if len(g["revealed"]) == GRID - g["mines_count"]:          # board cleared: auto cash out
            pay = _payout(g["bet"], g["mines_count"], len(g["revealed"]))
            if not await _settle(g, "cashed", pay, uid):
                return _err("Could not finish the game. Try again.", 500)
            return web.json_response({"boom": False, "cleared": True, "payout": pay, "tile": tile,
                                      "game": _game_view(g, True), "balance": await get_balance(uid)})
        return web.json_response({"boom": False, "tile": tile, "game": _game_view(g)})


async def api_mines_cashout(request: web.Request):
    uid = request["user"]["id"]
    async with LOCKS.setdefault(uid, asyncio.Lock()):
        g = await _active_game(uid)
        if not g:
            return _err("No active game.", 404)
        if not g["revealed"]:
            return _err("Open at least one tile first.")
        pay = _payout(g["bet"], g["mines_count"], len(g["revealed"]))
        if not await _settle(g, "cashed", pay, uid):
            return _err("Could not cash out. Try again.", 500)
        return web.json_response({"payout": pay, "game": _game_view(g, True), "balance": await get_balance(uid)})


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
    try:
        await mines_col.create_index("user_id", unique=True, partialFilterExpression={"status": "active"})
    except Exception as exc:
        LOGGER.warning("[webapp] mines index: %s", exc)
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
        web.get("/api/mines/state", api_mines_state),
        web.post("/api/mines/start", api_mines_start),
        web.post("/api/mines/reveal", api_mines_reveal),
        web.post("/api/mines/cashout", api_mines_cashout),
    ])
    _runner = web.AppRunner(app)
    await _runner.setup()
    port = int(os.getenv("PORT", "8080"))
    await web.TCPSite(_runner, "0.0.0.0", port).start()
    LOGGER.info("Mini App server listening on :%s", port)


# ── /shop command ─────────────────────────────────────────────────────
# Paste your image link here (or set the SHOP_IMAGE_URL env). Leave empty for text only.
SHOP_IMAGE_URL = os.getenv("SHOP_IMAGE_URL", "https://ik.imagekit.io/klirlaxnf/52043_processed.jpg?updatedAt=1797075368953").strip()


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
    text = ("<b>🌐 ᴛʜᴇ ᴏғғɪᴄɪᴀʟ ˹𝐖ᴀɪғᴜ 𝐂ᴀᴛᴄʜᴇʀ 𝐖ᴇʙ 𝐀ᴘᴘ˼ ɪs ɴᴏᴡ ʟɪᴠᴇ!</b>\n"
            "ᴇxᴘʟᴏʀᴇ, ᴄᴏʟʟᴇᴄᴛ ᴀɴᴅ ᴍᴀɴᴀɢᴇ ʏᴏᴜʀ ᴡᴀɪғᴜs ᴡɪᴛʜ ᴀ sᴍᴏᴏᴛʜ ᴡᴇʙ ᴇxᴘᴇʀɪᴇɴᴄᴇ. 🍀")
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
