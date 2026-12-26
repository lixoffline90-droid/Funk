"""Marketplace (same collections/locks/tax as the chat commands in modules/Marketplace.py)."""
import random
import re
import secrets
import string

from pymongo import ReturnDocument

from . import wishlist
from .deps import (LOGGER, MARKET_MAX_PRICE, MARKET_MIN_PRICE, MARKET_TAX_RATE, application, coins_col,
                   market_col, market_locks_col, market_stats_col, market_txn_col, user_collection)
from .tiers import TIERS, card, tier_of
from .util import ApiError, body, debit, get_balance, now, ok, page_arg, pages, text_arg, to_int, user_lock

PAGE = 12


def _listing_card(r: dict) -> dict:
    snap = r.get("waifu_snapshot") or {}
    return card({"id": r.get("waifu_id"), "name": r.get("waifu_name") or snap.get("name"),
                 "anime": r.get("waifu_anime") or snap.get("anime"),
                 "rarity": r.get("waifu_rarity") or snap.get("rarity"),
                 "img_url": r.get("waifu_img_url") or snap.get("img_url")})


def market_item(r: dict, uid: int) -> dict:
    return {"listing_id": r["listing_id"], "card": _listing_card(r), "price": int(r.get("price", 0)),
            "seller": {"id": r.get("seller_id"), "name": r.get("seller_first_name") or "Collector"},
            "mine": r.get("seller_id") == uid, "created_at": r.get("created_at")}


def _tax(price: int) -> int:
    return int(round(price * MARKET_TAX_RATE))


async def api_market(request):
    uid = request["user"]["id"]
    page = page_arg(request)
    q = text_arg(request, "q")
    sort = request.query.get("sort", "new")
    tier = request.query.get("tier", "")
    flt: dict = {"status": "ACTIVE"}
    wished = await wishlist.wished_ids(uid)
    if request.query.get("wish") == "1":
        flt["waifu_id"] = {"$in": list(wished) or ["-"]}
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        flt["$or"] = [{"waifu_name": rx}, {"waifu_anime": rx}, {"listing_id": q.upper()}, {"waifu_id": q}]
    order = {"price_asc": [("price", 1)], "price_desc": [("price", -1)]}.get(sort, [("created_at", -1)])
    if tier in TIERS:
        # tier is derived from rarity text, so filter in Python over a bounded window
        rows = await market_col.find(flt).sort(order).limit(2000).to_list(2000)
        rows = [r for r in rows if tier_of(r.get("waifu_rarity")) == tier]
        total = len(rows)
        rows = rows[(page - 1) * PAGE: page * PAGE]
    else:
        total = await market_col.count_documents(flt)
        rows = await market_col.find(flt).sort(order).skip((page - 1) * PAGE).limit(PAGE).to_list(PAGE)
    items = [{**market_item(r, uid), "wished": str(r.get("waifu_id")) in wished} for r in rows]
    return ok({"items": items, "page": page, "pages": pages(total, PAGE),
               "total": total, "tax_rate": MARKET_TAX_RATE})


async def api_market_mine(request):
    uid = request["user"]["id"]
    active = await market_col.find({"seller_id": uid, "status": "ACTIVE"}).sort("created_at", -1).to_list(100)
    sold = await market_col.find({"status": "SOLD", "$or": [{"seller_id": uid}, {"buyer_id": uid}]}
                                 ).sort("sold_at", -1).limit(20).to_list(20)
    history = []
    for r in sold:
        was_seller = r.get("seller_id") == uid
        history.append({"type": "sold" if was_seller else "bought", "card": _listing_card(r),
                        "price": int(r.get("price", 0)),
                        "net": int(r.get("seller_received", 0)) if was_seller else int(r.get("price", 0)),
                        "ts": r.get("sold_at")})
    return ok({"active": [market_item(r, uid) for r in active], "history": history})


async def _lock(seller_id, waifu_id, listing_id):
    await market_locks_col.update_one({"seller_id": seller_id, "waifu_id": waifu_id},
                                      {"$set": {"listing_id": listing_id, "locked_at": now()}}, upsert=True)


async def _unlock(seller_id, waifu_id, listing_id=None):
    q = {"seller_id": seller_id, "waifu_id": waifu_id}
    if listing_id:
        q["listing_id"] = listing_id
    await market_locks_col.delete_one(q)


def _new_listing_id() -> str:
    return "MKT" + "".join(random.choices(string.ascii_uppercase + string.digits, k=4))


async def api_market_sell(request):
    u = request["user"]
    uid = u["id"]
    data = await body(request)
    wid = str(data.get("waifu_id", ""))[:40]
    price = to_int(data.get("price"))
    if price is None or not MARKET_MIN_PRICE <= price <= MARKET_MAX_PRICE:
        raise ApiError(f"Price must be between {MARKET_MIN_PRICE:,} and {MARKET_MAX_PRICE:,}.")
    async with user_lock(uid):
        doc = await user_collection.find_one({"id": uid}, {"characters": 1}) or {}
        char = next((c for c in doc.get("characters", []) if str(c.get("id", "")).strip() == wid), None)
        if not char:
            raise ApiError("You don't own this waifu.", 404)
        if await market_col.find_one({"waifu_id": wid, "status": "ACTIVE"}) or \
                await market_locks_col.find_one({"seller_id": uid, "waifu_id": wid}):
            raise ApiError("This waifu is already listed.", 409)
        snap = {"id": wid, "name": str(char.get("name", "Unknown")), "anime": str(char.get("anime", "")),
                "rarity": str(char.get("rarity", "⚪ Common")), "img_url": str(char.get("img_url", "")),
                "emoji": str(char.get("emoji", "") or "")}
        ts = now()
        listing = None
        for _ in range(10):
            lid = _new_listing_id()
            if not await market_col.find_one({"listing_id": lid}):
                listing = {"listing_id": lid, "seller_id": uid, "seller_username": u.get("username"),
                           "seller_first_name": u.get("first_name"), "waifu_id": wid,
                           "waifu_name": snap["name"], "waifu_anime": snap["anime"],
                           "waifu_rarity": snap["rarity"], "waifu_img_url": snap["img_url"],
                           "waifu_snapshot": snap, "price": price, "tax_rate": MARKET_TAX_RATE,
                           "status": "ACTIVE", "created_at": ts, "updated_at": ts, "sold_at": None,
                           "buyer_id": None}
                break
        if not listing:
            raise ApiError("Try again.", 500)
        try:
            await market_col.insert_one(dict(listing))
        except Exception as exc:
            LOGGER.error("[market] insert failed: %s", exc)
            raise ApiError("Could not list this waifu (already listed?).", 409)
        try:
            await _lock(uid, wid, listing["listing_id"])
        except Exception:
            await market_col.delete_one({"listing_id": listing["listing_id"]})
            raise ApiError("Could not lock the waifu. Try again.", 500)
    tax = _tax(price)
    return ok(listing=market_item(listing, uid), tax=tax, net=price - tax)


async def api_market_cancel(request):
    uid = request["user"]["id"]
    lid = str((await body(request)).get("listing_id", "")).upper()[:20]
    return ok(await cancel_listing(lid, uid))


async def cancel_listing(lid: str, by_uid: int | None):
    """by_uid=None means an admin cancel (any seller)."""
    flt = {"listing_id": lid, "status": "ACTIVE"}
    if by_uid is not None:
        flt["seller_id"] = by_uid
    res = await market_col.find_one_and_update(flt, {"$set": {"status": "CANCELLED", "updated_at": now()}})
    if not res:
        raise ApiError("This listing is not active (or not yours).", 404)
    await _unlock(res["seller_id"], res["waifu_id"], lid)
    return {"ok": True}


async def api_market_buy(request):
    u = request["user"]
    buyer = u["id"]
    lid = str((await body(request)).get("listing_id", "")).upper()[:20]
    async with user_lock(buyer):
        listing = await market_col.find_one_and_update(
            {"listing_id": lid, "status": "ACTIVE", "seller_id": {"$ne": buyer}},
            {"$set": {"status": "PROCESSING", "buyer_id": buyer, "processing_at": now()}},
            return_document=ReturnDocument.AFTER)
        if not listing:
            mine = await market_col.find_one({"listing_id": lid, "seller_id": buyer})
            if mine:
                raise ApiError("You can't buy your own listing.", 400, "own_listing")
            raise ApiError("This listing is no longer available.", 404)
        price = int(listing["price"])
        tax = int(round(price * float(listing.get("tax_rate", MARKET_TAX_RATE))))
        net = price - tax
        seller_id = listing["seller_id"]
        wid = str(listing["waifu_id"])

        async def back_to_active():
            await market_col.update_one({"listing_id": lid, "status": "PROCESSING"},
                                        {"$set": {"status": "ACTIVE", "buyer_id": None, "processing_at": None}})

        if await debit(buyer, price, "market") is None:
            await back_to_active()
            raise ApiError("Not enough Edollers.", 402)

        async def refund_and_back():
            await coins_col.update_one({"user_id": buyer}, {"$inc": {"coins": price}})
            await back_to_active()

        # take the waifu from the seller (optimistic: array size + element id must be unchanged)
        removed = None
        for _ in range(3):
            seller = await user_collection.find_one({"id": seller_id}, {"characters": 1})
            chars = list((seller or {}).get("characters", []))
            idx = next((i for i, c in enumerate(chars) if str(c.get("id", "")).strip() == wid), None)
            if idx is None:
                break
            new_chars = chars[:idx] + chars[idx + 1:]
            res = await user_collection.update_one(
                {"id": seller_id, "characters": {"$size": len(chars)}, f"characters.{idx}.id": chars[idx].get("id")},
                {"$set": {"characters": new_chars}})
            if res.modified_count:
                removed = chars[idx]
                break
        if removed is None:
            await refund_and_back()
            await market_col.update_one({"listing_id": lid, "status": "ACTIVE"}, {"$set": {"status": "CANCELLED"}})
            await _unlock(seller_id, wid, lid)
            raise ApiError("The seller no longer owns this waifu. Listing removed.", 409)

        snap = listing.get("waifu_snapshot") or removed
        try:
            await user_collection.update_one(
                {"id": buyer}, {"$push": {"characters": snap},
                                "$setOnInsert": {"username": u.get("username"), "first_name": u.get("first_name")}},
                upsert=True)
            await coins_col.update_one({"user_id": seller_id}, {"$inc": {"coins": net}}, upsert=True)
            await market_stats_col.update_one({"_id": "marketplace"}, {"$inc": {"tax_pot": tax}}, upsert=True)
        except Exception as exc:
            LOGGER.error("[market] settlement failed %s: %s", lid, exc)
            try:
                await user_collection.update_one({"id": seller_id}, {"$push": {"characters": removed}})
            finally:
                await refund_and_back()
            raise ApiError("Purchase failed. You were not charged.", 500)

        txn = "TXN" + "".join(random.choices(string.ascii_uppercase + string.digits, k=9))
        try:
            await market_col.update_one({"listing_id": lid}, {"$set": {
                "status": "SOLD", "sold_at": now(), "updated_at": now(), "buyer_id": buyer, "tax_paid": tax,
                "seller_received": net, "transaction_id": txn}})
            await _unlock(seller_id, wid, lid)
            await market_txn_col.insert_one({
                "transaction_id": txn, "listing_id": lid, "buyer_id": buyer, "seller_id": seller_id,
                "waifu_id": wid, "waifu_name": listing.get("waifu_name"), "amount": price, "tax": tax,
                "seller_received": net, "timestamp": now(), "status": "COMPLETED"})
        except Exception as exc:
            LOGGER.error("[market] finalize error %s: %s", lid, exc)

    from NoxxNetwork.modules.tglog import log_sale
    await log_sale(application.bot, buyer, seller_id, listing.get("waifu_name"), wid, price, tax, txn, "web app")
    try:
        await application.bot.send_message(
            seller_id, f"🎉 Sold! {listing.get('waifu_name')} for {price:,} (you received {net:,} Edollers).")
    except Exception:
        pass
    return ok(balance=await get_balance(buyer), card=card(snap))
