"""Public profiles, avatars and friends."""
import re
import time

from aiohttp import web
from pymongo.errors import DuplicateKeyError

from . import badges, styles
from .admin import _find_user
from .deps import (BOT_USERNAME, application, coins_col, daily_col, friends_col, guild_members_col, guilds_col,
                   profile_views_col, settings_col, user_collection)
from .tiers import TIERS, card, tier_of
from .util import ApiError, RateLimiter, body, clean_str, ok, text_arg, to_int, now

MAX_FRIENDS = 50
_names: dict = {}


async def names(ids: list[int]) -> dict[int, dict]:
    ids = list({int(i) for i in ids})
    out: dict[int, dict] = {}
    async for s in settings_col.find({"user_id": {"$in": ids}}, {"user_id": 1, "name": 1, "username": 1, "profile_style": 1}):
        out[s["user_id"]] = {"name": s.get("name") or "", "username": s.get("username"), "style": s.get("profile_style", "default")}
    miss = [i for i in ids if not out.get(i, {}).get("name")]
    if miss:
        async for u in user_collection.find({"id": {"$in": miss}}, {"id": 1, "first_name": 1, "username": 1}):
            o = out.setdefault(u["id"], {"style": "default"})
            o["name"] = u.get("first_name") or "Collector"
            o["username"] = o.get("username") or u.get("username")
    for i in ids:
        out.setdefault(i, {"name": "Collector", "username": None, "style": "default"})
        out[i]["name"] = out[i].get("name") or "Collector"
    return out


async def _counts(ids: list[int]) -> dict[int, int]:
    rows = await user_collection.aggregate([{"$match": {"id": {"$in": ids}}},
                                            {"$project": {"id": 1, "n": {"$size": {"$ifNull": ["$characters", []]}}}}]).to_list(len(ids) + 1)
    return {r["id"]: r["n"] for r in rows}


# ── avatar (proxied so the share card canvas is never tainted) ────────
_AV: dict[int, tuple[float, bytes]] = {}
AV_LIMIT = RateLimiter(60, 60)


async def api_avatar(request):
    uid = to_int(request.query.get("id"))
    if uid is None:
        raise ApiError("Bad id.")
    if AV_LIMIT.check(request["user"]["id"]):
        raise ApiError("Slow down.", 429, "rate_limited")
    hit = _AV.get(uid)
    if not hit or time.time() - hit[0] > 3600:
        data = b""
        try:
            ph = await application.bot.get_user_profile_photos(uid, limit=1)
            if ph.total_count:
                f = await application.bot.get_file(ph.photos[0][0].file_id)      # smallest size is plenty
                data = bytes(await f.download_as_bytearray())
        except Exception:
            data = b""
        if len(_AV) > 2000:
            _AV.clear()
        hit = _AV[uid] = (time.time(), data)
    if not hit[1]:
        raise web.HTTPNotFound()
    return web.Response(body=hit[1], content_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


# ── public profile ────────────────────────────────────────────────────
async def friend_state(a: int, b: int) -> str:
    if a == b:
        return "self"
    r = await friends_col.find_one({"a": min(a, b), "b": max(a, b)})
    if not r:
        return "none"
    return "friends" if r["status"] == "accepted" else ("sent" if r["from"] == a else "received")


async def api_user_profile(request):
    viewer = request["user"]["id"]
    uid = to_int(request.query.get("id"))
    if uid is None:
        raise ApiError("User not found.", 404)
    s = await settings_col.find_one({"user_id": uid})
    u = await user_collection.find_one({"id": uid}, {"first_name": 1, "username": 1, "characters": 1})
    if not s and not u and not await coins_col.find_one({"user_id": uid}):
        raise ApiError("User not found.", 404)
    nm = (await names([uid]))[uid]
    mem = await guild_members_col.find_one({"user_id": uid})
    g = await guilds_col.find_one({"id": mem["guild_id"]}) if mem else None
    base = {"id": uid, "name": nm["name"], "username": nm["username"], "friend": await friend_state(viewer, uid),
            "guild": {"id": g["id"], "name": g["name"], "color": g.get("color", "")} if g else None}
    pub = (s or {}).get("public_profile", True) or viewer == uid
    if not pub:
        return ok({**base, "private": True})
    bal = int((await coins_col.find_one({"user_id": uid}) or {}).get("coins", 0))
    rank = await coins_col.count_documents({"coins": {"$gt": bal}}) + 1
    daily = await daily_col.find_one({"user_id": uid}) or {}
    chars = (u or {}).get("characters", [])
    by_id = {str(c.get("id")): c for c in chars}
    fav = [card(by_id[i]) for i in (s or {}).get("favourites", []) if i in by_id][:3]
    views = await badges.stored_views(uid)
    pinned_ids = (s or {}).get("pinned_badges", [])
    pinned = [v for i in pinned_ids for v in views if v["id"] == i and v["unlocked"]]
    style = (s or {}).get("profile_style", "default")
    tiers = {k: 0 for k in TIERS}
    best = None
    for c in chars:
        tr = tier_of(c.get("rarity"))
        tiers[tr] = tiers.get(tr, 0) + 1
        if tr != "event" and (best is None or TIERS.index(tr) > TIERS.index(tier_of(best.get("rarity")))):
            best = c
    seen = 0
    if viewer != uid:                                                   # unique visitors per day
        try:
            await profile_views_col.insert_one({"user_id": uid, "viewer": viewer, "day": now() // 86400})
        except DuplicateKeyError:
            pass
    seen = await profile_views_col.count_documents({"user_id": uid})
    joined = (s or {}).get("_id").generation_time.timestamp() if (s or {}).get("_id") else 0
    mutual = 0
    if viewer != uid:
        fv = {r["b"] if r["a"] == viewer else r["a"] async for r in friends_col.find({"$or": [{"a": viewer}, {"b": viewer}], "status": "accepted"})}
        mutual = await friends_col.count_documents({"$or": [{"a": uid, "b": {"$in": list(fv)}}, {"b": uid, "a": {"$in": list(fv)}}], "status": "accepted"}) if fv else 0
    return ok({**base, "private": False, "rank": rank, "waifus": len(chars), "streak": int(daily.get("best", 0)),
               "tiers": tiers, "rarest": card(best) if best else None, "joined": int(joined), "views": seen, "mutual": mutual,
               "badges_total": len(views), "favourites": fav, "badges": pinned, "badges_unlocked": sum(1 for v in views if v["unlocked"]),
               "style": style if style in styles.IDS else "default",
               "link": f"https://t.me/{(BOT_USERNAME or '').lstrip('@')}?start=u_{uid}"})


# ── friends ───────────────────────────────────────────────────────────
async def api_friends(request):
    uid = request["user"]["id"]
    rows = await friends_col.find({"$or": [{"a": uid}, {"b": uid}]}).sort("created_at", -1).to_list(200)
    other = lambda r: r["b"] if r["a"] == uid else r["a"]
    ids = [other(r) for r in rows]
    nm, cnt = await names(ids), await _counts(ids)
    rank_rows = {}
    def item(r):
        i = other(r)
        return {"id": i, "name": nm[i]["name"], "username": nm[i]["username"], "style": nm[i]["style"], "waifus": cnt.get(i, 0)}
    fr = [item(r) for r in rows if r["status"] == "accepted"]
    inc = [item(r) for r in rows if r["status"] == "pending" and r["from"] != uid]
    out = [item(r) for r in rows if r["status"] == "pending" and r["from"] == uid]
    return ok(friends=fr, incoming=inc, outgoing=out, max=MAX_FRIENDS)


FR_LIMIT = RateLimiter(15, 60)


async def api_friend_request(request):
    u = request["user"]
    uid = u["id"]
    if FR_LIMIT.check(uid):
        raise ApiError("Slow down a little.", 429, "rate_limited")
    q = clean_str((await body(request)).get("q"), 64)
    target = await _find_user(q)
    if target == uid:
        raise ApiError("You can't add yourself.", 400, "self_friend")
    if not (await settings_col.find_one({"user_id": target}, {"_id": 1}) or await user_collection.find_one({"id": target}, {"_id": 1})):
        raise ApiError("User not found.", 404)
    a, b = min(uid, target), max(uid, target)
    cur = await friends_col.find_one({"a": a, "b": b})
    if cur:
        if cur["status"] == "pending" and cur["from"] == target:                     # they already asked: accept
            await friends_col.update_one({"a": a, "b": b}, {"$set": {"status": "accepted", "since": now()}})
            return ok(status="friends")
        raise ApiError("Already friends." if cur["status"] == "accepted" else "Request already sent.", 409, "already_friends")
    if await friends_col.count_documents({"$or": [{"a": uid}, {"b": uid}], "status": "accepted"}) >= MAX_FRIENDS:
        raise ApiError("Your friend list is full.", 409, "friends_full")
    try:
        await friends_col.insert_one({"a": a, "b": b, "from": uid, "status": "pending", "created_at": now()})
    except DuplicateKeyError:
        raise ApiError("Request already sent.", 409, "already_friends")
    try:
        await application.bot.send_message(target, f"👋 {u.get('first_name', 'Someone')} sent you a friend request in Waifu Catcher!")
    except Exception:
        pass
    return ok(status="sent")


async def api_friend_respond(request):
    uid = request["user"]["id"]
    d = await body(request)
    other = to_int(d.get("id"))
    if other is None:
        raise ApiError("User not found.", 404)
    a, b = min(uid, other), max(uid, other)
    cur = await friends_col.find_one({"a": a, "b": b, "status": "pending", "from": other})
    if not cur:
        raise ApiError("No such request.", 404)
    if d.get("accept"):
        if await friends_col.count_documents({"$or": [{"a": uid}, {"b": uid}], "status": "accepted"}) >= MAX_FRIENDS:
            raise ApiError("Your friend list is full.", 409, "friends_full")
        await friends_col.update_one({"a": a, "b": b}, {"$set": {"status": "accepted", "since": now()}})
    else:
        await friends_col.delete_one({"a": a, "b": b})
    return ok(ok=True)


async def api_friend_remove(request):
    uid = request["user"]["id"]
    other = to_int((await body(request)).get("id"))
    if other is None:
        raise ApiError("User not found.", 404)
    await friends_col.delete_one({"a": min(uid, other), "b": max(uid, other)})
    return ok(ok=True)
