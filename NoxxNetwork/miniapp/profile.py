"""/api/me, settings, own-waifu picker, home feed, leaderboard."""
import asyncio
import re
import time

from . import analytics, badges, daily, events, mail, rewards, styles
from .deps import (banned_groups_col, groups_col, friends_col, LOGGER, BOT_USERNAME, SUPPORT_CHAT, UPDATE_CHAT, banners_col, coins_col, collection,
                   daily_col, is_admin, market_col, market_locks_col, settings_col, user_collection)
from .games import mines_config
from .tiers import card
from .util import ApiError, body, clean_str, get_balance, ok, page_arg, pages, text_arg, to_int
import os

THEMES = ("auto", "sage", "sakura", "midnight", "neon", "sunset", "amoled")
LANGS = ("en", "hi", "uz", "ru", "es", "id", "tr")
FX = ("full", "shimmer", "sparkle", "ring", "lite")
PAGE = 20


def _settings_view(doc: dict | None) -> dict:
    d = doc or {}
    return {"theme": d.get("theme") if d.get("theme") in THEMES else "auto",
            "lang": d.get("lang") if d.get("lang") in LANGS else None,
            "fx": d.get("fx") if d.get("fx") in FX else "full",
            "fullscreen": bool(d.get("fullscreen", False)),
            "favourites": list(d.get("favourites", []))[:3],
            "pinned_badges": list(d.get("pinned_badges", []))[:3],
            "profile_style": d.get("profile_style") if d.get("profile_style") in styles.IDS else "default",
            "public_profile": bool(d.get("public_profile", True))}


async def _owned_cards(uid: int, ids: list[str]) -> list[dict]:
    if not ids:
        return []
    doc = await user_collection.find_one({"id": uid}, {"characters": 1}) or {}
    by_id = {str(c.get("id")): c for c in doc.get("characters", [])}
    return [card(by_id[i]) for i in ids if i in by_id]


def _pinned(views: list[dict], ids: list[str]) -> list[dict]:
    by = {v["id"]: v for v in views}
    return [by[i] for i in ids if i in by and by[i]["unlocked"]]


async def api_me(request):
    u = request["user"]
    uid = u["id"]
    sdoc, bal, n_chars, d_view, views = await asyncio.gather(
        settings_col.find_one({"user_id": uid}),
        get_balance(uid),
        user_collection.aggregate(
            [{"$match": {"id": uid}}, {"$project": {"n": {"$size": {"$ifNull": ["$characters", []]}}}}]).to_list(1),
        daily.get_view(uid),
        badges.stored_views(uid),
    )
    ref = None
    sp = u.get("_start", "")
    if sdoc is None and sp.startswith("ref_") and sp[4:].isdigit():
        try:
            ref = await rewards.try_claim_referral(uid, int(sp[4:]), clean_str(u.get("first_name"), 40))
        except Exception as exc:
            LOGGER.warning("[webapp] referral failed: %s", exc)
        if ref:
            bal = await get_balance(uid)
    sett = _settings_view(sdoc)
    rank, fav, _ = await asyncio.gather(
        coins_col.count_documents({"coins": {"$gt": bal}}),
        _owned_cards(uid, sett["favourites"]),
        settings_col.update_one(
            {"user_id": uid},
            {"$set": {"name": clean_str(u.get("first_name"), 64), "username": u.get("username"),
                      "last_seen": int(time.time())}, "$setOnInsert": {"user_id": uid}}, upsert=True),
    )
    analytics.touch(uid)
    badges.refresh_later(uid, bal)                 # unlock check runs in the background
    return ok({
        "id": uid, "name": u.get("first_name", "Collector"), "username": u.get("username"),
        "photo": u.get("photo_url"), "balance": bal, "rank": rank + 1,
        "waifus": n_chars[0]["n"] if n_chars else 0,
        "admin": request["admin"],
        "bot": (BOT_USERNAME or "").lstrip("@"), "support": (SUPPORT_CHAT or "").lstrip("@"),
        "updates": (UPDATE_CHAT or "").lstrip("@"), "privacy_url": os.getenv("PRIVACY_URL", "").strip(),
        "market_tax": 0.05,
        "settings": sett, "favourites": fav, "daily": d_view,
        "badges": badges.summary(views), "pinned": _pinned(views, sett["pinned_badges"]),
        "mines": mines_config(),
        "referral_bonus": ref["invited_reward"] if ref else 0,
        "mail_unread": await mail.unread(uid),
        "friend_requests": await friends_col.count_documents({"$or": [{"a": uid}, {"b": uid}], "status": "pending", "from": {"$ne": uid}}),
    })


async def api_styles(request):
    return ok(items=await styles.listing(request["user"]["id"]))


async def api_settings(request):
    uid = request["user"]["id"]
    data = await body(request)
    upd: dict = {}
    if "theme" in data:
        if data["theme"] not in THEMES:
            raise ApiError("Unknown theme.")
        upd["theme"] = data["theme"]
    if "lang" in data:
        if data["lang"] not in LANGS:
            raise ApiError("Unknown language.")
        upd["lang"] = data["lang"]
    if "fx" in data:
        if data["fx"] not in FX:
            raise ApiError("Unknown fx mode.")
        upd["fx"] = data["fx"]
    if "fullscreen" in data:
        upd["fullscreen"] = bool(data["fullscreen"])
    if "favourites" in data:
        ids = data["favourites"]
        if not isinstance(ids, list):
            raise ApiError("favourites must be a list.")
        ids = list(dict.fromkeys(str(i)[:40] for i in ids))[:3]
        owned = {c["id"] for c in await _owned_cards(uid, ids)}
        if any(i not in owned for i in ids):
            raise ApiError("You can only showcase waifus you own.", 400)
        upd["favourites"] = ids
    if "pinned_badges" in data:
        ids = data["pinned_badges"]
        if not isinstance(ids, list):
            raise ApiError("pinned_badges must be a list.")
        ids = list(dict.fromkeys(str(i)[:40] for i in ids))[:3]
        views, _ = await badges.sync(uid)
        ok_ids = {v["id"] for v in views if v["unlocked"]}
        if any(i not in ok_ids for i in ids):
            raise ApiError("You can only pin badges you have unlocked.", 400)
        upd["pinned_badges"] = ids
    if "public_profile" in data:
        upd["public_profile"] = bool(data["public_profile"])
    if "profile_style" in data:
        if not await styles.can_use(uid, data["profile_style"]):
            raise ApiError("That style is locked.", 403, "style_locked")
        upd["profile_style"] = data["profile_style"]
    if upd:
        await settings_col.update_one({"user_id": uid}, {"$set": upd, "$setOnInsert": {"user_id": uid}}, upsert=True)
    sett = _settings_view(await settings_col.find_one({"user_id": uid}))
    views, _ = await badges.sync(uid)
    return ok({"settings": sett, "favourites": await _owned_cards(uid, sett["favourites"]),
               "pinned": _pinned(views, sett["pinned_badges"])})


async def api_mywaifus(request):
    uid = request["user"]["id"]
    q = text_arg(request, "q").lower()
    sellable = request.query.get("sellable") == "1"
    doc = await user_collection.find_one({"id": uid}, {"characters": 1}) or {}
    locked = {d["waifu_id"] async for d in market_locks_col.find({"seller_id": uid})}
    merged: dict[str, dict] = {}
    for c in doc.get("characters", []):
        cid = str(c.get("id"))
        if cid in merged:
            merged[cid]["qty"] += 1
        else:
            merged[cid] = {**card(c), "qty": 1, "listed": cid in locked}
    items = [m for m in merged.values()
             if (not q or q in m["name"].lower() or q in m["anime"].lower() or q == m["id"])
             and not (sellable and m["listed"])]
    items.sort(key=lambda m: (m["name"].lower(), m["id"]))
    page = page_arg(request)
    return ok({"items": items[(page - 1) * PAGE: page * PAGE], "page": page,
               "pages": pages(len(items), PAGE), "total": len(items)})


async def api_badges(request):
    views, _ = await badges.sync(request["user"]["id"])
    return ok({"badges": views, **badges.summary(views)})


async def api_badge_claim(request):
    bid = str((await body(request)).get("id", ""))
    return ok(await badges.claim(request["user"]["id"], bid))


async def api_daily_claim(request):
    uid = request["user"]["id"]
    res = await daily.claim(uid)
    _, new = await badges.sync(uid)
    res["new_badges"] = new
    return ok(res)


async def api_home(request):
    from .market import market_item          # local import avoids a cycle
    t = int(time.time())
    uid = request["user"]["id"]
    rows, latest, d_view, n_users, n_waifus, evs = await asyncio.gather(
        banners_col.find({"active": True, "$or": [{"expires_at": 0}, {"expires_at": {"$gt": t}},
                                                   {"expires_at": None}]}).sort("order", 1).to_list(10),
        market_col.find({"status": "ACTIVE"}).sort("created_at", -1).limit(6).to_list(6),
        daily.get_view(uid),
        user_collection.estimated_document_count(),
        collection.estimated_document_count(),
        events.home_events(),
    )
    banners = [{k: r.get(k, "") for k in ("id", "title", "subtitle", "img", "link", "cta", "accent")} for r in rows]
    return ok({"banners": banners, "daily": d_view, "events": evs,
               "stats": {"users": n_users, "waifus_total": n_waifus},
               "latest_market": [market_item(r, uid) for r in latest]})


async def api_leaderboard(request):
    uid = request["user"]["id"]
    kind = request.query.get("kind", "coins")
    if kind == "groups":        # bot ke /TopGroups wala data
        banned = await banned_groups_col.distinct("chat_id")
        rows = await groups_col.find({"group_id": {"$nin": banned}}).sort("count", -1).limit(20).to_list(20)
        return ok(top=[{"name": g.get("group_name") or "Group", "score": int(g.get("count", 0)), "me": False}
                       for g in rows], me=None)
    if kind not in ("coins", "waifus", "streak"):
        raise ApiError("Unknown leaderboard.")
    names: dict[int, str] = {}

    async def fill(ids):
        async for d in user_collection.find({"id": {"$in": ids}}, {"id": 1, "first_name": 1}):
            names[d["id"]] = d.get("first_name") or "Collector"
        async for d in settings_col.find({"user_id": {"$in": ids}}, {"user_id": 1, "name": 1}):
            if d.get("name"):
                names[d["user_id"]] = d["name"]

    if kind == "waifus":
        rows = await user_collection.aggregate([
            {"$project": {"id": 1, "n": {"$size": {"$ifNull": ["$characters", []]}}}},
            {"$sort": {"n": -1}}, {"$limit": 20}]).to_list(20)
        pairs = [(r["id"], r["n"]) for r in rows]
        mine = await user_collection.aggregate(
            [{"$match": {"id": uid}}, {"$project": {"n": {"$size": {"$ifNull": ["$characters", []]}}}}]).to_list(1)
        score = mine[0]["n"] if mine else 0
        agg = await user_collection.aggregate([
            {"$project": {"n": {"$size": {"$ifNull": ["$characters", []]}}}},
            {"$match": {"n": {"$gt": score}}}, {"$count": "c"}]).to_list(1)
        rank = (agg[0]["c"] if agg else 0) + 1
    elif kind == "streak":
        rows = await daily_col.find({}, {"user_id": 1, "best": 1}).sort("best", -1).limit(20).to_list(20)
        pairs = [(r["user_id"], int(r.get("best", 0))) for r in rows]
        mine = await daily_col.find_one({"user_id": uid}) or {}
        score = int(mine.get("best", 0))
        rank = await daily_col.count_documents({"best": {"$gt": score}}) + 1
    else:
        rows = await coins_col.find({}, {"user_id": 1, "coins": 1}).sort("coins", -1).limit(20).to_list(20)
        pairs = [(r["user_id"], int(r.get("coins", 0))) for r in rows]
        score = await get_balance(uid)
        rank = await coins_col.count_documents({"coins": {"$gt": score}}) + 1
    await fill([p[0] for p in pairs])
    top = [{"id": i, "name": names.get(i, "Collector"), "score": s, "me": i == uid, "photo": None} for i, s in pairs]
    return ok({"kind": kind, "top": top, "me": {"rank": rank, "score": score}})
