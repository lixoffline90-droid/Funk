import { api } from '../api.js';
import { S } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, safeUrl, initial, cardHtml, skeleton, errorHtml, money, pct } from '../ui.js';
import { openSettings, manageFavourites } from './settings.js';
import { groupsHtml, badgeHtml, openBadge } from './badges.js';

function showcase(fav) {
  const slot = i => fav[i]
    ? cardHtml(fav[i], { cls: i === 0 ? 'big fill' : 'fill', attrs: 'data-act="fav"', tagL: i === 0 ? '★ ' + t('profile.main') : '' })
    : `<button class="slot fill" data-act="fav" aria-label="${esc(t('settings.favourites'))}">${icon('plus', 26)}<small>${esc(t('profile.addFav'))}</small></button>`;
  return `<div class="showcase"><div class="sc-main">${slot(0)}</div><div class="sc-a">${slot(1)}</div><div class="sc-b">${slot(2)}</div></div>`;
}
function render(root, badges) {
  const m = S.me, fav = m.favourites || [], d = m.daily || { streak: 0 };
  const photo = safeUrl(m.photo);
  const pinned = (m.pinned || []);
  const total = badges.total, un = badges.unlocked;
  root.innerHTML = `<button class="hero" data-act="settings" aria-label="${esc(t('settings.title'))}">
      <span class="avatar">${photo ? `<img src="${esc(photo)}" alt="" referrerpolicy="no-referrer" data-fb="${esc(initial(m.name))}">` : esc(initial(m.name))}</span>
      <span class="hero-t"><b class="ell">${esc(m.name)}</b><small class="ell">${m.username ? '@' + esc(m.username) + ' · ' : ''}${esc(t('profile.rank', { n: num(m.rank) }))}</small>
        ${pinned.length ? `<span class="pins">${pinned.map(b => badgeHtml(b, { compact: true }).replace('<button', '<span').replace('</button>', '</span>')).join('')}</span>` : ''}</span>
      <span class="gear">${icon('gear', 20)}</span></button>
    <p class="hint tap">${esc(t('profile.tapHint'))}</p>
    <div class="stats4"><div><b>${num(m.balance)}</b><small>${esc(t('common.balance'))}</small></div><div><b>${num(m.waifus)}</b><small>${esc(t('home.waifus'))}</small></div><div><b>#${num(m.rank)}</b><small>${esc(t('nav.ranks'))}</small></div><div><b>${icon('flame', 14)} ${num(d.streak)}</b><small>${esc(t('profile.streak'))}</small></div></div>
    <div class="sec"><h2>${esc(t('profile.showcase'))}</h2><button data-act="fav">${esc(t('common.edit'))}</button></div>${showcase(fav)}
    <div class="sec"><h2>${esc(t('profile.achievements'))}</h2><em class="mute" style="font-style:normal;font-weight:800">${num(un)}/${num(total)}</em></div>
    <div class="bar lg"><i style="width:${pct(un, total)}%"></i></div>
    ${badges.claimable ? `<p class="claimnote">🎁 ${esc(t('profile.claimable', { n: num(badges.claimable) }))}</p>` : ''}
    ${groupsHtml(badges.badges)}`;
  root.onclick = e => {
    if (e.target.closest('[data-act=retry]')) return mount(root);
    const a = e.target.closest('[data-act]');
    if (a && a.dataset.act === 'settings') return openSettings();
    if (a && a.dataset.act === 'fav') return manageFavourites(() => mount(root));
    const b = e.target.closest('[data-badge]');
    if (b) { const bd = badges.badges.find(x => x.id === b.dataset.badge); if (bd) openBadge(bd, () => mount(root)); }
  };
}
export async function mount(root) {
  root.innerHTML = '<div class="sk" style="height:96px"></div>' + skeleton(4, 120);
  try {
    const [me, badges] = await Promise.all([api('/api/me'), api('/api/badges')]);
    Object.assign(S.me, me);
    document.dispatchEvent(new CustomEvent('wc:me'));
    render(root, badges);
  } catch (e) { root.innerHTML = errorHtml(e); root.onclick = ev => { if (ev.target.closest('[data-act=retry]')) mount(root); }; }
}
