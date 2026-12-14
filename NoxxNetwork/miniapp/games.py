"""Mines. The server decides everything; the client never sees mine positions."""
import os
import secrets

from pymongo import ReturnDocument

from .deps import LOGGER, coins_col, mines_col
from .util import track, ApiError, body, get_balance, now, ok, to_int, user_lock

GRID = 25
MODES = {"easy": 3, "medium": 5, "hard": 10}
EDGE = float(os.getenv("MINES_EDGE", "0.03"))
MIN_BET = int(os.getenv("MINES_MIN_BET", "10"))
MAX_BET = int(os.getenv("MINES_MAX_BET", "100000"))
MAX_PAYOUT = int(os.getenv("MINES_MAX_PAYOUT", "5000000"))


def mines_mult(mines: int, k: int) -> float:
    if k <= 0:
        return 1.0
    m = 1.0
    for i in range(k):
        m *= (GRID - i) / (GRID - mines - i)
    return m * (1 - EDGE)


def mines_config() -> dict:
    return {"min": MIN_BET, "max": MAX_BET, "grid": GRID,
            "modes": [{"id": k, "mines": v, "first": round(mines_mult(v, 1), 2)} for k, v in MODES.items()]}


def _payout(bet, mines, k):
    return min(int(bet * mines_mult(mines, k)), MAX_PAYOUT)


def _view(g, reveal=False):
    k, mc = len(g["revealed"]), g["mines_count"]
    v = {"mode": g["mode"], "mines_count": mc, "bet": g["bet"], "status": g["status"],
         "revealed": g["revealed"], "mult": round(mines_mult(mc, k), 4),
         "cash": _payout(g["bet"], mc, k) if k else 0,
         "next_mult": round(mines_mult(mc, k + 1), 4) if k < GRID - mc else None}
    if reveal:
        v["mines"] = g["mines"]
    return v


async def _active(uid):
    return await mines_col.find_one({"user_id": uid, "status": "active"})


async def api_state(request):
    g = await _active(request["user"]["id"])
    return ok(game=_view(g) if g else None)


async def api_start(request):
    uid = request["user"]["id"]
    data = await body(request)
    mode, bet = data.get("mode"), to_int(data.get("bet"))
    if mode not in MODES:
        raise ApiError("Choose a difficulty.")
    if bet is None or not MIN_BET <= bet <= MAX_BET:
        raise ApiError(f"Bet must be between {MIN_BET:,} and {MAX_BET:,}.")
    async with user_lock(uid):
        if await _active(uid):
            raise ApiError("You already have a game in progress.", 409)
        paid = await coins_col.find_one_and_update(
            {"user_id": uid, "coins": {"$gte": bet}}, {"$inc": {"coins": -bet}}, return_document=ReturnDocument.AFTER)
        if not paid:
            raise ApiError("Not enough Edollers.", 402)
        track("mines", out=bet)
        mc = MODES[mode]
        game = {"user_id": uid, "mode": mode, "mines_count": mc, "bet": bet,
                "mines": sorted(secrets.SystemRandom().sample(range(GRID), mc)),
                "revealed": [], "status": "active", "created_at": now()}
        try:
            await mines_col.insert_one(game)
        except Exception as exc:
            LOGGER.error("[mines] could not start, refunding %s: %s", uid, exc)
            await coins_col.update_one({"user_id": uid}, {"$inc": {"coins": bet}})
            raise ApiError("Could not start the game. You were not charged.", 500)
    return ok(game=_view(game), balance=int(paid.get("coins", 0)))


async def _settle(g, status, pay, uid, extra=None) -> bool:
    claimed = await mines_col.find_one_and_update(
        {"_id": g["_id"], "status": "active"},
        {"$set": {"status": status, "payout": pay, "ended_at": now(), **(extra or {})}})
    if not claimed:
        return False
    if pay:
        try:
            await coins_col.update_one({"user_id": uid}, {"$inc": {"coins": pay}}, upsert=True)
            track("mines", inn=pay)
        except Exception as exc:
            LOGGER.error("[mines] payout failed for %s: %s", uid, exc)
            await mines_col.update_one({"_id": g["_id"]}, {"$set": {"status": "active"}})
            return False
    g["status"] = status
    return True


async def api_reveal(request):
    uid = request["user"]["id"]
    tile = to_int((await body(request)).get("tile"), -1)
    if not 0 <= tile < GRID:
        raise ApiError("Invalid tile.")
    async with user_lock(uid):
        g = await _active(uid)
        if not g:
            raise ApiError("No active game.", 404, "no_game")
        if tile in g["revealed"]:
            raise ApiError("Tile already opened.", 409)
        if tile in g["mines"]:
            await _settle(g, "lost", 0, uid, {"picked": tile})
            return ok(boom=True, tile=tile, game=_view(g, True), balance=await get_balance(uid))
        g["revealed"].append(tile)
        await mines_col.update_one({"_id": g["_id"]}, {"$set": {"revealed": g["revealed"]}})
        if len(g["revealed"]) == GRID - g["mines_count"]:
            pay = _payout(g["bet"], g["mines_count"], len(g["revealed"]))
            if not await _settle(g, "cashed", pay, uid):
                raise ApiError("Could not finish the game. Try again.", 500)
            return ok(boom=False, cleared=True, payout=pay, tile=tile, game=_view(g, True),
                      balance=await get_balance(uid))
        return ok(boom=False, tile=tile, game=_view(g))


async def api_cashout(request):
    uid = request["user"]["id"]
    async with user_lock(uid):
        g = await _active(uid)
        if not g:
            raise ApiError("No active game.", 404, "no_game")
        if not g["revealed"]:
            raise ApiError("Open at least one tile first.")
        pay = _payout(g["bet"], g["mines_count"], len(g["revealed"]))
        if not await _settle(g, "cashed", pay, uid):
            raise ApiError("Could not cash out. Try again.", 500)
        return ok(payout=pay, game=_view(g, True), balance=await get_balance(uid))
