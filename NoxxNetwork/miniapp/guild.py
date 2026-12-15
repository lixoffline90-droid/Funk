"""Guilds: open communities with a shared daily chest and a power score (waifus owned by members)."""
import os
import re
import uuid

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from .admin import log, need_admin
from .daily import today
from .deps import coins_col, guild_members_col, guilds_col
from .social import _counts, names
from .util import (ApiError, body, clean_color, clean_str, credit, debit, get_balance, now, ok, page_arg, pages,
                   text_arg, to_int, user_lock)

COST = int(os.getenv("GUILD_COST", "5000"))
MAX_MEMBERS = int(os.getenv("GUILD_MAX_MEMBERS", "30"))
CHEST_PER_MEMBER = int(os.getenv("GUILD_CHEST_PER_MEMBER", "50"))
NAME_RE = re.compile(r"^[\w][\w \-]{1,18}[\w]$", re.UNICODE)
PAGE = 20


def _chest(n: int) -> int:
    return CHEST_PER_MEMBER * min(n, MAX_MEMBERS)


async def _members(gid: str) -> list[dict]:
    return await guild_members_col.find({"guild_id": gid}).sort("joined_at", 1).to_list(MAX_MEMBERS + 5)


async def _view(g: dict, members: list[dict], viewer: int, detail: bool = False) -> dict:
    ids = [m["user_id"] for m in members]
    cnt = await _counts(ids) if ids else {}
    v = {"id": g["id"], "name": g["name"], "desc": g.get("desc", ""), "color": g.get("color", ""), "owner_id": g["owner_id"],
         "members": len(members), "max": MAX_MEMBERS, "power": sum(cnt.values()), "chest": _chest(len(members)),
         "joined": viewer in ids}
    if detail:
        nm = await names(ids)
        rows = [{"id": m["user_id"], "name": nm[m["user_id"]]["name"], "username": nm[m["user_id"]]["username"],
                 "style": nm[m["user_id"]]["style"], "role": "owner" if m["user_id"] == g["owner_id"] else "member",
                 "waifus": cnt.get(m["user_id"], 0)} for m in members]
        rows.sort(key=lambda r: (r["role"] != "owner", -r["waifus"]))
        v["list"] = rows
    return v


async def _mine(uid: int):
    m = await guild_members_col.find_one({"user_id": uid})
    g = await guilds_col.find_one({"id": m["guild_id"]}) if m else None
    return m, g


async def api_guild(request):
    uid = request["user"]["id"]
    m, g = await _mine(uid)
    info = {"cost": COST, "max": MAX_MEMBERS, "chest_per_member": CHEST_PER_MEMBER}
    if not g:
        return ok(guild=None, **info)
    v = await _view(g, await _members(g["id"]), uid, detail=True)
    v["chest_ready"] = m.get("chest_day") != today()
    return ok(guild=v, **info)


async def api_guild_view(request):
    uid = request["user"]["id"]
    g = await guilds_col.find_one({"id": clean_str(request.query.get("id"), 16)})
    if not g:
        raise ApiError("Guild not found.", 404)
    return ok(guild=await _view(g, await _members(g["id"]), uid, detail=True))


async def api_guilds(request):
    uid = request["user"]["id"]
    q = text_arg(request, "q")
    page = page_arg(request)
    flt = {"name_lc": {"$regex": re.escape(q.lower())}} if q else {}
    total = await guilds_col.count_documents(flt)
    gs = await guilds_col.find(flt).sort([("size", -1), ("created_at", 1)]).skip((page - 1) * PAGE).limit(PAGE).to_list(PAGE)
    out = []
    for g in gs:
        out.append(await _view(g, await _members(g["id"]), uid))
    return ok(items=out, page=page, pages=pages(total, PAGE), total=total)


async def api_guild_create(request):
    uid = request["user"]["id"]
    d = await body(request)
    name = re.sub(r"\s+", " ", clean_str(d.get("name"), 20))
    if not NAME_RE.match(name):
        raise ApiError("Guild name must be 3–20 letters, numbers, spaces or dashes.", 400, "bad_name")
    async with user_lock(uid):
        if await guild_members_col.find_one({"user_id": uid}, {"_id": 1}):
            raise ApiError("Leave your current guild first.", 409, "in_guild")
        if await guilds_col.find_one({"name_lc": name.lower()}, {"_id": 1}):
            raise ApiError("That guild name is taken.", 409, "name_taken")
        if await debit(uid, COST, "guild") is None:
            raise ApiError("Not enough Edollers.", 402)
        gid = uuid.uuid4().hex[:10]
        try:
            await guilds_col.insert_one({"id": gid, "name": name, "name_lc": name.lower(), "desc": clean_str(d.get("desc"), 80),
                                         "color": clean_color(d.get("color")) or "#6d4bd8", "owner_id": uid, "size": 1, "created_at": now()})
            await guild_members_col.insert_one({"user_id": uid, "guild_id": gid, "joined_at": now()})
        except Exception as exc:
            await credit(uid, COST, "refund")
            await guilds_col.delete_one({"id": gid})
            if isinstance(exc, DuplicateKeyError):
                raise ApiError("That guild name is taken.", 409, "name_taken")
            raise
    return ok(id=gid, balance=await get_balance(uid))


async def api_guild_join(request):
    uid = request["user"]["id"]
    gid = clean_str((await body(request)).get("id"), 16)
    async with user_lock(10**13 + hash(gid) % 100000):
        g = await guilds_col.find_one({"id": gid})
        if not g:
            raise ApiError("Guild not found.", 404)
        if await guild_members_col.find_one({"user_id": uid}, {"_id": 1}):
            raise ApiError("Leave your current guild first.", 409, "in_guild")
        if await guild_members_col.count_documents({"guild_id": gid}) >= MAX_MEMBERS:
            raise ApiError("This guild is full.", 409, "guild_full")
        try:
            await guild_members_col.insert_one({"user_id": uid, "guild_id": gid, "joined_at": now()})
        except DuplicateKeyError:
            raise ApiError("Leave your current guild first.", 409, "in_guild")
        await guilds_col.update_one({"id": gid}, {"$inc": {"size": 1}})
    return ok(ok=True)


async def _remove(uid: int, gid: str):
    await guild_members_col.delete_one({"user_id": uid, "guild_id": gid})
    left = await _members(gid)
    if not left:
        await guilds_col.delete_one({"id": gid})
        return
    g = await guilds_col.find_one({"id": gid})
    upd = {"size": len(left)}
    if g and g["owner_id"] == uid:
        upd["owner_id"] = left[0]["user_id"]                  # oldest member inherits it
    await guilds_col.update_one({"id": gid}, {"$set": upd})


async def api_guild_leave(request):
    uid = request["user"]["id"]
    m, g = await _mine(uid)
    if not m:
        raise ApiError("You are not in a guild.", 404)
    await _remove(uid, m["guild_id"])
    return ok(ok=True)


async def api_guild_kick(request):
    uid = request["user"]["id"]
    target = to_int((await body(request)).get("user_id"))
    m, g = await _mine(uid)
    if not g or g["owner_id"] != uid:
        raise ApiError("Only the guild owner can do this.", 403)
    if target is None or target == uid:
        raise ApiError("Pick another member.")
    if not await guild_members_col.find_one({"user_id": target, "guild_id": g["id"]}, {"_id": 1}):
        raise ApiError("Member not found.", 404)
    await _remove(target, g["id"])
    return ok(ok=True)


async def api_guild_chest(request):
    uid = request["user"]["id"]
    async with user_lock(uid):
        m, g = await _mine(uid)
        if not g:
            raise ApiError("Join a guild first.", 404)
        n = await guild_members_col.count_documents({"guild_id": g["id"]})
        res = await guild_members_col.update_one({"user_id": uid, "chest_day": {"$ne": today()}}, {"$set": {"chest_day": today()}})
        if not res.modified_count:
            raise ApiError("You already opened today's chest.", 409, "already_claimed")
        amount = _chest(n)
        await credit(uid, amount, "guild")
    return ok(amount=amount, balance=await get_balance(uid))


async def api_admin_guild_delete(request):
    need_admin(request)
    gid = clean_str((await body(request)).get("id"), 16)
    await guild_members_col.delete_many({"guild_id": gid})
    res = await guilds_col.delete_one({"id": gid})
    await log(request, "guild.delete", gid)
    return ok(ok=bool(res.deleted_count))


_RANK: dict = {"t": 0, "rows": []}


async def api_guild_rank(request):
    """Public guild leaderboard (by power = waifus owned by members). No prizes, just bragging rights."""
    uid = request["user"]["id"]
    if now() - _RANK["t"] > 60:
        gs = await guilds_col.find({}).limit(300).to_list(300)
        rows = []
        for g in gs:
            mem = await _members(g["id"])
            v = await _view(g, mem, 0)
            rows.append({"id": g["id"], "name": g["name"], "color": v["color"], "members": v["members"], "power": v["power"],
                         "member_ids": [m["user_id"] for m in mem]})
        rows.sort(key=lambda r: (-r["power"], -r["members"], r["name"].lower()))
        _RANK.update(t=now(), rows=rows)
    rows = _RANK["rows"]
    mine = next((i for i, r in enumerate(rows) if uid in r["member_ids"]), None)
    top = [{"id": r["id"], "name": r["name"], "color": r["color"], "members": r["members"], "power": r["power"],
            "me": i == mine} for i, r in enumerate(rows[:20])]
    return ok(top=top, total=len(rows), me=None if mine is None else {"rank": mine + 1, **{k: rows[mine][k] for k in ("id", "name", "color", "members", "power")}})
