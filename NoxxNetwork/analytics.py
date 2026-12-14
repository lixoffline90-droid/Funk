"""Admin analytics: activity, growth and the Edollar economy (sources vs sinks)."""
import asyncio
import datetime as dt

from bson import ObjectId

from .admin import need_admin
from .deps import (bundle_buys_col, coins_col, dau_col, econ_col, friends_col, guild_members_col, guilds_col, referrals_col,
                   settings_col)
from .util import now, ok, to_int

DAY = 86400
_seen: set = set()
_bg: set = set()


def touch(uid: int) -> None:
    """Record 'active today' once per user per UTC day (called when the app opens)."""
    day = now() // DAY
    if (day, uid) in _seen:
        return
    if len(_seen) > 200000:
        _seen.clear()
    _seen.add((day, uid))

    async def run():
        try:
            await dau_col.update_one({"day": day, "user_id": uid}, {"$setOnInsert": {"ts": now()}}, upsert=True)
        except Exception:
            pass
    t = asyncio.get_running_loop().create_task(run())
    _bg.add(t)
    t.add_done_callback(_bg.discard)


async def api_analytics(request):
    need_admin(request)
    days = max(7, min(60, to_int(request.query.get("days"), 14) or 14))
    today = now() // DAY
    start = today - days + 1
    idx = lambda d: d - start

    dau = [0] * days
    async for r in dau_col.aggregate([{"$match": {"day": {"$gte": start}}}, {"$group": {"_id": "$day", "n": {"$sum": 1}}}]):
        if 0 <= idx(r["_id"]) < days:
            dau[idx(r["_id"])] = r["n"]

    new = [0] * days
    cutoff = ObjectId.from_datetime(dt.datetime.fromtimestamp(start * DAY, dt.timezone.utc))
    async for r in settings_col.find({"_id": {"$gte": cutoff}}, {"_id": 1}).limit(100000):
        d = int(r["_id"].generation_time.timestamp()) // DAY
        if 0 <= idx(d) < days:
            new[idx(d)] += 1

    minted, spent = [0] * days, [0] * days
    why: dict[str, dict] = {}
    async for r in econ_col.find({"day": {"$gte": start}}):
        i = idx(r["day"])
        if 0 <= i < days:
            minted[i] += int(r.get("in", 0)); spent[i] += int(r.get("out", 0))
            w = why.setdefault(r["why"], {"why": r["why"], "in": 0, "out": 0, "n": 0})
            w["in"] += int(r.get("in", 0)); w["out"] += int(r.get("out", 0)); w["n"] += int(r.get("n", 0))
    breakdown = sorted(why.values(), key=lambda w: -(w["in"] + w["out"]))

    async def distinct_since(d):
        return len(await dau_col.distinct("user_id", {"day": {"$gte": d}}))
    a1, a7, a30, total_users, coins, guilds, members, friends, refs, bundles = await asyncio.gather(
        distinct_since(today), distinct_since(today - 6), distinct_since(today - 29), settings_col.estimated_document_count(),
        coins_col.aggregate([{"$group": {"_id": None, "s": {"$sum": "$coins"}}}]).to_list(1),
        guilds_col.estimated_document_count(), guild_members_col.estimated_document_count(),
        friends_col.count_documents({"status": "accepted"}), referrals_col.estimated_document_count(),
        bundle_buys_col.estimated_document_count())
    return ok(days=days, start=start * DAY, dau=dau, new_users=new, minted=minted, spent=spent, breakdown=breakdown,
              totals={"users": total_users, "active_1d": a1, "active_7d": a7, "active_30d": a30,
                      "circulation": int(coins[0]["s"]) if coins else 0, "guilds": guilds, "guild_members": members,
                      "friendships": friends, "referrals": refs, "bundle_sales": bundles,
                      "minted": sum(minted), "spent": sum(spent)})
