"""Redeem codes (Edollers or a waifu). Same collection as the bot's /redeem, so codes work in both places."""
import random
import re
import string
import time

from .deps import LOGGER, collection, redeem_col, user_collection
from .tiers import card
from .util import ApiError, RateLimiter, body, clean_str, credit, flag, get_balance, now, ok, to_int, user_lock
from .admin import need_admin, log

CODE_RE = re.compile(r"^[A-Z0-9]{4,20}$")
FAILS = RateLimiter(6, 600)          # 6 wrong codes per 10 minutes per user (stops guessing)
MAX_COINS = 100_000_000


def _view(c: dict) -> dict:
    ch = c.get("character_data")
    kind = c.get("kind") or ("coins" if c.get("amount") and not ch and not c.get("character_id") else "waifu")
    return {"code": c["code"], "kind": kind, "amount": int(c.get("amount", 0)),
            "card": card(ch) if ch else None, "max_uses": int(c.get("max_uses", 0)),
            "used": len(c.get("redeemed_by", [])), "expires_at": int(c.get("expires_at") or 0),
            "created_at": int(c.get("created_at") or 0)}


async def redeem_code(u: dict, raw) -> dict:
    """Redeem a code for a Telegram user dict {id, username, first_name}. Shared by the Mini App and the bot's /redeem.
    Returns {"kind": "coins"|"waifu", ...}; raises ApiError with a user-readable message."""
    uid = u["id"]
    code = clean_str(raw, 40).upper()

    def too_many(wait):
        flag(uid, "redeem_guess", "wrong codes")
        return ApiError("Too many wrong codes. Try again later.", 429, "rate_limited", retry_after=wait)

    if not CODE_RE.match(code):
        wait = FAILS.check(uid)
        if wait:
            raise too_many(wait)
        raise ApiError("Invalid code.", 404, "invalid_code")
    async with user_lock(uid):
        doc = await redeem_col.find_one({"code": code})
        if not doc:
            wait = FAILS.check(uid)
            if wait:
                raise too_many(wait)
            raise ApiError("Invalid or expired code.", 404, "invalid_code")
        v = _view(doc)
        if v["expires_at"] and v["expires_at"] < now():
            raise ApiError("This code has expired.", 409, "code_expired")
        if uid in doc.get("redeemed_by", []):
            raise ApiError("You already redeemed this code.", 409, "already_redeemed")
        mx = v["max_uses"]
        flt = {"code": code, "redeemed_by": {"$ne": uid}}
        if mx > 0:
            flt[f"redeemed_by.{mx - 1}"] = {"$exists": False}       # atomic "still has a free use"
        claimed = await redeem_col.find_one_and_update(flt, {"$push": {"redeemed_by": uid}}, return_document=True)
        if not claimed:
            raise ApiError("This code has no uses left.", 409, "code_exhausted")
        try:
            if v["kind"] == "coins":
                await credit(uid, v["amount"], "redeem")
                result = {"kind": "coins", "amount": v["amount"]}
            else:
                ch = doc.get("character_data") or await collection.find_one({"id": doc.get("character_id")})
                if not ch:
                    raise ApiError("This code's waifu no longer exists.", 404, "invalid_code")
                ch = {k: val for k, val in ch.items() if k != "_id"}
                await user_collection.update_one(
                    {"id": uid}, {"$push": {"characters": ch},
                                  "$setOnInsert": {"username": u.get("username"), "first_name": u.get("first_name")}},
                    upsert=True)
                result = {"kind": "waifu", "card": card(ch), "character": ch}
        except Exception as exc:
            await redeem_col.update_one({"code": code}, {"$pull": {"redeemed_by": uid}})      # give the use back
            if isinstance(exc, ApiError):
                raise
            LOGGER.error("[redeem] failed for %s: %s", uid, exc)
            raise ApiError("Could not redeem right now. Try again.", 500)
        left = None
        if mx > 0:
            left = max(0, mx - len(claimed.get("redeemed_by", [])))
            if left == 0:
                await redeem_col.delete_one({"code": code})                  # last use: same behaviour as the bot
        result["left"] = left
    return result


async def api_redeem(request):
    u = request["user"]
    result = await redeem_code(u, (await body(request)).get("code"))
    result.pop("character", None)
    result.pop("left", None)
    return ok(result, balance=await get_balance(u["id"]))


# ── admin ─────────────────────────────────────────────────────────────
async def api_codes(request):
    need_admin(request)
    rows = await redeem_col.find({}).sort("created_at", -1).limit(100).to_list(100)
    return ok(items=[_view(r) for r in rows])


async def api_code_create(request):
    need_admin(request)
    d = await body(request)
    kind = d.get("kind")
    max_uses = to_int(d.get("max_uses"), 0)
    expires = to_int(d.get("expires_at"), 0) or 0
    if max_uses is None or not 0 <= max_uses <= 1_000_000:
        raise ApiError("Max uses must be 0 (unlimited) or a positive number.")
    if expires and expires < now():
        raise ApiError("Expiry must be in the future.")
    doc = {"created_by": request["user"]["id"], "created_at": now(), "max_uses": max_uses,
           "expires_at": expires, "redeemed_by": [], "kind": kind}
    if kind == "coins":
        amount = to_int(d.get("amount"))
        if amount is None or not 1 <= amount <= MAX_COINS:
            raise ApiError(f"Amount must be between 1 and {MAX_COINS:,}.")
        doc["amount"] = amount
    elif kind == "waifu":
        wid = clean_str(d.get("waifu_id"), 40)
        ch = await collection.find_one({"id": wid})
        if not ch:
            raise ApiError("Waifu not found.", 404)
        doc["character_id"] = wid
        doc["character_data"] = {k: v for k, v in ch.items() if k != "_id"}
    else:
        raise ApiError("Choose coins or waifu.")
    custom = clean_str(d.get("code"), 20).upper()
    if custom:
        if not CODE_RE.match(custom):
            raise ApiError("Custom code must be 4-20 letters or digits.")
        if await redeem_col.find_one({"code": custom}):
            raise ApiError("That code already exists.", 409)
        code = custom
    else:
        code = None
        for _ in range(10):
            c = "".join(random.choices(string.ascii_uppercase + string.digits, k=10))
            if not await redeem_col.find_one({"code": c}):
                code = c
                break
        if not code:
            raise ApiError("Could not generate a code. Try again.", 500)
    await redeem_col.insert_one({"code": code, **doc})
    await log(request, "code.create", f"{code} {kind} {doc.get('amount') or doc.get('character_id')} x{max_uses or 'inf'}")
    return ok(ok=True, code=code)


async def api_code_delete(request):
    need_admin(request)
    code = clean_str((await body(request)).get("code"), 40).upper()
    res = await redeem_col.delete_one({"code": code})
    await log(request, "code.delete", code)
    return ok(ok=bool(res.deleted_count))
