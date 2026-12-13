import { S, loadLocal, saveLocal, setBalance } from './state.js';
import { api, DEMO, INIT, ensureSession } from './api.js';
import { loadLang, pickLang, t, missing, num } from './i18n.js';
import { applyAll, applyFullscreen, watchTelegram } from './themes.js';
import { $, esc, icon, tg, hap, errMsg } from './ui.js';

const TABS = [
  { id: 'home', ic: 'home' }, { id: 'shop', ic: 'shop' }, { id: 'market', ic: 'market' },
  { id: 'games', ic: 'games' }, { id: 'ranks', ic: 'ranks' }, { id: 'profile', ic: 'profile' },
  { id: 'admin', ic: 'admin', admin: true },
];
const loaders = {
  home: () => import('./views/home.js'), shop: () => import('./views/shop.js'),
  market: () => import('./views/market.js'), games: () => import('./views/games.js'),
  ranks: () => import('./views/ranks.js'), profile: () => import('./views/profile.js'),
  admin: () => import('./views/admin.js'),
};
window.__wc = { missing, S }; // used by the dev/test scripts

function renderTop() {
  $('#topbar').innerHTML = `<div class="brand"><span class="brand-mark">${icon('sparkle', 18)}</span><b>${esc(t('app.name'))}</b></div>
    <div class="bal" title="${esc(t('common.balance'))}">${icon('coin', 16)}<span data-bal>${num(S.me.balance)}</span></div>`;
}
function renderNav() {
  const tabs = TABS.filter(x => !x.admin || S.me.admin);
  $('#nav').innerHTML = tabs.map(x => `<button type="button" data-tab="${x.id}" aria-selected="${S.tab === x.id}" aria-label="${esc(t('nav.' + x.id))}">${icon(x.ic, 22)}<span>${esc(t('nav.' + x.id))}</span>${x.id === 'profile' && S.me.badges && S.me.badges.claimable ? '<i class="dot"></i>' : ''}</button>`).join('');
}
function section(id) {
  let s = document.getElementById('view-' + id);
  if (!s) { s = document.createElement('section'); s.id = 'view-' + id; s.className = 'view'; s.hidden = true; $('#views').appendChild(s); }
  return s;
}
let mountSeq = 0;
export async function go(tab, opts = {}) {
  if (tab === 'admin' && !S.me.admin) tab = 'home';
  if (!loaders[tab]) tab = 'home';
  const seq = ++mountSeq;
  S.tab = tab;
  document.querySelectorAll('#nav button').forEach(b => b.setAttribute('aria-selected', String(b.dataset.tab === tab)));
  document.querySelectorAll('#views > section').forEach(s => { s.hidden = s.id !== 'view-' + tab; });
  const root = section(tab);
  root.hidden = false;
  if (!opts.keepScroll) window.scrollTo(0, 0);
  try {
    const mod = await loaders[tab]();
    if (seq !== mountSeq) return;
    await mod.mount(root, opts);
  } catch (e) {
    console.error(e);
    root.innerHTML = `<div class="errbox"><b>${esc(errMsg(e))}</b><button class="pill ghost sm" data-go="${tab}">${esc(t('common.retry'))}</button></div>`;
  }
}
export async function refreshMe() {
  try { S.me = Object.assign(S.me || {}, await api('/api/me')); renderTop(); renderNav(); } catch (e) { /* keep old */ }
}

document.addEventListener('click', e => {
  const n = e.target.closest('#nav [data-tab]');
  if (n) { hap('light'); go(n.dataset.tab); return; }
  const g = e.target.closest('[data-go]');
  if (g) { go(g.dataset.go); }
});
document.addEventListener('wc:go', e => go(e.detail.tab, e.detail));
document.addEventListener('wc:rerender', () => { renderTop(); renderNav(); go(S.tab, { keepScroll: true }); });
document.addEventListener('wc:refresh-me', () => refreshMe());
document.addEventListener('wc:me', () => { renderTop(); renderNav(); });

function fatal(e) {
  $('#boot').classList.remove('out');
  $('#boot').innerHTML = `<div class="errbox"><b>${esc(e && e.code === 'unauthorized' ? t('err.reopen') : errMsg(e))}</b><button class="pill" id="retryBoot">${esc(t('common.retry'))}</button></div>`;
  $('#retryBoot').onclick = () => location.reload();
}

async function boot() {
  S.demo = DEMO;
  if (tg) { try { tg.ready(); tg.expand(); if (tg.disableVerticalSwipes) tg.disableVerticalSwipes(); } catch (e) { /* ignore */ } }
  await ensureSession();
  watchTelegram();
  const local = loadLocal();
  Object.assign(S.settings, local);
  const params = new URLSearchParams(location.search);
  const forced = pickLang(params.get('lang'));
  const tgl = tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.language_code;
  await loadLang(forced || pickLang(local.lang) || pickLang(tgl) || pickLang(navigator.language) || 'en');
  applyAll();
  try { S.me = await api('/api/me'); } catch (e) { fatal(e); return; }
  const srv = S.me.settings || {};
  if (srv.theme) S.settings.theme = srv.theme;
  if (srv.fx) S.settings.fx = srv.fx;
  if (typeof srv.fullscreen === 'boolean') S.settings.fullscreen = srv.fullscreen;
  S.settings.favourites = srv.favourites || [];
  S.settings.pinned_badges = srv.pinned_badges || [];
  const want = forced || pickLang(srv.lang) || pickLang(tgl) || 'en';
  S.settings.lang = await loadLang(want);
  applyAll(); saveLocal();
  if (S.settings.fullscreen) applyFullscreen(true);
  if (tg && tg.onEvent) { try { tg.onEvent('themeChanged', () => applyAll()); } catch (e) { /* ignore */ } }
  renderTop(); renderNav();
  $('#app').hidden = false;
  await go(params.get('tab') || 'home');
  $('#boot').classList.add('out');
  setTimeout(() => $('#boot').remove(), 500);
}
boot().catch(e => { console.error(e); fatal(e); });
export { setBalance, TABS, INIT };
