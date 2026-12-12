"""Real frontend + real backend (fake Mongo). python3 tests/e2e_ui.py  -> screenshots in /home/claude/work/shots2"""
import asyncio, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
import test_miniapp as T
from aiohttp import web
from playwright.async_api import async_playwright

OUT = "/home/claude/work/shots2"; os.makedirs(OUT, exist_ok=True)

async def main():
    db = T._db
    chars = [{"id": str(i), "name": f"Char{i}", "anime": "Anime", "rarity": r, "img_url": ""}
             for i, r in enumerate(["⚪ Common", "🟣 Rare", "🟡 Legendary", "🔮 Mythical", "💮 Exclusive", "🪔 Diwali edition"], 1)]
    await T.fake.collection.insert_many([dict(c) for c in chars])
    await T.fake.user_collection.insert_one({"id": T.ALICE, "first_name": "Alice", "username": "u100", "characters": [dict(c) for c in chars[:3]]})
    await T.fake.user_collection.insert_one({"id": T.BOB, "first_name": "Bob", "characters": [dict(chars[3])]})
    await T.coins_col.insert_many([{"user_id": T.ALICE, "coins": 5000}, {"user_id": T.BOB, "coins": 90000}])
    from NoxxNetwork.miniapp import server
    runner = web.AppRunner(server.build_app()); await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 8765); await site.start()
    # BOB lists a waifu so the market has content
    errors = []
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for uid, label in ((T.ALICE, "user"), (T.SUDO, "admin")):
            ctx = await b.new_context(viewport={"width": 390, "height": 844})
            page = await ctx.new_page()
            page.on("console", lambda m, l=label: errors.append((l, m.text)) if m.type == "error" else None)
            page.on("pageerror", lambda e, l=label: errors.append((l, str(e))))
            await page.route("**/telegram.org/**", lambda r: r.abort())
            await page.route("**/fonts.g*/**", lambda r: r.abort())
            init = T.init_data(uid, "Alice" if uid == T.ALICE else "Sudo")
            await page.add_init_script(f"""window.Telegram={{WebApp:{{initData:{json.dumps(init)},
              initDataUnsafe:{{user:{{id:{uid},first_name:'Alice',language_code:'hi'}}}},colorScheme:'light',ready(){{}},expand(){{}},
              HapticFeedback:{{impactOccurred(){{}},notificationOccurred(){{}},selectionChanged(){{}}}},
              BackButton:{{show(){{}},hide(){{}},onClick(){{}},offClick(){{}}}},onEvent(){{}},offEvent(){{}},
              setHeaderColor(){{}},setBackgroundColor(){{}},disableVerticalSwipes(){{}},openLink(){{}},openTelegramLink(){{}},themeParams:{{}}}}}};""")
            await page.goto("http://127.0.0.1:8765/")
            await page.wait_for_timeout(1500)
            await page.screenshot(path=f"{OUT}/{label}_home.png")
            tabs = await page.eval_on_selector_all("[data-tab]", "els=>[...new Set(els.map(e=>e.dataset.tab))]")
            print(label, "tabs:", tabs)
            for t in tabs:
                await page.click(f"nav [data-tab='{t}'], .tabbar [data-tab='{t}'], [data-tab='{t}']", timeout=3000)
                await page.wait_for_timeout(700)
                await page.screenshot(path=f"{OUT}/{label}_{t}.png")
            await ctx.close()
        await b.close()
    await runner.cleanup()
    print("ERRORS:", json.dumps(errors, ensure_ascii=False, indent=1) if errors else "none")

asyncio.run(main())
