"""Admin watchtower: suspicious activity (unusual earnings, code guessing, referral farming, hammering the API)
and which groups get the most waifu spawns."""
import os

from .admin import log, need_admin
from .deps import coins_col, flags_col, group_stats_col, is_admin, referrals_col, user_day_col
from .social import names
from .util import ApiError, body, now, ok, to_int

DAY = 86400
EARN_LIMIT = int(os.getenv("SUSP_DAILY_EARN", "300000"))       # Edollers earned in a day (admin gifts excluded)
REF_LIMIT = int(os.getenv("SUSP_REFERRALS_DAY", "5"))          # referrals brought by one user in a day
_W = {"redeem_guess": 40, "rate_limit": 1, "ads_fast": 6, "bad_auth": 1}
_TXT = {"redeem_guess": "Guessing redeem codes", "rate_limit": "Hitting rate limits", "ads_fast": "Skipping ads too fast",
        "earn": "Very high earnings today", "referrals": "Many referrals in a day"}


async def record_spawn(chat_id: int, title: str | None, caught: bool = False) -> None:
    """Called by the bot when a waifu spawns (caught=False) or is guessed (caught=True)."""
    inc = {"caught": 1} if caught else {"spawns": 1}
    await group_stats_col.update_one({"chat_id": int(chat_id), "day": now() // DAY},
                                     {"$inc": inc, "$set": {"title": (title or "")[:64]}}, upsert=True)


async def api_groups(request):
    need_admin(request)
    days = max(1, min(3650, to_int(request.query.get("days"), 7) or 7))
    start = now() // DAY - days + 1
    rows = await group_stats_col.aggregate([
        {"$match": {"day": {"$gte": start}}},
        {"$group": {"_id": "$chat_id", "spawns": {"$sum": "$spawns"}, "caught": {"$sum": "$caught"},
                    "title": {"$last": "$title"}, "last": {"$max": "$day"}}},
        {"$sort": {"spawns": -1}}, {"$limit": 15}]).to_list(15)
    total = await group_stats_col.aggregate([{"$match": {"day": {"$gte": start}}},
                                             {"$group": {"_id": None, "s": {"$sum": "$spawns"}, "c": {"$sum": "$caught"}}}]).to_list(1)
    return ok(days=days, total_spawns=total[0]["s"] if total else 0, total_caught=total[0]["c"] if total else 0,
              items=[{"chat_id": r["_id"], "title": r.get("title") or str(r["_id"]), "spawns": r["spawns"], "caught": r["caught"],
                      "rate": round(100 * r["caught"] / r["spawns"]) if r["spawns"] else 0} for r in rows])


async def api_suspicious(request):
    need_admin(request)
    t = now()
    today = t // DAY
    dis = {d["user_id"]: d async for d in flags_col.find({"kind": "_dismissed"})}
    score: dict[int, float] = {}
    why: dict[int, list] = {}

    def add(uid, pts, kind, n, detail=""):
        score[uid] = score.get(uid, 0) + pts
        why.setdefault(uid, []).append({"kind": kind, "n": n, "detail": detail})

    # 1) earnings
    async for r in user_day_col.find({"day": {"$gte": today - 1}, "in": {"$gte": EARN_LIMIT // 2}}).limit(500):
        net = int(r["in"]) - int((r.get("by") or {}).get("admin", 0))
        if net >= EARN_LIMIT and not (dis.get(r["user_id"]) and dis[r["user_id"]]["day"] >= r["day"]):
            add(r["user_id"], min(60, 25 + 25 * net / EARN_LIMIT), "earn", net, ", ".join(
                f"{k} {int(v):,}" for k, v in sorted((r.get("by") or {}).items(), key=lambda kv: -kv[1])[:3]))
    # 2) behaviour flags (last 2 days)
    agg: dict[tuple, dict] = {}
    async for f in flags_col.find({"day": {"$gte": today - 1}, "kind": {"$ne": "_dismissed"}}).limit(2000):
        d = dis.get(f["user_id"])
        if d and f.get("last", 0) <= d["ts"]:
            continue
        a = agg.setdefault((f["user_id"], f["kind"]), {"n": 0, "detail": f.get("detail", "")})
        a["n"] += int(f.get("n", 1))
    for (uid, kind), a in agg.items():
        if kind == "rate_limit" and a["n"] < 15:
            continue
        add(uid, min(50, _W.get(kind, 5) * a["n"]), kind, a["n"], a["detail"])
    # 3) referral farming
    async for r in referrals_col.aggregate([{"$match": {"created_at": {"$gte": t - DAY}}},
                                            {"$group": {"_id": "$referrer_id", "n": {"$sum": 1}}}, {"$match": {"n": {"$gte": REF_LIMIT}}}]):
        d = dis.get(r["_id"])
        if not (d and d["ts"] >= t - DAY):
            add(r["_id"], min(50, 15 + 5 * r["n"]), "referrals", r["n"])
    ids = [u for u in score if not is_admin(u)]
    ids.sort(key=lambda u: -score[u])
    ids = ids[:40]
    nm = await names(ids) if ids else {}
    bal = {d["user_id"]: int(d.get("coins", 0)) async for d in coins_col.find({"user_id": {"$in": ids}})}
    return ok(items=[{"id": u, "name": nm[u]["name"], "username": nm[u]["username"], "score": int(min(100, score[u])),
                      "balance": bal.get(u, 0),
                      "reasons": [{"kind": r["kind"], "text": _TXT.get(r["kind"], r["kind"]), "n": r["n"], "detail": r["detail"]} for r in why[u]]}
                     for u in ids], earn_limit=EARN_LIMIT)


async def api_suspicious_dismiss(request):
    need_admin(request)
    uid = to_int((await body(request)).get("id"))
    if uid is None:
        raise ApiError("Bad user.")
    await flags_col.update_one({"user_id": uid, "kind": "_dismissed"},
                               {"$set": {"ts": now(), "day": now() // DAY}}, upsert=True)
    await log(request, "watch.dismiss", str(uid))
    return ok(ok=True)
