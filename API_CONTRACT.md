# Waifu Catcher Mini App — API contract (frontend <-> backend)

All endpoints are under `/api/`, JSON in/out, and need header `X-Init-Data: <Telegram.WebApp.initData>`.
Errors: HTTP 4xx/5xx with body `{"error": "<human readable English message>", "code": "<snake_case>"}`.
Rate limited: HTTP 429 `{"error":..., "code":"rate_limited", "retry_after": seconds}`.
Money unit: "Edollers" (integers). Timestamps: unix seconds (int).

## Card object (a waifu)
`{id, name, anime, rarity, tier, img}`
- `rarity` is the raw DB text, e.g. "🟣 Rare".
- `tier` is one of `common | rare | epic | legendary | mythic | event` (use for glow CSS: `.tier-<tier>`).

## Themes / languages / fx
- themes: `auto, sage, sakura, midnight, neon, sunset, amoled`  (default `auto` = follow Telegram colorScheme -> sage light/dark)
- langs: `en, hi, uz, ru, es, id, tr`
- fx: `full | lite` (lite = no glow animation / reduced motion)

## Endpoints

### GET /api/me
```
{ id, name, username, photo (url|null), balance, rank, waifus (int count),
  admin (bool: owner or sudo — only then show the Admin tab),
  bot, support, updates, privacy_url, market_tax (0.05),
  settings: {theme, lang, fx, favourites:[waifu ids, max 3], pinned_badges:[badge ids, max 3]},
  favourites: [Card...],            // resolved, same order, only ones still owned
  daily: <Daily object>,
  badges: {unlocked, total, claimable},   // claimable = rewards waiting
  pinned: [Badge...],               // resolved pinned badges
  mines: {min, max, grid, modes:[{id, mines, first}]} }
```

### POST /api/settings   body: any of {theme, lang, fx, favourites:[ids], pinned_badges:[ids]}
-> `{settings, favourites:[Card], pinned:[Badge]}`

### GET /api/mywaifus?q=&page=&sellable=1
Own waifus de-duplicated by id: `{items:[Card + {qty, listed(bool)}], page, pages, total}` (20/page).
Used by the *picker* (choose favourite / choose waifu to sell). NOT a collection tab.

### GET /api/home
`{ banners:[{id,title,subtitle,img,link,cta,accent}], daily:<Daily>, stats:{users, waifus_total} , latest_market:[MarketItem x6] }`
Banners already filtered (active, not expired) and ordered. `link` may be "" or an https URL or "tab:market" / "tab:shop" / "tab:games".
If there are no banners the frontend should show 1 built-in welcome banner.

Daily object: `{streak, best, can_claim, claimed_today, rewards:[7 ints], day_index (0..6 = position of NEXT claim inside the 7-day cycle), next_reward, seconds_to_reset, total_claims}`

### POST /api/daily/claim
-> `{reward, bonus (extra on day 7), streak, balance, daily:<Daily>, new_badges:[Badge]}`  (409 code `already_claimed`)

### GET /api/badges
`{ badges:[Badge], unlocked, total, claimable }`
Badge: `{id, kind, tier ('bronze'|'silver'|'gold'|'diamond'), icon (emoji), goal, progress, unlocked, unlocked_at, reward, claimed, claimable}`
`kind` is one of: `collect, streak, daily_total, wealth, market_sell, market_buy, shop_buy, mines_win, tier_variety, favourite`.
The frontend builds names/descriptions from i18n keys: `ach.<kind>.name` and `ach.<kind>.desc` (desc has `{n}` = goal) plus tier name `tier.<tier>`.

### POST /api/badges/claim  {id} -> `{reward, balance}`  (409 `not_claimable`)

### GET /api/shop?q=&page=     -> `{items:[Card+{price, owned}], page, pages, total}`
### POST /api/shop/buy {id}    -> `{balance, id}`

### GET /api/market?q=&sort=new|price_asc|price_desc&tier=&page=
-> `{items:[MarketItem], page, pages, total, tax_rate}`
MarketItem: `{listing_id, card:Card, price, seller:{id,name}, mine(bool), created_at}`
### GET /api/market/mine
-> `{active:[MarketItem], history:[{type:'sold'|'bought', card:Card, price, net, ts}]}`
### POST /api/market/sell {waifu_id, price} -> `{listing: MarketItem, tax, net}`
### POST /api/market/buy {listing_id}       -> `{balance, card}`
### POST /api/market/cancel {listing_id}    -> `{ok:true}`

### GET /api/leaderboard?kind=coins|waifus|streak  -> `{kind, top:[{name, score, me, photo?:null}], me:{rank, score}}`

### Mines (UNCHANGED from the old app)
GET /api/mines/state -> `{game|null}`; POST /api/mines/start {mode, bet}; POST /api/mines/reveal {tile}; POST /api/mines/cashout.
Responses exactly as in the previous `webapp.py` (fields: game{mode,mines_count,bet,status,revealed,mult,cash,next_mult,mines?}, boom, tile, cleared, payout, balance).

### Admin (HTTP 403 `forbidden` unless me.admin)
- GET  /api/admin/stats -> `{users, groups, characters, banned_users, banned_groups, coins_total, listings_active, sales_total, sales_volume, claims_today, shop_items, banners}`
- GET  /api/admin/catalog?q=  -> `{items:[Card+{in_shop, price}]}`
- POST /api/admin/shop/add {id, price} ; POST /api/admin/shop/remove {id}      -> `{ok:true}`
- GET  /api/admin/banners -> `{items:[{id,title,subtitle,img,link,cta,accent,active,order,expires_at}]}`
- POST /api/admin/banners/save {id?, title, subtitle, img, link, cta, accent, active, order, expires_at (0 = never)} -> `{ok, id}`
- POST /api/admin/banners/delete {id}
- GET  /api/admin/user?q=<id or @username> -> `{id,name,username,balance,waifus,banned,streak,listings}`
- POST /api/admin/user/coins {id, amount (signed int)} -> `{balance}`
- POST /api/admin/user/ban {id, ban(bool), reason?} -> `{ok, banned}`
- GET  /api/admin/listings?page= -> `{items:[MarketItem+{seller_id}], page, pages, total}`
- POST /api/admin/listing/cancel {listing_id} -> `{ok:true}`
- GET  /api/admin/log -> `{items:[{ts, admin_id, admin_name, action, detail}]}`

## Frontend rules (agreed)
- Files split: `webapp/index.html`, `webapp/css/*.css`, `webapp/js/*.js` (ES modules), `webapp/lang/<code>.js`.
- Static paths served by backend: `/css/..`, `/js/..`, `/lang/..`, `/assets/..`; `/` = index.html.
- Escape ALL dynamic text (names, banner titles, etc.) — use `textContent` or an `esc()` helper. Never inject server strings into HTML unescaped. Only allow `http(s)://` image URLs.
- Admin tab rendered only when `me.admin`; the server enforces it anyway.
- No separate Settings tab: tapping the profile header/avatar on the Profile tab opens a Settings sheet (appearance/theme, language, fx, favourites, pinned badges, support/privacy links).
- Language auto-detect: settings.lang from server, else Telegram `language_code`, else `en`.
