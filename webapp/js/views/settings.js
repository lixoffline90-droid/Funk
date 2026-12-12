// Settings live inside a bottom sheet that opens from the profile header (there is no Settings tab).
import { api } from '../api.js';
import { S, saveLocal } from '../state.js';
import { t, LANGS, loadLang } from '../i18n.js';
import { THEMES, applyTheme, applyFx } from '../themes.js';
import { esc, icon, openSheet, toast, fail, hap, cardHtml, openLink, tgLink, safeUrl } from '../ui.js';
import { openPicker } from './picker.js';
import { badgeHtml, badgeName } from './badges.js';

const rerender = () => document.dispatchEvent(new CustomEvent('wc:rerender'));

export async function saveSettings(patch) {
  const r = await api('/api/settings', patch);
  Object.assign(S.settings, r.settings || {});
  S.me.settings = r.settings || S.me.settings;
  if (r.favourites) S.me.favourites = r.favourites;
  if (r.pinned) S.me.pinned = r.pinned;
  saveLocal();
  return r;
}
export function manageFavourites(done) {
  openPicker({
    title: t('settings.favourites'), multi: true, max: 3, selected: S.me.favourites || [],
    onDone: async list => {
      try { await saveSettings({ favourites: list.map(c => c.id) }); hap('ok'); toast(t('settings.saved')); if (done) done(); } catch (e) { fail(e); }
    },
  });
}
async function managePinned(done) {
  let data;
  try { data = await api('/api/badges'); } catch (e) { return fail(e); }
  const owned = data.badges.filter(b => b.unlocked);
  const sel = new Set(S.settings.pinned_badges || []);
  const h = openSheet(`<h3>${esc(t('settings.pinned'))}</h3><p class="mute" style="margin:6px 0 14px">${esc(t('settings.pinnedSub'))}</p>
    ${owned.length ? `<div class="pin-grid">${owned.map(b => badgeHtml(b)).join('')}</div>` : `<div class="empty"><b>${esc(t('settings.noBadges'))}</b></div>`}
    <button class="pill big" data-ok style="margin-top:16px">${esc(t('common.save'))}</button>`);
  const mark = () => h.el.querySelectorAll('[data-badge]').forEach(b => b.classList.toggle('picked', sel.has(b.dataset.badge)));
  mark();
  h.el.addEventListener('click', async e => {
    const b = e.target.closest('[data-badge]');
    if (b) { const id = b.dataset.badge; if (sel.has(id)) sel.delete(id); else if (sel.size < 3) sel.add(id); else fail({ message: t('picker.max', { n: 3 }) }); mark(); return; }
    if (e.target.closest('[data-ok]')) {
      try { await saveSettings({ pinned_badges: [...sel] }); h.close(); toast(t('settings.saved')); if (done) done(); } catch (er) { fail(er); }
    }
  });
}
function themeTile(th) {
  const [bg, sf, ac, a2] = th.sw;
  return `<button type="button" class="thm" data-theme-id="${th.id}" aria-pressed="${S.settings.theme === th.id}" style="--tb:${bg};--ts:${sf};--ta:${ac};--tc:${a2}">
    <span class="thm-pv"><i></i><i></i><b style="font-family:'${th.font}',sans-serif">Aa</b></span><span class="thm-n">${esc(t('theme.' + th.id))}</span></button>`;
}
function body() {
  const fav = S.me.favourites || [];
  const links = [];
  if (S.me.support) links.push(['support', tgLink(S.me.support)]);
  if (S.me.updates) links.push(['updates', tgLink(S.me.updates)]);
  const priv = safeUrl(S.me.privacy_url);
  return `<div class="set-h"><h3>${esc(t('settings.title'))}</h3><button class="icon-btn" data-close aria-label="${esc(t('common.close'))}">${icon('close')}</button></div>
  <div class="lbl">${esc(t('settings.appearance'))}</div>
  <div class="thm-grid">${THEMES.map(themeTile).join('')}</div>
  <div class="lbl">${esc(t('settings.fx'))}</div>
  <div class="seg"><button data-fxv="full" aria-pressed="${S.settings.fx !== 'lite'}">${esc(t('settings.fxFull'))}</button><button data-fxv="lite" aria-pressed="${S.settings.fx === 'lite'}">${esc(t('settings.fxLite'))}</button></div>
  <p class="mute" style="font-size:12px;margin-top:-4px">${esc(t('settings.fxHint'))}</p>
  <div class="lbl">${esc(t('settings.language'))}</div>
  <div class="langs">${LANGS.map(l => `<button type="button" class="lang" data-lang="${l.code}" aria-pressed="${S.settings.lang === l.code}"><span>${l.flag}</span><b>${esc(l.name)}</b>${S.settings.lang === l.code ? icon('check', 18) : ''}</button>`).join('')}</div>
  <div class="lbl">${esc(t('settings.showcase'))}</div>
  <div class="fav-mini">${[0, 1, 2].map(i => fav[i] ? cardHtml(fav[i], { cls: 'sm' }) : `<div class="slot">${icon('plus', 22)}</div>`).join('')}</div>
  <div class="grid2" style="margin-top:10px"><button class="pill ghost sm" data-act="fav">${icon('heart', 16)} ${esc(t('settings.favourites'))}</button><button class="pill ghost sm" data-act="pin">${icon('star', 16)} ${esc(t('settings.pinned'))}</button></div>
  <div class="lbl">${esc(t('settings.about'))}</div>
  ${links.map(([k, u]) => `<button class="row linkrow" data-url="${esc(u)}">${icon('link', 18)}<span class="who">${esc(t('settings.' + k))}</span>${icon('chev', 18)}</button>`).join('')}
  <button class="row linkrow" data-url="${esc(priv)}" data-priv>${icon('lock', 18)}<span class="who">${esc(t('settings.privacy'))}</span>${icon('chev', 18)}</button>`;
}
export function openSettings(onClose) {
  let dirty = false;
  const h = openSheet(body(), { cls: 'full', label: t('settings.title'), onClose: () => { if (dirty) rerender(); if (onClose) onClose(); } });
  const redraw = () => { const y = h.el.scrollTop; h.el.innerHTML = body(); h.el.scrollTop = y; };
  h.el.addEventListener('click', async e => {
    const T = s => e.target.closest(s);
    const th = T('[data-theme-id]');
    if (th) {
      S.settings.theme = th.dataset.themeId; applyTheme(S.settings.theme); saveLocal(); redraw(); hap('light');
      try { await saveSettings({ theme: S.settings.theme }); } catch (er) { fail(er); } return;
    }
    const fx = T('[data-fxv]');
    if (fx) { S.settings.fx = fx.dataset.fxv; applyFx(S.settings.fx); saveLocal(); redraw(); try { await saveSettings({ fx: S.settings.fx }); } catch (er) { fail(er); } return; }
    const lg = T('[data-lang]');
    if (lg) {
      S.settings.lang = await loadLang(lg.dataset.lang); saveLocal(); dirty = true; redraw(); hap('light');
      try { await saveSettings({ lang: S.settings.lang }); } catch (er) { fail(er); } return;
    }
    const a = T('[data-act]');
    if (a && a.dataset.act === 'fav') return manageFavourites(() => { dirty = true; redraw(); });
    if (a && a.dataset.act === 'pin') return managePinned(() => { dirty = true; });
    const u = T('[data-url]');
    if (u) {
      if (u.hasAttribute('data-priv') && !safeUrl(u.dataset.url)) {
        return openSheet(`<h3>${esc(t('settings.privacy'))}</h3><div class="doc"><p>${esc(t('privacy.body'))}</p></div><button class="pill big" data-close>${esc(t('common.ok'))}</button>`);
      }
      openLink(u.dataset.url);
    }
  });
  return h;
}
