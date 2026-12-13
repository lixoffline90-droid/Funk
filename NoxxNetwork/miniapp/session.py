"""'Open in Browser': a one-time link turns into a signed 12h session (no Telegram needed afterwards)."""
import base64
import hashlib
import hmac
import json
import secrets
import time

from .deps import TOKEN, WEBAPP_URL, browser_tokens_col
from .util import ApiError, RateLimiter, body, now, ok

LINK_TTL = 120
SESSION_TTL = 12 * 3600
_KEY = hashlib.sha256(b"wc-browser-session:" + (TOKEN or "").encode()).digest()
IP_LIMIT = RateLimiter(20, 60)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def make_session(user: dict) -> str:
    keep = {k: user.get(k) for k in ("id", "first_name", "username", "photo_url", "language_code") if user.get(k) is not None}
    payload = _b64(json.dumps({"u": keep, "e": now() + SESSION_TTL}, separators=(",", ":")).encode())
    return payload + "." + _b64(hmac.new(_KEY, payload.encode(), hashlib.sha256).digest())


def verify_session(token: str):
    try:
        payload, sig = token.split(".", 1)
        if not hmac.compare_digest(_b64(hmac.new(_KEY, payload.encode(), hashlib.sha256).digest()), sig):
            return None
        data = json.loads(_unb64(payload))
        if data["e"] < now():
            return None
        u = data["u"]
        return u if isinstance(u.get("id"), int) else None
    except Exception:
        return None


def _hash(t: str) -> str:
    return hashlib.sha256(t.encode()).hexdigest()


async def api_session_browser(request):
    token = secrets.token_urlsafe(32)
    u = request["user"]
    await browser_tokens_col.insert_one({"h": _hash(token), "user": {k: u.get(k) for k in ("id", "first_name", "username", "photo_url", "language_code")},
                                         "exp": now() + LINK_TTL, "used": False})
    base = WEBAPP_URL.rstrip("/") if WEBAPP_URL else f"https://{request.host}"
    return ok(url=f"{base}/?bt={token}")


async def api_auth_browser(request):
    ip = (request.headers.get("X-Forwarded-For", "").split(",")[0].strip() or request.remote or "?")
    if IP_LIMIT.check(hash(ip)):
        raise ApiError("Too many attempts.", 429, "rate_limited")
    token = str((await body(request)).get("token", ""))[:100]
    doc = await browser_tokens_col.find_one_and_update(
        {"h": _hash(token), "used": False, "exp": {"$gt": now()}}, {"$set": {"used": True}})
    if not doc:
        raise ApiError("This link has expired. Open the app from Telegram again.", 401, "unauthorized")
    return ok(session=make_session(doc["user"]), expires_in=SESSION_TTL)
