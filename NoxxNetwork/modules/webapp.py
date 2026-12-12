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
    DAILY_BASE / DAILY_STEP   daily reward (defaults 100 / 25 per streak day, 7-day cycle)
    ADMIN_MAX_GRANT  largest coin grant or code reward an admin can set (default 10,000,000)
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
from datetime import datetime, timedelta, timezone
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
    banned_users,
    collection,
    db,
    pm_users,
    redeem_codes,
    sudo_users,
    top_global_groups_collection,
    user_collection,
)
from NoxxNetwork.modules.coin import coins_collection, get_balance
from NoxxNetwork.modules.moderation import is_user_banned

shop_items = db["webshop_items"]
mines_col = db["webgames_mines"]
webapp_codes = db["webapp_codes"]      # Edollers codes (bot /redeem would delete them, so they live apart)
audit_col = db["webapp_audit"]         # log of admin actions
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

# ── Daily reward / admin limits ───────────────────────────────────────
DAILY_BASE = int(os.getenv("DAILY_BASE", "100"))       # day-1 reward
DAILY_STEP = int(os.getenv("DAILY_STEP", "25"))        # extra per streak day (7-day cycle)
ADMIN_MAX_GRANT = int(os.getenv("ADMIN_MAX_GRANT", "10000000"))
CODE_LOCK = asyncio.Lock()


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


# ── Daily reward ──────────────────────────────────────────────────────
def _day(offset: int = 0) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=offset)).strftime("%Y-%m-%d")


def _daily_reward(streak: int) -> int:
    return DAILY_BASE + DAILY_STEP * ((max(streak, 1) - 1) % 7)


async def _daily_state(uid: int) -> dict:
    doc = await coins_collection.find_one({"user_id": uid}) or {}
    last, streak = doc.get("daily_day"), int(doc.get("daily_streak", 0))
    claimed = last == _day()
    if not claimed and last != _day(-1):
        streak = 0                                       # streak broken
    return {
        "claimed": claimed, "streak": streak,
        "done": ((streak - 1) % 7) + 1 if claimed else streak % 7,
        "rewards": [_daily_reward(i) for i in range(1, 8)],
        "next_reward": _daily_reward(streak + 1) if not claimed else None,
    }


async def api_daily(request: web.Request):
    return web.json_response(await _daily_state(request["user"]["id"]))


async def api_daily_claim(request: web.Request):
    uid = request["user"]["id"]
    async with LOCKS.setdefault(uid, asyncio.Lock()):
        st = await _daily_state(uid)
        if st["claimed"]:
            return _err("You already claimed today. Come back tomorrow.", 409)
        streak = st["streak"] + 1
        reward = _daily_reward(streak)
        await coins_collection.update_one(
            {"user_id": uid},
            {"$inc": {"coins": reward}, "$set": {"daily_day": _day(), "daily_streak": streak}},
            upsert=True,
        )
    return web.json_response({"reward": reward, "balance": await get_balance(uid),
                              "state": await _daily_state(uid)})


# ── Redeem codes (bot waifu codes + app Edollers codes) ───────────────
async def _push_character(u: dict, char: dict) -> None:
    await user_collection.update_one(
        {"id": u["id"]},
        {"$push": {"characters": char},
         "$setOnInsert": {"username": u.get("username"), "first_name": u.get("first_name")}},
        upsert=True,
    )


async def api_redeem(request: web.Request):
    u = request["user"]
    uid = u["id"]
    code = str((await _body(request)).get("code", "")).strip().upper()
    if not re.fullmatch(r"[A-Z0-9_-]{3,32}", code):
        return _err("That code doesn't look right.")

    async with CODE_LOCK:
        doc, col, kind = await redeem_codes.find_one({"code": code}), redeem_codes, "waifu"
        if not doc:
            doc, col, kind = await webapp_codes.find_one({"code": code}), webapp_codes, "coins"
        if not doc:
            return _err("Invalid or expired code.", 404)

        used = list(doc.get("redeemed_by", []))
        n_used = len(used)
        max_uses = int(doc.get("max_uses", 0))
        if uid in used:
            return _err("You already redeemed this code.", 409)
        if doc.get("expires_at") and time.time() > doc["expires_at"]:
            await col.delete_one({"code": code})
            return _err("This code has expired.", 410)
        if max_uses > 0 and n_used >= max_uses:
            await col.delete_one({"code": code})
            return _err("This code has reached its maximum uses.", 410)

        result: dict
        if kind == "waifu":
            char = doc.get("character_data") or await collection.find_one({"id": doc.get("character_id")})
            if not char:
                await col.delete_one({"code": code})
                return _err("This code is no longer valid.", 410)
            await _push_character(u, char)
            result = {"kind": "waifu", **_view(char)}
        else:
            amount = int(doc.get("coins", 0))
            await coins_collection.update_one({"user_id": uid}, {"$inc": {"coins": amount}}, upsert=True)
            result = {"kind": "coins", "amount": amount}

        await col.update_one({"code": code}, {"$push": {"redeemed_by": uid}})
        if max_uses > 0 and n_used + 1 >= max_uses:
            await col.delete_one({"code": code})
            result["remaining"] = 0
        else:
            result["remaining"] = None if max_uses == 0 else max_uses - n_used - 1
    result["balance"] = await get_balance(uid)
    return web.json_response(result)


# ── Admin panel (owner + sudo) ────────────────────────────────────────
async def _audit(request: web.Request, action: str, detail: str) -> None:
    try:
        await audit_col.insert_one({"at": int(time.time()), "admin_id": request["user"]["id"],
                                    "admin": request["user"].get("first_name", "Admin"),
                                    "action": action, "detail": detail})
    except Exception as exc:
        LOGGER.warning("[webapp] audit failed: %s", exc)


async def _count(col, flt=None) -> int:
    try:
        return await col.count_documents(flt or {})
    except Exception:
        return 0


async def api_admin_stats(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    try:
        circ = await coins_collection.aggregate([{"$group": {"_id": None, "t": {"$sum": "$coins"}}}]).to_list(1)
        circulation = int(circ[0]["t"]) if circ else 0
    except Exception:
        circulation = 0
    try:
        groups = len(await top_global_groups_collection.distinct("group_id"))
    except Exception:
        groups = 0
    return web.json_response({
        "users": await _count(user_collection), "private": await _count(pm_users), "groups": groups,
        "characters": await _count(collection), "circulation": circulation,
        "shop": await _count(shop_items, {"active": True}),
        "codes": await _count(redeem_codes) + await _count(webapp_codes),
        "banned": await _count(banned_users),
        "live_games": await _count(mines_col, {"status": "active"}),
    })


async def api_admin_user(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    q = request.query.get("q", "").strip().lstrip("@")[:40]
    if not q:
        return _err("Enter a user ID or @username.")
    if q.isdigit():
        uid = int(q)
        doc = await user_collection.find_one({"id": uid}, {"first_name": 1, "username": 1, "characters": 1})
    else:
        doc = await user_collection.find_one({"username": {"$regex": f"^{re.escape(q)}$", "$options": "i"}},
                                             {"id": 1, "first_name": 1, "username": 1, "characters": 1})
        uid = doc["id"] if doc else None
    if not doc or uid is None:
        return _err("User not found.", 404)
    return web.json_response({
        "id": uid, "name": doc.get("first_name") or "User", "username": doc.get("username"),
        "balance": await get_balance(uid), "waifus": len(doc.get("characters", [])),
        "banned": bool(await banned_users.find_one({"user_id": uid})),
        "protected": uid == OWNER_ID or str(uid) in {str(x) for x in (sudo_users or [])},
    })


async def api_admin_coins(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    body = await _body(request)
    try:
        uid, amount = int(body.get("id")), int(body.get("amount"))
    except (TypeError, ValueError):
        return _err("Invalid request.")
    if amount == 0 or abs(amount) > ADMIN_MAX_GRANT:
        return _err(f"Amount must be between 1 and {ADMIN_MAX_GRANT:,}.")
    if amount < 0:
        res = await coins_collection.find_one_and_update(
            {"user_id": uid, "coins": {"$gte": -amount}}, {"$inc": {"coins": amount}},
            return_document=ReturnDocument.AFTER)
        if not res:
            return _err("The user doesn't have that many Edollers.", 409)
        balance = int(res.get("coins", 0))
    else:
        await coins_collection.update_one({"user_id": uid}, {"$inc": {"coins": amount}}, upsert=True)
        balance = await get_balance(uid)
    await _audit(request, "coins", f"{amount:+,} to {uid}")
    return web.json_response({"balance": balance})


async def api_admin_ban(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    body = await _body(request)
    try:
        uid = int(body.get("id"))
    except (TypeError, ValueError):
        return _err("Invalid request.")
    if uid == OWNER_ID or str(uid) in {str(x) for x in (sudo_users or [])}:
        return _err("You can't ban the owner or a sudo user.", 403)
    if body.get("banned"):
        doc = await user_collection.find_one({"id": uid}, {"first_name": 1, "username": 1}) or {}
        await banned_users.update_one(
            {"user_id": uid},
            {"$set": {"user_id": uid, "first_name": doc.get("first_name"), "username": doc.get("username"),
                      "banned_by": request["user"]["id"]}}, upsert=True)
    else:
        await banned_users.delete_one({"user_id": uid})
    await _audit(request, "ban" if body.get("banned") else "unban", str(uid))
    return web.json_response({"banned": bool(body.get("banned"))})


async def api_admin_codes(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    out = []
    for d in await redeem_codes.find({}).sort("created_at", -1).limit(30).to_list(30):
        cd = d.get("character_data") or {}
        out.append({"code": d.get("code"), "kind": "waifu", "label": cd.get("name", "Unknown"),
                    "used": len(d.get("redeemed_by", [])), "max": int(d.get("max_uses", 0)),
                    "at": d.get("created_at", 0)})
    for d in await webapp_codes.find({}).sort("created_at", -1).limit(30).to_list(30):
        out.append({"code": d.get("code"), "kind": "coins", "label": f"${int(d.get('coins', 0)):,}",
                    "used": len(d.get("redeemed_by", [])), "max": int(d.get("max_uses", 0)),
                    "at": d.get("created_at", 0)})
    out.sort(key=lambda x: x["at"], reverse=True)
    return web.json_response({"codes": out[:40]})


async def api_admin_code_create(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    body = await _body(request)
    try:
        max_uses = int(body.get("max_uses", 0))
    except (TypeError, ValueError):
        return _err("Enter a valid number of uses.")
    if not 0 <= max_uses <= 1_000_000:
        return _err("Uses must be 0 (unlimited) or more.")
    kind = body.get("kind")
    doc = {"created_by": request["user"]["id"], "created_at": int(time.time()),
           "max_uses": max_uses, "redeemed_by": []}
    if kind == "waifu":
        char = await collection.find_one({"id": str(body.get("waifu_id", ""))})
        if not char:
            return _err("Waifu not found.", 404)
        doc.update({"character_id": str(char.get("id")), "character_data": char})
        col, label = redeem_codes, char.get("name", "Waifu")
    elif kind == "coins":
        try:
            amount = int(body.get("amount"))
        except (TypeError, ValueError):
            return _err("Enter a valid amount.")
        if not 1 <= amount <= ADMIN_MAX_GRANT:
            return _err(f"Amount must be between 1 and {ADMIN_MAX_GRANT:,}.")
        doc["coins"] = amount
        col, label = webapp_codes, f"${amount:,}"
    else:
        return _err("Choose a code type.")
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    for _ in range(10):
        code = "".join(secrets.choice(alphabet) for _ in range(10))
        if not await redeem_codes.find_one({"code": code}) and not await webapp_codes.find_one({"code": code}):
            doc["code"] = code
            await col.insert_one(doc)
            await _audit(request, "code", f"{code} · {label} · uses {max_uses or 'unlimited'}")
            return web.json_response({"code": code, "label": label, "kind": kind})
    return _err("Could not generate a code. Try again.", 500)


async def api_admin_code_delete(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    code = str((await _body(request)).get("code", "")).strip().upper()
    n = (await redeem_codes.delete_one({"code": code})).deleted_count + \
        (await webapp_codes.delete_one({"code": code})).deleted_count
    if n:
        await _audit(request, "code-delete", code)
    return web.json_response({"ok": bool(n)})


async def api_admin_audit(request: web.Request):
    if not request["admin"]:
        return _err("Admins only.", 403)
    rows = await audit_col.find({}).sort("at", -1).limit(15).to_list(15)
    return web.json_response({"items": [{"at": r.get("at", 0), "admin": r.get("admin", ""),
                                         "action": r.get("action", ""), "detail": r.get("detail", "")} for r in rows]})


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
        web.get("/api/daily", api_daily),
        web.post("/api/daily/claim", api_daily_claim),
        web.post("/api/redeem", api_redeem),
        web.get("/api/admin/stats", api_admin_stats),
        web.get("/api/admin/user", api_admin_user),
        web.post("/api/admin/coins", api_admin_coins),
        web.post("/api/admin/ban", api_admin_ban),
        web.get("/api/admin/codes", api_admin_codes),
        web.post("/api/admin/codes/create", api_admin_code_create),
        web.post("/api/admin/codes/delete", api_admin_code_delete),
        web.get("/api/admin/audit", api_admin_audit),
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
