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

---
## v2 additions (round 2)

### Settings
- `fx` is now one of: `full` (rarity glow, default), `shimmer`, `sparkle`, `ring`, `lite` (all effects off).
- New setting `fullscreen` (bool) in `me.settings` and in `POST /api/settings`.

### Redeem codes (everyone)
`POST /api/redeem {code}` ->
- coins code:  `{kind:'coins', amount, balance}`
- waifu code:  `{kind:'waifu', card:Card, balance}`
Errors (`code`): `invalid_code` 404, `already_redeemed` 409, `code_exhausted` 409, `code_expired` 409, `rate_limited` 429 (too many wrong tries).
Codes are case-insensitive A–Z/0–9, 4–20 chars. The same codes work with the bot's `/redeem`.

### Admin codes (admin only)
- `GET  /api/admin/codes` -> `{items:[{code, kind:'coins'|'waifu', amount (coins only), card (waifu only), max_uses (0 = unlimited), used, expires_at (0 = never), created_at}]}`
- `POST /api/admin/codes/create {kind, amount? (coins), waifu_id? (waifu), max_uses, expires_at, code? (optional custom)}` -> `{ok, code}`
- `POST /api/admin/codes/delete {code}` -> `{ok}`

### Open in Browser
1. In Telegram: `POST /api/session/browser` (normal auth) -> `{url}` — a one-time link valid ~2 minutes. Open it with `Telegram.WebApp.openLink(url)` (external browser).
2. In the browser the page loads as `/?bt=<token>` with no Telegram initData: call `POST /api/auth/browser {token}` (NO auth header) -> `{session, expires_in}` (12h). Store `session` in localStorage (`wc_session`), remove `bt` from the URL (history.replaceState), and from then on send header `X-Session: <session>` on every /api call instead of `X-Init-Data`. If a call returns 401 `unauthorized`, show "Open the app from Telegram again".
3. Browser mode = no `window.Telegram.WebApp.initData`. In browser mode hide the "Open in Browser" and "Fullscreen" rows.

---
# v3 — Rewards, wishlist, events, admin characters

Nav is now: home, shop, market, **rewards**, games, profile (+admin). `ranks` route still exists (Home tile / Profile tile). `tab:rewards` is a valid banner link.

### Rewards
- `GET /api/rewards` -> `{daily, wheel, referral, ads, events}`
- Wheel: `GET /api/wheel` -> `{can_spin, prizes:[int], seconds_to_reset, last_prize, total_spins}`; `POST /api/wheel/spin` -> `{index, amount, multiplier, balance, wheel}` (`already_spun` 409). Server picks the prize; `index` is the segment to land on.
- Referral: `GET /api/referral` -> `{links:{bot,app}, invited, earned, reward_referrer, reward_invited, max, milestones:[{n,reward,reached}], recent:[{name,ts}]}`. Links: `t.me/<bot>?start=ref_<uid>` (handled in the bot's /start) and `startapp=ref_<uid>` (read from initData `start_param`; `/api/me` returns `referral_bonus` once for a brand-new user).
- Watch & Earn: `GET /api/ads/state` -> `{enabled, block_id, reward, daily_limit, watched_today, remaining, min_watch, cooldown_left}`; `POST /api/ads/start` -> `{ticket, min_watch}`; show the Adsgram ad; `POST /api/ads/claim {ticket}` -> `{reward, balance, ads}`. Errors: `ads_disabled` 503, `ads_limit` 409, `ads_cooldown` 429, `ads_invalid` 409, `ads_too_fast` 409, `ads_unconfirmed` 409. Optional S2S: `GET /api/ads/adsgram?userid=..&secret=..` (no Telegram auth).
- `POST /api/share/card {image: dataURL (PNG/JPEG ≤ ~700KB)}` -> `{ok}`; the bot sends it to the user's DM (`share_failed` 409 if the user never started the bot).

### Wishlist
`GET /api/wishlist` -> `{items:[Card], max}`; `POST /api/wishlist/toggle {id}` -> `{wished,count}` (`wishlist_full` 409); `GET /api/characters?q=&page=` (q ≥ 2 chars) -> `{items:[Card+wished], page,pages,total}`. Shop and market items now carry `wished`; `GET /api/market?wish=1` filters to the wishlist.

### Events
`GET /api/home` now has `events:[{id,title,subtitle,img,accent,starts_at,ends_at,daily_multiplier,shop_discount,active}]` (only live ones). Perks: daily claim and wheel prizes × `daily_multiplier` (claim returns `multiplier`); shop items have `price` (discounted), `orig_price`, and the response has `discount`.
Admin: `GET /api/admin/events`, `POST /api/admin/events/save {id?, title, subtitle, img, accent, starts_at, ends_at, daily_multiplier 1–5, shop_discount 0–90, active}`, `POST /api/admin/events/delete {id}`.

### Admin characters (no delete, no broadcast)
`GET /api/admin/chars?q=&page=` -> `{items:[Card], page,pages,total, rarities (page 1 only): [{n,emoji,name,text}]}`; `POST /api/admin/chars/save {id?, img, name, anime, rarity:n}` — no `id` = upload (new sequential id, posted to `CHARA_CHANNEL_ID` when possible → `{item, channel:bool}`), with `id` = edit (updates the channel post best-effort).

## v4 — social, bundles, analytics
- `GET /api/profile/styles`; `POST /api/settings {profile_style, public_profile}` (403 `style_locked`)
- `GET /api/user?id=` public profile (respects `public_profile`), `GET /api/avatar?id=` (profile photo proxy, 404 if none)
- Friends: `GET /api/friends`, `POST /api/friends/{request,respond,remove}` (request body `{q}` = id or @username)
- Guilds: `GET /api/guild`, `/api/guild/view?id=`, `/api/guilds`; `POST /api/guild/{create,join,leave,kick,chest}`; admin `POST /api/admin/guild/delete`
- Bundles / flash sale: `GET /api/bundles`, `POST /api/bundles/buy`; admin `GET /api/admin/bundles`, `POST /api/admin/bundles/{save,delete}`
- Admin analytics: `GET /api/admin/analytics?days=7..60` (DAU, new users, minted/spent, breakdown by reason). History starts from this version.
- Public link: `https://t.me/<bot>?start=u_<id>` (bot replies with a WebApp button; needs `WEBAPP_URL`).

## v5 — mailbox, guild ranks, watchtower
- Mail: `GET /api/mail` → `{items,unread}` (items: id,title,body,kind,link,label,image,pinned,new,created_at); `POST /api/mail/read`; `/api/me` has `mail_unread`
- Admin mail: `GET /api/admin/mail`, `POST /api/admin/mail/send {title,body,kind,link,label,image,days,pinned}` (link: https or `tab:<name>`, image: https), `POST /api/admin/mail/delete {id}`
- Guild leaderboard (no prizes): `GET /api/ranks/guilds` → `{top[20],total,me}` ranked by power (waifus owned by members), cached 60 s
- Public profile adds: `tiers`, `rarest`, `joined`, `views` (unique visitors/day), `mutual`, `badges_total`
- Admin: `GET /api/admin/suspicious`, `POST /api/admin/suspicious/dismiss {id}`, `GET /api/admin/groups?days=` (top groups by waifu spawns; bot records them via `watch.record_spawn`)
- Bot: `/redeem CODE` now redeems Edoller codes as well as waifu codes (same engine as the app); sudo `/create_coincode amount [max_uses] [CODE]`
- Security: admin writes return 401 `stale_auth` when the Telegram launch is older than `ADMIN_AUTH_MAX_AGE`; bad credentials are throttled per IP; `initData` from the future is rejected; extra headers (Permissions-Policy, HSTS, CORP)
