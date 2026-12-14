"""Character shop (everyone buys, admins manage in admin.py)."""
import re

from pymongo import ReturnDocument

from . import events, wishlist
from .deps import LOGGER, coins_col, collection, shop_items, shop_purchases, user_collection
from .tiers import card
from .util import track, ApiError, body, now, ok, page_arg, pages, text_arg, user_lock

PAGE = 20


def _price(item: dict, disc: int) -> int:
    p = int(item.get("price", 0))
    return max(1, p - p * disc // 100) if disc else p


async def api_shop(request):
    uid = request["user"]["id"]
    page = page_arg(request)
    q = text_arg(request, "q")
    flt: dict = {"active": True}
    if q:
        rx = {"$regex": re.escape(q), "$options": "i"}
        flt["$or"] = [{"name": rx}, {"anime": rx}]
    total = await shop_items.count_documents(flt)
    rows = await (shop_items.find(flt).sort("created_at", -1).skip((page - 1) * PAGE).limit(PAGE).to_list(PAGE))
    ids = [r["waifu_id"] for r in rows]
    owned: set = set()
    if ids:
        doc = await user_collection.find_one({"id": uid}, {"characters.id": 1}) or {}
        owned = {str(c.get("id")) for c in doc.get("characters", [])} & set(ids)
    _, disc = await events.perks()
    wished = await wishlist.wished_ids(uid)
    items = [{**card({**r, "id": r["waifu_id"]}), "price": _price(r, disc), "orig_price": int(r.get("price", 0)),
              "owned": r["waifu_id"] in owned, "wished": r["waifu_id"] in wished} for r in rows]
    return ok({"items": items, "page": page, "total": total, "pages": pages(total, PAGE), "discount": disc})


async def api_shop_buy(request):
    u = request["user"]
    uid = u["id"]
    wid = str((await body(request)).get("id", ""))[:40]
    item = await shop_items.find_one({"waifu_id": wid, "active": True})
    if not item:
        raise ApiError("This waifu is no longer in the shop.", 404)
    async with user_lock(uid):
        if await user_collection.find_one({"id": uid, "characters.id": wid}, {"_id": 1}):
            raise ApiError("You already own this waifu.", 409, "already_owned")
        char = await collection.find_one({"id": wid})
        if not char:
            raise ApiError("This waifu is no longer available.", 404)
        _, disc = await events.perks()
        price = _price(item, disc)
        paid = await coins_col.find_one_and_update(
            {"user_id": uid, "coins": {"$gte": price}}, {"$inc": {"coins": -price}},
            return_document=ReturnDocument.AFTER)
        if not paid:
            raise ApiError("Not enough Edollers.", 402)
        track("shop", out=price)
        try:
            await user_collection.update_one(
                {"id": uid},
                {"$push": {"characters": char},
                 "$setOnInsert": {"username": u.get("username"), "first_name": u.get("first_name")}},
                upsert=True)
        except Exception as exc:
            LOGGER.error("[shop] delivery failed, refunding %s: %s", uid, exc)
            await coins_col.update_one({"user_id": uid}, {"$inc": {"coins": price}})
            raise ApiError("Purchase failed. You were not charged.", 500)
        try:
            await shop_purchases.insert_one({"user_id": uid, "waifu_id": wid, "price": price, "ts": now()})
        except Exception:
            pass
    return ok(balance=int(paid.get("coins", 0)), id=wid)
