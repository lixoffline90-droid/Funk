"""Achievements / badges. Progress is computed live; unlocks are stored once."""
import asyncio
import time

from pymongo.errors import DuplicateKeyError

from .deps import (badges_col, daily_col, market_col, mines_col, settings_col, shop_purchases,
                   user_collection)
from .tiers import tier_of
from .util import ApiError, credit, get_balance, now

REWARD_BY_TIER = {"bronze": 100, "silver": 500, "gold": 2500, "diamond": 10000}
TIER_ORDER = ("bronze", "silver", "gold", "diamond")
ICONS = {"collect": "🎴", "streak": "🔥", "daily_total": "📅", "wealth": "💰", "market_sell": "🏷️",
         "market_buy": "🛒", "shop_buy": "🛍️", "mines_win": "💎", "tier_variety": "🌈", "favourite": "⭐"}
GOALS = {
    "collect": (10, 50, 250, 1000),
    "streak": (3, 7, 30, 100),
    "daily_total": (7, 30, 100, 365),
    "wealth": (10_000, 100_000, 1_000_000, 10_000_000),
    "market_sell": (1, 10, 50, 200),
    "market_buy": (1, 10, 50, 200),
    "shop_buy": (1, 5, 20, 50),
    "mines_win": (1, 10, 50, 200),
    "tier_variety": (2, 3, 4, 6),
    "favourite": (1,),
}
DEFS = [(kind, TIER_ORDER[i], goal) for kind, goals in GOALS.items() for i, goal in enumerate(goals)]
DEF_BY_ID = {f"{k}_{t}": (k, t, g) for k, t, g in DEFS}


async def collect_stats(uid: int, balance: int | None = None) -> dict:
    agg = await user_collection.find_one({"id": uid}, {"characters.id": 1, "characters.rarity": 1}) or {}
    chars = agg.get("characters", []) or []
    daily = await daily_col.find_one({"user_id": uid}) or {}
    sett = await settings_col.find_one({"user_id": uid}) or {}
    return {
        "collect": len(chars),
        "tier_variety": len({tier_of(c.get("rarity")) for c in chars}),
        "streak": int(daily.get("best", 0)),
        "daily_total": int(daily.get("total", 0)),
        "wealth": balance if balance is not None else await get_balance(uid),
        "market_sell": await market_col.count_documents({"seller_id": uid, "status": "SOLD"}),
        "market_buy": await market_col.count_documents({"buyer_id": uid, "status": "SOLD"}),
        "shop_buy": await shop_purchases.count_documents({"user_id": uid}),
        "mines_win": await mines_col.count_documents({"user_id": uid, "status": "cashed"}),
        "favourite": 1 if sett.get("favourites") else 0,
    }


def _view(kind, tier, goal, stats, rec) -> dict:
    progress = min(int(stats.get(kind, 0)), goal)
    unlocked = rec is not None
    return {
        "id": f"{kind}_{tier}", "kind": kind, "tier": tier, "icon": ICONS[kind], "goal": goal,
        "progress": goal if unlocked else progress, "unlocked": unlocked,
        "unlocked_at": (rec or {}).get("unlocked_at"), "reward": REWARD_BY_TIER[tier],
        "claimed": bool((rec or {}).get("claimed")),
        "claimable": unlocked and not (rec or {}).get("claimed"),
    }


async def sync(uid: int, balance: int | None = None) -> tuple[list[dict], list[dict]]:
    """Unlock anything newly earned. Returns (all badge views, newly unlocked views)."""
    stats = await collect_stats(uid, balance)
    recs = {r["id"]: r async for r in badges_col.find({"user_id": uid})}
    new = []
    for kind, tier, goal in DEFS:
        bid = f"{kind}_{tier}"
        if bid not in recs and stats.get(kind, 0) >= goal:
            rec = {"user_id": uid, "id": bid, "unlocked_at": now(), "claimed": False}
            try:
                await badges_col.insert_one(dict(rec))
                recs[bid] = rec
                new.append(bid)
            except DuplicateKeyError:
                recs[bid] = await badges_col.find_one({"user_id": uid, "id": bid})
    views = [_view(k, t, g, stats, recs.get(f"{k}_{t}")) for k, t, g in DEFS]
    return views, [v for v in views if v["id"] in new]


def summary(views: list[dict]) -> dict:
    return {"unlocked": sum(1 for v in views if v["unlocked"]), "total": len(views),
            "claimable": sum(1 for v in views if v["claimable"])}


async def claim(uid: int, bid: str) -> dict:
    if bid not in DEF_BY_ID:
        raise ApiError("Unknown badge.", 404)
    rec = await badges_col.find_one_and_update(
        {"user_id": uid, "id": bid, "claimed": False}, {"$set": {"claimed": True, "claimed_at": now()}})
    if not rec:
        raise ApiError("Nothing to claim for this badge.", 409, "not_claimable")
    reward = REWARD_BY_TIER[DEF_BY_ID[bid][1]]
    try:
        await credit(uid, reward, "badge")
    except Exception:
        await badges_col.update_one({"user_id": uid, "id": bid}, {"$set": {"claimed": False}})
        raise ApiError("Could not give the reward. Try again.", 500)
    return {"reward": reward, "balance": await get_balance(uid)}


# ── cheap path used by /api/me: read what is already stored, refresh in the background ──
_last_sync: dict[int, float] = {}
_tasks: set = set()


async def stored_views(uid: int) -> list[dict]:
    recs = {r["id"]: r async for r in badges_col.find({"user_id": uid})}
    return [_view(k, t, g, {k: g} if f"{k}_{t}" in recs else {}, recs.get(f"{k}_{t}")) for k, t, g in DEFS]


def refresh_later(uid: int, balance: int | None = None) -> None:
    """Run a full unlock check at most once a minute per user, without making the caller wait."""
    if time.monotonic() - _last_sync.get(uid, -999) < 60:
        return
    if len(_last_sync) > 20000:
        _last_sync.clear()
    _last_sync[uid] = time.monotonic()

    async def run():
        try:
            await sync(uid, balance)
        except Exception:
            pass
    task = asyncio.get_running_loop().create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
