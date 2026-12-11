# Waifu Hub Mini App

Tabs: Home, Shop, Leaderboard, Profile.

Files:
- `NoxxNetwork/modules/webapp.py`  API (initData verified), static server, `/app` command
- `webapp/index.html`              Mini App frontend (English, minimal UI)
- `NoxxNetwork/__main__.py`        starts the web server in `runner()` (+7 lines)
- `Procfile`, `app.json`           web process and `WEBAPP_URL` env

Shop rules:
- Only `OWNER_ID` and `SUDO_USERS` see the Add / Remove controls and can use them.
- Admins pick any character from `anime_characters_lol` and set a price in Edollers.
- Items are stored in the new collection `webshop_items` (created automatically).
- A purchase debits `user_coins` atomically and pushes the character into `user_collection`.
  A user can own each shop waifu once; if delivery fails the user is refunded.

Setup:
1. Deploy so the bot has a public HTTPS URL (heroku.yml already runs a web process).
2. Set env `WEBAPP_URL=https://<your-app>.herokuapp.com` (optional: `SHOP_MAX_PRICE`).
3. @BotFather -> your bot -> Bot Settings -> Menu Button -> same URL.
4. Send `/app` to the bot in a private chat.

Open `webapp/index.html` in a normal browser to preview it with demo data.
