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
fake.CHARA_CHANNEL_ID = -100123
fake.BOT_USERNAME = fake.SUPPORT_CHAT = fake.UPDATE_CHAT = "x"
fake.application = types.SimpleNamespace(bot=types.SimpleNamespace(send_message=lambda *a, **k: _noop()))
async def _noop(): return None
fake.__path__ = [os.path.join(os.path.dirname(__file__), "..", "NoxxNetwork")]
sys.modules["NoxxNetwork"] = fake

from NoxxNetwork.miniapp import server  # noqa: E402
from NoxxNetwork.miniapp.deps import coins_col  # noqa: E402


def init_data(uid, name="U", token=TOKEN, age=0, start=None):
    user = json.dumps({"id": uid, "first_name": name, "username": f"u{uid}"})
    pairs = {"auth_date": str(int(time.time()) - age), "user": user}
    if start: pairs["start_param"] = start
    check = "\n".join(f"{k}={v}" for k, v in sorted(pairs.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    pairs["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(pairs)


@pytest.fixture
async def cli():
    for n in await _db.list_collection_names():
        await _db.drop_collection(n)
    server.READ_LIMITER.hits.clear(); server.WRITE_LIMITER.hits.clear(); server.AUTH_FAIL.hits.clear(); server._ban_cache.clear(); server.analytics._seen.clear()
    chars = [{"id": str(i), "name": f"Char{i}", "anime": "A", "rarity": r, "img_url": "https://x/y.png"}
             for i, r in enumerate(["⚪ Common", "🟣 Rare", "🟡 Legendary", "🔮 Mythical", "💮 Exclusive", "🪔 Diwali edition"], 1)]
    await fake.collection.insert_many([dict(c) for c in chars])
    await fake.user_collection.insert_one({"id": ALICE, "first_name": "Alice", "username": "u100", "characters": [dict(chars[0]), dict(chars[1])]})
    await fake.user_collection.insert_one({"id": BOB, "first_name": "Bob", "username": "u200", "characters": [dict(chars[2])]})
    await coins_col.insert_many([{"user_id": ALICE, "coins": 5000}, {"user_id": BOB, "coins": 100000}])
    await server._indexes()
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


async def test_wheel(cli):
    s, d = await get(cli, "/api/wheel"); assert d["can_spin"] and 0 in d["prizes"]
    s, d = await post(cli, "/api/wheel/spin"); assert s == 200 and d["amount"] == d["wheel"]["prizes"][d["index"]]
    assert d["balance"] == 5000 + d["amount"] and not d["wheel"]["can_spin"]
    assert (await post(cli, "/api/wheel/spin"))[0] == 409


async def test_referral(cli):
    CAROL = 300
    r = await cli.get("/api/me", headers={"X-Init-Data": init_data(CAROL, start="ref_%d" % ALICE)}); me = await r.json()
    assert r.status == 200 and me["balance"] == 500 and me["referral_bonus"] == 500
    s, d = await get(cli, "/api/referral"); assert d["invited"] == 1 and d["earned"] == 1000
    assert (await get(cli, "/api/me", ALICE))[1]["balance"] == 6000
    # second open / self referral / existing user -> nothing
    await cli.get("/api/me", headers={"X-Init-Data": init_data(CAROL, start="ref_%d" % ALICE)})
    await cli.get("/api/me", headers={"X-Init-Data": init_data(ALICE, start="ref_%d" % ALICE)})
    r = await cli.get("/api/me", headers={"X-Init-Data": init_data(BOB, start="ref_%d" % ALICE)}); assert (await r.json())["balance"] == 100000
    assert (await get(cli, "/api/referral"))[1]["invited"] == 1
    # unknown referrer
    r = await cli.get("/api/me", headers={"X-Init-Data": init_data(400, start="ref_999999")}); assert (await r.json())["balance"] == 0


async def test_watch_and_earn(cli):
    from NoxxNetwork.miniapp import rewards
    rewards.ADS_BLOCK, rewards.ADS_MIN_WATCH, rewards.ADS_COOLDOWN, rewards.ADS_DAILY = "blk", 0, 0, 2
    s, d = await get(cli, "/api/ads/state"); assert d["enabled"] and d["reward"] == 200 and d["remaining"] == 2
    assert (await post(cli, "/api/ads/claim", {"ticket": "fake"}))[0] == 409          # no ticket
    for i in range(2):
        s, t = await post(cli, "/api/ads/start"); assert s == 200
        s, d = await post(cli, "/api/ads/claim", {"ticket": t["ticket"]}); assert s == 200 and d["reward"] == 200
        assert (await post(cli, "/api/ads/claim", {"ticket": t["ticket"]}))[0] == 409  # single use
    assert (await get(cli, "/api/me"))[1]["balance"] == 5400
    assert (await post(cli, "/api/ads/start"))[0] == 409                               # daily cap
    rewards.ADS_MIN_WATCH, rewards.ADS_DAILY = 30, 10
    await rewards.ad_stats_col.delete_many({})
    s, t = await post(cli, "/api/ads/start"); assert (await post(cli, "/api/ads/claim", {"ticket": t["ticket"]}))[0] == 409   # too fast
    rewards.ADS_BLOCK = ""
    assert (await post(cli, "/api/ads/start"))[0] == 503


async def test_wishlist_events_shop(cli):
    await post(cli, "/api/admin/shop/add", {"id": "4", "price": 1000}, OWNER)
    s, d = await post(cli, "/api/wishlist/toggle", {"id": "4"}); assert d["wished"] is True
    assert (await post(cli, "/api/wishlist/toggle", {"id": "nope"}))[0] == 404
    assert [c["id"] for c in (await get(cli, "/api/wishlist"))[1]["items"]] == ["4"]
    assert (await get(cli, "/api/shop"))[1]["items"][0]["wished"] is True
    s, d = await get(cli, "/api/characters?q=char"); assert d["total"] == 6
    t = int(time.time())
    ev = {"title": "Festival", "starts_at": t - 10, "ends_at": t + 3600, "daily_multiplier": 2, "shop_discount": 50}
    assert (await post(cli, "/api/admin/events/save", ev, ALICE))[0] == 403
    s, d = await post(cli, "/api/admin/events/save", ev, OWNER); assert s == 200
    assert (await post(cli, "/api/admin/events/save", {**ev, "daily_multiplier": 9}, OWNER))[0] == 400
    assert len((await get(cli, "/api/home"))[1]["events"]) == 1
    item = (await get(cli, "/api/shop"))[1]["items"][0]; assert item["price"] == 500 and item["orig_price"] == 1000
    s, d = await post(cli, "/api/shop/buy", {"id": "4"}); assert s == 200 and d["balance"] == 4500      # charged discounted price
    s, d = await post(cli, "/api/daily/claim"); assert d["reward"] == 1000 and d["multiplier"] == 2
    await post(cli, "/api/admin/events/delete", {"id": (await get(cli, "/api/admin/events", OWNER))[1]["items"][0]["id"]}, OWNER)
    assert (await get(cli, "/api/home"))[1]["events"] == []


async def test_market_wish_filter(cli):
    await post(cli, "/api/market/sell", {"waifu_id": "3", "price": 700}, BOB)
    await post(cli, "/api/wishlist/toggle", {"id": "3"})
    s, d = await get(cli, "/api/market?wish=1"); assert d["total"] == 1 and d["items"][0]["wished"] is True
    await post(cli, "/api/wishlist/toggle", {"id": "3"})
    assert (await get(cli, "/api/market?wish=1"))[1]["total"] == 0


async def test_admin_characters(cli):
    assert (await get(cli, "/api/admin/chars", ALICE))[0] == 403
    s, d = await get(cli, "/api/admin/chars?q=char2", SUDO); assert d["total"] == 1 and len(d["rarities"]) >= 20
    new = {"img": "https://x/z.png", "name": "rem-chan", "anime": "re-zero", "rarity": 2}
    assert (await post(cli, "/api/admin/chars/save", {**new, "img": "javascript:alert(1)"}, SUDO))[0] == 400
    assert (await post(cli, "/api/admin/chars/save", {**new, "rarity": 999}, SUDO))[0] == 400
    s, d = await post(cli, "/api/admin/chars/save", new, SUDO); assert s == 200 and d["item"]["name"] == "Rem Chan" and d["item"]["anime"] == "Re Zero"
    cid = d["item"]["id"]
    s, d2 = await post(cli, "/api/admin/chars/save", new, OWNER); assert int(d2["item"]["id"]) == int(cid) + 1       # sequence advances
    s, d = await post(cli, "/api/admin/chars/save", {"id": cid, "name": "Rem", "rarity": 13}, SUDO)
    assert s == 200 and d["item"]["name"] == "Rem" and d["item"]["tier"] == "legendary"
    assert (await post(cli, "/api/admin/chars/save", {"id": "zzz", "name": "x"}, SUDO))[0] == 404
    assert (await post(cli, "/api/admin/chars/save", {"id": cid}, SUDO))[0] == 400


async def test_share_card(cli):
    import base64
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 2000
    sent = []
    async def send_photo(**kw): sent.append(kw)
    fake.application.bot.send_photo = send_photo
    s, d = await post(cli, "/api/share/card", {"image": "data:image/png;base64," + base64.b64encode(png).decode()}); assert s == 200 and sent
    assert (await post(cli, "/api/share/card", {"image": base64.b64encode(b"nope" * 500).decode()}))[0] == 400


async def test_profile_styles_and_public_profile(cli):
    s, d = await get(cli, "/api/profile/styles"); by = {x["id"]: x for x in d["items"]}
    assert by["default"]["unlocked"] and by["sakura"]["unlocked"] and not by["gold"]["unlocked"] and not by["neon"]["unlocked"]
    assert (await post(cli, "/api/settings", {"profile_style": "gold"}))[0] == 403
    assert (await post(cli, "/api/settings", {"profile_style": "nope"}))[0] == 403
    s, d = await post(cli, "/api/settings", {"profile_style": "sakura", "public_profile": True}); assert d["settings"]["profile_style"] == "sakura"
    assert (await get(cli, "/api/profile/styles", BOB))[1]["items"][6]["unlocked"] is True        # Bob owns a Legendary -> gold
    await get(cli, "/api/me")
    s, d = await get(cli, f"/api/user?id={ALICE}", BOB)
    assert s == 200 and d["name"] == "U" and d["waifus"] == 2 and d["style"] == "sakura" and d["friend"] == "none" and not d["private"]
    await post(cli, "/api/settings", {"public_profile": False})
    s, d = await get(cli, f"/api/user?id={ALICE}", BOB); assert d["private"] is True and "waifus" not in d
    assert (await get(cli, "/api/user?id=99999999", BOB))[0] == 404
    assert (await get(cli, f"/api/avatar?id={ALICE}"))[0] == 404                                  # no Telegram in tests


async def test_friends(cli):
    await get(cli, "/api/me"); await get(cli, "/api/me", BOB)
    assert (await post(cli, "/api/friends/request", {"q": str(ALICE)}))[0] == 400                  # self
    assert (await post(cli, "/api/friends/request", {"q": "nobody_here"}))[0] == 404
    s, d = await post(cli, "/api/friends/request", {"q": "u200"}); assert s == 200 and d["status"] == "sent"
    assert (await post(cli, "/api/friends/request", {"q": str(BOB)}))[0] == 409
    s, d = await get(cli, "/api/friends", BOB); assert [x["id"] for x in d["incoming"]] == [ALICE] and d["friends"] == []
    assert (await get(cli, f"/api/user?id={ALICE}", BOB))[1]["friend"] == "received"
    assert (await post(cli, "/api/friends/respond", {"id": ALICE, "accept": True}, ALICE))[0] == 404   # requester can't accept own
    assert (await post(cli, "/api/friends/respond", {"id": ALICE, "accept": True}, BOB))[0] == 200
    s, d = await get(cli, "/api/friends"); assert [x["id"] for x in d["friends"]] == [BOB] and d["friends"][0]["waifus"] == 1
    await post(cli, "/api/friends/remove", {"id": BOB}); assert (await get(cli, "/api/friends"))[1]["friends"] == []
    await post(cli, "/api/friends/request", {"q": "u200"}); await post(cli, "/api/friends/request", {"q": "u100"}, BOB)  # crossing requests accept
    assert len((await get(cli, "/api/friends"))[1]["friends"]) == 1


async def test_guild(cli):
    from NoxxNetwork.miniapp import guild as G
    assert (await post(cli, "/api/guild/create", {"name": "x"}))[0] == 400
    s, d = await post(cli, "/api/guild/create", {"name": "Moon Club", "desc": "hi"}); assert s == 200 and d["balance"] == 5000 - G.COST
    gid = d["id"]
    assert (await post(cli, "/api/guild/create", {"name": "Other One"}))[0] == 409                  # already in one
    assert (await post(cli, "/api/guild/create", {"name": "moon club"}, BOB))[0] == 409            # name taken (case-insens.)
    s, d = await get(cli, "/api/guild"); assert d["guild"]["name"] == "Moon Club" and d["guild"]["members"] == 1 and d["guild"]["chest_ready"]
    assert (await post(cli, "/api/guild/join", {"id": gid}, BOB))[0] == 200
    s, d = await get(cli, "/api/guilds?q=moon"); assert d["total"] == 1 and d["items"][0]["members"] == 2 and d["items"][0]["power"] == 3
    s, d = await post(cli, "/api/guild/chest"); assert s == 200 and d["amount"] == 100
    assert (await post(cli, "/api/guild/chest"))[0] == 409
    assert (await post(cli, "/api/guild/kick", {"user_id": ALICE}, BOB))[0] == 403
    assert (await post(cli, "/api/guild/kick", {"user_id": BOB}))[0] == 200
    await post(cli, "/api/guild/join", {"id": gid}, BOB)
    assert (await post(cli, "/api/guild/leave"))[0] == 200                                         # owner leaves -> Bob inherits
    s, d = await get(cli, "/api/guild", BOB); assert d["guild"]["owner_id"] == BOB and d["guild"]["members"] == 1
    assert (await get(cli, f"/api/user?id={BOB}", ALICE))[1]["guild"]["name"] == "Moon Club"
    assert (await post(cli, "/api/guild/leave", {}, BOB))[0] == 200 and (await get(cli, "/api/guilds"))[1]["total"] == 0   # empty guild is removed


async def test_bundles(cli):
    t = int(time.time())
    b = {"title": "Starter", "items": ["3", "4", "nope"], "price": 1000, "worth": 3000, "limit": 1}
    assert (await post(cli, "/api/admin/bundles/save", b, ALICE))[0] == 403
    assert (await post(cli, "/api/admin/bundles/save", b, OWNER))[0] == 404                         # unknown waifu id
    b["items"] = ["3", "4"]
    s, d = await post(cli, "/api/admin/bundles/save", b, OWNER); assert s == 200
    s, d = await get(cli, "/api/bundles"); it = d["items"][0]; assert it["price"] == 1000 and it["left"] == 1 and len(it["cards"]) == 2
    s, d = await post(cli, "/api/bundles/buy", {"id": it["id"]}); assert s == 200 and d["balance"] == 4000 and d["got"] == 2
    assert (await post(cli, "/api/bundles/buy", {"id": it["id"]}))[0] in (404, 409)                # one per user / sold out
    assert (await get(cli, "/api/me"))[1]["waifus"] == 4
    assert (await get(cli, "/api/bundles"))[1]["items"] == []                                      # stock gone
    assert (await post(cli, "/api/bundles/buy", {"id": it["id"]}, BOB))[0] == 404
    await post(cli, "/api/admin/bundles/save", {"title": "Flash", "items": ["5"], "price": 10, "ends_at": t + 3600}, OWNER)
    assert len((await get(cli, "/api/bundles", BOB))[1]["items"]) == 1
    await bundles_col_fix()


async def bundles_col_fix():
    from NoxxNetwork.miniapp.deps import bundles_col
    await bundles_col.update_many({"title": "Flash"}, {"$set": {"ends_at": 1}})                     # expired flash sale disappears
    assert (await bundles_col.count_documents({})) == 2


async def test_analytics(cli):
    assert (await get(cli, "/api/admin/analytics", ALICE))[0] == 403
    await get(cli, "/api/me"); await get(cli, "/api/me", BOB)
    await post(cli, "/api/daily/claim"); await post(cli, "/api/wheel/spin", {}, BOB)
    import asyncio; await asyncio.sleep(0.05)
    s, d = await get(cli, "/api/admin/analytics?days=7", SUDO)
    assert s == 200 and len(d["dau"]) == 7 and d["dau"][-1] == 2 and d["totals"]["active_1d"] == 2 and d["new_users"][-1] >= 2
    assert d["minted"][-1] >= 500 and any(x["why"] == "daily" for x in d["breakdown"])


async def test_bot_redeem_shares_engine(cli):
    """The bot's /redeem calls redeem_code(): coin codes must pay out there too."""
    from NoxxNetwork.miniapp.redeem import redeem_code
    from NoxxNetwork.miniapp.util import ApiError
    await post(cli, "/api/admin/codes/create", {"kind": "coins", "amount": 250, "max_uses": 1, "code": "BOTCOIN"}, SUDO)
    r = await redeem_code({"id": ALICE, "username": "u100", "first_name": "Alice"}, "botcoin")
    assert r["kind"] == "coins" and r["amount"] == 250 and r["left"] == 0
    assert (await get(cli, "/api/me"))[1]["balance"] == 5250
    with pytest.raises(ApiError) as e:
        await redeem_code({"id": BOB}, "BOTCOIN")
    assert e.value.code == "invalid_code"
    await post(cli, "/api/admin/codes/create", {"kind": "waifu", "waifu_id": "4", "code": "BOTWAIFU"}, SUDO)
    r = await redeem_code({"id": BOB, "first_name": "Bob"}, "BOTWAIFU")
    assert r["kind"] == "waifu" and r["character"]["id"] == "4"


async def test_mail(cli):
    m = {"title": "Hello", "body": "Welcome <b>all</b>", "kind": "event", "link": "tab:rewards", "label": "Open"}
    assert (await post(cli, "/api/admin/mail/send", m, ALICE))[0] == 403
    assert (await post(cli, "/api/admin/mail/send", {"title": "x"}, SUDO))[0] == 400
    assert (await post(cli, "/api/admin/mail/send", {**m, "link": "javascript:alert(1)"}, SUDO))[0] == 400
    assert (await post(cli, "/api/admin/mail/send", {**m, "image": "http://x/y.png"}, SUDO))[0] == 400
    s, d = await post(cli, "/api/admin/mail/send", m, SUDO); assert s == 200
    assert (await get(cli, "/api/me"))[1]["mail_unread"] == 1
    s, d = await get(cli, "/api/mail"); assert d["unread"] == 1 and d["items"][0]["title"] == "Hello" and d["items"][0]["link"] == "tab:rewards"
    await post(cli, "/api/mail/read")
    assert (await get(cli, "/api/me"))[1]["mail_unread"] == 0 and (await get(cli, "/api/me", BOB))[1]["mail_unread"] == 1
    s, d = await get(cli, "/api/admin/mail", SUDO); mid = d["items"][0]["id"]
    assert (await post(cli, "/api/admin/mail/delete", {"id": mid}, SUDO))[1]["ok"] is True
    assert (await get(cli, "/api/mail", BOB))[1]["items"] == []


async def test_guild_rank_and_profile_extras(cli):
    s, d = await post(cli, "/api/guild/create", {"name": "Moon Club"}); gid = d["id"]
    await post(cli, "/api/guild/join", {"id": gid}, BOB)
    await post(cli, "/api/guild/create", {"name": "Tiny Crew"}, SUDO) if False else None
    s, d = await get(cli, "/api/ranks/guilds")
    assert s == 200 and d["top"][0]["name"] == "Moon Club" and d["top"][0]["power"] == 3 and d["top"][0]["me"] and d["me"]["rank"] == 1
    s, d = await get(cli, f"/api/user?id={BOB}", ALICE)
    assert d["tiers"]["legendary"] == 1 and d["rarest"]["tier"] == "legendary" and d["views"] == 1 and d["badges_total"] >= 1
    await get(cli, f"/api/user?id={BOB}", ALICE)                      # same viewer, same day: not counted twice
    assert (await get(cli, f"/api/user?id={BOB}", ALICE))[1]["views"] == 1


async def test_watch_suspicious_and_groups(cli):
    import asyncio
    from NoxxNetwork.miniapp import watch
    from NoxxNetwork.miniapp.util import credit
    assert (await get(cli, "/api/admin/suspicious", ALICE))[0] == 403
    await credit(BOB, watch.EARN_LIMIT + 10, "wheel")
    for _ in range(7):
        await post(cli, "/api/redeem", {"code": "WRONG123"}, ALICE)
    await asyncio.sleep(0.1)
    s, d = await get(cli, "/api/admin/suspicious", SUDO)
    kinds = {i["id"]: {r["kind"] for r in i["reasons"]} for i in d["items"]}
    assert "earn" in kinds[BOB] and "redeem_guess" in kinds[ALICE]
    await post(cli, "/api/admin/suspicious/dismiss", {"id": BOB}, SUDO)
    assert BOB not in {i["id"] for i in (await get(cli, "/api/admin/suspicious", SUDO))[1]["items"]}
    await watch.record_spawn(-1001, "Cool Group"); await watch.record_spawn(-1001, "Cool Group"); await watch.record_spawn(-1001, "Cool Group", caught=True)
    await watch.record_spawn(-1002, "Quiet")
    s, d = await get(cli, "/api/admin/groups?days=7", SUDO)
    assert d["items"][0]["title"] == "Cool Group" and d["items"][0]["spawns"] == 2 and d["items"][0]["caught"] == 1 and d["total_spawns"] == 3


async def test_security_extras(cli):
    r = await cli.get("/health"); assert "Permissions-Policy" in r.headers and "Strict-Transport-Security" in r.headers
    # admin writes need a recent launch
    old = {"X-Init-Data": init_data(OWNER, age=7 * 3600)}
    r = await cli.post("/api/admin/mail/send", json={"title": "a", "body": "b"}, headers=old); assert r.status == 401 and (await r.json())["code"] == "stale_auth"
    assert (await cli.get("/api/me", headers=old)).status == 200                      # normal use is fine
    # initData from the future is rejected
    assert (await cli.get("/api/me", headers={"X-Init-Data": init_data(ALICE, age=-3600)})).status == 401
    # repeated bad credentials from one address get throttled
    codes = [(await cli.get("/api/me", headers={"X-Init-Data": "bad"})).status for _ in range(30)]
    assert codes[0] == 401 and codes[-1] == 429
