// Admin area (owner / sudo only; the server enforces it too).
import { api } from '../api.js';
import { S } from '../state.js';
import { t, num, ago } from '../i18n.js';
import { esc, icon, cardHtml, skeleton, errorHtml, emptyHtml, openSheet, toast, fail, hap, confirmSheet, safeUrl, money } from '../ui.js';
import { slideHtml } from './home.js';
import { eventsView, charsView, bundlesView, analyticsView, bindExt } from './admin_ext.js';
import { commandsView } from './admin_cmds.js';
import { mailAdminView, watchView, bindWatch } from './admin_watch.js';

const SUBS = ['stats', 'commands', 'analytics', 'watch', 'mail', 'shop', 'bundles', 'banners', 'events', 'chars', 'codes', 'users', 'listings', 'log'];
const SUB_IC = { commands: 'list', watch: 'alert', mail: 'mail', stats: 'chart', shop: 'shop', banners: 'image', events: 'sparkle', chars: 'plus', analytics: 'chart', bundles: 'gift', codes: 'gift', users: 'users', listings: 'tag', log: 'list' };
let sub = 'stats', root = null;
const body = () => root.querySelector('#ad-body');
const retryable = (fn, e) => { body().innerHTML = errorHtml(e); body().querySelector('[data-act=retry]').onclick = fn; };
const thumb = c => `<span class="thumb">${safeUrl(c.img) ? `<img src="${esc(safeUrl(c.img))}" alt="" referrerpolicy="no-referrer" data-fb="${esc((c.name || '?')[0])}">` : esc((c.name || '?')[0])}</span>`;

/* ---------- stats ---------- */
async function stats() {
  body().innerHTML = skeleton(8, 80);
  try {
    const s = await api('/api/admin/stats');
    const keys = ['users', 'groups', 'characters', 'banned_users', 'banned_groups', 'coins_total', 'listings_active', 'sales_total', 'sales_volume', 'claims_today', 'shop_items', 'banners'];
    body().innerHTML = `<div class="grid2 stat-grid">${keys.map(k => `<div class="stat"><small>${esc(t('admin.s.' + k))}</small><b>${num(s[k])}</b></div>`).join('')}</div>`;
  } catch (e) { retryable(stats, e); }
}
/* ---------- shop manager ---------- */
let shopPage = 1;
async function shop() {
  body().innerHTML = `<div class="search">${icon('search')}<input class="input" id="cq" type="search" maxlength="40" placeholder="${esc(t('admin.catalogSearch'))}" aria-label="${esc(t('admin.catalogSearch'))}"></div><div id="cat"></div>
    <div class="sec"><h2>${esc(t('admin.inShop'))}</h2></div><div id="cur"></div>`;
  let timer;
  body().querySelector('#cq').oninput = e => { clearTimeout(timer); timer = setTimeout(() => catalog(e.target.value.trim()), 350); };
  shopPage = 1; curShop(true);
}
async function catalog(q) {
  const box = body().querySelector('#cat');
  if (q.length < 2) { box.innerHTML = ''; return; }
  try {
    const r = await api('/api/admin/catalog?q=' + encodeURIComponent(q));
    box.innerHTML = r.items.length ? r.items.map(c => `<div class="row">${thumb(c)}<span class="who ell">${esc(c.name)}<span class="sub">${esc(c.anime)} · ${esc(c.rarity)} · #${esc(c.id)}</span></span>
      ${c.in_shop ? `<button class="pill ghost sm" data-rm="${esc(c.id)}">${esc(t('admin.remove'))}</button>` : `<button class="pill sm" data-add="${esc(c.id)}" data-name="${esc(c.name)}">${esc(t('admin.add'))}</button>`}</div>`).join('') : emptyHtml(t('admin.none'));
  } catch (e) { box.innerHTML = errorHtml(e); }
}
async function curShop(reset) {
  const box = body().querySelector('#cur'); if (!box) return;
  try {
    const r = await api('/api/shop?page=' + shopPage);
    const html = r.items.map(c => `<div class="row">${thumb(c)}<span class="who ell">${esc(c.name)}<span class="sub">${esc(c.rarity)} · ${money(c.price)}</span></span><button class="pill ghost sm" data-rm="${esc(c.id)}">${esc(t('admin.remove'))}</button></div>`).join('');
    if (reset) box.innerHTML = html || emptyHtml(t('admin.none')); else box.insertAdjacentHTML('beforeend', html);
    box.querySelector('[data-morecur]')?.remove();
    if (shopPage < r.pages) box.insertAdjacentHTML('beforeend', `<button class="pill ghost more" data-morecur>${esc(t('common.more'))}</button>`);
  } catch (e) { box.innerHTML = errorHtml(e); }
}
function addToShop(id, name) {
  const h = openSheet(`<h3>${esc(name)}</h3><div class="field"><label for="pp">${esc(t('admin.price'))}</label><input id="pp" class="input" inputmode="numeric" placeholder="1000"></div><button class="pill big" data-ok disabled>${esc(t('admin.add'))}</button>`);
  const inp = h.el.querySelector('#pp'), ok = h.el.querySelector('[data-ok]');
  inp.oninput = () => { inp.value = inp.value.replace(/\D/g, ''); ok.disabled = !inp.value; };
  ok.onclick = async () => {
    ok.disabled = true;
    try { await api('/api/admin/shop/add', { id, price: parseInt(inp.value, 10) }); toast(t('admin.done')); h.close(); shop(); } catch (e) { ok.disabled = false; fail(e); }
  };
  setTimeout(() => inp.focus(), 350);
}
/* ---------- banners ---------- */
let banners = [];
async function bannersView() {
  body().innerHTML = skeleton(3, 90);
  try {
    banners = (await api('/api/admin/banners')).items;
    body().innerHTML = `<button class="pill big" data-newb>${icon('plus', 18)} ${esc(t('admin.newBanner'))}</button><div style="margin-top:14px">${banners.length ? banners.map((b, i) => `<div class="row"><span class="who ell">${esc(b.title)}<span class="sub">${b.active ? '● ' + esc(t('admin.active')) : '○ ' + esc(t('admin.inactive'))} · #${num(b.order)}${b.expires_at ? ' · ' + esc(new Date(b.expires_at * 1000).toISOString().slice(0, 10)) : ''}</span></span>
      <button class="icon-btn" data-editb="${i}" aria-label="${esc(t('common.edit'))}">${icon('edit')}</button><button class="icon-btn" data-delb="${i}" aria-label="${esc(t('admin.remove'))}">${icon('trash')}</button></div>`).join('') : emptyHtml(t('admin.none'))}</div>`;
  } catch (e) { retryable(bannersView, e); }
}
function bannerForm(b) {
  b = b || { title: '', subtitle: '', img: '', link: '', cta: '', accent: '#3f6a5b', active: true, order: banners.length + 1, expires_at: 0 };
  const exp = b.expires_at ? new Date(b.expires_at * 1000).toISOString().slice(0, 10) : '';
  const h = openSheet(`<h3>${esc(b.id ? t('admin.editBanner') : t('admin.newBanner'))}</h3>
    <div class="car pv"><div class="car-track" id="bpv"></div></div>
    <div class="field"><label>${esc(t('admin.f.title'))}</label><input class="input" data-f="title" maxlength="60" value="${esc(b.title)}"></div>
    <div class="field"><label>${esc(t('admin.f.subtitle'))}</label><input class="input" data-f="subtitle" maxlength="120" value="${esc(b.subtitle)}"></div>
    <div class="field"><label>${esc(t('admin.f.img'))}</label><input class="input" data-f="img" inputmode="url" placeholder="https://…" value="${esc(b.img)}"></div>
    <div class="field"><label>${esc(t('admin.f.link'))}</label><input class="input" data-f="link" placeholder="tab:market / https://…" value="${esc(b.link)}"></div>
    <div class="grid2"><div class="field"><label>${esc(t('admin.f.cta'))}</label><input class="input" data-f="cta" maxlength="24" value="${esc(b.cta)}"></div>
    <div class="field"><label>${esc(t('admin.f.accent'))}</label><input class="input" type="color" data-f="accent" value="${/^#[0-9a-f]{6}$/i.test(b.accent) ? esc(b.accent) : '#3f6a5b'}" style="padding:4px;height:48px"></div></div>
    <div class="grid2"><div class="field"><label>${esc(t('admin.f.order'))}</label><input class="input" data-f="order" inputmode="numeric" value="${esc(b.order)}"></div>
    <div class="field"><label>${esc(t('admin.f.expires'))}</label><input class="input" type="date" data-f="expires" value="${exp}"></div></div>
    <div class="row"><span class="who">${esc(t('admin.f.active'))}</span><button type="button" class="sw" role="switch" aria-checked="${b.active ? 'true' : 'false'}" data-sw aria-label="${esc(t('admin.f.active'))}"></button></div>
    <button class="pill big" data-save style="margin-top:12px">${esc(t('common.save'))}</button>`, { cls: 'full' });
  const val = () => {
    const g = k => h.el.querySelector(`[data-f=${k}]`).value.trim();
    return { id: b.id, title: g('title'), subtitle: g('subtitle'), img: g('img'), link: g('link'), cta: g('cta'), accent: g('accent'),
      order: parseInt(g('order'), 10) || 0, expires_at: g('expires') ? Math.floor(Date.parse(g('expires') + 'T23:59:59Z') / 1000) : 0,
      active: h.el.querySelector('[data-sw]').getAttribute('aria-checked') === 'true' };
  };
  const pv = () => { h.el.querySelector('#bpv').innerHTML = slideHtml({ ...val(), title: val().title || t('admin.f.title') }); };
  pv();
  h.el.addEventListener('input', pv);
  h.el.addEventListener('click', async e => {
    const sw = e.target.closest('[data-sw]');
    if (sw) { sw.setAttribute('aria-checked', String(sw.getAttribute('aria-checked') !== 'true')); return; }
    if (!e.target.closest('[data-save]')) return;
    const v = val();
    if (!v.title) return fail({ message: t('admin.titleReq') });
    try { await api('/api/admin/banners/save', v); toast(t('admin.done')); h.close(); bannersView(); } catch (er) { fail(er); }
  });
}
/* ---------- users ---------- */
function userView() {
  body().innerHTML = `<div class="search">${icon('search')}<input class="input" id="uq" maxlength="40" placeholder="${esc(t('admin.userSearch'))}" aria-label="${esc(t('admin.userSearch'))}" autocapitalize="off" autocomplete="off"></div><div id="ures"></div>`;
  const inp = body().querySelector('#uq');
  inp.onkeydown = e => { if (e.key === 'Enter') lookup(inp.value.trim()); };
  inp.onchange = () => lookup(inp.value.trim());
}
async function lookup(q) {
  const box = body().querySelector('#ures'); if (!q) return;
  box.innerHTML = skeleton(1, 160);
  try {
    const u = await api('/api/admin/user?q=' + encodeURIComponent(q));
    box.innerHTML = `<div class="ucard"><div class="u-h"><span class="avatar sm">${esc((u.name || '?')[0])}</span><div style="min-width:0"><b class="ell" style="display:block" data-tg="${esc(u.id)}" role="button" tabindex="0">${esc(u.name)} ›</b><small class="mute">${u.username ? '@' + esc(u.username) + ' · ' : ''}ID ${esc(u.id)}</small></div>${u.banned ? `<span class="chip bad">${esc(t('admin.banned'))}</span>` : ''}</div>
      <div class="kv"><span>${esc(t('common.balance'))}</span><b data-ubal>${num(u.balance)}</b></div><div class="kv"><span>${esc(t('home.waifus'))}</span><b>${num(u.waifus)}</b></div>
      <div class="kv"><span>${esc(t('profile.streak'))}</span><b>${num(u.streak)}</b></div><div class="kv"><span>${esc(t('admin.s.listings_active'))}</span><b>${num(u.listings)}</b></div>
      <div class="field"><label>${esc(t('admin.amount'))}</label><input class="input" id="amt" inputmode="numeric" placeholder="500"></div>
      <div class="grid2"><button class="pill sm" data-coins="1">+ ${esc(t('admin.give'))}</button><button class="pill ghost sm" data-coins="-1">− ${esc(t('admin.take'))}</button></div>
      <button class="pill ${u.banned ? '' : 'danger'} big" data-ban="${u.banned ? 0 : 1}" style="margin-top:12px">${esc(u.banned ? t('admin.unban') : t('admin.ban'))}</button></div>`;
    box.querySelector('#amt').oninput = e => { e.target.value = e.target.value.replace(/\D/g, '').slice(0, 9); };
    box.onclick = async e => {
      const c = e.target.closest('[data-coins]');
      if (c) {
        const n = parseInt(box.querySelector('#amt').value, 10);
        if (!n) return fail({ message: t('admin.amountReq') });
        try { const r = await api('/api/admin/user/coins', { id: u.id, amount: n * Number(c.dataset.coins) }); u.balance = r.balance; box.querySelector('[data-ubal]').textContent = num(r.balance); hap('ok'); toast(t('admin.done')); } catch (er) { fail(er); }
        return;
      }
      const b = e.target.closest('[data-ban]');
      if (b) {
        const ban = b.dataset.ban === '1';
        if (!await confirmSheet({ title: ban ? t('admin.ban') : t('admin.unban'), text: u.name + ' · ' + u.id, yes: ban ? t('admin.ban') : t('admin.unban'), danger: ban })) return;
        try { await api('/api/admin/user/ban', { id: u.id, ban }); toast(t('admin.done')); lookup(q); } catch (er) { fail(er); }
      }
    };
  } catch (e) { box.innerHTML = errorHtml(e); box.querySelector('[data-act=retry]').onclick = () => lookup(q); }
}
/* ---------- listings ---------- */
let lPage = 1;
async function listings(reset = true) {
  if (reset) { lPage = 1; body().innerHTML = '<div id="lst"></div>'; body().querySelector('#lst').innerHTML = skeleton(3, 70); }
  const box = body().querySelector('#lst');
  try {
    const r = await api('/api/admin/listings?page=' + lPage);
    const html = r.items.map(m => `<div class="row">${thumb(m.card)}<span class="who ell">${esc(m.card.name)}<span class="sub">${money(m.price)} · <span data-tg="${esc(m.seller_id)}" role="button" tabindex="0">${esc(m.seller.name)} (${esc(m.seller_id)}) ›</span></span></span><button class="pill ghost sm" data-lc="${esc(m.listing_id)}">${esc(t('admin.cancel'))}</button></div>`).join('');
    if (reset) box.innerHTML = html || emptyHtml(t('admin.none')); else box.insertAdjacentHTML('beforeend', html);
    box.querySelector('[data-morel]')?.remove();
    if (lPage < r.pages) box.insertAdjacentHTML('beforeend', `<button class="pill ghost more" data-morel>${esc(t('common.more'))}</button>`);
  } catch (e) { retryable(() => listings(true), e); }
}
/* ---------- log ---------- */
async function log() {
  body().innerHTML = skeleton(4, 60);
  try {
    const r = await api('/api/admin/log');
    body().innerHTML = r.items.length ? r.items.map(x => `<div class="row"><span class="who">${esc(x.action)}<span class="sub">${esc(x.detail)}</span></span><span class="v mute" style="font-size:12px;text-align:right">${esc(x.admin_name)}<br>${esc(ago(x.ts))}</span></div>`).join('') : emptyHtml(t('admin.none'));
  } catch (e) { retryable(log, e); }
}
/* ---------- redeem codes ---------- */
let codes = [];
const codeInfo = c => (c.kind === 'coins' ? '+' + num(c.amount) + ' Edollers' : (c.card ? c.card.name : '?'))
  + ' · ' + t('admin.used', { a: num(c.used), b: c.max_uses ? num(c.max_uses) : '∞' })
  + (c.expires_at ? ' · ' + new Date(c.expires_at * 1000).toISOString().slice(0, 10) : '');
async function codesView() {
  body().innerHTML = skeleton(4, 70);
  try { codes = (await api('/api/admin/codes')).items; } catch (e) { return retryable(codesView, e); }
  body().innerHTML = `<button class="pill big" data-newcode>${icon('plus', 18)} ${esc(t('admin.newCode'))}</button><div style="margin-top:14px">${codes.length ? codes.map((c, i) => `<div class="row"><span class="who ell"><b style="font-family:var(--font-head);letter-spacing:.08em">${esc(c.code)}</b><span class="sub">${esc(codeInfo(c))}</span></span><button class="icon-btn" data-copycode="${i}" aria-label="${esc(t('admin.copy'))}">${icon('link', 18)}</button><button class="icon-btn" data-delcode="${i}" aria-label="${esc(t('admin.remove'))}">${icon('trash', 18)}</button></div>`).join('') : emptyHtml(t('admin.none'))}</div>`;
}
function codeForm() {
  let kind = 'coins', waifu = null;
  const h = openSheet(`<h3>${esc(t('admin.newCode'))}</h3>
    <div class="seg"><button data-k="coins" aria-pressed="true">${esc(t('admin.kind.coins'))}</button><button data-k="waifu" aria-pressed="false">${esc(t('admin.kind.waifu'))}</button></div>
    <div class="field" data-for="coins"><label>${esc(t('admin.f.amount'))}</label><input class="input" data-f="amount" type="number" min="1" inputmode="numeric" value="1000"></div>
    <div class="field" data-for="waifu" hidden><label>${esc(t('admin.f.pickWaifu'))}</label><input class="input" data-f="q" type="search" maxlength="40" placeholder="${esc(t('admin.catalogSearch'))}"><div id="cf-res" style="margin-top:8px"></div><div id="cf-sel" class="mute" style="margin-top:6px;font-weight:700"></div></div>
    <div class="field"><label>${esc(t('admin.f.maxUses'))}</label><input class="input" data-f="max" type="number" min="0" inputmode="numeric" value="1"><small class="mute">${esc(t('admin.f.maxUsesHint'))}</small></div>
    <div class="field"><label>${esc(t('admin.f.expires'))}</label><input class="input" data-f="exp" type="date"></div>
    <div class="field"><label>${esc(t('admin.f.customCode'))}</label><input class="input" data-f="code" maxlength="20" autocapitalize="characters" placeholder="AUTO"></div>
    <button class="pill big" data-save style="margin-top:12px">${esc(t('common.save'))}</button>`, { cls: 'full' });
  const el = h.el, f = n => el.querySelector(`[data-f=${n}]`);
  const sync = () => { el.querySelectorAll('[data-k]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.k === kind))); el.querySelectorAll('[data-for]').forEach(d => { d.hidden = d.dataset.for !== kind; }); };
  let timer;
  f('q').oninput = e => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = e.target.value.trim(), box = el.querySelector('#cf-res');
      if (q.length < 2) { box.innerHTML = ''; return; }
      try { const r = await api('/api/admin/catalog?q=' + encodeURIComponent(q)); box.innerHTML = r.items.map(c => `<div class="row" data-pick='${esc(JSON.stringify({ id: c.id, name: c.name }))}' role="button" tabindex="0">${thumb(c)}<span class="who ell">${esc(c.name)}<span class="sub">${esc(c.anime)} · #${esc(c.id)}</span></span></div>`).join(''); } catch (er) { fail(er); }
    }, 350);
  };
  el.addEventListener('click', async e => {
    const k = e.target.closest('[data-k]'); if (k) { kind = k.dataset.k; return sync(); }
    const p = e.target.closest('[data-pick]');
    if (p) { waifu = JSON.parse(p.dataset.pick); el.querySelector('#cf-sel').textContent = '✓ ' + waifu.name + ' #' + waifu.id; el.querySelector('#cf-res').innerHTML = ''; return; }
    if (!e.target.closest('[data-save]')) return;
    const exp = f('exp').value ? Math.floor(new Date(f('exp').value + 'T23:59:59').getTime() / 1000) : 0;
    const bodyd = { kind, max_uses: Math.max(0, Math.floor(+f('max').value || 0)), expires_at: exp, code: f('code').value.trim() };
    if (kind === 'coins') bodyd.amount = Math.floor(+f('amount').value); else { if (!waifu) return fail({ message: t('admin.f.pickWaifu') }); bodyd.waifu_id = waifu.id; }
    try {
      const r = await api('/api/admin/codes/create', bodyd);
      try { await navigator.clipboard.writeText(r.code); } catch (er) { /* clipboard may be blocked */ }
      hap('ok'); toast(t('admin.codeCreated', { code: r.code })); h.close(); codesView();
    } catch (er) { fail(er); }
  });
}
const VIEWS = { commands: () => commandsView(body()), watch: () => watchView(body()), mail: () => mailAdminView(body()), stats, shop, banners: bannersView, events: () => eventsView(body()), analytics: () => analyticsView(body()), bundles: () => bundlesView(body()), chars: () => charsView(body()), codes: codesView, users: userView, listings: () => listings(true), log };
function show(k) {
  sub = k;
  root.querySelectorAll('[data-sub]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.sub === k)));
  VIEWS[k]();
}
export function mount(el) {
  root = el;
  root.innerHTML = `<h1>${esc(t('nav.admin'))}</h1><p class="mute" style="margin:4px 0 8px">${esc(t('admin.sub'))}</p>
    <div class="chips">${SUBS.map(k => `<button class="chip" data-sub="${k}" aria-pressed="${k === sub}">${icon(SUB_IC[k], 14)} ${esc(t('admin.' + k))}</button>`).join('')}</div><div id="ad-body"></div>`;
  root.onclick = async e => {
    const T = s => e.target.closest(s);
    const s = T('[data-sub]'); if (s) return show(s.dataset.sub);
    const add = T('[data-add]'); if (add) return addToShop(add.dataset.add, add.dataset.name);
    const rm = T('[data-rm]');
    if (rm) {
      if (!await confirmSheet({ title: t('admin.remove'), text: t('admin.confirmRm'), yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/shop/remove', { id: rm.dataset.rm }); toast(t('admin.done')); shop(); } catch (er) { fail(er); } return;
    }
    if (T('[data-morecur]')) { shopPage++; return curShop(false); }
    if (T('[data-morel]')) { lPage++; return listings(false); }
    if (T('[data-newcode]')) return codeForm();
    const cc = T('[data-copycode]');
    if (cc) { try { await navigator.clipboard.writeText(codes[+cc.dataset.copycode].code); toast(t('admin.copied')); } catch (er) { toast(codes[+cc.dataset.copycode].code); } return; }
    const dc = T('[data-delcode]');
    if (dc) {
      const c = codes[+dc.dataset.delcode];
      if (!await confirmSheet({ title: t('admin.remove'), text: c.code, yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/codes/delete', { code: c.code }); toast(t('admin.done')); codesView(); } catch (er) { fail(er); } return;
    }
    if (T('[data-newb]')) return bannerForm(null);
    const eb = T('[data-editb]'); if (eb) return bannerForm(banners[+eb.dataset.editb]);
    const db = T('[data-delb]');
    if (db) {
      const b = banners[+db.dataset.delb];
      if (!await confirmSheet({ title: t('admin.remove'), text: b.title, yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/banners/delete', { id: b.id }); toast(t('admin.done')); bannersView(); } catch (er) { fail(er); } return;
    }
    const lc = T('[data-lc]');
    if (lc) {
      if (!await confirmSheet({ title: t('admin.cancel'), text: lc.dataset.lc, yes: t('admin.cancel'), danger: true })) return;
      try { await api('/api/admin/listing/cancel', { listing_id: lc.dataset.lc }); toast(t('admin.done')); listings(true); } catch (er) { fail(er); }
    }
  };
  bindExt(root.querySelector('#ad-body'));
  bindWatch(root.querySelector('#ad-body'));
  show(sub);
}
