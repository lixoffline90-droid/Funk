"""Profile styles (cosmetic backgrounds). Colours live in the web app; unlock rules live here."""
from . import badges
from .deps import coins_col, daily_col, user_collection
from .tiers import TIERS, tier_of

# id, rule. Rules: free | streak N | waifus N | coins N | tier NAME | badge_tier NAME
STYLES = [("default", None), ("sakura", None), ("midnight", None),
          ("sunset", ("streak", 7)), ("aurora", ("waifus", 25)), ("royal", ("tier", "epic")),
          ("gold", ("tier", "legendary")), ("galaxy", ("tier", "mythic")), ("neon", ("coins", 100000)),
          ("diamond", ("badge_tier", "diamond"))]
IDS = [s for s, _ in STYLES]


async def user_stats(uid: int) -> dict:
    coins = await coins_col.find_one({"user_id": uid}) or {}
    daily = await daily_col.find_one({"user_id": uid}) or {}
    doc = await user_collection.find_one({"id": uid}, {"characters.rarity": 1}) or {}
    chars = doc.get("characters", [])
    views = await badges.stored_views(uid)
    return {"coins": int(coins.get("coins", 0)), "streak": int(daily.get("best", 0)), "waifus": len(chars),
            "tier": {tier_of(c.get("rarity")) for c in chars},
            "badge_tier": {v["tier"] for v in views if v["unlocked"]}}


def unlocked(rule, st: dict) -> bool:
    if not rule:
        return True
    kind, val = rule
    if kind in ("tier", "badge_tier"):
        return val in st[kind]
    return st[kind] >= val


async def listing(uid: int) -> list[dict]:
    st = await user_stats(uid)
    return [{"id": i, "unlocked": unlocked(r, st), "need": {"kind": r[0], "value": r[1]} if r else None} for i, r in STYLES]


async def can_use(uid: int, style: str) -> bool:
    rule = dict(STYLES).get(style, "x")
    if rule == "x":
        return False
    return unlocked(rule, await user_stats(uid)) if rule else True
