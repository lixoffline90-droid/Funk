"""Wishlist (max 30) + public character search used to add to it."""
import re

from .deps import collection, wishlist_col
from .tiers import card
from .util import ApiError, body, ok, page_arg, pages, text_arg

MAX_WISH = 30
PAGE = 20


async def wished_ids(uid: int) -> set[str]:
    doc = await wishlist_col.find_one({"user_id": uid}) or {}
    return set(doc.get("ids", []))


async def api_wishlist(request):
    ids = list((await wishlist_col.find_one({"user_id": request["user"]["id"]}) or {}).get("ids", []))
    rows = {str(c["id"]): c async for c in collection.find({"id": {"$in": ids}})} if ids else {}
    return ok(items=[{**card(rows[i]), "wished": True} for i in reversed(ids) if i in rows], max=MAX_WISH)


async def api_wishlist_toggle(request):
    uid = request["user"]["id"]
    wid = str((await body(request)).get("id", ""))[:40]
    if not await collection.find_one({"id": wid}, {"_id": 1}):
        raise ApiError("Waifu not found.", 404)
    cur = await wished_ids(uid)
    if wid in cur:
        await wishlist_col.update_one({"user_id": uid}, {"$pull": {"ids": wid}})
        return ok(wished=False, count=len(cur) - 1)
    if len(cur) >= MAX_WISH:
        raise ApiError(f"Your wishlist is full ({MAX_WISH}).", 409, "wishlist_full")
    await wishlist_col.update_one({"user_id": uid}, {"$addToSet": {"ids": wid}}, upsert=True)
    return ok(wished=True, count=len(cur) + 1)


async def api_characters(request):
    """Search every character (to add to the wishlist)."""
    uid = request["user"]["id"]
    q = text_arg(request, "q")
    if len(q) < 2:
        return ok(items=[], page=1, pages=1, total=0)
    rx = {"$regex": re.escape(q), "$options": "i"}
    flt = {"$or": [{"name": rx}, {"anime": rx}, {"id": q}]}
    page = page_arg(request)
    total = await collection.count_documents(flt)
    rows = await collection.find(flt).sort("name", 1).skip((page - 1) * PAGE).limit(PAGE).to_list(PAGE)
    wished = await wished_ids(uid)
    return ok(items=[{**card(r), "wished": str(r.get("id")) in wished} for r in rows], page=page,
              pages=pages(total, PAGE), total=total)
