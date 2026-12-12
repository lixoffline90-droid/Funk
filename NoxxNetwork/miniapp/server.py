"""aiohttp app: auth, rate limits, security headers, static files, routes."""
import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from aiohttp import web
from pymongo.errors import PyMongoError

from . import admin, daily, games, market, profile, shop
from .deps import (LOGGER, TOKEN, WEBROOT, badges_col, banned_users_col, banners_col, daily_col, is_admin,
                   market_col, mines_col, settings_col, shop_items, shop_purchases)
from .util import ApiError, RateLimiter

import os

READ_LIMITER = RateLimiter(int(os.getenv("API_READ_LIMIT", "120")))
WRITE_LIMITER = RateLimiter(int(os.getenv("API_WRITE_LIMIT", "40")))
_ban_cache: dict[int, tuple[float, bool]] = {}

CSP = ("default-src 'self'; script-src 'self' https://telegram.org; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self'; base-uri 'none'; "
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
        if time.time() - int(pairs.get("auth_date", 0)) > max_age:
            return None
        user = json.loads(pairs["user"])
        return user if isinstance(user, dict) and isinstance(user.get("id"), int) else None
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
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Content-Security-Policy"] = CSP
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
    user = verify_init_data(request.headers.get("X-Init-Data", ""))
    if not user:
        raise ApiError("Please reopen the app from Telegram.", 401)
    uid = user["id"]
    limiter = WRITE_LIMITER if request.method != "GET" else READ_LIMITER
    wait = limiter.check(uid)
    if wait:
        raise ApiError("Too many requests. Slow down a little.", 429, "rate_limited", retry_after=wait)
    if await _is_banned(uid):
        raise ApiError("Your account is restricted.", 403, "banned")
    request["user"] = user
    request["admin"] = is_admin(uid)
    return await handler(request)


async def index(request):
    return web.FileResponse(os.path.join(WEBROOT, "index.html"), headers={"Cache-Control": "no-cache"})


async def health(request):
    return web.Response(text="ok")


def build_app() -> web.Application:
    app = web.Application(middlewares=[secure_mw, auth_mw], client_max_size=64 * 1024)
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
    ])
    for sub in ("css", "js", "lang", "assets"):
        path = os.path.join(WEBROOT, sub)
        if os.path.isdir(path):
            app.router.add_static(f"/{sub}/", path, follow_symlinks=False)
    return app


async def _indexes():
    jobs = [
        (shop_items, "waifu_id", {"unique": True}),
        (daily_col, "user_id", {"unique": True}),
        (badges_col, [("user_id", 1), ("id", 1)], {"unique": True}),
        (settings_col, "user_id", {"unique": True}),
        (banners_col, "id", {"unique": True}),
        (shop_purchases, "user_id", {}),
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
