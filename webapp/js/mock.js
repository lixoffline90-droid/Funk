// In-memory fake backend for ?demo=1 (and for opening the page outside Telegram).
// Implements every endpoint of API_CONTRACT.md so the whole UI is clickable offline.
import { ApiError } from './api.js';

const params = new URLSearchParams(location.search);
const IS_ADMIN = params.get('admin') === '1';
const TIERS = ['common', 'rare', 'epic', 'legendary', 'mythic', 'event'];
const RAR = { common: '⚪ Common', rare: '🟣 Rare', epic: '🪼 Exotic', legendary: '🟡 Legendary', mythic: '🔮 Mythical', event: '🪔 Diwali edition' };
const COL = { common: ['#8fa8a0', '#3d5650'], rare: ['#4aa3ff', '#1d3f7a'], epic: ['#c46bff', '#4a1d8a'], legendary: ['#ffc83d', '#8a4b00'], mythic: ['#ff4fa3', '#3a1d8a'], event: ['#42e6b0', '#0b4f7a'] };
const NAMES = ['Sakura Mochi', 'Yuki Frost', 'Rin Ember', 'Mio Tide', 'Luna Veil', 'Aoi Sky', 'Hana Bloom', 'Kira Star', 'Nami Wave', 'Emi Dawn', 'Rei Ash', 'Sora Wind', 'Miku Echo', 'Asuka Flame', 'Chiyo Moon', 'Haru Petal', 'Ayame Mist', 'Tsubaki Red', 'Kaede Leaf', 'Shiori Ink', 'Noa Prism', 'Riko Spark', 'Mei Lantern', 'Yuna Pearl', 'Akane Dusk', 'Koharu Snow', 'Nozomi Glow', 'Tomoe Blade', 'Sayo Violet', 'Hikari Gold', 'Ren Shadow', 'Mitsuki Rose', 'Fuyu Frost', 'Natsu Sun', 'Kasumi Fog', 'Reina Crown', 'Ibuki Storm', 'Madoka Pink', 'Shizuku Rain', 'Himari Bee', 'Ouka Bloom', 'Suzu Bell', 'Yume Dream', 'Kanna Drake', 'Tama Cat', 'Ruri Azure', 'Sumire Lily', 'Hotaru Light'];
const ANIME = ['Spring Tales', 'Winter Bloom', 'Ashfall', 'Blue Harbor', 'Night Letters', 'Cloud Atlas Club', 'Stargazers', 'Moon Garden'];
const mkImg = (name, tier) => {
  const [a, b] = COL[tier], i = (name || '?')[0];
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 430"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${a}"/><stop offset="1" stop-color="${b}"/></linearGradient></defs><rect width="300" height="430" fill="url(#g)"/><circle cx="230" cy="80" r="70" fill="#fff" opacity=".12"/><circle cx="150" cy="170" r="52" fill="#fff" opacity=".28"/><path d="M60 430c0-90 40-140 90-140s90 50 90 140z" fill="#fff" opacity=".24"/><text x="150" y="190" font-family="sans-serif" font-size="62" font-weight="700" fill="#fff" text-anchor="middle" opacity=".9">${i}</text><g fill="#fff" opacity=".6"><circle cx="40" cy="300" r="3"/><circle cx="260" cy="250" r="4"/><circle cx="90" cy="60" r="2.500"/></g></svg>`;
  return 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
};
const CARDS = NAMES.map((name, i) => {
  const tier = i % 11 === 0 ? 'mythic' : i % 7 === 0 ? 'legendary' : i % 5 === 0 ? 'event' : i % 4 === 0 ? 'epic' : i % 3 === 0 ? 'rare' : 'common';
  return { id: String(100 + i), name, anime: ANIME[i % ANIME.length], rarity: RAR[tier], tier, img: mkImg(name, tier) };
});
const card = id => CARDS.find(c => c.id === String(id)) || (st.extra || []).find(c => c.id === String(id));

const ME = { id: 1001, name: 'Aiko', username: 'aiko_demo' };
const st = {
  balance: 12500,
  owned: new Map([['100', 1], ['103', 2], ['107', 1], ['105', 1], ['111', 1], ['114', 1], ['116', 1], ['120', 1], ['121', 1], ['125', 1], ['128', 1], ['131', 1], ['104', 1], ['102', 1]]),
  codes: [{ code: 'COINS500', kind: 'coins', amount: 500, max_uses: 0, used: 3, expires_at: 0, created_at: 0 }, { code: 'WAIFU1', kind: 'waifu', waifu_id: '107', max_uses: 5, used: 1, expires_at: 0, created_at: 0 }, { code: 'USED1', kind: 'coins', amount: 50, max_uses: 0, used: 1, expires_at: 0, created_at: 0 }, { code: 'OLD1', kind: 'coins', amount: 50, max_uses: 0, used: 0, expires_at: 1, created_at: 0 }],
  redeemed: new Set(['USED1']),
  settings: { theme: 'auto', lang: 'en', fx: 'full', fullscreen: false, favourites: ['107', '121'], pinned_badges: ['collect_10'] },
  daily: { streak: 2, best: 5, claimedToday: false, total: 9 },
  unlocked: new Map(), claimed: new Set(),
  sold: 1, bought: 2, shopBuys: 1, minesWins: 0,
  shop: new Map(CARDS.slice(24, 50).map((c, i) => [c.id, 150 + i * 70])),
  listings: CARDS.slice(8, 20).filter(c => !['103', '107', '105', '111', '114', '116'].includes(c.id)).map((c, i) => ({
    listing_id: 'MKT' + (1000 + i), card: c, price: 300 + i * 130, seller: { id: 2000 + i, name: ['Sora', 'Mika', 'Daichi', 'Lena'][i % 4] }, mine: false, created_at: Math.floor(Date.now() / 1000) - 600 * (i + 1),
  })),
  history: [{ type: 'sold', card: CARDS[12], price: 800, net: 760, ts: Math.floor(Date.now() / 1000) - 86400 }, { type: 'bought', card: CARDS[3], price: 450, net: 0, ts: Math.floor(Date.now() / 1000) - 3 * 86400 }],
  banners: [
    { id: 'b1', title: 'Diwali Festival', subtitle: 'Event waifus drop in the shop all week', img: '', link: 'tab:shop', cta: 'Open shop', accent: '#e4572e', active: true, order: 1, expires_at: 0 },
    { id: 'b2', title: 'Market tax is only 5%', subtitle: 'Sell your duplicates to other collectors', img: '', link: 'tab:market', cta: 'Sell now', accent: '#6d4bd8', active: true, order: 2, expires_at: 0 },
    { id: 'b3', title: 'Try Mines', subtitle: 'Pick tiles, grow your multiplier', img: '', link: 'tab:games', cta: 'Play', accent: '#0f8b8d', active: true, order: 3, expires_at: 0 },
  ],
  banned: new Set(), log: [],
  wheel: { spun: false, prizes: [50, 100, 200, 300, 500, 1000, 2500, 5000, 0] },
  ads: { count: 0, last: 0 },
  wish: new Set(['110', '117']),
  refs: [{ name: 'Mika', ts: Math.floor(Date.now() / 1000) - 7200 }],
  events: [{ id: 'e1', title: 'Diwali Festival', subtitle: 'Double daily rewards and cheaper waifus', img: '', accent: '#e4572e', starts_at: Math.floor(Date.now() / 1000) - 3600, ends_at: Math.floor(Date.now() / 1000) + 3 * 86400 + 5400, daily_multiplier: 2, shop_discount: 20, active: true }],
  friends: [{ id: 3001, name: 'Mika', username: 'mika_w', style: 'sakura', waifus: 41 }, { id: 3002, name: 'Sora', username: 'sora', style: 'gold', waifus: 77 }],
  incoming: [{ id: 3003, name: 'Daichi', username: 'daichi', style: 'default', waifus: 12 }], outgoing: [],
  guild: null,
  guilds: [{ id: 'g1', name: 'Moon Club', desc: 'Chill collectors', color: '#6d4bd8', owner_id: 3002, members: 12, max: 30, power: 480, chest: 600, joined: false }, { id: 'g2', name: 'Night Owls', desc: 'We play late', color: '#0f8b8d', owner_id: 3001, members: 30, max: 30, power: 910, chest: 1500, joined: false }],
  mail: [
    { id: 'm1', title: 'Diwali event is live!', body: 'Event waifus are in the shop and the wheel pays double all week.\nHappy Diwali, collectors!', link: 'tab:shop', label: 'Open shop', image: '', kind: 'event', created_at: Math.floor(Date.now() / 1000) - 3600, expires_at: 0, pinned: true },
    { id: 'm2', title: 'Guilds are here', body: 'Create or join a guild, open the daily chest together and climb the Guild ranks.', link: '', label: '', image: '', kind: 'update', created_at: Math.floor(Date.now() / 1000) - 86400 * 2, expires_at: 0, pinned: false },
  ], mailRead: 0,
  chest: false, style: 'default', publicProfile: true,
  bundles: [{ id: 'b1', title: 'Starter Pack', subtitle: 'Three waifus, one price', price: 900, worth: 2400, ends_at: Math.floor(Date.now() / 1000) + 5 * 3600, limit: 20, left: 7, accent: '#6d4bd8', cards: [], ids: ['101', '102', '106'], bought: false, owned_n: 0, active: true, sold: 13 }],
  extra: [], rar: [[1, '⚪', 'Common'], [2, '🌟', 'Galaxies'], [7, '🐦‍🔥', 'Marvelous'], [10, '🔮', 'Mythical'], [13, '🟡', 'Legendary'], [15, '🟣', 'Rare']],
};
const now = () => Math.floor(Date.now() / 1000);
const wait = ms => new Promise(r => setTimeout(r, ms));
const bad = (msg, code, status = 400) => { throw new ApiError(msg, code, status); };
const addLog = (action, detail) => st.log.unshift({ ts: now(), admin_id: ME.id, admin_name: ME.name, action, detail });

/* ---------- badges ---------- */
const KIND_ICON = { collect: '🎴', streak: '🔥', daily_total: '📅', wealth: '💰', market_sell: '🏷️', market_buy: '🛒', shop_buy: '🛍️', mines_win: '💎', tier_variety: '🌈', favourite: '❤️' };
const GOALS = { collect: [1, 10, 50, 100], streak: [3, 7, 30, 100], daily_total: [7, 30, 100], wealth: [10000, 100000, 1000000], market_sell: [1, 10, 50], market_buy: [1, 10, 50], shop_buy: [1, 5, 25], mines_win: [1, 10, 50], tier_variety: [3, 5, 6], favourite: [1, 3] };
const BT = ['bronze', 'silver', 'gold', 'diamond'], REW = { bronze: 100, silver: 500, gold: 2500, diamond: 10000 };
const progress = k => ({
  collect: [...st.owned.values()].reduce((a, b) => a + b, 0), streak: st.daily.best, daily_total: st.daily.total, wealth: st.balance,
  market_sell: st.sold, market_buy: st.bought, shop_buy: st.shopBuys, mines_win: st.minesWins,
  tier_variety: new Set([...st.owned.keys()].map(i => card(i).tier)).size, favourite: st.settings.favourites.length,
}[k]);
function badges() {
  const out = [];
  for (const [kind, goals] of Object.entries(GOALS)) {
    goals.forEach((goal, gi) => {
      const tier = BT[Math.min(3, gi + (4 - goals.length))], id = `${kind}_${goal}`, p = progress(kind), unlocked = p >= goal;
      if (unlocked && !st.unlocked.has(id)) st.unlocked.set(id, now());
      out.push({ id, kind, tier, icon: KIND_ICON[kind], goal, progress: p, unlocked, unlocked_at: st.unlocked.get(id) || 0, reward: REW[tier], claimed: st.claimed.has(id), claimable: unlocked && !st.claimed.has(id) });
    });
  }
  return out;
}
const badgeSummary = () => { const b = badges(); return { unlocked: b.filter(x => x.unlocked).length, total: b.length, claimable: b.filter(x => x.claimable).length }; };

/* ---------- helpers ---------- */
const REWARDS = [200, 250, 300, 350, 400, 500, 1000];
const perks = () => { const t0 = now(); const a = st.events.filter(e => e.active && e.starts_at <= t0 && e.ends_at > t0); return { mult: Math.max(1, ...a.map(e => e.daily_multiplier)), disc: Math.max(0, ...a.map(e => e.shop_discount)) }; };
function daily() {
  const d = st.daily, idx = d.streak % 7;
  return { streak: d.streak, best: d.best, can_claim: !d.claimedToday, claimed_today: d.claimedToday, rewards: REWARDS, day_index: idx, next_reward: REWARDS[idx] + (idx === 6 ? 500 : 0), seconds_to_reset: 86400 - (now() % 86400), total_claims: d.total };
}
const allCards = () => CARDS.concat(st.extra);
const favCards = () => st.settings.favourites.filter(i => st.owned.has(i)).map(card);
const pinned = () => { const b = badges(); return st.settings.pinned_badges.map(id => b.find(x => x.id === id)).filter(x => x && x.unlocked); };
const listedIds = () => new Set(st.listings.filter(l => l.mine).map(l => l.card.id));
const page = (arr, p, n = 20) => ({ items: arr.slice((p - 1) * n, p * n), page: p, pages: Math.max(1, Math.ceil(arr.length / n)), total: arr.length });
const rank = () => 1 + LB_COINS().filter(u => u.score > st.balance).length;
const FAKE = [['Sora', 98000, 80, 41], ['Mika', 72000, 120, 22], ['Daichi', 51000, 33, 12], ['Lena', 33000, 64, 9], ['Yuto', 21000, 18, 6], ['Hina', 17500, 55, 30], ['Ken', 9000, 12, 3], ['Maya', 6400, 9, 4]];
const LB_COINS = () => FAKE.map(f => ({ name: f[0], score: f[1] }));
function me() {
  return {
    id: ME.id, name: ME.name, username: ME.username, photo: null, balance: st.balance, rank: rank(), waifus: [...st.owned.values()].reduce((a, b) => a + b, 0),
    admin: IS_ADMIN, bot: 'WaifuCatcherBot', support: 'WaifuCatcherSupport', updates: 'WaifuCatcherNews', privacy_url: '', market_tax: 0.05,
    friend_requests: st.incoming.length, mail_unread: mailView().filter(x => x.new).length, settings: { ...st.settings, profile_style: st.style, public_profile: st.publicProfile }, favourites: favCards(), daily: daily(), badges: badgeSummary(), pinned: pinned(),
    mines: { min: 10, max: 100000, grid: 25, modes: [{ id: 'easy', mines: 3, first: 1.1 }, { id: 'medium', mines: 5, first: 1.21 }, { id: 'hard', mines: 10, first: 1.62 }] },
  };
}
const mItem = l => ({ wished: st.wish.has(l.card.id), listing_id: l.listing_id, card: l.card, price: l.price, seller: l.seller, mine: !!l.mine, created_at: l.created_at });
const admin = () => { if (!IS_ADMIN) bad('Forbidden', 'forbidden', 403); };

/* ---------- mines (same maths as the real backend) ---------- */
const MODES = { easy: 3, medium: 5, hard: 10 };
let mg = null;
const mult = (m, k) => { if (k <= 0) return 1; let x = 1; for (let i = 0; i < k; i++) x *= (25 - i) / (25 - m - i); return x * 0.97; };
const mview = (g, rev) => { const k = g.revealed.length; const v = { mode: g.mode, mines_count: g.mc, bet: g.bet, status: g.status, revealed: g.revealed.slice(), mult: +mult(g.mc, k).toFixed(4), cash: k ? Math.floor(g.bet * mult(g.mc, k)) : 0, next_mult: k < 25 - g.mc ? +mult(g.mc, k + 1).toFixed(4) : null }; if (rev) v.mines = g.mines; return v; };

/* ---------- social helpers ---------- */
const STYLE_RULES = { default: null, sakura: null, midnight: null, sunset: ['streak', 7], aurora: ['waifus', 25], royal: ['tier', 'epic'], gold: ['tier', 'legendary'], galaxy: ['tier', 'mythic'], neon: ['coins', 100000], diamond: ['badge_tier', 'diamond'] };
const styleOk = id => { const r = STYLE_RULES[id]; if (!r) return true; if (r[0] === 'streak') return st.daily.best >= r[1]; if (r[0] === 'waifus') return [...st.owned.values()].reduce((a, b) => a + b, 0) >= r[1]; if (r[0] === 'coins') return st.balance >= r[1]; if (r[0] === 'tier') return [...st.owned.keys()].some(i => card(i).tier === r[1]); return badges().some(b => b.unlocked && b.tier === r[1]); };
const bundleView = b => ({ ...b, cards: b.ids.map(card), owned_n: b.ids.filter(i => st.owned.has(i)).length });
const guildView = g => ({ ...g, list: [{ id: g.owner_id, name: 'Sora', username: 'sora', style: 'gold', role: 'owner', waifus: 77 }, ...(g.joined ? [{ id: ME.id, name: ME.name, username: ME.username, style: st.style, role: g.owner_id === ME.id ? 'owner' : 'member', waifus: 15 }] : []), { id: 3001, name: 'Mika', username: 'mika_w', style: 'sakura', role: 'member', waifus: 41 }] });
const publicUser = id => {
  const all = [...st.friends, ...st.incoming, { id: 3004, name: 'Ken', username: 'ken', style: 'neon', waifus: 12 }];
  const u = all.find(x => x.id === id); if (!u) bad('User not found.', 'not_found', 404);
  const fr = st.friends.some(x => x.id === id) ? 'friends' : st.incoming.some(x => x.id === id) ? 'received' : st.outgoing.some(x => x.id === id) ? 'sent' : 'none';
  return { id, name: u.name, username: u.username, friend: fr, tiers: { common: 5, rare: 4, epic: 2, legendary: 1, mythic: 0, event: 0 }, rarest: CARDS.find(c => c.tier === 'legendary') || CARDS[0], joined: 1735689600, views: 12 + id % 7, mutual: id % 3, badges_total: 24, guild: id === 3002 ? { id: 'g1', name: 'Moon Club', color: '#6d4bd8' } : null, private: false, rank: 3 + (id % 5), waifus: u.waifus, streak: 12, favourites: CARDS.slice(id % 9, id % 9 + 3), badges: badges().filter(b => b.unlocked).slice(0, 4), badges_unlocked: 9, style: u.style, link: 'https://t.me/WaifuCatcherBot?start=u_' + id };
};
const mailView = () => st.mail.map(x => ({ ...x, new: x.created_at > st.mailRead })).sort((a, b) => (b.pinned - a.pinned) || b.created_at - a.created_at);
/* ---------- rewards helpers ---------- */
const wheelState = () => ({ can_spin: !st.wheel.spun, prizes: st.wheel.prizes, seconds_to_reset: 86400 - (now() % 86400), last_prize: null, total_spins: st.wheel.spun ? 1 : 0 });
const adsState = () => ({ enabled: true, block_id: 'demo', reward: 200, daily_limit: 10, watched_today: st.ads.count, remaining: Math.max(0, 10 - st.ads.count), min_watch: 0, cooldown_left: Math.max(0, st.ads.last + 5 - now()) });
const refState = () => ({ links: { bot: 'https://t.me/WaifuCatcherBot?start=ref_1001', app: '' }, invited: st.refs.length, earned: st.refs.length * 1000, reward_referrer: 1000, reward_invited: 500, max: 200,
  milestones: [5, 10, 25, 50].map((n, i) => ({ n, reward: [2000, 5000, 15000, 40000][i], reached: st.refs.length >= n })), recent: st.refs });

/* ---------- router ---------- */
export async function handle(path, body) {
  await wait(60);
  const u = new URL(path, location.origin), p = u.pathname, q = u.searchParams, B = body || {};
  const pg = +(q.get('page') || 1), qs = (q.get('q') || '').toLowerCase();

  if (p === '/api/me') return me();
  if (p === '/api/settings' && B.profile_style !== undefined) { if (!styleOk(B.profile_style)) bad('That style is locked.', 'style_locked', 403); st.style = B.profile_style; }
  if (p === '/api/settings' && B.public_profile !== undefined) st.publicProfile = !!B.public_profile;
  if (p === '/api/settings') {
    const s = st.settings;
    if (B.theme) { if (!['auto', 'sage', 'sakura', 'midnight', 'neon', 'sunset', 'amoled'].includes(B.theme)) bad('Invalid theme', 'invalid'); s.theme = B.theme; }
    if (B.lang) { if (!['en', 'hi', 'uz', 'ru', 'es', 'id', 'tr'].includes(B.lang)) bad('Invalid language', 'invalid'); s.lang = B.lang; }
    if (B.fx) s.fx = ['full', 'shimmer', 'sparkle', 'ring', 'lite'].includes(B.fx) ? B.fx : 'full';
    if (typeof B.fullscreen === 'boolean') s.fullscreen = B.fullscreen;
    if (B.favourites) s.favourites = B.favourites.map(String).filter(i => st.owned.has(i)).slice(0, 3);
    if (B.pinned_badges) s.pinned_badges = B.pinned_badges.slice(0, 3);
    return { settings: { ...s, profile_style: st.style, public_profile: st.publicProfile }, favourites: favCards(), pinned: pinned() };
  }
  if (p === '/api/mywaifus') {
    const L = listedIds();
    const arr = [...st.owned.entries()].map(([id, qty]) => ({ ...card(id), qty, listed: L.has(id) })).filter(c => !qs || (c.name + c.anime).toLowerCase().includes(qs));
    return page(arr, pg);
  }
  if (p === '/api/home') return { events: st.events.filter(e => e.active && e.starts_at <= now() && e.ends_at > now()), banners: st.banners.filter(b => b.active).sort((a, b) => a.order - b.order), daily: daily(), stats: { users: 1284, waifus_total: 3920 }, latest_market: st.listings.filter(l => !l.mine).slice(0, 6).map(mItem) };
  if (p === '/api/daily/claim') {
    const d = st.daily; if (d.claimedToday) bad('Already claimed today.', 'already_claimed', 409);
    const idx = d.streak % 7, bonus = idx === 6 ? 500 : 0, before = new Set(badges().filter(b => b.unlocked).map(b => b.id));
    d.streak++; d.best = Math.max(d.best, d.streak); d.total++; d.claimedToday = true;
    const mu = perks().mult;
    st.balance += (REWARDS[idx] + bonus) * mu;
    return { reward: REWARDS[idx] * mu, bonus: bonus * mu, multiplier: mu, streak: d.streak, balance: st.balance, daily: daily(), new_badges: badges().filter(b => b.unlocked && !before.has(b.id)) };
  }
  if (p === '/api/badges') { const b = badges(); return { badges: b, ...badgeSummary() }; }
  if (p === '/api/badges/claim') {
    const b = badges().find(x => x.id === B.id); if (!b || !b.claimable) bad('Nothing to claim.', 'not_claimable', 409);
    st.claimed.add(b.id); st.balance += b.reward; return { reward: b.reward, balance: st.balance };
  }
  if (p === '/api/shop') {
    const dc = perks().disc;
    const arr = [...st.shop.entries()].map(([id, price]) => ({ ...card(id), price: dc ? Math.max(1, price - Math.floor(price * dc / 100)) : price, orig_price: price, owned: st.owned.has(id), wished: st.wish.has(id) })).filter(c => !qs || (c.name + c.anime).toLowerCase().includes(qs));
    return page(arr, pg);
  }
  if (p === '/api/shop/buy') {
    const dc0 = perks().disc, base = st.shop.get(String(B.id)), price = base == null ? null : (dc0 ? Math.max(1, base - Math.floor(base * dc0 / 100)) : base); if (price == null) bad('This waifu is no longer in the shop.', 'not_found', 404);
    if (st.owned.has(String(B.id))) bad('You already own this waifu.', 'already_owned', 409);
    if (st.balance < price) bad('Not enough Edollers.', 'insufficient_funds', 402);
    st.balance -= price; st.owned.set(String(B.id), 1); st.shopBuys++; return { balance: st.balance, id: String(B.id) };
  }
  if (p === '/api/market') {
    let arr = st.listings.filter(l => (q.get('wish') !== '1' || st.wish.has(l.card.id)) && (!qs || (l.card.name + l.card.anime).toLowerCase().includes(qs)) && (!q.get('tier') || l.card.tier === q.get('tier')));
    const s = q.get('sort') || 'new';
    arr = arr.slice().sort((a, b) => s === 'price_asc' ? a.price - b.price : s === 'price_desc' ? b.price - a.price : b.created_at - a.created_at);
    const r = page(arr, pg); r.items = r.items.map(mItem); r.tax_rate = 0.05; return r;
  }
  if (p === '/api/market/mine') return { active: st.listings.filter(l => l.mine).map(mItem), history: st.history };
  if (p === '/api/market/sell') {
    const id = String(B.waifu_id), price = Math.floor(Number(B.price));
    if (!st.owned.has(id)) bad('You do not own this waifu.', 'not_owned', 404);
    if (listedIds().has(id)) bad('Already listed.', 'already_listed', 409);
    if (!(price >= 1 && price <= 10000000)) bad('Price must be between 1 and 10,000,000.', 'invalid_price');
    const l = { listing_id: 'MKT' + Math.floor(1000 + Math.random() * 8999), card: card(id), price, seller: { id: ME.id, name: ME.name }, mine: true, created_at: now() };
    st.listings.unshift(l); const tax = Math.round(price * 0.05); return { listing: mItem(l), tax, net: price - tax };
  }
  if (p === '/api/market/buy') {
    const i = st.listings.findIndex(l => l.listing_id === B.listing_id); if (i < 0) bad('Listing no longer available.', 'not_found', 404);
    const l = st.listings[i]; if (l.mine) bad("You can't buy your own listing.", 'own_listing', 409);
    if (st.balance < l.price) bad('Not enough Edollers.', 'insufficient_funds', 402);
    st.balance -= l.price; st.owned.set(l.card.id, (st.owned.get(l.card.id) || 0) + 1); st.listings.splice(i, 1); st.bought++;
    st.history.unshift({ type: 'bought', card: l.card, price: l.price, net: 0, ts: now() }); return { balance: st.balance, card: l.card };
  }
  if (p === '/api/market/cancel') {
    const i = st.listings.findIndex(l => l.listing_id === B.listing_id && l.mine); if (i < 0) bad('Listing not found.', 'not_found', 404);
    st.listings.splice(i, 1); return { ok: true };
  }
  if (p === '/api/leaderboard') {
    const k = q.get('kind') || 'coins', idx = k === 'coins' ? 1 : k === 'waifus' ? 2 : 3;
    const mine = k === 'coins' ? st.balance : k === 'waifus' ? [...st.owned.values()].reduce((a, b) => a + b, 0) : st.daily.best;
    const rows = FAKE.map(f => ({ name: f[0], score: f[idx], me: false })); rows.push({ name: ME.name, score: mine, me: true });
    rows.sort((a, b) => b.score - a.score); const rk = rows.findIndex(r => r.me) + 1;
    return { kind: k, top: rows.slice(0, 20), me: { rank: rk, score: mine } };
  }
  /* mines */
  if (p === '/api/mines/state') return { game: mg && mg.status === 'active' ? mview(mg) : null };
  if (p === '/api/mines/start') {
    if (mg && mg.status === 'active') bad('You already have a game in progress.', 'game_active', 409);
    if (!MODES[B.mode]) bad('Choose a difficulty.', 'invalid');
    const bet = Math.floor(B.bet); if (!(bet >= 10 && bet <= 100000)) bad('Bet must be between 10 and 100,000.', 'invalid');
    if (st.balance < bet) bad('Not enough Edollers.', 'insufficient_funds', 402);
    st.balance -= bet; const all = [...Array(25).keys()].sort(() => Math.random() - .5);
    mg = { mode: B.mode, mc: MODES[B.mode], bet, mines: all.slice(0, MODES[B.mode]), revealed: [], status: 'active' };
    return { game: mview(mg), balance: st.balance };
  }
  if (p === '/api/mines/reveal') {
    const g = mg; if (!g || g.status !== 'active') bad('No active game.', 'no_game', 404);
    if (g.revealed.includes(B.tile)) bad('Tile already opened.', 'invalid', 409);
    if (g.mines.includes(B.tile)) { g.status = 'lost'; return { boom: true, tile: B.tile, game: mview(g, true), balance: st.balance }; }
    g.revealed.push(B.tile);
    if (g.revealed.length === 25 - g.mc) { const pay = Math.floor(g.bet * mult(g.mc, g.revealed.length)); g.status = 'cashed'; st.balance += pay; st.minesWins++; return { boom: false, cleared: true, payout: pay, tile: B.tile, game: mview(g, true), balance: st.balance }; }
    return { boom: false, tile: B.tile, game: mview(g) };
  }
  if (p === '/api/mines/cashout') {
    const g = mg; if (!g || g.status !== 'active') bad('No active game.', 'no_game', 404);
    if (!g.revealed.length) bad('Open at least one tile first.', 'invalid');
    const pay = Math.floor(g.bet * mult(g.mc, g.revealed.length)); g.status = 'cashed'; st.balance += pay; st.minesWins++;
    return { payout: pay, game: mview(g, true), balance: st.balance };
  }
  if (p === '/api/wheel' || p === '/api/rewards' || p === '/api/referral' || p === '/api/ads/state') {
    const R = { wheel: wheelState(), referral: refState(), ads: adsState(), daily: daily(), events: st.events };
    if (p === '/api/rewards') return R;
    return p === '/api/wheel' ? R.wheel : p === '/api/referral' ? R.referral : R.ads;
  }
  if (p === '/api/wheel/spin') {
    if (st.wheel.spun) bad('You already spun today.', 'already_spun', 409);
    st.wheel.spun = true;
    const idx = [4, 1, 0, 5, 8, 2][Math.floor(Math.random() * 6)], mu = perks().mult, amount = st.wheel.prizes[idx] * mu;
    st.balance += amount;
    return { index: idx, amount, multiplier: mu, balance: st.balance, wheel: wheelState() };
  }
  if (p === '/api/ads/start') {
    const a = adsState(); if (a.remaining <= 0) bad('Daily ad limit reached.', 'ads_limit', 409);
    if (a.cooldown_left > 0) bad('Wait a moment.', 'ads_cooldown', 429);
    return { ticket: 'demo-' + now(), min_watch: 0 };
  }
  if (p === '/api/ads/claim') {
    st.ads.count++; st.ads.last = now(); st.balance += 200;
    return { reward: 200, balance: st.balance, ads: adsState() };
  }
  if (p === '/api/share/card') return { ok: true };
  if (p === '/api/wishlist') return { items: [...st.wish].map(i => ({ ...card(i), wished: true })).filter(c => c.id), max: 30 };
  if (p === '/api/wishlist/toggle') {
    const id = String(B.id); if (!card(id)) bad('Waifu not found.', 'not_found', 404);
    if (st.wish.has(id)) { st.wish.delete(id); return { wished: false, count: st.wish.size }; }
    if (st.wish.size >= 30) bad('Your wishlist is full.', 'wishlist_full', 409);
    st.wish.add(id); return { wished: true, count: st.wish.size };
  }
  if (p === '/api/characters') {
    if (qs.length < 2) return { items: [], page: 1, pages: 1, total: 0 };
    const r = page(allCards().filter(c => (c.name + c.anime + c.id).toLowerCase().includes(qs)), pg);
    r.items = r.items.map(c => ({ ...c, wished: st.wish.has(c.id) })); return r;
  }
  if (p === '/api/profile/styles') return { items: Object.keys(STYLE_RULES).map(id => ({ id, unlocked: styleOk(id), need: STYLE_RULES[id] ? { kind: STYLE_RULES[id][0], value: STYLE_RULES[id][1] } : null })) };
  if (p === '/api/user') return publicUser(+q.get('id'));
  if (p === '/api/avatar') bad('none', 'not_found', 404);
  if (p === '/api/friends') return { friends: st.friends, incoming: st.incoming, outgoing: st.outgoing, max: 50 };
  if (p === '/api/friends/request') {
    const qq = String(B.q).replace(/^@/, '').toLowerCase(); if (!qq) bad('Enter a user ID or @username.');
    if (qq === ME.username || +qq === ME.id) bad("You can't add yourself.", 'self_friend', 400);
    const u = [...st.friends, ...st.incoming].find(x => x.username === qq || String(x.id) === qq) || (qq === 'ken' ? { id: 3004, name: 'Ken', username: 'ken', style: 'neon', waifus: 12 } : null);
    if (!u) bad('User not found.', 'not_found', 404);
    if (st.friends.some(x => x.id === u.id)) bad('Already friends.', 'already_friends', 409);
    const inc = st.incoming.find(x => x.id === u.id); if (inc) { st.incoming = st.incoming.filter(x => x !== inc); st.friends.push(inc); return { status: 'friends' }; }
    st.outgoing.push(u); return { status: 'sent' };
  }
  if (p === '/api/friends/respond') { const u = st.incoming.find(x => x.id === +B.id); if (!u) bad('No such request.', 'not_found', 404); st.incoming = st.incoming.filter(x => x !== u); if (B.accept) st.friends.push(u); return { ok: true }; }
  if (p === '/api/friends/remove') { st.friends = st.friends.filter(x => x.id !== +B.id); return { ok: true }; }
  if (p === '/api/guild') return { guild: st.guild ? { ...guildView(st.guild), chest_ready: !st.chest } : null, cost: 5000, max: 30, chest_per_member: 50 };
  if (p === '/api/guild/view') { const g = st.guilds.find(x => x.id === q.get('id')) || st.guild; if (!g) bad('Guild not found.', 'not_found', 404); return { guild: guildView(g) }; }
  if (p === '/api/guilds') { const r = page(st.guilds.filter(g => !qs || g.name.toLowerCase().includes(qs)), pg); return r; }
  if (p === '/api/guild/create') {
    if (!/^[\w][\w \-]{1,18}[\w]$/.test(String(B.name || ''))) bad('Guild name must be 3–20 letters, numbers, spaces or dashes.', 'bad_name', 400);
    if (st.balance < 5000) bad('Not enough Edollars.', 'insufficient_funds', 402);
    st.balance -= 5000; st.guild = { id: 'gm', name: B.name, desc: B.desc || '', color: B.color || '#6d4bd8', owner_id: ME.id, members: 1, max: 30, power: 15, chest: 50, joined: true };
    return { id: 'gm', balance: st.balance };
  }
  if (p === '/api/guild/join') { const g = st.guilds.find(x => x.id === B.id); if (!g) bad('Guild not found.', 'not_found', 404); if (g.members >= g.max) bad('This guild is full.', 'guild_full', 409); st.guild = { ...g, joined: true, members: g.members + 1 }; return { ok: true }; }
  if (p === '/api/guild/leave') { st.guild = null; return { ok: true }; }
  if (p === '/api/guild/kick') return { ok: true };
  if (p === '/api/guild/chest') { if (st.chest) bad('You already opened today\'s chest.', 'already_claimed', 409); st.chest = true; st.balance += st.guild.chest; return { amount: st.guild.chest, balance: st.balance }; }
  if (p === '/api/bundles') return { items: st.bundles.filter(b => b.active).map(bundleView) };
  if (p === '/api/bundles/buy') {
    const b = st.bundles.find(x => x.id === B.id); if (!b || b.bought) bad('This bundle is no longer available.', 'not_found', 404);
    if (st.balance < b.price) bad('Not enough Edollers.', 'insufficient_funds', 402);
    st.balance -= b.price; let got = 0; b.ids.forEach(i => { if (!st.owned.has(i)) { st.owned.set(i, 1); got++; } }); b.bought = true; b.left = Math.max(0, b.left - 1);
    return { balance: st.balance, got };
  }
  if (p === '/api/mail') { const it = mailView(); return { items: it, unread: it.filter(x => x.new).length }; }
  if (p === '/api/mail/read') { st.mailRead = now(); return { ok: true }; }
  if (p === '/api/ranks/guilds') {
    const all = [...st.guilds].sort((a, b) => b.power - a.power);
    const top = all.map(g => ({ id: g.id, name: g.name, color: g.color, members: g.members, power: g.power, me: !!(st.guild && st.guild.id === g.id) }));
    const i = st.guild ? top.findIndex(x => x.me) : -1;
    return { top, total: top.length, me: i < 0 ? null : { rank: i + 1, ...top[i] } };
  }
  if (p === '/api/redeem') {
    const code = String(B.code || '').trim().toUpperCase();
    const c = st.codes.find(x => x.code === code);
    if (!c) bad('Invalid or expired code.', 'invalid_code', 404);
    if (c.expires_at && c.expires_at < now()) bad('This code has expired.', 'code_expired', 409);
    if (st.redeemed.has(code)) bad('You already redeemed this code.', 'already_redeemed', 409);
    if (c.max_uses && c.used >= c.max_uses) bad('This code has no uses left.', 'code_exhausted', 409);
    st.redeemed.add(code); c.used++;
    if (c.kind === 'coins') { st.balance += c.amount; return { kind: 'coins', amount: c.amount, balance: st.balance }; }
    st.owned.set(c.waifu_id, (st.owned.get(c.waifu_id) || 0) + 1); return { kind: 'waifu', card: card(c.waifu_id), balance: st.balance };
  }
  if (p === '/api/session/browser') return { url: location.origin + '/?bt=demo-token' };
  /* admin */
  if (p.startsWith('/api/admin/')) {
    admin();
    if (p === '/api/admin/stats') return { users: 1284, groups: 96, characters: CARDS.length, banned_users: st.banned.size, banned_groups: 2, coins_total: 8450200, listings_active: st.listings.length, sales_total: 412, sales_volume: 288400, claims_today: 87, shop_items: st.shop.size, banners: st.banners.length };
    if (p === '/api/admin/catalog') { if (qs.length < 2) return { items: [] }; return { items: CARDS.filter(c => (c.name + c.anime + c.id).toLowerCase().includes(qs)).slice(0, 12).map(c => ({ ...c, in_shop: st.shop.has(c.id), price: st.shop.get(c.id) || null })) }; }
    if (p === '/api/admin/shop/add') { if (!card(B.id)) bad('Waifu not found.', 'not_found', 404); st.shop.set(String(B.id), Math.floor(B.price)); addLog('shop_add', `#${B.id} @ ${B.price}`); return { ok: true }; }
    if (p === '/api/admin/shop/remove') { st.shop.delete(String(B.id)); addLog('shop_remove', `#${B.id}`); return { ok: true }; }
    if (p === '/api/admin/banners') return { items: st.banners.slice().sort((a, b) => a.order - b.order) };
    if (p === '/api/admin/banners/save') {
      const b = { ...B }; if (!b.id) { b.id = 'b' + Math.floor(Math.random() * 1e6); st.banners.push(b); } else { const i = st.banners.findIndex(x => x.id === b.id); if (i >= 0) st.banners[i] = b; }
      addLog('banner_save', b.title); return { ok: true, id: b.id };
    }
    if (p === '/api/admin/banners/delete') { st.banners = st.banners.filter(b => b.id !== B.id); addLog('banner_delete', B.id); return { ok: true }; }
    if (p === '/api/admin/user') {
      const s = (q.get('q') || '').replace('@', '').toLowerCase();
      if (s === '1001' || s === ME.username) return { id: ME.id, name: ME.name, username: ME.username, balance: st.balance, waifus: st.owned.size, banned: st.banned.has(1001), streak: st.daily.streak, listings: st.listings.filter(l => l.mine).length };
      if (s === '2000' || s === 'sora') return { id: 2000, name: 'Sora', username: 'sora', balance: 98000, waifus: 80, banned: st.banned.has(2000), streak: 41, listings: 1 };
      bad('User not found.', 'not_found', 404);
    }
    if (p === '/api/admin/user/coins') { if (+B.id === ME.id) st.balance = Math.max(0, st.balance + B.amount); addLog('coins', `${B.id} ${B.amount > 0 ? '+' : ''}${B.amount}`); return { balance: +B.id === ME.id ? st.balance : 98000 + B.amount }; }
    if (p === '/api/admin/user/ban') { B.ban ? st.banned.add(+B.id) : st.banned.delete(+B.id); addLog(B.ban ? 'ban' : 'unban', String(B.id)); return { ok: true, banned: !!B.ban }; }
    if (p === '/api/admin/listings') { const r = page(st.listings, pg); r.items = r.items.map(l => ({ ...mItem(l), seller_id: l.seller.id })); return r; }
    if (p === '/api/admin/listing/cancel') { st.listings = st.listings.filter(l => l.listing_id !== B.listing_id); addLog('listing_cancel', B.listing_id); return { ok: true }; }
    if (p === '/api/admin/codes') return { items: st.codes.map(c => ({ ...c, card: c.waifu_id ? card(c.waifu_id) : null })) };
    if (p === '/api/admin/codes/create') {
      const code = (B.code || 'GEN' + Math.floor(1000 + Math.random() * 8999)).toUpperCase();
      if (st.codes.some(c => c.code === code)) bad('That code already exists.', 'conflict', 409);
      st.codes.unshift({ code, kind: B.kind, amount: B.amount || 0, waifu_id: B.waifu_id, max_uses: B.max_uses || 0, used: 0, expires_at: B.expires_at || 0, created_at: now() });
      addLog('code_create', code); return { ok: true, code };
    }
    if (p === '/api/admin/codes/delete') { st.codes = st.codes.filter(c => c.code !== String(B.code).toUpperCase()); addLog('code_delete', B.code); return { ok: true }; }
    if (p === '/api/admin/mail') return { items: mailView().map(x => ({ ...x, new: false })) };
    if (p === '/api/admin/mail/send') {
      if (!B.title || !B.body) bad('A title and a message are required.');
      st.mail.unshift({ id: 'm' + Date.now(), title: B.title, body: B.body, link: B.link || '', label: B.label || '', image: B.image || '', kind: B.kind || 'news', created_at: now(), expires_at: 0, pinned: !!B.pinned });
      return { id: 'new' };
    }
    if (p === '/api/admin/mail/delete') { st.mail = st.mail.filter(x => x.id !== B.id); return { ok: true }; }
    if (p === '/api/admin/groups') {
      const items = [['Anime Hub 🌸', 912, 640], ['Waifu Lounge', 744, 598], ['Night Owls Chat', 530, 301], ['Chill Zone', 211, 190]].map(([title, spawns, caught], i) => ({ chat_id: -1000 - i, title, spawns, caught, rate: Math.round(caught / spawns * 100) }));
      return { days: +(q.get('days') || 7), total_spawns: items.reduce((a, b) => a + b.spawns, 0), total_caught: items.reduce((a, b) => a + b.caught, 0), items };
    }
    if (p === '/api/admin/suspicious') {
      if (st.suspDone === undefined) st.suspDone = [];
      const all = [
        { id: 5001, name: 'Rahul', username: 'rahul_x', score: 88, balance: 912000, reasons: [{ kind: 'earn', text: 'Very high earnings today', n: 640000, detail: 'wheel 400,000, ads 200,000' }, { kind: 'ads_fast', text: '', n: 9, detail: 'claimed before the ad could finish' }] },
        { id: 5002, name: 'Zed', username: null, score: 52, balance: 1200, reasons: [{ kind: 'redeem_guess', text: '', n: 8, detail: 'wrong codes' }] },
        { id: 5003, name: 'Mia', username: 'mia', score: 31, balance: 40, reasons: [{ kind: 'referrals', text: '', n: 7, detail: '' }] },
      ];
      return { items: all.filter(x => !st.suspDone.includes(x.id)), earn_limit: 300000 };
    }
    if (p === '/api/admin/suspicious/dismiss') { st.suspDone.push(+B.id); return { ok: true }; }
    if (p === '/api/admin/bundles') return { items: st.bundles.map(b => ({ ...bundleView(b), sold: b.sold, items: b.ids })) };
    if (p === '/api/admin/bundles/save') {
      if (!B.title || !B.items.length) bad('A title and at least one waifu are required.');
      const doc = { title: B.title, subtitle: B.subtitle || '', price: B.price, worth: B.worth || 0, limit: B.limit || 0, left: B.limit || null, ends_at: B.ends_at || 0, accent: B.accent || '', ids: B.items, active: !!B.active, bought: false, sold: 0 };
      if (B.id) Object.assign(st.bundles.find(x => x.id === B.id) || {}, doc); else st.bundles.push({ id: 'b' + Date.now(), ...doc });
      return { id: B.id || 'new' };
    }
    if (p === '/api/admin/bundles/delete') { st.bundles = st.bundles.filter(b => b.id !== B.id); return { ok: true }; }
    if (p === '/api/admin/analytics') {
      const n = +(q.get('days') || 14), start = (Math.floor(now() / 86400) - n + 1) * 86400, rnd = (a, b, i) => Math.round(a + (b - a) * (0.5 + 0.5 * Math.sin(i * 1.3 + a)));
      const dau = Array.from({ length: n }, (_, i) => rnd(80, 190, i)), minted = Array.from({ length: n }, (_, i) => rnd(40000, 120000, i)), spent = Array.from({ length: n }, (_, i) => rnd(30000, 100000, i + 3));
      return { days: n, start, dau, new_users: dau.map((v, i) => Math.round(v / 6 + i % 4)), minted, spent,
        breakdown: [{ why: 'daily', in: 420000, out: 0, n: 900 }, { why: 'wheel', in: 210000, out: 0, n: 760 }, { why: 'ads', in: 150000, out: 0, n: 750 }, { why: 'shop', in: 0, out: 380000, n: 210 }, { why: 'market', in: 0, out: 260000, n: 140 }, { why: 'mines', in: 120000, out: 140000, n: 400 }],
        totals: { users: 1284, active_1d: dau[n - 1], active_7d: 612, active_30d: 1010, circulation: 8450200, guilds: 14, guild_members: 160, friendships: 322, referrals: 88, bundle_sales: 41, minted: minted.reduce((a, b) => a + b, 0), spent: spent.reduce((a, b) => a + b, 0) } };
    }
    if (p === '/api/admin/events') return { items: st.events.slice().sort((a, b) => b.ends_at - a.ends_at) };
    if (p === '/api/admin/events/save') {
      if (!B.title) bad('Title is required.');
      if (!(B.ends_at > B.starts_at)) bad('End time must be after the start time.');
      const doc = { title: B.title, subtitle: B.subtitle || '', img: B.img || '', accent: B.accent || '', starts_at: B.starts_at, ends_at: B.ends_at, daily_multiplier: B.daily_multiplier, shop_discount: B.shop_discount, active: !!B.active };
      if (B.id) Object.assign(st.events.find(e => e.id === B.id) || {}, doc); else st.events.push({ id: 'e' + Date.now(), ...doc });
      addLog('event_save', B.title); return { ok: true };
    }
    if (p === '/api/admin/events/delete') { st.events = st.events.filter(e => e.id !== B.id); addLog('event_delete', B.id); return { ok: true }; }
    if (p === '/api/admin/chars') {
      const arr = allCards().slice().reverse().filter(c => !qs || (c.name + c.anime + c.id).toLowerCase().includes(qs));
      const r = page(arr, pg); r.rarities = pg === 1 ? st.rar.map(([n, emoji, name]) => ({ n, emoji, name, text: emoji + ' ' + name })) : null; return r;
    }
    if (p === '/api/admin/chars/save') {
      const rr = st.rar.find(x => x[0] === B.rarity); if (!rr) bad('Pick a valid rarity.');
      const tier = { 1: 'common', 15: 'rare', 2: 'epic', 7: 'legendary', 13: 'legendary', 10: 'mythic' }[rr[0]] || 'common';
      if (B.id) {
        const c = card(B.id); if (!c) bad('Character not found.', 'not_found', 404);
        Object.assign(c, { name: B.name || c.name, anime: B.anime || c.anime, rarity: rr[1] + ' ' + rr[2], tier, img: B.img || c.img });
        addLog('char_edit', B.id); return { item: c };
      }
      if (!B.name || !B.anime || !B.img) bad('Image link (https), name and anime are required.');
      const c = { id: String(200 + st.extra.length), name: B.name, anime: B.anime, rarity: rr[1] + ' ' + rr[2], tier, img: B.img };
      st.extra.push(c); addLog('char_add', c.id); return { item: c, channel: true };
    }
    if (p === '/api/admin/log') return { items: st.log.length ? st.log.slice(0, 50) : [{ ts: now() - 3600, admin_id: ME.id, admin_name: ME.name, action: 'banner_save', detail: 'Diwali Festival' }] };
  }
  bad('Not found', 'not_found', 404);
}
