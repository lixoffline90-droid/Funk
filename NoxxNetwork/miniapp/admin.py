"""Owner / sudo tools. Every route calls ``need_admin`` and every change is audit-logged."""
import re
import uuid

from .deps import (OWNER_ID, admin_log_col, banned_groups_col, banned_users_col, banners_col, coins_col,
                   collection, daily_col, groups_col, is_admin, market_col, market_txn_col, pm_users_col,
                   settings_col, shop_items, user_collection)
from .market import cancel_listing, market_item
from .tiers import card
from .util import (ApiError, body, clean_color, clean_str, clean_url, credit, get_balance, now, ok,
                   page_arg, pages, text_arg, to_int, user_lock)
from .daily import today

MAX_PRICE = 10_000_000
MAX_COIN_CHANGE = 100_000_000


def need_admin(request):
    if not request["admin"]:
        raise ApiError("Admins only.", 403)


async def log(request, action: str, detail: str):
    u = request["user"]
    try:
        await admin_log_col.insert_one({"ts": now(), "admin_id": u["id"], "admin_name": clean_str(u.get("first_name"), 64),
                                        "action": action, "detail": detail[:300]})
    except Exception:
        pass


async def api_stats(request):
    need_admin(request)
    agg = await coins_col.aggregate([{"$group": {"_id": None, "s": {"$sum": "$coins"}}}]).to_list(1)
    sales = await market_txn_col.aggregate([{"$group": {"_id": None, "n": {"$sum": 1}, "v": {"$sum": "$amount"}}}]).to_list(1)
    users = max(await user_collection.estimated_document_count(), await pm_users_col.estimated_document_count())
    return ok(users=users, groups=len(await groups_col.distinct("group_id")),
              characters=await collection.estimated_document_count(),
              banned_users=await banned_users_col.count_documents({}),
              banned_groups=await banned_groups_col.count_documents({}),
              coins_total=int(agg[0]["s"]) if agg else 0,
              listings_active=await market_col.count_documents({"status": "ACTIVE"}),
              sales_total=sales[0]["n"] if sales else 0, sales_volume=int(sales[0]["v"]) if sales else 0,
              claims_today=await daily_col.count_documents({"last_day": today()}),
              shop_items=await shop_items.count_documents({"active": True}),
              banners=await banners_col.count_documents({}))


# ── shop ──────────────────────────────────────────────────────────────
async def api_catalog(request):
    need_admin(request)
    q = text_arg(request, "q")
    if len(q) < 2:
        return ok(items=[])
    rx = {"$regex": re.escape(q), "$options": "i"}
    rows = await collection.find({"$or": [{"name": rx}, {"anime": rx}, {"id": q}]}).limit(12).to_list(12)
    ids = [str(r.get("id")) for r in rows]
    in_shop = {r["waifu_id"]: int(r.get("price", 0)) async for r in shop_items.find({"waifu_id": {"$in": ids}, "active": True})}
    return ok(items=[{**card(r), "in_shop": str(r.get("id")) in in_shop, "price": in_shop.get(str(r.get("id")))} for r in rows])


async def api_shop_add(request):
    need_admin(request)
    data = await body(request)
    wid = str(data.get("id", ""))[:40]
    price = to_int(data.get("price"))
    if price is None or not 1 <= price <= MAX_PRICE:
        raise ApiError(f"Price must be between 1 and {MAX_PRICE:,}.")
    char = await collection.find_one({"id": wid})
    if not char:
        raise ApiError("Waifu not found.", 404)
    await shop_items.update_one({"waifu_id": wid}, {
        "$set": {"waifu_id": wid, "name": char.get("name"), "anime": char.get("anime"), "rarity": char.get("rarity"),
                 "img_url": char.get("img_url"), "price": price, "active": True, "added_by": request["user"]["id"]},
        "$setOnInsert": {"created_at": now()}}, upsert=True)
    await log(request, "shop.add", f"{char.get('name')} ({wid}) @ {price}")
    return ok(ok=True)


async def api_shop_remove(request):
    need_admin(request)
    wid = str((await body(request)).get("id", ""))[:40]
    res = await shop_items.delete_one({"waifu_id": wid})
    await log(request, "shop.remove", wid)
    return ok(ok=bool(res.deleted_count))


# ── banners ───────────────────────────────────────────────────────────
def _banner_view(r):
    return {"id": r["id"], "title": r.get("title", ""), "subtitle": r.get("subtitle", ""), "img": r.get("img", ""),
            "link": r.get("link", ""), "cta": r.get("cta", ""), "accent": r.get("accent", ""),
            "active": bool(r.get("active", True)), "order": int(r.get("order", 0)), "expires_at": int(r.get("expires_at") or 0)}


async def api_banners(request):
    need_admin(request)
    rows = await banners_col.find({}).sort("order", 1).to_list(100)
    return ok(items=[_banner_view(r) for r in rows])


async def api_banner_save(request):
    need_admin(request)
    d = await body(request)
    title = clean_str(d.get("title"), 60)
    if not title:
        raise ApiError("Title is required.")
    doc = {"title": title, "subtitle": clean_str(d.get("subtitle"), 120), "img": clean_url(d.get("img")),
           "link": clean_url(d.get("link"), allow_tab=True), "cta": clean_str(d.get("cta"), 24),
           "accent": clean_color(d.get("accent")), "active": bool(d.get("active", True)),
           "order": max(-1000, min(1000, to_int(d.get("order"), 0) or 0)),
           "expires_at": max(0, to_int(d.get("expires_at"), 0) or 0)}
    bid = clean_str(d.get("id"), 16)
    if bid:
        res = await banners_col.update_one({"id": bid}, {"$set": doc})
        if not res.matched_count:
            raise ApiError("Banner not found.", 404)
    else:
        if await banners_col.count_documents({}) >= 30:
            raise ApiError("Too many banners. Delete an old one first.")
        bid = uuid.uuid4().hex[:10]
        await banners_col.insert_one({"id": bid, "created_at": now(), **doc})
    await log(request, "banner.save", f"{bid} {title}")
    return ok(ok=True, id=bid)


async def api_banner_delete(request):
    need_admin(request)
    bid = clean_str((await body(request)).get("id"), 16)
    res = await banners_col.delete_one({"id": bid})
    await log(request, "banner.delete", bid)
    return ok(ok=bool(res.deleted_count))


# ── users ─────────────────────────────────────────────────────────────
async def _find_user(q: str):
    q = q.strip().lstrip("@")
    if not q:
        raise ApiError("Enter a user ID or @username.")
    uid = to_int(q)
    if uid is None:
        rx = {"$regex": f"^{re.escape(q)}$", "$options": "i"}
        doc = await user_collection.find_one({"username": rx}) or await settings_col.find_one({"username": rx})
        if not doc:
            raise ApiError("User not found.", 404)
        uid = doc.get("id", doc.get("user_id"))
    return uid


async def api_user(request):
    need_admin(request)
    uid = await _find_user(text_arg(request, "q", 64))
    udoc = await user_collection.find_one({"id": uid}, {"first_name": 1, "username": 1, "characters.id": 1})
    sdoc = await settings_col.find_one({"user_id": uid}) or {}
    if not udoc and not sdoc and not await coins_col.find_one({"user_id": uid}):
        raise ApiError("User not found.", 404)
    daily = await daily_col.find_one({"user_id": uid}) or {}
    return ok(id=uid, name=(udoc or {}).get("first_name") or sdoc.get("name") or "Collector",
              username=(udoc or {}).get("username") or sdoc.get("username"), balance=await get_balance(uid),
              waifus=len((udoc or {}).get("characters", [])),
              banned=bool(await banned_users_col.find_one({"user_id": uid})), streak=int(daily.get("best", 0)),
              listings=await market_col.count_documents({"seller_id": uid, "status": "ACTIVE"}))


async def api_user_coins(request):
    need_admin(request)
    d = await body(request)
    uid, amount = to_int(d.get("id")), to_int(d.get("amount"))
    if uid is None or amount is None or amount == 0 or abs(amount) > MAX_COIN_CHANGE:
        raise ApiError(f"Amount must be a non-zero number up to {MAX_COIN_CHANGE:,}.")
    async with user_lock(uid):
        if amount > 0:
            await credit(uid, amount, "admin")
        else:
            take = min(-amount, await get_balance(uid))
            if take:
                await coins_col.update_one({"user_id": uid, "coins": {"$gte": take}}, {"$inc": {"coins": -take}})
        bal = await get_balance(uid)
    await log(request, "coins", f"{uid} {amount:+,} -> {bal:,}")
    return ok(balance=bal)


async def api_user_ban(request):
    need_admin(request)
    d = await body(request)
    uid = to_int(d.get("id"))
    if uid is None:
        raise ApiError("Invalid user ID.")
    if is_admin(uid):
        raise ApiError("You can't ban the owner or a sudo user.", 403)
    if d.get("ban"):
        await banned_users_col.update_one({"user_id": uid}, {"$set": {
            "user_id": uid, "reason": clean_str(d.get("reason"), 200) or "Banned from Mini App",
            "banned_by": request["user"]["id"], "banned_at": now()}}, upsert=True)
    else:
        await banned_users_col.delete_one({"user_id": uid})
    await log(request, "ban" if d.get("ban") else "unban", str(uid))
    return ok(ok=True, banned=bool(d.get("ban")))


# ── listings / log ────────────────────────────────────────────────────
async def api_listings(request):
    need_admin(request)
    page = page_arg(request)
    total = await market_col.count_documents({"status": "ACTIVE"})
    rows = await market_col.find({"status": "ACTIVE"}).sort("created_at", -1).skip((page - 1) * 15).limit(15).to_list(15)
    return ok(items=[{**market_item(r, 0), "seller_id": r.get("seller_id")} for r in rows],
              page=page, pages=pages(total, 15), total=total)


async def api_listing_cancel(request):
    need_admin(request)
    lid = str((await body(request)).get("listing_id", "")).upper()[:20]
    res = await cancel_listing(lid, None)
    await log(request, "listing.cancel", lid)
    return ok(res)


async def api_log(request):
    need_admin(request)
    rows = await admin_log_col.find({}).sort("ts", -1).limit(50).to_list(50)
    return ok(items=[{k: r.get(k) for k in ("ts", "admin_id", "admin_name", "action", "detail")} for r in rows])
