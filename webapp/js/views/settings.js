// Settings live inside a bottom sheet that opens from the profile header (there is no Settings tab).
import { api, BROWSER } from '../api.js';
import { S, saveLocal, setBalance } from '../state.js';
import { t, LANGS, loadLang, num, has } from '../i18n.js';
import { THEMES, FX, applyTheme, applyFx, applyFullscreen, canFullscreen, inTelegram } from '../themes.js';
import { esc, icon, openSheet, toast, fail, hap, cardHtml, openLink, tgLink, safeUrl, tg, confetti, errMsg } from '../ui.js';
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

const SAMPLE = { id: '0', name: 'Aria', anime: '', rarity: '', tier: 'legendary', img: '' };
const themeName = () => t('theme.' + (S.settings.theme || 'auto'));
const langName = () => (LANGS.find(l => l.code === S.settings.lang) || LANGS[0]).name;
const row = (go, ic, title, value, sub) => `<button type="button" class="mrow" data-go="${go}"><span class="mi">${icon(ic, 20)}</span><span class="mtx"><b>${esc(title)}</b>${sub ? `<small>${esc(sub)}</small>` : ''}</span>${value ? `<span class="mv">${esc(value)}</span>` : ''}${icon('chev', 18)}</button>`;

function head_(title, back) {
  return `<div class="set-h">${back ? `<button class="icon-btn" data-back aria-label="${esc(t('common.back'))}">${icon('back', 20)}</button>` : '<span style="width:38px"></span>'}<h3>${esc(title)}</h3><button class="icon-btn" data-close aria-label="${esc(t('common.close'))}">${icon('close', 20)}</button></div>`;
}
const PAGES = {
  menu() {
    const links = [];
    if (S.me.support) links.push(['support', 'link', tgLink(S.me.support)]);
    if (S.me.updates) links.push(['updates', 'sparkle', tgLink(S.me.updates)]);
    const priv = safeUrl(S.me.privacy_url);
    const nFav = (S.me.favourites || []).length, nPin = (S.me.pinned || []).length;
    return head_(t('settings.title'), false) + `
    <div class="mgroup">
      ${row('appearance', 'palette', t('settings.appearance'), themeName())}
      ${inTelegram() ? `<button type="button" class="mrow" data-browser><span class="mi">${icon('globe', 20)}</span><span class="mtx"><b>${esc(t('settings.browser'))}</b><small>${esc(t('settings.browserSub'))}</small></span>${icon('chev', 18)}</button>` : ''}
      ${row('language', 'globe', t('settings.language'), langName())}
    </div>
    <div class="mgroup">${row('redeem', 'gift', t('settings.redeem'), '', t('settings.redeemSub'))}
      <button type="button" class="mrow" data-pub aria-pressed="${S.settings.public_profile !== false}"><span class="mi">${icon('globe', 20)}</span><span class="mtx"><b>${esc(t('pub.setting'))}</b><small>${esc(t('pub.settingSub'))}</small></span><span class="sw"></span></button></div>
    <div class="mgroup">
      <button type="button" class="mrow" data-act="fav"><span class="mi">${icon('heart', 20)}</span><span class="mtx"><b>${esc(t('settings.favourites'))}</b></span><span class="mv">${nFav}/3</span>${icon('chev', 18)}</button>
      <button type="button" class="mrow" data-act="pin"><span class="mi">${icon('star', 20)}</span><span class="mtx"><b>${esc(t('settings.pinned'))}</b></span><span class="mv">${nPin}/3</span>${icon('chev', 18)}</button>
    </div>
    <div class="lbl">${esc(t('settings.about'))}</div>
    <div class="mgroup">
      ${links.map(([k, ic, u]) => `<button type="button" class="mrow" data-url="${esc(u)}"><span class="mi">${icon(ic, 20)}</span><span class="mtx"><b>${esc(t('settings.' + k))}</b></span>${icon('chev', 18)}</button>`).join('')}
      <button type="button" class="mrow" data-url="${esc(priv)}" data-priv><span class="mi">${icon('lock', 20)}</span><span class="mtx"><b>${esc(t('settings.privacy'))}</b></span>${icon('chev', 18)}</button>
    </div>`;
  },
  appearance() {
    const fsOk = canFullscreen();
    return head_(t('settings.appearance'), true) + `
    <div class="lbl">${esc(t('settings.theme'))}</div>
    <div class="thm-grid">${THEMES.map(themeTile).join('')}</div>
    <div class="lbl">${esc(t('settings.fx'))}</div>
    <div class="fx-grid">${FX.map(f => `<button type="button" class="fx" data-fxv="${f}" aria-pressed="${(S.settings.fx || 'full') === f}"><span data-fx-demo="${f}">${cardHtml(SAMPLE, { cls: 'sm' })}</span><span class="fx-n">${esc(t('fx.' + f))}</span></button>`).join('')}</div>
    <p class="page-hint">${esc(t('settings.fxHint'))}</p>
    ${inTelegram() ? `<div class="lbl">${esc(t('settings.fullscreen'))}</div>
    <div class="mgroup"><button type="button" class="mrow" data-fs aria-pressed="${!!S.settings.fullscreen}" ${fsOk ? '' : 'disabled'}><span class="mi">${icon('sparkle', 20)}</span><span class="mtx"><b>${esc(t('settings.fullscreen'))}</b><small>${esc(fsOk ? t('settings.fullscreenSub') : t('settings.fullscreenNA'))}</small></span><span class="sw"></span></button></div>` : ''}`;
  },
  language() {
    return head_(t('settings.language'), true) + `<div class="langs" style="margin-top:14px">${LANGS.map(l => `<button type="button" class="lang" data-lang="${l.code}" aria-pressed="${S.settings.lang === l.code}"><span>${l.flag}</span><b>${esc(l.name)}</b>${S.settings.lang === l.code ? icon('check', 18) : ''}</button>`).join('')}</div>`;
  },
  redeem() {
    return head_(t('settings.redeem'), true) + `
    <p class="mute" style="margin:6px 0 16px;text-align:center">${esc(t('redeem.hint'))}</p>
    <input class="rd-in" id="rd-code" maxlength="20" autocomplete="off" autocapitalize="characters" spellcheck="false" placeholder="${esc(t('redeem.placeholder'))}" aria-label="${esc(t('settings.redeem'))}">
    <button class="pill big" id="rd-go" style="margin-top:14px">${icon('gift', 18)} ${esc(t('redeem.btn'))}</button>
    <div id="rd-res" aria-live="polite"></div>`;
  },
};

export function openSettings(onClose) {
  let dirty = false, page = 'menu';
  const h = openSheet('', { cls: 'full', label: t('settings.title'), onClose: () => { if (dirty) rerender(); if (onClose) onClose(); } });
  const draw = (keepScroll) => { const y = h.el.scrollTop; h.el.innerHTML = PAGES[page](); h.el.scrollTop = keepScroll ? y : 0; };
  const go = p => { page = p; draw(false); if (p === 'redeem') setTimeout(() => { const i = h.el.querySelector('#rd-code'); if (i) i.focus(); }, 250); };
  draw();

  async function redeem() {
    const input = h.el.querySelector('#rd-code'), btn = h.el.querySelector('#rd-go'), out = h.el.querySelector('#rd-res');
    const code = input.value.trim().toUpperCase();
    if (!code) return input.focus();
    btn.disabled = true; out.innerHTML = '';
    try {
      const r = await api('/api/redeem', { code });
      setBalance(r.balance); hap('ok'); confetti(70);
      if (r.kind === 'coins') out.innerHTML = `<div class="rd-res"><div class="rd-amt">+${esc(num(r.amount))}</div><b>${esc(t('redeem.coins'))}</b></div>`;
      else { out.innerHTML = `<div class="rd-res">${cardHtml(r.card, { cls: 'big' })}<b>${esc(t('redeem.waifu'))}</b></div>`; document.dispatchEvent(new CustomEvent('wc:refresh-me')); }
      input.value = '';
    } catch (e) {
      hap('err');
      const key = 'redeem.err.' + (e.code || '');
      out.innerHTML = `<div class="rd-res"><p style="color:var(--danger);font-weight:700">${esc(has(key) ? t(key) : errMsg(e))}</p></div>`;
    } finally { btn.disabled = false; }
  }
  h.el.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.id === 'rd-code') redeem(); });
  h.el.addEventListener('click', async e => {
    const T = s => e.target.closest(s);
    if (T('[data-back]')) return go('menu');
    const g = T('[data-go]'); if (g) { hap('light'); return go(g.dataset.go); }
    if (T('#rd-go')) return redeem();
    const pb = T('[data-pub]');
    if (pb) { const on = pb.getAttribute('aria-pressed') !== 'true'; try { await saveSettings({ public_profile: on }); pb.setAttribute('aria-pressed', String(on)); hap('light'); } catch (er) { fail(er); } return; }
    const th = T('[data-theme-id]');
    if (th) {
      S.settings.theme = th.dataset.themeId; applyTheme(S.settings.theme); saveLocal(); draw(true); hap('light');
      try { await saveSettings({ theme: S.settings.theme }); } catch (er) { fail(er); } return;
    }
    const fx = T('[data-fxv]');
    if (fx) { S.settings.fx = fx.dataset.fxv; applyFx(S.settings.fx); saveLocal(); draw(true); hap('light'); try { await saveSettings({ fx: S.settings.fx }); } catch (er) { fail(er); } return; }
    if (T('[data-fs]')) {
      S.settings.fullscreen = !S.settings.fullscreen; applyFullscreen(S.settings.fullscreen); saveLocal(); draw(true); hap('light');
      try { await saveSettings({ fullscreen: S.settings.fullscreen }); } catch (er) { fail(er); } return;
    }
    const lg = T('[data-lang]');
    if (lg) {
      S.settings.lang = await loadLang(lg.dataset.lang); saveLocal(); dirty = true; draw(true); hap('light');
      try { await saveSettings({ lang: S.settings.lang }); } catch (er) { fail(er); } return;
    }
    const bb = T('[data-browser]');
    if (bb) {
      bb.disabled = true;
      try {
        const r = await api('/api/session/browser', {});
        toast(t('settings.browserOpened'));
        if (tg && tg.openLink) tg.openLink(r.url); else window.open(r.url, '_blank', 'noopener');
      } catch (er) { fail(er); } finally { bb.disabled = false; }
      return;
    }
    const a = T('[data-act]');
    if (a && a.dataset.act === 'fav') return manageFavourites(() => { dirty = true; draw(true); });
    if (a && a.dataset.act === 'pin') return managePinned(() => { dirty = true; draw(true); });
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
