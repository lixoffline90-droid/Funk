"""End-to-end API tests for the Mini App backend (fake Mongo, no Telegram needed).
Run:  pip install mongomock-motor pytest pytest-asyncio aiohttp pymongo && pytest tests -q
"""
import hashlib, hmac, json, logging, os, sys, time, types
from urllib.parse import urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer
from mongomock_motor import AsyncMongoMockClient

TOKEN = "123456:TEST"
OWNER, SUDO, ALICE, BOB = 1, 2, 100, 200

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
fake = types.ModuleType("NoxxNetwork")
_db = AsyncMongoMockClient()["t"]
fake.db = _db
fake.collection = _db["anime_characters_lol"]
fake.user_collection = _db["user_collection_lmaoooo"]
fake.LOGGER = logging.getLogger("t")
fake.TOKEN, fake.OWNER_ID, fake.sudo_users = TOKEN, OWNER, [str(SUDO)]
fake.BOT_USERNAME = fake.SUPPORT_CHAT = fake.UPDATE_CHAT = "x"
fake.application = types.SimpleNamespace(bot=types.SimpleNamespace(send_message=lambda *a, **k: _noop()))
async def _noop(): return None
fake.__path__ = [os.path.join(os.path.dirname(__file__), "..", "NoxxNetwork")]
sys.modules["NoxxNetwork"] = fake

from NoxxNetwork.miniapp import server  # noqa: E402
from NoxxNetwork.miniapp.deps import coins_col  # noqa: E402


def init_data(uid, name="U", token=TOKEN, age=0):
    user = json.dumps({"id": uid, "first_name": name, "username": f"u{uid}"})
    pairs = {"auth_date": str(int(time.time()) - age), "user": user}
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


@pytest.fixture
async def cli():
    for n in await _db.list_collection_names():
        await _db.drop_collection(n)
    server.READ_LIMITER.hits.clear(); server.WRITE_LIMITER.hits.clear(); server._ban_cache.clear()
    chars = [{"id": str(i), "name": f"Char{i}", "anime": "A", "rarity": r, "img_url": "https://x/y.png"}
             for i, r in enumerate(["⚪ Common", "🟣 Rare", "🟡 Legendary", "🔮 Mythical", "💮 Exclusive", "🪔 Diwali edition"], 1)]
    await fake.collection.insert_many([dict(c) for c in chars])
    await fake.user_collection.insert_one({"id": ALICE, "first_name": "Alice", "username": "u100", "characters": [dict(chars[0]), dict(chars[1])]})
    await fake.user_collection.insert_one({"id": BOB, "first_name": "Bob", "username": "u200", "characters": [dict(chars[2])]})
    await coins_col.insert_many([{"user_id": ALICE, "coins": 5000}, {"user_id": BOB, "coins": 100000}])
    c = TestClient(TestServer(server.build_app()))
    await c.start_server()
    yield c
    await c.close()


def H(uid, **kw): return {"X-Init-Data": init_data(uid, **kw)}


async def get(c, path, uid=ALICE): r = await c.get(path, headers=H(uid)); return r.status, await r.json()
async def post(c, path, data=None, uid=ALICE): r = await c.post(path, json=data or {}, headers=H(uid)); return r.status, await r.json()


async def test_auth(cli):
    r = await cli.get("/api/me"); assert r.status == 401
    r = await cli.get("/api/me", headers=H(ALICE, token="999:BAD")); assert r.status == 401
    r = await cli.get("/api/me", headers=H(ALICE, age=999999)); assert r.status == 401
    s, d = await get(cli, "/api/me"); assert s == 200 and d["balance"] == 5000 and d["waifus"] == 2 and d["admin"] is False
    assert d["settings"]["lang"] is None and d["settings"]["theme"] == "auto"
    s, d = await get(cli, "/api/me", SUDO); assert d["admin"] is True


async def test_headers_and_static(cli):
    r = await cli.get("/health"); assert "frame-ancestors" in r.headers["Content-Security-Policy"]
    r = await cli.get("/"); assert r.status == 200 and "Waifu Catcher" in await r.text()
    r = await cli.get("/js/main.js"); assert r.status == 200
    r = await cli.get("/lang/hi.js"); assert r.status == 200
    r = await cli.get("/js/../../NoxxNetwork/config.py"); assert r.status in (400, 403, 404)
    r = await cli.get("/css/%2e%2e/%2e%2e/.env"); assert r.status in (400, 403, 404)


async def test_rate_limit(cli):
    codes = [(await cli.get("/api/me", headers=H(ALICE))).status for _ in range(125)]
    assert 429 in codes and codes[0] == 200


async def test_settings_and_favourites(cli):
    s, d = await post(cli, "/api/settings", {"theme": "neon", "lang": "uz", "fx": "lite", "favourites": ["2", "1"]})
    assert s == 200 and d["settings"]["theme"] == "neon" and [c["id"] for c in d["favourites"]] == ["2", "1"]
    assert d["favourites"][0]["tier"] == "rare"
    assert (await post(cli, "/api/settings", {"theme": "hack"}))[0] == 400
    assert (await post(cli, "/api/settings", {"favourites": ["3"]}))[0] == 400     # not owned
    assert (await post(cli, "/api/settings", {"pinned_badges": ["wealth_gold"]}))[0] == 400
    s, d = await get(cli, "/api/me"); assert d["settings"]["lang"] == "uz" and len(d["favourites"]) == 2
    s, d = await get(cli, "/api/mywaifus?q=char1"); assert d["total"] == 1


async def test_daily_and_badges(cli):
    s, d = await get(cli, "/api/home"); assert d["daily"]["can_claim"] and d["banners"] == []
    s, d = await post(cli, "/api/daily/claim"); assert s == 200 and d["reward"] == 500 and d["streak"] == 1 and d["balance"] == 5500
    assert (await post(cli, "/api/daily/claim"))[1]["code"] == "already_claimed"
    # fake yesterday's claim 6 days in a row -> 7th day gives the bonus
    from NoxxNetwork.miniapp.deps import daily_col
    from NoxxNetwork.miniapp.daily import today
    await daily_col.update_one({"user_id": ALICE}, {"$set": {"last_day": today() - 1, "streak": 6}})
    s, d = await post(cli, "/api/daily/claim"); assert d["streak"] == 7 and d["bonus"] > 0
    await daily_col.update_one({"user_id": ALICE}, {"$set": {"last_day": today() - 3}})   # missed days
    s, d = await post(cli, "/api/daily/claim"); assert d["streak"] == 1
    s, d = await get(cli, "/api/badges")
    b = {x["id"]: x for x in d["badges"]}
    assert b["streak_silver"]["unlocked"] and b["streak_silver"]["claimable"] and not b["streak_gold"]["unlocked"]
    bal = (await get(cli, "/api/me"))[1]["balance"]
    s, r = await post(cli, "/api/badges/claim", {"id": "streak_silver"}); assert s == 200 and r["balance"] == bal + 500
    assert (await post(cli, "/api/badges/claim", {"id": "streak_silver"}))[1]["code"] == "not_claimable"
    assert (await post(cli, "/api/badges/claim", {"id": "wealth_diamond"}))[0] in (404, 409)
    s, d = await post(cli, "/api/settings", {"pinned_badges": ["streak_silver"]}); assert d["pinned"][0]["id"] == "streak_silver"


async def test_shop(cli):
    s, d = await post(cli, "/api/admin/shop/add", {"id": "3", "price": 1000}, ALICE); assert s == 403
    s, d = await post(cli, "/api/admin/shop/add", {"id": "3", "price": 1000}, SUDO); assert s == 200
    s, d = await get(cli, "/api/shop"); assert d["total"] == 1 and not d["items"][0]["owned"]
    s, d = await post(cli, "/api/shop/buy", {"id": "3"}); assert s == 200 and d["balance"] == 4000
    assert (await post(cli, "/api/shop/buy", {"id": "3"}))[0] == 409
    await post(cli, "/api/admin/shop/add", {"id": "4", "price": 99999}, OWNER)
    assert (await post(cli, "/api/shop/buy", {"id": "4"}))[0] == 402
    assert (await get(cli, "/api/me"))[1]["waifus"] == 3


async def test_market_flow(cli):
    assert (await post(cli, "/api/market/sell", {"waifu_id": "1", "price": 0}))[0] == 400
    assert (await post(cli, "/api/market/sell", {"waifu_id": "3", "price": 100}))[0] == 404   # not owned
    s, d = await post(cli, "/api/market/sell", {"waifu_id": "1", "price": 1000})
    assert s == 200 and d["tax"] == 50 and d["net"] == 950
    lid = d["listing"]["listing_id"]
    assert (await post(cli, "/api/market/sell", {"waifu_id": "1", "price": 1000}))[0] == 409  # already listed
    s, d = await get(cli, "/api/mywaifus?sellable=1"); assert [i["id"] for i in d["items"]] == ["2"]
    s, d = await get(cli, "/api/market", BOB); assert d["total"] == 1 and d["items"][0]["mine"] is False
    assert (await get(cli, "/api/market?tier=legendary", BOB))[1]["total"] == 0
    assert (await get(cli, "/api/market?tier=common", BOB))[1]["total"] == 1
    assert (await post(cli, "/api/market/buy", {"listing_id": lid}, ALICE))[1]["code"] == "own_listing"
    s, d = await post(cli, "/api/market/buy", {"listing_id": lid}, BOB)
    assert s == 200 and d["balance"] == 99000 and d["card"]["id"] == "1"
    assert (await post(cli, "/api/market/buy", {"listing_id": lid}, BOB))[0] == 404
    assert (await get(cli, "/api/me"))[1]["balance"] == 5950
    s, d = await get(cli, "/api/market/mine"); assert d["history"][0]["type"] == "sold" and d["history"][0]["net"] == 950
    s, d = await get(cli, "/api/market/mine", BOB); assert d["history"][0]["type"] == "bought"
    # alice no longer owns char 1; bob does
    assert (await get(cli, "/api/mywaifus"))[1]["total"] == 1
    # cancel flow + admin cancel
    s, d = await post(cli, "/api/market/sell", {"waifu_id": "2", "price": 500}); lid2 = d["listing"]["listing_id"]
    assert (await post(cli, "/api/market/cancel", {"listing_id": lid2}, BOB))[0] == 404
    assert (await post(cli, "/api/market/cancel", {"listing_id": lid2}))[0] == 200
    s, d = await post(cli, "/api/market/sell", {"waifu_id": "2", "price": 500}); lid3 = d["listing"]["listing_id"]
    assert (await post(cli, "/api/admin/listing/cancel", {"listing_id": lid3}, SUDO))[0] == 200
    assert (await post(cli, "/api/market/sell", {"waifu_id": "2", "price": 500}))[0] == 200   # unlocked again
    s, d = await get(cli, "/api/badges"); assert {x["id"]: x for x in d["badges"]}["market_sell_bronze"]["unlocked"]


async def test_market_insufficient(cli):
    s, d = await post(cli, "/api/market/sell", {"waifu_id": "3", "price": 9999}, BOB); lid = d["listing"]["listing_id"]
    s, d = await post(cli, "/api/market/buy", {"listing_id": lid}, ALICE); assert s == 402
    s, d = await get(cli, "/api/market", ALICE); assert d["total"] == 1       # listing restored to ACTIVE


async def test_mines(cli):
    s, d = await get(cli, "/api/mines/state"); assert d["game"] is None
    assert (await post(cli, "/api/mines/start", {"mode": "easy", "bet": 5}))[0] == 400
    s, d = await post(cli, "/api/mines/start", {"mode": "easy", "bet": 100}); assert s == 200 and d["balance"] == 4900 and "mines" not in d["game"]
    assert (await post(cli, "/api/mines/start", {"mode": "easy", "bet": 100}))[0] == 409
    assert (await post(cli, "/api/mines/cashout"))[0] == 400
    from NoxxNetwork.miniapp.deps import mines_col
    g = await mines_col.find_one({"user_id": ALICE}); safe = [i for i in range(25) if i not in g["mines"]][0]
    s, d = await post(cli, "/api/mines/reveal", {"tile": safe}); assert s == 200 and not d["boom"]
    s, d = await post(cli, "/api/mines/cashout"); assert s == 200 and d["payout"] >= 100
    assert (await post(cli, "/api/mines/reveal", {"tile": 1}))[1]["code"] == "no_game"
    await post(cli, "/api/mines/start", {"mode": "hard", "bet": 100})
    g = await mines_col.find_one({"user_id": ALICE, "status": "active"})
    s, d = await post(cli, "/api/mines/reveal", {"tile": g["mines"][0]}); assert d["boom"] and "mines" in d["game"]
    assert (await get(cli, "/api/badges"))[1]["badges"]


async def test_admin(cli):
    for path in ("stats", "banners", "log", "listings", "user?q=1", "catalog?q=ch"):
        assert (await get(cli, f"/api/admin/{path}", ALICE))[0] == 403
    s, d = await get(cli, "/api/admin/stats", OWNER); assert s == 200 and d["characters"] == 6 and d["coins_total"] == 105000
    bad = {"title": "x", "img": "javascript:alert(1)"}
    assert (await post(cli, "/api/admin/banners/save", bad, SUDO))[0] == 400
    assert (await post(cli, "/api/admin/banners/save", {"title": "T", "link": "tab:evil"}, SUDO))[0] == 400
    s, d = await post(cli, "/api/admin/banners/save", {"title": "Diwali <b>", "subtitle": "s", "img": "https://i/x.png", "link": "tab:market", "accent": "#ff8800", "order": 1}, SUDO)
    assert s == 200; bid = d["id"]
    s, d = await get(cli, "/api/home"); assert len(d["banners"]) == 1 and d["banners"][0]["title"] == "Diwali <b>"
    await post(cli, "/api/admin/banners/save", {"id": bid, "title": "Old", "expires_at": 1, "active": True}, SUDO)
    assert (await get(cli, "/api/home"))[1]["banners"] == []                      # expired
    await post(cli, "/api/admin/banners/delete", {"id": bid}, SUDO)
    s, d = await get(cli, "/api/admin/user?q=@u100", SUDO); assert d["id"] == ALICE and d["balance"] == 5000
    assert (await get(cli, "/api/admin/user?q=nobody", SUDO))[0] == 404
    assert (await post(cli, "/api/admin/user/coins", {"id": ALICE, "amount": 250}, SUDO))[1]["balance"] == 5250
    assert (await post(cli, "/api/admin/user/coins", {"id": ALICE, "amount": -999999}, SUDO))[1]["balance"] == 0
    assert (await post(cli, "/api/admin/user/coins", {"id": ALICE, "amount": 0}, SUDO))[0] == 400
    assert (await post(cli, "/api/admin/user/ban", {"id": OWNER, "ban": True}, SUDO))[0] == 403
    assert (await post(cli, "/api/admin/user/ban", {"id": BOB, "ban": True}, SUDO))[0] == 200
    server._ban_cache.clear()
    assert (await get(cli, "/api/me", BOB))[1]["code"] == "banned"
    await post(cli, "/api/admin/user/ban", {"id": BOB, "ban": False}, SUDO); server._ban_cache.clear()
    assert (await get(cli, "/api/me", BOB))[0] == 200
    s, d = await get(cli, "/api/admin/log", OWNER); assert len(d["items"]) >= 6 and d["items"][0]["admin_id"] in (SUDO, OWNER)


async def test_leaderboard(cli):
    for k in ("coins", "waifus", "streak"):
        s, d = await get(cli, f"/api/leaderboard?kind={k}"); assert s == 200 and "rank" in d["me"], k
    assert (await get(cli, "/api/leaderboard?kind=zzz"))[0] == 400
    s, d = await get(cli, "/api/leaderboard?kind=coins"); assert d["top"][0]["name"] == "Bob"


async def test_static_gzip_and_cache(cli):
    r = await cli.get("/", headers={"Accept-Encoding": "gzip"})
    html = (await r.read()).decode() if False else await r.text()
    assert r.headers.get("Content-Encoding") == "gzip" and html.count('rel="stylesheet" href="css/') == 1 and "css/all.css" in html
    r = await cli.get("/css/all.css", headers={"Accept-Encoding": "gzip"})
    assert r.status == 200 and r.headers["Content-Type"].startswith("text/css") and "max-age" in r.headers["Cache-Control"]
    etag = r.headers["ETag"]
    r = await cli.get("/css/all.css", headers={"If-None-Match": etag}); assert r.status == 304
    r = await cli.get("/js/main.js"); assert r.headers["Content-Type"].startswith("text/javascript")
    assert (await cli.get("/js/nope.js")).status == 404
    assert (await cli.get("/lang/..%2f..%2fREADME.md")).status in (400, 404)


async def test_redeem_flow(cli):
    s, d = await post(cli, "/api/admin/codes/create", {"kind": "coins", "amount": 777, "max_uses": 2, "code": "pay777"}, ALICE); assert s == 403
    s, d = await post(cli, "/api/admin/codes/create", {"kind": "coins", "amount": 777, "max_uses": 2, "code": "pay777"}, SUDO)
    assert s == 200 and d["code"] == "PAY777"
    assert (await post(cli, "/api/admin/codes/create", {"kind": "coins", "amount": 1, "code": "PAY777"}, SUDO))[0] == 409
    assert (await post(cli, "/api/admin/codes/create", {"kind": "coins", "amount": 0}, SUDO))[0] == 400
    assert (await post(cli, "/api/admin/codes/create", {"kind": "waifu", "waifu_id": "nope"}, SUDO))[0] == 404
    s, d = await post(cli, "/api/redeem", {"code": " pay777 "}); assert s == 200 and d["kind"] == "coins" and d["balance"] == 5777
    assert (await post(cli, "/api/redeem", {"code": "PAY777"}))[1]["code"] == "already_redeemed"
    s, d = await post(cli, "/api/redeem", {"code": "PAY777"}, BOB); assert s == 200       # 2nd and last use
    assert (await post(cli, "/api/redeem", {"code": "PAY777"}, SUDO))[1]["code"] == "invalid_code"   # deleted when used up
    # waifu code, unlimited
    s, d = await post(cli, "/api/admin/codes/create", {"kind": "waifu", "waifu_id": "5", "max_uses": 0, "code": "GIFT5"}, SUDO)
    s, d = await post(cli, "/api/redeem", {"code": "gift5"}); assert d["kind"] == "waifu" and d["card"]["id"] == "5" and d["card"]["tier"] == "epic"
    assert (await get(cli, "/api/me"))[1]["waifus"] == 3
    # expired
    await post(cli, "/api/admin/codes/create", {"kind": "coins", "amount": 5, "code": "OLDONE"}, SUDO)
    from NoxxNetwork.miniapp.deps import redeem_col
    await redeem_col.update_one({"code": "OLDONE"}, {"$set": {"expires_at": 5}})
    assert (await post(cli, "/api/redeem", {"code": "OLDONE"}))[1]["code"] == "code_expired"
    # list + delete
    s, d = await get(cli, "/api/admin/codes", SUDO); assert {c["code"] for c in d["items"]} == {"GIFT5", "OLDONE"}
    assert (await post(cli, "/api/admin/codes/delete", {"code": "oldone"}, SUDO))[1]["ok"] is True
    # bot-made legacy code (no kind field) still works
    await redeem_col.insert_one({"code": "LEGACY1", "character_id": "6", "character_data": {"id": "6", "name": "Char6", "anime": "A", "rarity": "🪔 Diwali edition", "img_url": ""}, "max_uses": 0, "redeemed_by": []})
    s, d = await post(cli, "/api/redeem", {"code": "LEGACY1"}, BOB); assert d["kind"] == "waifu" and d["card"]["tier"] == "event"


async def test_redeem_bruteforce_limit(cli):
    codes = [(await post(cli, "/api/redeem", {"code": f"BAD{i}XX"}))[0] for i in range(8)]
    assert codes[:6] == [404] * 6 and 429 in codes[6:]


async def test_browser_session(cli):
    s, d = await post(cli, "/api/session/browser"); assert s == 200 and "/?bt=" in d["url"]
    tok = d["url"].split("bt=")[1]
    r = await cli.post("/api/auth/browser", json={"token": tok}); j = await r.json(); assert r.status == 200 and j["expires_in"] > 3600
    sess = j["session"]
    r = await cli.get("/api/me", headers={"X-Session": sess}); me = await r.json(); assert r.status == 200 and me["id"] == ALICE and me["balance"] == 5000
    r = await cli.post("/api/auth/browser", json={"token": tok}); assert r.status == 401            # single use
    r = await cli.get("/api/me", headers={"X-Session": sess[:-3] + "xyz"}); assert r.status == 401  # tampered
    r = await cli.get("/api/me", headers={"X-Session": "garbage"}); assert r.status == 401
    r = await cli.post("/api/auth/browser", json={"token": "nope"}); assert r.status == 401
    # a session for a non-admin can't reach admin routes
    r = await cli.get("/api/admin/stats", headers={"X-Session": sess}); assert r.status == 403
    # expired link
    from NoxxNetwork.miniapp.deps import browser_tokens_col
    s, d = await post(cli, "/api/session/browser"); tok2 = d["url"].split("bt=")[1]
    await browser_tokens_col.update_many({}, {"$set": {"exp": 1}})
    assert (await cli.post("/api/auth/browser", json={"token": tok2})).status == 401


async def test_effects_and_fullscreen_settings(cli):
    for fx in ("shimmer", "sparkle", "ring", "lite", "full"):
        assert (await post(cli, "/api/settings", {"fx": fx}))[1]["settings"]["fx"] == fx
    assert (await post(cli, "/api/settings", {"fx": "disco"}))[0] == 400
    assert (await post(cli, "/api/settings", {"fullscreen": True}))[1]["settings"]["fullscreen"] is True
    assert (await get(cli, "/api/me"))[1]["settings"]["fullscreen"] is True
