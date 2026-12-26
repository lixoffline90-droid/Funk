// Public profile sheet (friends, guild members, shared links) + the profile-style picker.
import { api } from '../api.js';
import { S } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, safeUrl, initial, openSheet, cardHtml, toast, fail, hap, openLink, copyText, avatarUrl, skeleton, errorHtml } from '../ui.js';
import { PS, PS_IDS, psAttr, psCss } from '../pstyles.js';
import { badgeHtml } from './badges.js';
import { saveSettings } from './settings.js';

const fire = (n, d) => document.dispatchEvent(new CustomEvent(n, { detail: d }));

export function profileLink(uid) {
  const bot = S.me.bot; if (!bot) return '';
  return `https://t.me/${bot}?start=u_${uid}`;
}
export async function openUser(uid) {
  const h = openSheet(skeleton(3, 90).replace('grid2', 'stack'), { cls: 'full', label: t('nav.profile') });
  let u;
  try { u = await api('/api/user?id=' + encodeURIComponent(uid)); } catch (e) { h.el.innerHTML = errorHtml(e); return; }
  const me = u.id === S.me.id;
  const link = u.link || profileLink(u.id);
  const fr = {
    none: `<button class="pill" data-fr="add">${icon('plus', 16)} ${esc(t('fr.add'))}</button>`,
    sent: `<button class="pill ghost" disabled>${esc(t('fr.sent'))}</button>`,
    received: `<button class="pill" data-fr="accept">${esc(t('fr.accept'))}</button>`,
    friends: `<button class="pill ghost" data-fr="remove">${icon('users', 16)} ${esc(t('fr.friends'))}</button>`, self: '',
  }[u.friend] || '';
  const tiers = ['common', 'rare', 'epic', 'legendary', 'mythic', 'event'];
  const tot = u.tiers ? tiers.reduce((a, k) => a + (u.tiers[k] || 0), 0) : 0;
  const since = u.joined ? new Date(u.joined * 1000).toLocaleDateString(undefined, { month: 'short', year: 'numeric' }) : '';
  h.el.innerHTML = `<div class="hero up pub" ${psAttr(u.style)}><span class="avatar big"><span data-av>${esc(initial(u.name))}</span></span>
      <span class="hero-t"><b class="ell">${esc(u.name)}</b><small class="ell">${u.username ? '@' + esc(u.username) : ''}</small>
      <span class="tags">${u.guild ? `<button class="gtag" data-guild="${esc(u.guild.id)}" style="--gc:${/^#[0-9a-f]{6}$/i.test(u.guild.color) ? u.guild.color : '#6d4bd8'}">${icon('shield', 12)} ${esc(u.guild.name)}</button>` : ''}${since ? `<span class="gtag soft">${icon('clock', 12)} ${esc(t('pub.joined', { d: since }))}</span>` : ''}</span></span></div>
    <div class="kv"><span>Name</span><b class="ell">${esc(u.name)}</b></div>
    <div class="kv" data-cpid role="button" tabindex="0"><span>Telegram ID</span><b>${esc(u.id)} ${icon('copy', 14)}</b></div>
    <div class="kv"${u.username ? ' data-tgopen role="button" tabindex="0"' : ''}><span>Username</span><b class="ell">${u.username ? '@' + esc(u.username) : '—'}</b></div>
    ${u.private ? `<p class="mute" style="text-align:center;margin:22px 0">${icon('lock', 16)} ${esc(t('pub.private'))}</p>` : `
    <div class="stats4" style="margin-top:12px"><div><b>#${num(u.rank)}</b><small>${esc(t('nav.ranks'))}</small></div><div><b>${num(u.waifus)}</b><small>${esc(t('home.waifus'))}</small></div><div><b>${icon('flame', 14)} ${num(u.streak)}</b><small>${esc(t('profile.streak'))}</small></div><div><b>${num(u.badges_unlocked)}<em>/${num(u.badges_total || 0)}</em></b><small>${esc(t('pub.badges'))}</small></div></div>
    ${tot ? `<div class="sec"><h2>${esc(t('pub.collection'))}</h2></div><div class="tbar">${tiers.filter(k => u.tiers[k]).map(k => `<i class="tb-${k}" style="flex:${u.tiers[k]}" title="${esc(k)} ${u.tiers[k]}"></i>`).join('')}</div>
      <div class="tleg">${tiers.filter(k => u.tiers[k]).map(k => `<span><i class="tb-${k}"></i>${esc(t('ct.' + k))} <b>${num(u.tiers[k])}</b></span>`).join('')}</div>` : ''}
    <div class="pubmeta"><span>${icon('eye', 15)} <b>${num(u.views || 0)}</b> ${esc(t('pub.views'))}</span>${!me && u.mutual ? `<span>${icon('users', 15)} <b>${num(u.mutual)}</b> ${esc(t('pub.mutual'))}</span>` : ''}</div>
    ${u.rarest ? `<div class="sec"><h2>${esc(t('pub.rarest'))}</h2></div><div class="rarest">${cardHtml(u.rarest, { cls: 'sm' })}<div><b>${esc(u.rarest.name)}</b><small class="mute">${esc(u.rarest.anime)}</small></div></div>` : ''}
    ${u.favourites.length ? `<div class="sec"><h2>${esc(t('profile.showcase'))}</h2></div><div class="grid3">${u.favourites.map(c => cardHtml(c, { cls: 'sm' })).join('')}</div>` : ''}
    ${u.badges.length ? `<div class="sec"><h2>${esc(t('profile.achievements'))}</h2></div><div class="bg-row">${u.badges.map(b => badgeHtml(b)).join('')}</div>` : ''}`}
    <div class="grid2" style="margin-top:16px">${me ? '' : fr}<button class="pill ghost" data-copy>${icon('link', 16)} ${esc(t(me ? 'pub.copy' : 'pub.copyOther'))}</button></div>`;
  avatarUrl(u.id, u.name).then(url => { const el = h.el.querySelector('[data-av]'); if (url && el) el.outerHTML = `<img src="${esc(url)}" alt="">`; });
  h.el.onclick = async e => {
    const T = s => e.target.closest(s);
    if (T('[data-cpid]')) { if (await copyText(String(u.id))) { hap('ok'); toast(t('ref.copied')); } return; }
    if (T('[data-tgopen]')) return openLink('https://t.me/' + u.username);
    if (T('[data-copy]')) { if (await copyText(link)) { hap('ok'); toast(t('ref.copied')); } return; }
    const g = T('[data-guild]'); if (g) { h.close(); return fire('wc:guild', { id: g.dataset.guild }); }
    const f = T('[data-fr]'); if (!f) return;
    f.disabled = true;
    try {
      const a = f.dataset.fr;
      if (a === 'add') await api('/api/friends/request', { q: String(u.id) });
      else if (a === 'accept') await api('/api/friends/respond', { id: u.id, accept: true });
      else await api('/api/friends/remove', { id: u.id });
      hap('ok'); toast(t('admin.done')); h.close(); openUser(uid); fire('wc:friends-changed');
    } catch (er) { f.disabled = false; fail(er); }
  };
}

const NEED = { streak: 'ps.need.streak', waifus: 'ps.need.waifus', coins: 'ps.need.coins', tier: 'ps.need.tier', badge_tier: 'ps.need.badge' };
export async function openStyles(done) {
  const h = openSheet(skeleton(4, 100), { cls: 'full', label: t('ps.title') });
  let list;
  try { list = (await api('/api/profile/styles')).items; } catch (e) { h.el.innerHTML = errorHtml(e); return; }
  const cur = S.settings.profile_style || 'default';
  const draw = sel => {
    h.el.innerHTML = `<h3>${esc(t('ps.title'))}</h3><p class="mute" style="margin:4px 0 12px">${esc(t('ps.sub'))}</p>
      <div class="psgrid">${list.map(s => {
        const need = s.need ? t(NEED[s.need.kind], { n: typeof s.need.value === 'number' ? num(s.need.value) : t('ps.tier.' + s.need.value) }) : '';
        return `<button type="button" class="pstile${sel === s.id ? ' sel' : ''}${s.unlocked ? '' : ' lock'}" data-ps="${s.id}"><span class="psprev"${PS[s.id] ? ` style="${psCss(s.id)}"` : ''}><i class="avatar sm">A</i></span><b>${esc(t('ps.name.' + s.id))}</b><small>${s.unlocked ? (sel === s.id ? '✓ ' + esc(t('ps.active')) : '&nbsp;') : icon('lock', 11) + ' ' + esc(need)}</small></button>`;
      }).join('')}</div>`;
  };
  let sel = PS_IDS.includes(cur) ? cur : 'default';
  draw(sel);
  h.el.onclick = async e => {
    const b = e.target.closest('[data-ps]'); if (!b) return;
    const s = list.find(x => x.id === b.dataset.ps);
    if (!s.unlocked) { hap('err'); return toast(t('ps.locked'), true); }
    try { await saveSettings({ profile_style: s.id }); sel = s.id; hap('ok'); draw(sel); if (done) done(); } catch (er) { fail(er); }
  };
}
