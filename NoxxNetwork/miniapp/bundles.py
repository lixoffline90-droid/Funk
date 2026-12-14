"""Bundles / flash sales: several waifus for one price, optional timer and stock limit."""
import uuid

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .admin import log, need_admin
from .deps import LOGGER, bundle_buys_col, bundles_col, coins_col, collection, user_collection
from .tiers import card
from .util import ApiError, body, clean_str, clean_url, now, ok, to_int, track, user_lock


async def _cards(ids: list[str]) -> list[dict]:
    rows = {str(c["id"]): c async for c in collection.find({"id": {"$in": ids}})}
    return [card(rows[i]) for i in ids if i in rows]


def _live_filter() -> dict:
    t = now()
    return {"active": True, "$or": [{"ends_at": 0}, {"ends_at": {"$gt": t}}]}


def _view(b: dict, cards: list[dict], owned: set, bought: bool) -> dict:
    return {"id": b["id"], "title": b["title"], "subtitle": b.get("subtitle", ""), "price": int(b["price"]),
            "worth": int(b.get("worth", 0)), "ends_at": int(b.get("ends_at", 0)), "limit": int(b.get("limit", 0)),
            "left": max(0, int(b.get("limit", 0)) - int(b.get("sold", 0))) if b.get("limit") else None,
            "cards": cards, "owned_n": sum(1 for c in cards if c["id"] in owned), "bought": bought,
            "active": bool(b.get("active", True)), "accent": b.get("accent", "")}


async def api_bundles(request):
    uid = request["user"]["id"]
    rows = await bundles_col.find(_live_filter()).sort("created_at", -1).limit(10).to_list(10)
    rows = [r for r in rows if not r.get("limit") or r.get("sold", 0) < r["limit"]]
    doc = await user_collection.find_one({"id": uid}, {"characters.id": 1}) or {}
    owned = {str(c.get("id")) for c in doc.get("characters", [])}
    bought = {r["bundle_id"] async for r in bundle_buys_col.find({"user_id": uid})}
    return ok(items=[_view(r, await _cards(r["items"]), owned, r["id"] in bought) for r in rows])


async def api_bundle_buy(request):
    u = request["user"]
    uid = u["id"]
    bid = clean_str((await body(request)).get("id"), 16)
    async with user_lock(uid):
        b = await bundles_col.find_one({"id": bid, **_live_filter()})
        if not b or (b.get("limit") and b.get("sold", 0) >= b["limit"]):
            raise ApiError("This bundle is no longer available.", 404)
        if await bundle_buys_col.find_one({"user_id": uid, "bundle_id": bid}, {"_id": 1}):
            raise ApiError("You already bought this bundle.", 409, "already_owned")
        doc = await user_collection.find_one({"id": uid}, {"characters.id": 1}) or {}
        owned = {str(c.get("id")) for c in doc.get("characters", [])}
        chars = [c async for c in collection.find({"id": {"$in": b["items"]}}) if str(c["id"]) not in owned]
        if not chars:
            raise ApiError("You already own every waifu in this bundle.", 409, "already_owned")
        price = int(b["price"])
        if b.get("limit"):       # reserve a unit of stock atomically
            res = await bundles_col.update_one({"id": bid, "sold": {"$lt": b["limit"]}}, {"$inc": {"sold": 1}})
            if not res.modified_count:
                raise ApiError("Sold out.", 409, "sold_out")
        else:
            await bundles_col.update_one({"id": bid}, {"$inc": {"sold": 1}})
        paid = await coins_col.find_one_and_update({"user_id": uid, "coins": {"$gte": price}}, {"$inc": {"coins": -price}},
                                                   return_document=ReturnDocument.AFTER)
        if not paid:
            await bundles_col.update_one({"id": bid}, {"$inc": {"sold": -1}})
            raise ApiError("Not enough Edollers.", 402)
        try:
            await bundle_buys_col.insert_one({"user_id": uid, "bundle_id": bid, "ts": now(), "price": price})
            await user_collection.update_one({"id": uid}, {"$push": {"characters": {"$each": chars}},
                                             "$setOnInsert": {"username": u.get("username"), "first_name": u.get("first_name")}}, upsert=True)
        except Exception as exc:
            LOGGER.error("[bundle] delivery failed, refunding %s: %s", uid, exc)
            await coins_col.update_one({"user_id": uid}, {"$inc": {"coins": price}})
            await bundles_col.update_one({"id": bid}, {"$inc": {"sold": -1}})
            await bundle_buys_col.delete_one({"user_id": uid, "bundle_id": bid})
            raise ApiError("Purchase failed. You were not charged.", 500)
        track("bundle", out=price)
    return ok(balance=int(paid.get("coins", 0)), got=len(chars))


# ── admin ─────────────────────────────────────────────────────────────
async def api_admin_bundles(request):
    need_admin(request)
    rows = await bundles_col.find({}).sort("created_at", -1).limit(50).to_list(50)
    out = []
    for r in rows:
        v = _view(r, await _cards(r["items"]), set(), False)
        v.update(sold=int(r.get("sold", 0)), items=r["items"])
        out.append(v)
    return ok(items=out)


async def api_admin_bundle_save(request):
    need_admin(request)
    d = await body(request)
    title = clean_str(d.get("title"), 50)
    ids = list(dict.fromkeys(str(i)[:40] for i in (d.get("items") or [])))[:8]
    price, worth = to_int(d.get("price")), to_int(d.get("worth"), 0) or 0
    limit, ends = to_int(d.get("limit"), 0) or 0, to_int(d.get("ends_at"), 0) or 0
    if not title or not ids:
        raise ApiError("A title and at least one waifu are required.")
    if price is None or not 1 <= price <= 100_000_000 or limit < 0 or worth < 0:
        raise ApiError("Enter a valid price.")
    if ends and ends <= now():
        raise ApiError("End time must be in the future.")
    found = {str(c["id"]) async for c in collection.find({"id": {"$in": ids}}, {"id": 1})}
    if any(i not in found for i in ids):
        raise ApiError("One of the waifu IDs does not exist.", 404)
    doc = {"title": title, "subtitle": clean_str(d.get("subtitle"), 100), "items": ids, "price": price, "worth": worth,
           "limit": limit, "ends_at": ends, "active": bool(d.get("active", True)), "accent": clean_str(d.get("accent"), 7)}
    bid = clean_str(d.get("id"), 16)
    if bid:
        if not (await bundles_col.update_one({"id": bid}, {"$set": doc})).matched_count:
            raise ApiError("Bundle not found.", 404)
    else:
        bid = uuid.uuid4().hex[:10]
        await bundles_col.insert_one({"id": bid, "created_at": now(), "sold": 0, **doc})
    await log(request, "bundle.save", f"{bid} {title}")
    return ok(id=bid)


async def api_admin_bundle_delete(request):
    need_admin(request)
    bid = clean_str((await body(request)).get("id"), 16)
    res = await bundles_col.delete_one({"id": bid})
    await log(request, "bundle.delete", bid)
    return ok(ok=bool(res.deleted_count))
