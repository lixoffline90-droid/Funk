"""Rewards hub: lucky wheel, referrals, Watch & Earn (rewarded ads), profile share card."""
import asyncio
import base64
import httpx
import os
import secrets
import hmac
from pymongo.errors import DuplicateKeyError

from . import daily, events
from .deps import (BOT_USERNAME, TOKEN, LOGGER, WEBAPP_URL, ad_stats_col, ad_tickets_col, application, coins_col,
                   daily_col, pm_users_col, referrals_col, settings_col, user_collection, wheel_col, db)
from .util import ApiError, RateLimiter, body, credit, flag, get_balance, now, ok, to_int, user_lock

DAY = 86400
today = daily.today

# ═════════════════════════ lucky wheel ═════════════════════════
def _prizes() -> list[tuple[int, float]]:
    raw = os.getenv("WHEEL_PRIZES", "50:30,60:25,70:18,80:10,90:7,100:4,250:1.5,500:0.5,0:4")
    try:
        out = [(int(a), float(w)) for a, w in (p.split(":") for p in raw.split(",") if p.strip())]
        if len(out) >= 4 and all(w > 0 for _, w in out):
            return out
    except ValueError:
        pass
    return [(50, 30), (60, 25), (70, 18), (80, 10), (90, 7), (100, 4), (250, 1.5), (500, 0.5), (0, 4)]


PRIZES = _prizes()


async def wheel_state(uid: int) -> dict:
    doc = await wheel_col.find_one({"user_id": uid}) or {}
    can = doc.get("last_day") != today()
    return {"can_spin": can, "prizes": [a for a, _ in PRIZES], "seconds_to_reset": (today() + 1) * DAY - now(),
            "last_prize": doc.get("last_prize"), "total_spins": int(doc.get("spins", 0))}


async def api_wheel_spin(request):
    uid = request["user"]["id"]
    async with user_lock(uid):
        t = today()
        res = await wheel_col.update_one({"user_id": uid, "last_day": {"$lt": t}}, {"$set": {"last_day": t}, "$inc": {"spins": 1}})
        if not res.matched_count:
            if await wheel_col.find_one({"user_id": uid}, {"_id": 1}):
                raise ApiError("You already spun today. Come back tomorrow!", 409, "already_spun")
            try:
                await wheel_col.insert_one({"user_id": uid, "last_day": t, "spins": 1})
            except DuplicateKeyError:
                raise ApiError("You already spun today. Come back tomorrow!", 409, "already_spun")
        idx = secrets.SystemRandom().choices(range(len(PRIZES)), weights=[w for _, w in PRIZES])[0]
        base = PRIZES[idx][0]
        mult, _ = await events.perks()
        amount = base * mult
        try:
            if amount:
                await credit(uid, amount, "wheel")
        except Exception:
            await wheel_col.update_one({"user_id": uid}, {"$set": {"last_day": t - 1}, "$inc": {"spins": -1}})
            raise ApiError("Could not give the prize. Try again.", 500)
        await wheel_col.update_one({"user_id": uid}, {"$set": {"last_prize": amount}})
    return ok(index=idx, amount=amount, multiplier=mult, balance=await get_balance(uid), wheel=await wheel_state(uid))


async def api_wheel(request):
    return ok(await wheel_state(request["user"]["id"]))


# ═════════════════════════ referrals ═════════════════════════
REF_REFERRER = int(os.getenv("REF_REWARD_REFERRER", "100"))
REF_INVITED = int(os.getenv("REF_REWARD_INVITED", "50"))
REF_MAX = int(os.getenv("REF_MAX", "200"))
MILESTONES = {5: 500, 10: 1000, 25: 2500, 50: 5000}
ref_stats = db["webapp_ref_stats"]


def _bot() -> str:
    return (BOT_USERNAME or "").lstrip("@")


def ref_links(uid: int) -> dict:
    short = os.getenv("WEBAPP_SHORT_NAME", "").strip().strip("/")
    return {"bot": f"https://t.me/{_bot()}?start=ref_{uid}" if _bot() else "",
            "app": f"https://t.me/{_bot()}/{short}?startapp=ref_{uid}" if _bot() and short else ""}


async def is_new_user(uid: int, skip_pm: bool = False) -> bool:
    cols = [(settings_col, "user_id"), (coins_col, "user_id"), (user_collection, "id"), (daily_col, "user_id")]
    if not skip_pm:
        cols.append((pm_users_col, "_id"))
    for col, key in cols:
        if await col.find_one({key: uid}, {"_id": 1}):
            return False
    return True


async def try_claim_referral(invited_id: int, referrer_id: int, invited_name: str = "", assume_new: bool = False) -> dict | None:   # assume_new: caller just created the bot-PM record
    """Reward both sides once. Safe to call repeatedly / from the bot's /start. Returns a summary or None."""
    if invited_id == referrer_id or referrer_id <= 0:
        return None
    if not await is_new_user(invited_id, skip_pm=assume_new):
        return None
    if await referrals_col.find_one({"invited_id": invited_id}, {"_id": 1}):
        return None
    if not (await settings_col.find_one({"user_id": referrer_id}, {"_id": 1}) or await coins_col.find_one({"user_id": referrer_id}, {"_id": 1})
            or await user_collection.find_one({"id": referrer_id}, {"_id": 1}) or await pm_users_col.find_one({"_id": referrer_id}, {"_id": 1})):
        return None                                           # unknown referrer id
    if await referrals_col.count_documents({"referrer_id": referrer_id}) >= REF_MAX:
        return None
    try:
        await referrals_col.insert_one({"invited_id": invited_id, "referrer_id": referrer_id, "name": (invited_name or "")[:40],
                                        "created_at": now(), "reward_referrer": REF_REFERRER, "reward_invited": REF_INVITED})
    except DuplicateKeyError:
        return None
    await credit(referrer_id, REF_REFERRER, "referral")
    await credit(invited_id, REF_INVITED, "referral")
    n = await referrals_col.count_documents({"referrer_id": referrer_id})
    bonus = 0
    for m, amt in MILESTONES.items():
        if n >= m:
            hit = await ref_stats.update_one({"user_id": referrer_id, "milestones": {"$ne": m}}, {"$addToSet": {"milestones": m}}, upsert=False)
            if not hit.modified_count:
                try:
                    await ref_stats.insert_one({"user_id": referrer_id, "milestones": [m]})
                    hit_ok = True
                except DuplicateKeyError:
                    hit_ok = False
            else:
                hit_ok = True
            if hit_ok:
                await credit(referrer_id, amt, "referral")
                bonus += amt
    try:
        await application.bot.send_message(referrer_id, f"🎉 {invited_name or 'Someone'} joined with your link! +{REF_REFERRER + bonus:,} Edollers")
    except Exception:
        pass
    return {"referrer_id": referrer_id, "invited_reward": REF_INVITED, "referrer_reward": REF_REFERRER, "bonus": bonus}


async def referral_state(uid: int) -> dict:
    n = await referrals_col.count_documents({"referrer_id": uid})
    recent = await referrals_col.find({"referrer_id": uid}).sort("created_at", -1).limit(10).to_list(10)
    got = set((await ref_stats.find_one({"user_id": uid}) or {}).get("milestones", []))
    return {"links": ref_links(uid), "invited": n, "earned": n * REF_REFERRER + sum(MILESTONES[m] for m in got if m in MILESTONES),
            "reward_referrer": REF_REFERRER, "reward_invited": REF_INVITED, "max": REF_MAX,
            "milestones": [{"n": m, "reward": a, "reached": n >= m} for m, a in MILESTONES.items()],
            "recent": [{"id": r.get("invited_id"), "name": r.get("name") or "Collector", "ts": r.get("created_at")} for r in recent]}


async def api_referral(request):
    return ok(await referral_state(request["user"]["id"]))


# ═════════════════════════ Watch & Earn (rewarded ads) ═════════════════════════
ADS_BLOCK = os.getenv("ADSGRAM_BLOCK_ID", "").strip()
ADS_REWARD = int(os.getenv("ADS_REWARD", "100"))
ADS_DAILY = int(os.getenv("ADS_DAILY_LIMIT", "10"))
ADS_COOLDOWN = int(os.getenv("ADS_COOLDOWN", "45"))
ADS_MIN_WATCH = int(os.getenv("ADS_MIN_WATCH", "12"))
ADS_CB_SECRET = os.getenv("ADS_CALLBACK_SECRET", "").strip()
ADS_REQUIRE_CB = os.getenv("ADS_REQUIRE_CALLBACK", "0") == "1" and bool(ADS_CB_SECRET)


async def ads_state(uid: int) -> dict:
    s = await ad_stats_col.find_one({"user_id": uid, "day": today()}) or {}
    n = int(s.get("count", 0))
    return {"enabled": bool(ADS_BLOCK), "block_id": ADS_BLOCK, "reward": ADS_REWARD, "daily_limit": ADS_DAILY,
            "watched_today": n, "remaining": max(0, ADS_DAILY - n), "min_watch": ADS_MIN_WATCH,
            "cooldown_left": max(0, int(s.get("last_at", 0)) + ADS_COOLDOWN - now())}


async def api_ads_state(request):
    return ok(await ads_state(request["user"]["id"]))


async def api_ads_start(request):
    uid = request["user"]["id"]
    if not ADS_BLOCK:
        raise ApiError("Watch & Earn is not available yet.", 503, "ads_disabled")
    st = await ads_state(uid)
    if st["remaining"] <= 0:
        raise ApiError("You reached today's ad limit. Come back tomorrow!", 409, "ads_limit")
    if st["cooldown_left"] > 0:
        raise ApiError("Please wait a moment before the next ad.", 429, "ads_cooldown", retry_after=st["cooldown_left"])
    await ad_tickets_col.delete_many({"user_id": uid, "status": "open"})
    token = secrets.token_urlsafe(18)
    await ad_tickets_col.insert_one({"token": token, "user_id": uid, "status": "open", "created_at": now()})
    return ok(ticket=token, min_watch=ADS_MIN_WATCH)


async def api_ads_claim(request):
    uid = request["user"]["id"]
    token = str((await body(request)).get("ticket", ""))[:60]
    async with user_lock(uid):
        t = now()
        tk = await ad_tickets_col.find_one({"token": token, "user_id": uid})
        if not tk or tk["status"] != "open" or t - tk["created_at"] > 900:
            raise ApiError("This ad session is no longer valid. Start again.", 409, "ads_invalid")
        if t - tk["created_at"] < ADS_MIN_WATCH:
            flag(uid, "ads_fast", "claimed before the ad could finish")
            raise ApiError("Watch the whole ad to get the reward.", 409, "ads_too_fast")
        st = await ads_state(uid)
        if st["remaining"] <= 0:
            raise ApiError("You reached today's ad limit. Come back tomorrow!", 409, "ads_limit")
        if st["cooldown_left"] > 0:
            raise ApiError("Please wait a moment before the next ad.", 429, "ads_cooldown", retry_after=st["cooldown_left"])
        # $not/$gte: callback wala naya doc "count" ke bina banta hai, "$lt" use match nahi karta tha
        flt = {"user_id": uid, "day": today(), "count": {"$not": {"$gte": ADS_DAILY}}}
        if ADS_REQUIRE_CB:
            flt["cb_pending"] = {"$gt": 0}
        upd = {"$inc": {"count": 1, **({"cb_pending": -1} if ADS_REQUIRE_CB else {})}, "$set": {"last_at": t}}
        try:
            res = await ad_stats_col.update_one(flt, upd, upsert=not ADS_REQUIRE_CB)
        except DuplicateKeyError:
            raise ApiError("You reached today's ad limit. Come back tomorrow!", 409, "ads_limit")
        if ADS_REQUIRE_CB and not res.matched_count:
            raise ApiError("The ad was not confirmed yet. Wait a few seconds and try again.", 409, "ads_unconfirmed")
        if not (await ad_tickets_col.update_one({"token": token, "status": "open"}, {"$set": {"status": "claimed", "claimed_at": t}})).modified_count:
            raise ApiError("This ad session is no longer valid. Start again.", 409, "ads_invalid")
        try:
            await credit(uid, ADS_REWARD, "ads")
        except Exception:
            await ad_stats_col.update_one({"user_id": uid, "day": today()}, {"$inc": {"count": -1}})
            raise ApiError("Could not give the reward. Try again.", 500)
    return ok(reward=ADS_REWARD, balance=await get_balance(uid), ads=await ads_state(uid))


async def api_ads_callback(request):
    """Optional server-to-server confirmation (Adsgram 'Reward URL': .../api/ads/adsgram?userid=[userId]&secret=...)."""
    if not ADS_CB_SECRET or not hmac.compare_digest(request.query.get("secret", ""), ADS_CB_SECRET):
        raise ApiError("Forbidden.", 403)
    uid = to_int(request.query.get("userid"))
    if uid is None:
        raise ApiError("Bad user.", 400)
    try:
        await ad_stats_col.update_one({"user_id": uid, "day": today()}, {"$inc": {"cb_pending": 1}}, upsert=True)
    except DuplicateKeyError:
        await ad_stats_col.update_one({"user_id": uid, "day": today()}, {"$inc": {"cb_pending": 1}})
    from aiohttp import web
    return web.Response(text="ok")


# ═════════════════════════ hub + share card ═════════════════════════
async def api_rewards(request):
    uid = request["user"]["id"]
    d, w, r, a, evs = await asyncio.gather(daily.get_view(uid), wheel_state(uid), referral_state(uid), ads_state(uid), events.home_events())
    return ok(daily=d, wheel=w, referral=r, ads=a, events=evs)


SHARE_LIMIT = RateLimiter(5, 60)


async def api_share_card(request):
    u = request["user"]
    uid = u["id"]
    if SHARE_LIMIT.check(uid):
        raise ApiError("Slow down a little.", 429, "rate_limited")
    data = str((await body(request)).get("image", ""))
    if "," in data[:40]:
        data = data.split(",", 1)[1]
    try:
        raw = base64.b64decode(data, validate=True)
    except Exception:
        raise ApiError("Invalid image.")
    if not 1000 < len(raw) <= 700_000 or not (raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:3] == b"\xff\xd8\xff"):
        raise ApiError("Invalid image.")
    links = ref_links(uid)
    link = links["app"] or links["bot"]
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🎴 Play Waifu Catcher", url=link)]]) if link else None
    try:
        msg = await application.bot.send_photo(chat_id=uid, photo=raw, caption="My Waifu Catcher profile ✨\nForward this to your friends!" + (f"\n{link}" if link else ""), reply_markup=kb)
    except Exception as exc:
        LOGGER.warning("[share] send failed for %s: %s", uid, exc)
        raise ApiError("Open the bot chat first (send /start to the bot), then try again.", 409, "share_failed")
    return ok(ok=True, prepared_id=await _prepare_share(uid, msg, link))


async def _prepare_share(uid: int, msg, link) -> str | None:
    """Telegram ka 'kisi bhi chat mein share' wala message (Bot API 8.0). Fail ho to DM wala hi kaafi."""
    try:
        result = {"type": "photo", "id": secrets.token_hex(8), "photo_file_id": msg.photo[-1].file_id,
                  "caption": "My Waifu Catcher profile ✨" + (f"\n{link}" if link else "")}
        if link:
            result["reply_markup"] = {"inline_keyboard": [[{"text": "🎴 Play Waifu Catcher", "url": link}]]}
        async with httpx.AsyncClient(timeout=10) as http:
            r = (await http.post(f"https://api.telegram.org/bot{TOKEN}/savePreparedInlineMessage", json={
                "user_id": uid, "result": result, "allow_user_chats": True, "allow_bot_chats": True,
                "allow_group_chats": True, "allow_channel_chats": True})).json()
        if r.get("ok"):
            return r["result"]["id"]
        LOGGER.warning("[share] prepare failed: %s", r.get("description"))
    except Exception as exc:
        LOGGER.warning("[share] prepare failed: %s", type(exc).__name__)   # URL mein token hota hai
    return None
