"""aiohttp app: auth, rate limits, security headers, static files, routes."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from aiohttp import web
from pymongo.errors import PyMongoError

from . import admin, adminchars, analytics, bundles, guild, mail, social, styles, watch, daily, events, games, market, profile, redeem, rewards, session, shop, wishlist
from .deps import (LOGGER, TOKEN, WEBROOT, browser_tokens_col, redeem_col, coins_col, badges_col, banned_users_col, banners_col, daily_col, is_admin,
                   market_col, mines_col, settings_col, shop_items, shop_purchases, wheel_col, referrals_col, ad_stats_col,
                   ad_tickets_col, wishlist_col, events_col, econ_col, dau_col, friends_col, guilds_col, guild_members_col,
                   bundles_col, bundle_buys_col, mail_col, mail_state_col, flags_col, user_day_col, group_stats_col, profile_views_col)
from .util import ApiError, RateLimiter, client_ip, flag

import os

READ_LIMITER = RateLimiter(int(os.getenv("API_READ_LIMIT", "120")))
WRITE_LIMITER = RateLimiter(int(os.getenv("API_WRITE_LIMIT", "40")))
_ban_cache: dict[int, tuple[float, bool]] = {}
AUTH_FAIL = RateLimiter(int(os.getenv("API_AUTH_FAIL_LIMIT", "25")), 60)     # bad credentials per IP per minute
ADMIN_MAX_AGE = int(os.getenv("ADMIN_AUTH_MAX_AGE", "21600"))                 # admin writes need a launch < 6h old


ADS_ON = bool(os.getenv("ADSGRAM_BLOCK_ID", "").strip())
_ADS = " https://sad.adsgram.ai https://*.adsgram.ai" if ADS_ON else ""
CSP = ("default-src 'self'; script-src 'self' https://telegram.org" + _ADS + "; "
       "frame-src" + (_ADS or " 'none'") + "; media-src 'self' https:; "
       "style-src-elem 'self' 'unsafe-inline' https://fonts.googleapis.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data: blob: https:; connect-src 'self'" + _ADS + "; base-uri 'none'; "
       "form-action 'none'; frame-ancestors https://web.telegram.org https://webk.telegram.org https://webz.telegram.org")


def verify_init_data(init_data: str, max_age: int = 86400):
    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        got = pairs.pop("hash", None)
        if not got or not TOKEN:
            return None
        check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
        secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, got):
            return None
        age = time.time() - int(pairs.get("auth_date", 0))
        if age > max_age or age < -300:
            return None
        user = json.loads(pairs["user"])
        if not (isinstance(user, dict) and isinstance(user.get("id"), int)):
            return None
        user["_age"] = int(age)
        sp = pairs.get("start_param", "")
        if sp:
            user["_start"] = sp[:64]
        return user
    except Exception:
        return None


async def _is_banned(uid: int) -> bool:
    hit = _ban_cache.get(uid)
    if hit and time.monotonic() - hit[0] < 20:
        return hit[1]
    banned = await banned_users_col.find_one({"user_id": uid}) is not None
    if len(_ban_cache) > 20000:
        _ban_cache.clear()
    _ban_cache[uid] = (time.monotonic(), banned)
    return banned


@web.middleware
async def secure_mw(request: web.Request, handler):
    start = time.monotonic()
    try:
        resp = await handler(request)
    except ApiError as e:
        resp = e.response()
    except web.HTTPException as e:
        if request.path.startswith("/api/"):
            resp = web.json_response({"error": e.reason, "code": "http_error"}, status=e.status)
        else:
            raise
    except PyMongoError as exc:
        LOGGER.error("[webapp] database error on %s: %s", request.path, exc)
        resp = web.json_response({"error": "Database is busy. Please try again.", "code": "db_error"}, status=503)
    except Exception:
        LOGGER.exception("[webapp] unhandled error on %s", request.path)
        resp = web.json_response({"error": "Something went wrong.", "code": "server_error"}, status=500)
    if request.path.startswith("/api/") and isinstance(resp, web.Response) and resp.body and len(resp.body) > 800 \
            and "Content-Encoding" not in resp.headers:
        resp.enable_compression()
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = CSP
    resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
    resp.headers["Strict-Transport-Security"] = "max-age=31536000"
    resp.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
        ms = (time.monotonic() - start) * 1000
        if ms > 1500 or resp.status >= 500:
            LOGGER.warning("[webapp] %s %s -> %s in %.0fms", request.method, request.path, resp.status, ms)
    return resp


@web.middleware
async def auth_mw(request: web.Request, handler):
    if not request.path.startswith("/api/"):
        return await handler(request)
    if request.path in ("/api/auth/browser", "/api/ads/adsgram"):    # no Telegram credentials (token exchange / ad callback)
        return await handler(request)
    user = verify_init_data(request.headers.get("X-Init-Data", ""))
    if not user and request.headers.get("X-Session"):
        user = session.verify_session(request.headers["X-Session"])
    if not user:
        wait = AUTH_FAIL.check(hash(client_ip(request)))
        if wait:
            raise ApiError("Too many failed attempts.", 429, "rate_limited", retry_after=wait)
        raise ApiError("Please reopen the app from Telegram.", 401)
    uid = user["id"]
    if request.path.startswith("/api/admin/") and request.method != "GET" and user.get("_age", 0) > ADMIN_MAX_AGE:
        raise ApiError("Your session is too old for admin changes. Close and reopen the app.", 401, "stale_auth")
    limiter = WRITE_LIMITER if request.method != "GET" else READ_LIMITER
    wait = limiter.check(uid)
    if wait:
        flag(uid, "rate_limit", request.path)
        raise ApiError("Too many requests. Slow down a little.", 429, "rate_limited", retry_after=wait)
    if await _is_banned(uid):
        raise ApiError("Your account is restricted.", 403, "banned")
    request["user"] = user
    request["admin"] = is_admin(uid)
    return await handler(request)


import asyncio
import gzip
import mimetypes
import re

_STATIC: dict[str, tuple[bytes, bytes, str, str]] = {}      # path -> (raw, gzipped, etag, content-type)
_CSS_LINK = re.compile(r'(?:<link rel="stylesheet" href="css/[a-z]+\.css">\s*)+')


def _pack(raw: bytes, ctype: str):
    return raw, gzip.compress(raw, 6), '"' + hashlib.md5(raw).hexdigest()[:16] + '"', ctype


def _load_static(rel: str):
    """Read a file from WEBROOT once, keep raw + gzip in memory. None if it isn't a regular file inside WEBROOT."""
    hit = _STATIC.get(rel)
    if hit:
        return hit
    if rel == "css/all.css":
        parts = ["base", "themes", "layout", "components", "cards", "views", "rewards"]
        raw = "\n".join(open(os.path.join(WEBROOT, "css", p + ".css"), encoding="utf-8").read() for p in parts).encode()
        _STATIC[rel] = _pack(raw, "text/css")
        return _STATIC[rel]
    full = os.path.realpath(os.path.join(WEBROOT, rel))
    if not full.startswith(os.path.realpath(WEBROOT) + os.sep) or not os.path.isfile(full):
        return None
    ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
    if full.endswith(".js"):
        ctype = "text/javascript"
    with open(full, "rb") as f:
        raw = f.read()
    if rel == "index.html":                      # one CSS request instead of six
        raw = _CSS_LINK.sub('<link rel="stylesheet" href="css/all.css">\n', raw.decode()).encode()
    _STATIC[rel] = _pack(raw, ctype)
    return _STATIC[rel]


async def _serve(request: web.Request, rel: str, cache: str) -> web.Response:
    item = _load_static(rel)
    if not item:
        raise web.HTTPNotFound()
    raw, gz, etag, ctype = item
    headers = {"ETag": etag, "Cache-Control": cache, "Vary": "Accept-Encoding"}
    if request.headers.get("If-None-Match") == etag:
        return web.Response(status=304, headers=headers)
    cs = "utf-8" if ctype.startswith("text") or "javascript" in ctype else None
    if "gzip" in request.headers.get("Accept-Encoding", "") and len(raw) > 600:
        headers["Content-Encoding"] = "gzip"
        return web.Response(body=gz, content_type=ctype.split(";")[0], charset=cs, headers=headers)
    return web.Response(body=raw, content_type=ctype.split(";")[0], charset=cs, headers=headers)


async def index(request):
    return await _serve(request, "index.html", "no-cache")


async def static_file(request):
    rel = request.match_info["sub"] + "/" + request.match_info["path"]
    if ".." in rel or rel.startswith("/"):
        raise web.HTTPNotFound()
    return await _serve(request, rel, "public, max-age=300")


async def health(request):
    return web.Response(text="ok")


def build_app() -> web.Application:
    app = web.Application(middlewares=[secure_mw, auth_mw], client_max_size=1024 * 1024)
    g, p = web.get, web.post
    app.add_routes([
        g("/", index), g("/health", health),
        g("/api/me", profile.api_me), p("/api/settings", profile.api_settings),
        g("/api/mywaifus", profile.api_mywaifus), g("/api/home", profile.api_home),
        p("/api/daily/claim", profile.api_daily_claim),
        g("/api/badges", profile.api_badges), p("/api/badges/claim", profile.api_badge_claim),
        g("/api/leaderboard", profile.api_leaderboard),
        g("/api/shop", shop.api_shop), p("/api/shop/buy", shop.api_shop_buy),
        g("/api/market", market.api_market), g("/api/market/mine", market.api_market_mine),
        p("/api/market/sell", market.api_market_sell), p("/api/market/buy", market.api_market_buy),
        p("/api/market/cancel", market.api_market_cancel),
        g("/api/mines/state", games.api_state), p("/api/mines/start", games.api_start),
        p("/api/mines/reveal", games.api_reveal), p("/api/mines/cashout", games.api_cashout),
        g("/api/admin/stats", admin.api_stats), g("/api/admin/catalog", admin.api_catalog),
        p("/api/admin/shop/add", admin.api_shop_add), p("/api/admin/shop/remove", admin.api_shop_remove),
        g("/api/admin/banners", admin.api_banners), p("/api/admin/banners/save", admin.api_banner_save),
        p("/api/admin/banners/delete", admin.api_banner_delete),
        g("/api/admin/user", admin.api_user), p("/api/admin/user/coins", admin.api_user_coins),
        p("/api/admin/user/ban", admin.api_user_ban),
        g("/api/admin/listings", admin.api_listings), p("/api/admin/listing/cancel", admin.api_listing_cancel),
        g("/api/admin/log", admin.api_log),
        p("/api/redeem", redeem.api_redeem), p("/api/session/browser", session.api_session_browser),
        p("/api/auth/browser", session.api_auth_browser),
        g("/api/admin/codes", redeem.api_codes), p("/api/admin/codes/create", redeem.api_code_create),
        p("/api/admin/codes/delete", redeem.api_code_delete),
        g("/api/rewards", rewards.api_rewards), g("/api/wheel", rewards.api_wheel), p("/api/wheel/spin", rewards.api_wheel_spin),
        g("/api/referral", rewards.api_referral),
        g("/api/ads/state", rewards.api_ads_state), p("/api/ads/start", rewards.api_ads_start), p("/api/ads/claim", rewards.api_ads_claim),
        g("/api/ads/adsgram", rewards.api_ads_callback),
        p("/api/share/card", rewards.api_share_card),
        g("/api/wishlist", wishlist.api_wishlist), p("/api/wishlist/toggle", wishlist.api_wishlist_toggle),
        g("/api/characters", wishlist.api_characters),
        g("/api/admin/events", events.api_events), p("/api/admin/events/save", events.api_event_save),
        p("/api/admin/events/delete", events.api_event_delete),
        g("/api/avatar", social.api_avatar), g("/api/user", social.api_user_profile),
        g("/api/profile/styles", profile.api_styles),
        g("/api/friends", social.api_friends), p("/api/friends/request", social.api_friend_request),
        p("/api/friends/respond", social.api_friend_respond), p("/api/friends/remove", social.api_friend_remove),
        g("/api/guild", guild.api_guild), g("/api/guild/view", guild.api_guild_view), g("/api/guilds", guild.api_guilds),
        p("/api/guild/create", guild.api_guild_create), p("/api/guild/join", guild.api_guild_join),
        p("/api/guild/leave", guild.api_guild_leave), p("/api/guild/kick", guild.api_guild_kick),
        p("/api/guild/chest", guild.api_guild_chest), p("/api/admin/guild/delete", guild.api_admin_guild_delete),
        g("/api/bundles", bundles.api_bundles), p("/api/bundles/buy", bundles.api_bundle_buy),
        g("/api/admin/bundles", bundles.api_admin_bundles), p("/api/admin/bundles/save", bundles.api_admin_bundle_save),
        p("/api/admin/bundles/delete", bundles.api_admin_bundle_delete), g("/api/admin/analytics", analytics.api_analytics),
        g("/api/ranks/guilds", guild.api_guild_rank),
        g("/api/mail", mail.api_mail), p("/api/mail/read", mail.api_mail_read),
        g("/api/admin/mail", mail.api_admin_mail), p("/api/admin/mail/send", mail.api_admin_mail_send),
        p("/api/admin/mail/delete", mail.api_admin_mail_delete),
        g("/api/admin/groups", watch.api_groups), g("/api/admin/suspicious", watch.api_suspicious),
        p("/api/admin/suspicious/dismiss", watch.api_suspicious_dismiss),
        g("/api/admin/chars", adminchars.api_chars), p("/api/admin/chars/save", adminchars.api_char_save),
    ])
    app.router.add_get("/{sub:(css|js|lang|assets)}/{path:.+}", static_file)
    return app


async def _indexes():
    jobs = [
        (shop_items, "waifu_id", {"unique": True}),
        (daily_col, "user_id", {"unique": True}),
        (badges_col, [("user_id", 1), ("id", 1)], {"unique": True}),
        (settings_col, "user_id", {"unique": True}),
        (banners_col, "id", {"unique": True}),
        (shop_purchases, "user_id", {}),
        (redeem_col, "code", {"unique": True}),
        (browser_tokens_col, "h", {"unique": True}),
        (coins_col, "user_id", {}),
        (wheel_col, "user_id", {"unique": True}),
        (referrals_col, "invited_id", {"unique": True}),
        (referrals_col, [("referrer_id", 1), ("created_at", -1)], {}),
        (ad_stats_col, [("user_id", 1), ("day", 1)], {"unique": True}),
        (ad_tickets_col, "token", {"unique": True}),
        (ad_tickets_col, "created_at", {"expireAfterSeconds": 3600}),
        (wishlist_col, "user_id", {"unique": True}),
        (events_col, "id", {"unique": True}),
        (econ_col, [("day", 1), ("why", 1)], {"unique": True}),
        (dau_col, [("day", 1), ("user_id", 1)], {"unique": True}),
        (friends_col, [("a", 1), ("b", 1)], {"unique": True}),
        (friends_col, "b", {}),
        (guilds_col, "id", {"unique": True}),
        (guilds_col, "name_lc", {"unique": True}),
        (guild_members_col, "user_id", {"unique": True}),
        (guild_members_col, "guild_id", {}),
        (bundles_col, "id", {"unique": True}),
        (mail_col, [("created_at", -1)], {}),
        (mail_state_col, "user_id", {"unique": True}),
        (flags_col, [("user_id", 1), ("kind", 1), ("day", 1)], {"unique": True}),
        (flags_col, "day", {}),
        (user_day_col, [("user_id", 1), ("day", 1)], {"unique": True}),
        (user_day_col, "day", {}),
        (group_stats_col, [("chat_id", 1), ("day", 1)], {"unique": True}),
        (group_stats_col, "day", {}),
        (profile_views_col, [("user_id", 1), ("viewer", 1), ("day", 1)], {"unique": True}),
        (bundle_buys_col, [("user_id", 1), ("bundle_id", 1)], {"unique": True}),
        (coins_col, [("coins", -1)], {}),
        (market_col, [("seller_id", 1), ("status", 1)], {}),
        (market_col, [("buyer_id", 1), ("status", 1)], {}),
        (mines_col, "user_id", {"unique": True, "partialFilterExpression": {"status": "active"}}),
    ]
    for col, keys, kw in jobs:
        try:
            await col.create_index(keys, **kw)
        except Exception as exc:
            LOGGER.warning("[webapp] index %s: %s", getattr(col, "name", col), exc)


_runner = None


async def start_webapp() -> None:
    global _runner
    if _runner:
        return
    await _indexes()
    _runner = web.AppRunner(build_app(), access_log=None)
    await _runner.setup()
    port = int(os.getenv("PORT", "8080"))
    await web.TCPSite(_runner, "0.0.0.0", port).start()
    LOGGER.info("Mini App server listening on :%s", port)
