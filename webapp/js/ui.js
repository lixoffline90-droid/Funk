import { S } from './state.js';
import { DEMO, rawGet } from './api.js';
import { t, has, num } from './i18n.js';

export const tg = window.Telegram && window.Telegram.WebApp || null;
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

/* ---------- escaping / urls ---------- */
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ESC[c]);
export function safeUrl(u) {
  u = String(u || '').trim();
  if (/^https?:\/\//i.test(u)) return u;
  if (/^blob:/i.test(u)) return u;
  if (DEMO && /^data:image\/svg\+xml/i.test(u)) return u;
  return '';
}
export const money = n => '$' + num(n);
export const initial = s => (String(s || '?').trim().charAt(0) || '?').toUpperCase();
export const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : '';

/* ---------- icons (inline svg) ---------- */
const IC = {
  home: '<path d="M3 11l9-8 9 8M5 10v10h14V10"/><path d="M10 20v-6h4v6"/>',
  shop: '<path d="M5 8h14l-1 12H6L5 8z"/><path d="M9 8V6a3 3 0 016 0v2"/>',
  market: '<path d="M3 9l2-5h14l2 5M3 9h18M3 9v1a3 3 0 006 0 3 3 0 006 0 3 3 0 006 0V9"/><path d="M5 13v7h14v-7"/>',
  games: '<rect x="2" y="7" width="20" height="11" rx="5"/><path d="M7 10v5M4.5 12.5h5M15 11h.01M18 14h.01"/>',
  ranks: '<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 01-10 0V4z"/><path d="M7 6H4v1a3 3 0 003 3M17 6h3v1a3 3 0 01-3 3"/>',
  profile: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>',
  admin: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  coin: '<circle cx="12" cy="12" r="9"/><path d="M14.5 9.2c-.5-.8-1.4-1.2-2.5-1.2-1.4 0-2.5.7-2.5 1.8 0 2.7 5.2 1.3 5.2 4 0 1.100-1.100 1.900-2.700 1.900-1.200 0-2.200-.5-2.700-1.400M12 6.500V8M12 16v1.500"/>',
  flame: '<path d="M12 3c1 3 5 5 5 10a5 5 0 01-10 0c0-2 1-3 2-4 .3 1.500 1 2 2 2-1-3 0-6 1-8z"/>',
  gift: '<rect x="3" y="8" width="18" height="5" rx="1"/><path d="M5 13v8h14v-8M12 8v13M12 8S10 3 7.500 4.500 8 8 12 8zm0 0s2-5 4.500-3.500S16 8 12 8z"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  close: '<path d="M6 6l12 12M18 6L6 18"/>',
  chev: '<path d="M9 6l6 6-6 6"/>',
  back: '<path d="M15 6l-6 6 6 6"/>',
  check: '<path d="M5 12l5 5 9-10"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M19 12a7 7 0 00-.1-1.200l2-1.500-2-3.400-2.300.9a7 7 0 00-2-1.200L14 3h-4l-.6 2.600a7 7 0 00-2 1.200l-2.300-.9-2 3.400 2 1.500A7 7 0 005 12a7 7 0 00.1 1.200l-2 1.500 2 3.400 2.300-.9a7 7 0 002 1.200L10 21h4l.6-2.600a7 7 0 002-1.200l2.300.9 2-3.400-2-1.500c.1-.4.1-.8.1-1.200z"/>',
  heart: '<path d="M12 20s-8-5-8-11a4.500 4.500 0 018-2.700A4.500 4.500 0 0120 9c0 6-8 11-8 11z"/>',
  star: '<path d="M12 3l2.700 5.600 6.100.9-4.400 4.300 1 6.100L12 17l-5.400 2.900 1-6.100L3.200 9.500l6.100-.9z"/>',
  trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/>',
  palette: '<path d="M12 3a9 9 0 100 18c1.500 0 2-1 1.500-2s0-2 1.500-2h2a4 4 0 004-4c0-5-4-10-9-10z"/><circle cx="7.500" cy="11" r="1"/><circle cx="10.500" cy="7" r="1"/><circle cx="15" cy="7.500" r="1"/>',
  link: '<path d="M10 14a4 4 0 005.700 0l3-3a4 4 0 00-5.700-5.700l-1 1M14 10a4 4 0 00-5.700 0l-3 3a4 4 0 005.700 5.700l1-1"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.500 8-8 9-4.500-1-8-4-8-9V6z"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 018 0v3"/>',
  tag: '<path d="M3 12V4h8l10 10-8 8L3 12z"/><circle cx="7.500" cy="8.500" r="1.200"/>',
  users: '<circle cx="9" cy="8" r="3.500"/><path d="M2 20c0-3.500 3-5.500 7-5.500s7 2 7 5.500M16 5a3.500 3.500 0 010 7M22 20c0-2.500-1.500-4-4-4.800"/>',
  list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-8M22 20H2"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 9"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
  sparkle: '<path d="M12 3l2 5 5 2-5 2-2 5-2-5-5-2 5-2z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  wheel: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2"/><path d="M12 3v7M12 14v7M3 12h7M14 12h7M5.600 5.600l5 5M13.400 13.400l5 5M18.400 5.600l-5 5M10.600 13.400l-5 5"/>',
  play: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M10 9.500v5l4.500-2.500z"/>',
  copy: '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 012-2h9"/>',
  share: '<circle cx="6" cy="12" r="2.500"/><circle cx="18" cy="6" r="2.500"/><circle cx="18" cy="18" r="2.500"/><path d="M8.300 10.800l7.400-3.600M8.300 13.200l7.400 3.600"/>',
  download: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3.5 7.500l8.500 6 8.500-6"/>',
  alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/>',
  eye: '<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  pin: '<path d="M9 4h6l-1 6 3 3H7l3-3zM12 13v8"/>',
  refresh: '<path d="M20 11a8 8 0 10-2.300 5.700M20 4v7h-7"/>',
};
export function icon(n, sz = 22) {
  return `<svg viewBox="0 0 24 24" width="${sz}" height="${sz}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[n] || ''}</svg>`;
}
export const GEM = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M7 3h10l5 6-10 12L2 9z" opacity=".95"/><path d="M2 9h20M9 3l-2 6 5 12 5-12-2-6" fill="none" stroke="rgba(255,255,255,.55)" stroke-width="1.2" stroke-linejoin="round"/></svg>';
export const BOMB = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="11" cy="14" r="7"/><path d="M16 8l3-3M18 3l1-2M20 6l2-1" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/><circle cx="9" cy="12" r="1.6" fill="rgba(255,255,255,.55)"/></svg>';

/* ---------- haptics / links ---------- */
export function hap(k) {
  if (!tg || !tg.HapticFeedback) return;
  try {
    if (k === 'ok') tg.HapticFeedback.notificationOccurred('success');
    else if (k === 'err') tg.HapticFeedback.notificationOccurred('error');
    else tg.HapticFeedback.impactOccurred(k || 'light');
  } catch (e) { /* ignore */ }
}
export function openLink(u) {
  u = String(u || '');
  if (!/^https?:\/\//i.test(u)) return;
  try {
    if (tg && /^https:\/\/t\.me\//.test(u) && tg.openTelegramLink) tg.openTelegramLink(u);
    else if (tg && tg.openLink) tg.openLink(u);
    else window.open(u, '_blank', 'noopener');
  } catch (e) { /* ignore */ }
}
export const tgLink = name => name ? `https://t.me/${String(name).replace(/^@/, '')}` : '';

/* ---------- toast / errors ---------- */
export function toast(msg, isErr) {
  const box = $('#toasts');
  const el = document.createElement('div');
  el.className = 'toast' + (isErr ? ' err' : '');
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => { el.classList.add('out'); setTimeout(() => el.remove(), 320); }, 2600);
}
export function errMsg(e) {
  const k = 'err.' + (e && e.code);
  if (e && e.code && has(k)) return t(k, e.extra || {});
  return (e && e.message) || t('err.generic');
}
export function fail(e) { hap('err'); toast(errMsg(e), true); }

/* ---------- sheets (stacked) ---------- */
const stack = [];
function syncBack() {
  if (!tg || !tg.BackButton) return;
  try { stack.length ? tg.BackButton.show() : tg.BackButton.hide(); } catch (e) { /* ignore */ }
}
if (tg && tg.BackButton) { try { tg.BackButton.onClick(() => closeSheet()); } catch (e) { /* ignore */ } }
export function openSheet(html, opts = {}) {
  const wrap = document.createElement('div');
  wrap.className = 'sheet-wrap';
  wrap.innerHTML = `<div class="sheet-bg"></div><div class="sheet ${opts.cls || ''}" role="dialog" aria-modal="true"${opts.label ? ` aria-label="${esc(opts.label)}"` : ''}><div class="grab"></div><div class="sheet-body">${html}</div></div>`;
  $('#sheets').appendChild(wrap);
  const body = $('.sheet-body', wrap);
  const handle = { el: body, wrap, onClose: opts.onClose, close: () => closeSheet(handle) };
  wrap.firstChild.addEventListener('click', () => handle.close());
  body.addEventListener('click', e => { if (e.target.closest('[data-close]')) handle.close(); });
  stack.push(handle);
  requestAnimationFrame(() => requestAnimationFrame(() => wrap.classList.add('on')));
  syncBack();
  return handle;
}
export function closeSheet(h) {
  h = h || stack[stack.length - 1];
  if (!h) return;
  const i = stack.indexOf(h);
  if (i < 0) return;
  stack.splice(i, 1);
  h.wrap.classList.remove('on');
  setTimeout(() => h.wrap.remove(), 340);
  syncBack();
  if (h.onClose) { try { h.onClose(); } catch (e) { /* ignore */ } }
}
export const sheetOpen = () => stack.length > 0;
export function closeAllSheets() { while (stack.length) closeSheet(); }

/* ---------- card ---------- */
export function cardHtml(c, o = {}) {
  const img = safeUrl(c.img);
  const tier = ['common', 'rare', 'epic', 'legendary', 'mythic', 'event'].includes(c.tier) ? c.tier : 'common';
  const art = img
    ? `<img${SEEN.has(img) ? ' class="ld"' : ''} src="${esc(img)}" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-fb="${esc(initial(c.name))}">`
    : `<div class="ph">${esc(initial(c.name))}</div>`;
  const left = o.tagL ? `<span class="tag ${o.tagLCls || ''}">${esc(o.tagL)}</span>` : (c.wished ? '<span class="tag heart">♥</span>' : '<span></span>');
  const right = o.tagR ? `<span class="tag ${o.tagRCls || ''}">${esc(o.tagR)}</span>` : '';
  const attrs = o.attrs || '';
  const pr = o.price != null ? `<span class="pr">${o.orig && o.orig > o.price ? `<s>${money(o.orig)}</s> ` : ''}${money(o.price)}</span>` : '';
  return `<div class="card tier-${tier} ${o.cls || ''}" role="button" tabindex="0" aria-label="${esc(c.name)}" ${attrs}>
    <div class="card-in"><div class="card-art">${art}</div><div class="shine"></div>
      <div class="card-top">${left}${right}</div>
      <div class="card-info"><b>${esc(c.name)}</b><small>${esc(c.anime)} · ${esc(c.rarity)}</small>${pr}</div>
    </div></div>`;
}
const SEEN = new Set();                       // images already shown once: no fade-in again (stops the flicker on re-render)
document.addEventListener('load', e => { const im = e.target; if (im && im.tagName === 'IMG') { im.classList.add('ld'); if (im.src) SEEN.add(im.getAttribute('src')); } }, true);
/* Re-render a list without blanking it: dim the old content, keep its height, swap when the data is in. */
export function softBusy(box, on) {
  if (!box) return;
  if (on) { box.style.minHeight = box.offsetHeight + 'px'; box.classList.add('busy'); }
  else { box.classList.remove('busy'); box.style.minHeight = ''; }
}
const AV = new Map();
export async function avatarUrl(uid, name) {
  if (AV.has(uid)) return AV.get(uid);
  let url = null;
  if (DEMO) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff9ac1"/><stop offset="1" stop-color="#6d4bd8"/></linearGradient></defs><rect width="120" height="120" fill="url(#g)"/><circle cx="60" cy="48" r="22" fill="#fff" opacity=".85"/><path d="M18 120c0-28 18-44 42-44s42 16 42 44z" fill="#fff" opacity=".85"/></svg>`;
    url = 'data:image/svg+xml;utf8,' + encodeURIComponent(svg);
  } else {
    const r = await rawGet('/api/avatar?id=' + encodeURIComponent(uid));
    if (r) { try { url = URL.createObjectURL(await r.blob()); } catch (e) { url = null; } }
  }
  AV.set(uid, url);
  return url;
}
// broken image -> initial placeholder (error events don't bubble: use capture)
document.addEventListener('error', e => {
  const im = e.target;
  if (im && im.tagName === 'IMG' && im.dataset.fb !== undefined) {
    const d = document.createElement('div'); d.className = 'ph'; d.textContent = im.dataset.fb; im.replaceWith(d);
  }
}, true);
// keyboard: Enter / Space on role=button
document.addEventListener('keydown', e => {
  if ((e.key === 'Enter' || e.key === ' ') && e.target.matches && e.target.matches('[role=button]')) { e.preventDefault(); e.target.click(); }
});

/* ---------- misc fragments ---------- */
export const skeleton = (n = 4, h = 180) => `<div class="grid2">${('<div class="sk" style="height:' + h + 'px"></div>').repeat(n)}</div>`;
export const emptyHtml = (title, sub) => `<div class="empty"><b>${esc(title)}</b>${sub ? esc(sub) : ''}</div>`;
export const errorHtml = e => `<div class="errbox"><b>${esc(errMsg(e))}</b><button class="pill ghost sm" data-act="retry">${icon('refresh', 16)} ${esc(t('common.retry'))}</button></div>`;
export function pct(a, b) { return b > 0 ? Math.max(0, Math.min(100, Math.round(a / b * 100))) : 0; }
export function fmtClock(sec) {
  sec = Math.max(0, Math.floor(sec));
  const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60), s = sec % 60;
  return [h, m, s].map(x => String(x).padStart(2, '0')).join(':');
}
export function fmtDur(sec) {
  sec = Math.max(0, Math.floor(sec));
  const d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : `${m}m ${sec % 60}s`;
}
export function copyText(s) {
  try { if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(s).then(() => true, () => false); } catch (e) { /* fall through */ }
  const ta = document.createElement('textarea'); ta.value = s; ta.style.cssText = 'position:fixed;opacity:0'; document.body.appendChild(ta); ta.select();
  let ok = false; try { ok = document.execCommand('copy'); } catch (e) { /* ignore */ } ta.remove(); return Promise.resolve(ok);
}
export function lockBtn(btn, fn) {
  if (btn.disabled) return Promise.resolve();
  btn.disabled = true;
  return Promise.resolve().then(fn).finally(() => { btn.disabled = false; });
}

/* ---------- confetti ---------- */
export function confetti(n = 90) {
  if (S.settings.fx === 'lite' || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const cv = $('#fxc'), ctx = cv.getContext('2d');
  cv.width = innerWidth; cv.height = innerHeight;
  const cols = ['#ffc83d', '#ff4fa3', '#5eead4', '#6ea8ff', '#b25bff', '#ff7a3d'];
  const ps = Array.from({ length: n }, () => ({
    x: innerWidth / 2 + (Math.random() - .5) * 80, y: innerHeight * .55,
    vx: (Math.random() - .5) * 11, vy: -Math.random() * 13 - 4, r: Math.random() * 6 + 3,
    c: cols[Math.floor(Math.random() * cols.length)], a: Math.random() * 6, va: (Math.random() - .5) * .4,
  }));
  let f = 0;
  (function step() {
    ctx.clearRect(0, 0, cv.width, cv.height);
    ps.forEach(p => {
      p.x += p.vx; p.y += p.vy; p.vy += .42; p.vx *= .99; p.a += p.va;
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.a); ctx.fillStyle = p.c;
      ctx.globalAlpha = Math.max(0, 1 - f / 90); ctx.fillRect(-p.r, -p.r / 2, p.r * 2, p.r); ctx.restore();
    });
    if (++f < 90) requestAnimationFrame(step); else ctx.clearRect(0, 0, cv.width, cv.height);
  })();
}

/* ---------- confirm dialog ---------- */
export function confirmSheet({ title, text, yes, danger } = {}) {
  return new Promise(resolve => {
    let done = false;
    const h = openSheet(`<h3>${esc(title || '')}</h3><p class="mute" style="margin:8px 0 18px">${esc(text || '')}</p>
      <div class="grid2"><button class="pill ghost" data-close>${esc(t('common.cancel'))}</button><button class="pill ${danger ? 'danger' : ''}" data-yes>${esc(yes || t('common.ok'))}</button></div>`,
      { onClose: () => { if (!done) resolve(false); } });
    h.el.querySelector('[data-yes]').onclick = () => { done = true; resolve(true); h.close(); };
  });
}
