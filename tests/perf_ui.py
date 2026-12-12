import asyncio, json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import test_miniapp as T
from aiohttp import web
from playwright.async_api import async_playwright

async def main():
    await T.fake.collection.insert_one({"id": "1", "name": "C", "anime": "A", "rarity": "⚪ Common", "img_url": ""})
    await T.fake.user_collection.insert_one({"id": T.ALICE, "first_name": "Alice", "characters": [{"id": "1", "name": "C", "rarity": "⚪ Common"}]})
    from NoxxNetwork.miniapp import server
    runner = web.AppRunner(server.build_app()); await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8766).start()
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 390, "height": 844})
        page = await ctx.new_page()
        cdp = await ctx.new_cdp_session(page)
        await cdp.send("Network.enable")
        await cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 150, "downloadThroughput": 250_000, "uploadThroughput": 100_000})
        reqs = []; bytes_ = [0]
        page.on("request", lambda r: reqs.append(r.url.split("8766")[-1]) if "8766" in r.url else None)
        page.on("response", lambda r: None)
        await page.route("**/telegram.org/**", lambda r: r.abort()); await page.route("**/fonts.g*/**", lambda r: r.abort())
        init = T.init_data(T.ALICE)
        await page.add_init_script(f"window.Telegram={{WebApp:{{initData:{json.dumps(init)},initDataUnsafe:{{user:{{id:100,language_code:'hi'}}}},ready(){{}},expand(){{}},onEvent(){{}},HapticFeedback:{{impactOccurred(){{}}}}}}}};")
        t0 = time.time()
        await page.goto("http://127.0.0.1:8766/")
        await page.wait_for_selector("#boot", state="detached", timeout=30000)
        print(f"boot finished in {time.time()-t0:.2f}s (150ms latency, 2Mbit)")
        print("requests:", len(reqs), "| /api/me:", reqs.count("/api/me"), "| /api/home:", reqs.count("/api/home"))
        await b.close()
    await runner.cleanup()
asyncio.run(main())
