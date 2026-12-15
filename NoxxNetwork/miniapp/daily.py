"""Daily reward + streak (UTC days)."""
import os

from pymongo.errors import DuplicateKeyError

from .deps import daily_col
from .util import ApiError, credit, get_balance, now, ok, user_lock

DAY = 86400


def _rewards() -> list[int]:
    raw = os.getenv("DAILY_REWARDS", "500,600,700,800,900,1000,1200")
    try:
        vals = [max(1, int(x)) for x in raw.split(",") if x.strip()]
    except ValueError:
        vals = []
    return vals if len(vals) == 7 else [500, 600, 700, 800, 900, 1000, 1200]


REWARDS = _rewards()
CYCLE_BONUS = int(os.getenv("DAILY_BONUS", "1500") or 0)     # extra on every 7th day of a streak


def today() -> int:
    return now() // DAY


def view(doc: dict | None) -> dict:
    t = today()
    last = (doc or {}).get("last_day")
    streak = int((doc or {}).get("streak", 0))
    if last is None or last < t - 1:
        streak = 0                                    # streak broken
    claimed_today = last == t
    return {
        "streak": streak,
        "best": int((doc or {}).get("best", 0)),
        "can_claim": not claimed_today,
        "claimed_today": claimed_today,
        "rewards": REWARDS,
        "day_index": streak % 7,
        "next_reward": REWARDS[streak % 7] + (CYCLE_BONUS if (streak + 1) % 7 == 0 else 0),
        "seconds_to_reset": (t + 1) * DAY - now(),
        "total_claims": int((doc or {}).get("total", 0)),
    }


async def get_view(uid: int) -> dict:
    return view(await daily_col.find_one({"user_id": uid}))


async def claim(uid: int) -> dict:
    async with user_lock(uid):
        doc = await daily_col.find_one({"user_id": uid})
        t = today()
        last = (doc or {}).get("last_day")
        if last == t:
            raise ApiError("You already claimed today. Come back tomorrow!", 409, "already_claimed")
        prev = int((doc or {}).get("streak", 0)) if last == t - 1 else 0
        streak = prev + 1
        from .events import perks
        mult, _ = await perks()
        reward = REWARDS[(streak - 1) % 7] * mult
        bonus = (CYCLE_BONUS if streak % 7 == 0 else 0) * mult
        new = {"last_day": t, "streak": streak, "best": max(streak, int((doc or {}).get("best", 0))),
               "total": int((doc or {}).get("total", 0)) + 1, "updated_at": now()}
        try:
            if doc is None:
                await daily_col.insert_one({"user_id": uid, **new})
            else:
                res = await daily_col.update_one({"user_id": uid, "last_day": last}, {"$set": new})
                if res.modified_count == 0:
                    raise ApiError("You already claimed today. Come back tomorrow!", 409, "already_claimed")
        except DuplicateKeyError:
            raise ApiError("You already claimed today. Come back tomorrow!", 409, "already_claimed")
        try:
            await credit(uid, reward + bonus, "daily")
        except Exception:
            if doc is None:
                await daily_col.delete_one({"user_id": uid})
            else:
                await daily_col.replace_one({"user_id": uid}, doc)
            raise ApiError("Could not give the reward. Try again.", 500)
        return {"reward": reward, "bonus": bonus, "streak": streak, "multiplier": mult, "balance": await get_balance(uid),
                "daily": view({"user_id": uid, **new})}
