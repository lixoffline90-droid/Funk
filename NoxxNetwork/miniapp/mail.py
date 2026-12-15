"""Mailbox: admins post announcements, every user reads them in the app (with an unread badge)."""
import uuid

from .admin import log, need_admin
from .deps import mail_col, mail_state_col
from .util import ApiError, body, clean_str, clean_url, now, ok, to_int

KEEP = 30


async def unread(uid: int) -> int:
    st = await mail_state_col.find_one({"user_id": uid}) or {}
    t = now()
    return await mail_col.count_documents({"created_at": {"$gt": int(st.get("read_ts", 0))},
                                           "$or": [{"expires_at": 0}, {"expires_at": {"$gt": t}}]})


def _view(m: dict, read_ts: int = 0, admin: bool = False) -> dict:
    v = {"id": m["id"], "title": m["title"], "body": m["body"], "link": m.get("link", ""), "label": m.get("label", ""),
         "image": m.get("image", ""), "kind": m.get("kind", "news"), "created_at": m["created_at"],
         "expires_at": int(m.get("expires_at") or 0), "pinned": bool(m.get("pinned")),
         "new": m["created_at"] > read_ts}
    return v


async def api_mail(request):
    uid = request["user"]["id"]
    st = await mail_state_col.find_one({"user_id": uid}) or {}
    rt = int(st.get("read_ts", 0))
    t = now()
    rows = await mail_col.find({"$or": [{"expires_at": 0}, {"expires_at": {"$gt": t}}]}) \
        .sort([("pinned", -1), ("created_at", -1)]).limit(KEEP).to_list(KEEP)
    items = [_view(m, rt) for m in rows]
    return ok(items=items, unread=sum(1 for i in items if i["new"]))


async def api_mail_read(request):
    uid = request["user"]["id"]
    await mail_state_col.update_one({"user_id": uid}, {"$set": {"read_ts": now()}}, upsert=True)
    return ok(ok=True)


# ── admin ─────────────────────────────────────────────────────────────
async def api_admin_mail(request):
    need_admin(request)
    rows = await mail_col.find({}).sort("created_at", -1).limit(60).to_list(60)
    return ok(items=[_view(m) for m in rows])


async def api_admin_mail_send(request):
    need_admin(request)
    d = await body(request)
    title, text = clean_str(d.get("title"), 80), clean_str(d.get("body"), 1500)
    if not title or not text:
        raise ApiError("A title and a message are required.")
    kind = d.get("kind") if d.get("kind") in ("news", "event", "update", "gift", "warning") else "news"
    days = to_int(d.get("days"), 0) or 0
    if not 0 <= days <= 365:
        raise ApiError("Days must be 0 (never expires) to 365.")
    link = clean_url(d.get("link"), allow_tab=True)
    doc = {"id": uuid.uuid4().hex[:10], "title": title, "body": text, "link": link, "label": clean_str(d.get("label"), 24) if link else "",
           "image": clean_url(d.get("image")), "kind": kind, "created_at": now(), "by": request["user"]["id"],
           "expires_at": now() + days * 86400 if days else 0, "pinned": bool(d.get("pinned"))}
    if doc["image"] and not doc["image"].startswith("https://"):
        raise ApiError("Image must be an https link.")
    await mail_col.insert_one(doc)
    await log(request, "mail.send", title)
    return ok(id=doc["id"])


async def api_admin_mail_delete(request):
    need_admin(request)
    mid = clean_str((await body(request)).get("id"), 16)
    res = await mail_col.delete_one({"id": mid})
    await log(request, "mail.delete", mid)
    return ok(ok=bool(res.deleted_count))
