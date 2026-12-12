# Waifu Catcher

Telegram waifu-collecting bot (python-telegram-bot + Kurigram + MongoDB) with a full **Mini App**:
Home (banner carousel, daily reward & streaks), Shop, Marketplace, Games (Mines), Ranks,
Profile (favourite showcase, achievements & badges, settings), and an **Admin** tab for owner/sudo only.

## Run
```sh
pip install -r requirements.txt
cp .env.example .env        # fill TOKEN, API_ID, API_HASH, MONGO_URL, OWNER_ID, WEBAPP_URL
python3 -m NoxxNetwork
```
Mini App setup: deploy so the bot has a public HTTPS URL → set `WEBAPP_URL` → @BotFather → Bot Settings →
Menu Button = same URL. For use inside groups create a Mini App with `/newapp` and set `WEBAPP_SHORT_NAME`.
Commands: `/app` (or `/shop`) opens the app, `/adminpanel` (owner/sudo, private chat) opens the Admin tab.

## Layout
- `NoxxNetwork/` bot · `NoxxNetwork/miniapp/` Mini App API (aiohttp) · `webapp/` frontend (plain ES modules, no build step)
- `API_CONTRACT.md` frontend↔backend contract · `MINIAPP.md` feature notes · `legacy/` retired code (old admin panel)

## Tests
```sh
pip install mongomock-motor pytest pytest-asyncio aiohttp pymongo
pytest tests -q            # backend API tests
node webapp/check-lang.mjs # every language has every key
```

## Security notes
`/eval` `/exec` work only for `OWNER_ID` (+ optional `DEV_IDS`). Never commit `.env`. The Mini App verifies Telegram
`initData` (HMAC, 24h), rate-limits per user, sets CSP/security headers and audit-logs every admin action.

License: see LICENSE (keep original credits).
