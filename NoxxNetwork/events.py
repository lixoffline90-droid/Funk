"""Limited-time events: a banner-like card with perks (daily reward multiplier, shop discount)."""
import uuid

from .admin import need_admin, log
from .deps import events_col
from .util import ApiError, body, clean_color, clean_str, clean_url, now, ok, to_int


async def active() -> list[dict]:
    t = now()
    return await events_col.find({"active": True, "starts_at": {"$lte": t}, "ends_at": {"$gt": t}}).sort("ends_at", 1).to_list(5)


async def perks() -> tuple[int, int]:
    """(daily multiplier, shop discount %) — the best active values."""
    evs = await active()
    mult = max([int(e.get("daily_multiplier", 1)) for e in evs] or [1])
    disc = max([int(e.get("shop_discount", 0)) for e in evs] or [0])
    return max(1, mult), max(0, min(90, disc))


def view(e: dict) -> dict:
    return {"id": e["id"], "title": e.get("title", ""), "subtitle": e.get("subtitle", ""), "img": e.get("img", ""),
            "accent": e.get("accent", ""), "starts_at": int(e.get("starts_at", 0)), "ends_at": int(e.get("ends_at", 0)),
            "daily_multiplier": int(e.get("daily_multiplier", 1)), "shop_discount": int(e.get("shop_discount", 0)),
            "active": bool(e.get("active", True))}


async def home_events() -> list[dict]:
    return [view(e) for e in await active()]


# ── admin ─────────────────────────────────────────────────────────────
async def api_events(request):
    need_admin(request)
    rows = await events_col.find({}).sort("ends_at", -1).limit(50).to_list(50)
    return ok(items=[view(r) for r in rows])


async def api_event_save(request):
    need_admin(request)
    d = await body(request)
    title = clean_str(d.get("title"), 60)
    if not title:
        raise ApiError("Title is required.")
    starts, ends = to_int(d.get("starts_at"), 0) or 0, to_int(d.get("ends_at"), 0) or 0
    if ends <= starts or ends <= now() - 86400:
        raise ApiError("End time must be after the start time.")
    mult = to_int(d.get("daily_multiplier"), 1)
    disc = to_int(d.get("shop_discount"), 0)
    if mult is None or not 1 <= mult <= 5:
        raise ApiError("Daily multiplier must be 1 to 5.")
    if disc is None or not 0 <= disc <= 90:
        raise ApiError("Shop discount must be 0 to 90 %.")
    doc = {"title": title, "subtitle": clean_str(d.get("subtitle"), 120), "img": clean_url(d.get("img")),
           "accent": clean_color(d.get("accent")), "starts_at": starts, "ends_at": ends,
           "daily_multiplier": mult, "shop_discount": disc, "active": bool(d.get("active", True))}
    eid = clean_str(d.get("id"), 16)
    if eid:
        if not (await events_col.update_one({"id": eid}, {"$set": doc})).matched_count:
            raise ApiError("Event not found.", 404)
    else:
        eid = uuid.uuid4().hex[:10]
        await events_col.insert_one({"id": eid, "created_at": now(), **doc})
    await log(request, "event.save", f"{eid} {title}")
    return ok(ok=True, id=eid)


async def api_event_delete(request):
    need_admin(request)
    eid = clean_str((await body(request)).get("id"), 16)
    res = await events_col.delete_one({"id": eid})
    await log(request, "event.delete", eid)
    return ok(ok=bool(res.deleted_count))
