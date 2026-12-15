"""Shared helpers: errors, locks, rate limit, validation, card views."""
import asyncio
import re
import time
from collections import deque

from aiohttp import web

from .deps import coins_col

_STATUS_CODE = {400: "bad_request", 401: "unauthorized", 402: "insufficient_funds", 403: "forbidden",
                404: "not_found", 409: "conflict", 429: "rate_limited", 500: "server_error"}


class ApiError(Exception):
    def __init__(self, msg: str, status: int = 400, code: str | None = None, **extra):
        super().__init__(msg)
        self.msg, self.status, self.extra = msg, status, extra
        self.code = code or _STATUS_CODE.get(status, "error")

    def response(self) -> web.Response:
        return web.json_response({"error": self.msg, "code": self.code, **self.extra}, status=self.status)


def ok(data: dict | None = None, **kw) -> web.Response:
    return web.json_response({**(data or {}), **kw})


async def body(request: web.Request) -> dict:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def to_int(value, default=None):
    try:
        if isinstance(value, bool):
            return default
        return int(value)
    except (TypeError, ValueError):
        return default


def page_arg(request: web.Request) -> int:
    return max(1, min(to_int(request.query.get("page"), 1) or 1, 10_000))


def text_arg(request: web.Request, name: str, limit: int = 40) -> str:
    return request.query.get(name, "").strip()[:limit]


def pages(total: int, size: int) -> int:
    return max(1, -(-total // size))


def clean_str(value, limit: int) -> str:
    return str(value or "").replace("\x00", "").strip()[:limit]


_URL_RE = re.compile(r"^https?://[^\s<>\"']{3,500}$", re.I)


def clean_url(value, allow_tab: bool = False) -> str:
    v = str(value or "").strip()
    if not v:
        return ""
    if allow_tab and re.fullmatch(r"tab:(home|shop|market|rewards|games|ranks|profile)", v):
        return v
    if _URL_RE.match(v):
        return v
    raise ApiError("Enter a valid http(s) link.")


def clean_color(value) -> str:
    v = str(value or "").strip()
    if not v:
        return ""
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v
    raise ApiError("Accent must look like #aabbcc.")


# ── per-user locks (bounded so the dict can't grow forever) ───────────
_locks: dict[int, asyncio.Lock] = {}


def user_lock(uid: int) -> asyncio.Lock:
    lk = _locks.get(uid)
    if lk is None:
        if len(_locks) > 5000:
            for k in [k for k, v in _locks.items() if not v.locked()][:2500]:
                _locks.pop(k, None)
        lk = _locks[uid] = asyncio.Lock()
    return lk


# ── sliding-window rate limiter ───────────────────────────────────────
class RateLimiter:
    def __init__(self, limit: int, window: int = 60):
        self.limit, self.window = limit, window
        self.hits: dict[int, deque] = {}

    def check(self, key: int) -> int:
        """Return 0 if allowed, else seconds to wait."""
        now = time.monotonic()
        dq = self.hits.setdefault(key, deque())
        while dq and now - dq[0] > self.window:
            dq.popleft()
        if len(dq) >= self.limit:
            return max(1, int(self.window - (now - dq[0])) + 1)
        dq.append(now)
        if len(self.hits) > 20000:
            for k in [k for k, v in self.hits.items() if not v][:10000]:
                self.hits.pop(k, None)
        return 0


# ── money ─────────────────────────────────────────────────────────────
async def get_balance(uid: int) -> int:
    doc = await coins_col.find_one({"user_id": uid})
    return int(doc.get("coins", 0)) if doc else 0


_bg: set = set()


def track(why: str, inn: int = 0, out: int = 0, uid: int | None = None) -> None:
    """Fire-and-forget economy ledger (per UTC day and reason) used by the admin analytics page.
    With a user id it also keeps a per-user daily total, which the suspicious-activity page reads."""
    from .deps import econ_col, user_day_col

    async def run():
        try:
            day = now() // 86400
            await econ_col.update_one({"day": day, "why": why},
                                      {"$inc": {"in": int(inn), "out": int(out), "n": 1}}, upsert=True)
            if uid is not None and inn:
                await user_day_col.update_one({"user_id": uid, "day": day},
                                              {"$inc": {"in": int(inn), f"by.{why}": int(inn)}}, upsert=True)
        except Exception:
            pass
    try:
        t = asyncio.get_running_loop().create_task(run())
        _bg.add(t)
        t.add_done_callback(_bg.discard)
    except RuntimeError:
        pass


async def credit(uid: int, amount: int, why: str = "other") -> None:
    await coins_col.update_one({"user_id": uid}, {"$inc": {"coins": int(amount)}}, upsert=True)
    track(why, inn=amount, uid=uid)


async def debit(uid: int, amount: int, why: str = "other") -> int | None:
    """Atomically take coins. Returns the new balance, or None if not enough."""
    doc = await coins_col.find_one_and_update(
        {"user_id": uid, "coins": {"$gte": int(amount)}},
        {"$inc": {"coins": -int(amount)}},
        return_document=True,
    )
    if doc:
        track(why, out=amount)
    return int(doc["coins"]) if doc else None


def now() -> int:
    return int(time.time())


def flag(uid: int, kind: str, detail: str = "") -> None:
    """Fire-and-forget: remember that a user did something worth a second look (shown to admins)."""
    from .deps import flags_col

    async def run():
        try:
            await flags_col.update_one({"user_id": uid, "kind": kind, "day": now() // 86400},
                                       {"$inc": {"n": 1}, "$set": {"last": now(), "detail": str(detail)[:120]}}, upsert=True)
        except Exception:
            pass
    try:
        t = asyncio.get_running_loop().create_task(run())
        _bg.add(t)
        t.add_done_callback(_bg.discard)
    except RuntimeError:
        pass


def client_ip(request) -> str:
    """Real client address behind the host's proxy (the proxy appends it as the LAST X-Forwarded-For entry)."""
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[-1].strip() if fwd else "") or request.remote or "?"
