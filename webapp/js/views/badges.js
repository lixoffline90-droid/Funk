import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num, dateStr } from '../i18n.js';
import { esc, icon, openSheet, toast, fail, hap, confetti, pct } from '../ui.js';

export const KINDS = ['collect', 'streak', 'daily_total', 'wealth', 'market_sell', 'market_buy', 'shop_buy', 'mines_win', 'tier_variety', 'favourite'];
/* ---------- badge artwork: a medal (hexagon) per tier with a line glyph per kind ---------- */
export const GLYPH = {
  collect: 'M7 7h9a2 2 0 012 2v10a2 2 0 01-2 2H7a2 2 0 01-2-2V9a2 2 0 012-2zM8 4h9a2 2 0 012 2v9',
  streak: 'M12 3c1 3 5 5 5 10a5 5 0 01-10 0c0-2 1-3 2-4 .3 1.5 1 2 2 2-1-3 0-6 1-8z',
  daily_total: 'M6 5h12a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V7a2 2 0 012-2zM4 10h16M8 3v4M16 3v4M9 15l2 2 4-4',
  wealth: 'M12 3a9 9 0 100 18 9 9 0 000-18zM14.5 9.5c-.5-.8-1.4-1.2-2.5-1.2-1.4 0-2.5.7-2.5 1.8 0 2.7 5.2 1.3 5.2 4 0 1.1-1.1 1.9-2.7 1.9-1.2 0-2.2-.5-2.7-1.4M12 6.5V8M12 16v1.5',
  market_sell: 'M3 12V4h8l10 10-8 8L3 12zM7.5 7.5h.01',
  market_buy: 'M3 4h2l2 11h10l2-8H7M9 19.5h.01M17 19.5h.01',
  shop_buy: 'M5 8h14l-1 12H6L5 8zM9 8V6a3 3 0 016 0v2',
  mines_win: 'M7 3h10l5 6-10 12L2 9zM2 9h20M9 3l-2 6 5 12 5-12-2-6',
  tier_variety: 'M3 18a9 9 0 0118 0M7 18a5 5 0 0110 0M11 18a1 1 0 012 0',
  favourite: 'M12 20s-8-5-8-11a4.5 4.5 0 018-2.7A4.5 4.5 0 0120 9c0 6-8 11-8 11z',
};
export const BTIER = {   // [light, mid, dark, rim, glow]
  bronze: ['#f3c08f', '#c9854e', '#7a4624', '#ffe0c0', '#e0905a'],
  silver: ['#f4f7fb', '#b9c2d0', '#6b7586', '#ffffff', '#aab6c8'],
  gold: ['#fff0a8', '#f2b72c', '#9a6406', '#fff8d6', '#ffcc33'],
  diamond: ['#d9fbff', '#6fc8ff', '#6a56e8', '#ffffff', '#7ad7ff'],
};
const LEVEL = { bronze: 1, silver: 2, gold: 3, diamond: 4 };
export const HEX = 'M32 3.500 58 18v28L32 60.500 6 46V18z';
export function badgeSvg(kind, tier, on = true) {
  const c = BTIER[tier] || BTIER.bronze, id = `bg${tier}`, g = GLYPH[kind] || GLYPH.collect, n = LEVEL[tier] || 1;
  const pips = Array.from({ length: n }, (_, i) => `<circle cx="${32 + (i - (n - 1) / 2) * 7}" cy="52" r="2.2" fill="${c[3]}"/>`).join('');
  return `<svg class="bsvg${on ? '' : ' off'}" viewBox="0 0 64 64" aria-hidden="true"><defs>
    <linearGradient id="${id}a" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${c[0]}"/><stop offset=".5" stop-color="${c[1]}"/><stop offset="1" stop-color="${c[2]}"/></linearGradient>
    <linearGradient id="${id}b" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="${c[2]}"/><stop offset="1" stop-color="${c[1]}"/></linearGradient>
    <linearGradient id="${id}s" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".75"/><stop offset=".45" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
    <path d="${HEX}" fill="url(#${id}a)" stroke="${c[3]}" stroke-width="1.6" stroke-linejoin="round"/>
    <path d="${HEX}" transform="translate(32 32) scale(.78) translate(-32 -32)" fill="url(#${id}b)" stroke="rgba(255,255,255,.45)" stroke-width="1.2" stroke-linejoin="round"/>
    <g transform="translate(19 15) scale(1.1)" fill="none" stroke="#fff" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="filter:drop-shadow(0 1px 1px rgba(0,0,0,.35))"><path d="${g}"/></g>
    ${pips}
    <path d="${HEX}" fill="url(#${id}s)" opacity=".55"/></svg>`;
}
export const badgeName = b => t('ach.' + b.kind + '.name');
export const badgeDesc = b => t('ach.' + b.kind + '.desc', { n: num(b.goal) });

export function badgeHtml(b, o = {}) {
  const p = pct(b.progress, b.goal);
  return `<button type="button" class="bdg tier-${esc(b.tier)} ${b.unlocked ? 'on' : 'off'} ${b.claimable ? 'claim' : ''}" data-badge="${esc(b.id)}" aria-label="${esc(badgeName(b) + ' ' + t('bt.' + b.tier))}">
    <span class="bdg-art">${badgeSvg(b.kind, b.tier, b.unlocked)}${b.unlocked ? '' : `<i class="bdg-lock">${icon('lock', 11)}</i>`}</span>
    ${o.compact ? '' : `<b class="ell">${esc(badgeName(b))}</b><small>${esc(t('bt.' + b.tier))}</small>
    <span class="bar"><i style="width:${p}%"></i></span>`}</button>`;
}
export function groupsHtml(list) {
  return KINDS.map(k => {
    const items = list.filter(b => b.kind === k);
    if (!items.length) return '';
    const done = items.filter(b => b.unlocked).length;
    return `<div class="bgroup"><div class="bg-h"><span>${esc(items[0].icon)} ${esc(t('ach.' + k + '.name'))}</span><em>${done}/${items.length}</em></div>
      <div class="bg-row">${items.map(b => badgeHtml(b)).join('')}</div></div>`;
  }).join('');
}
export function openBadge(b, onChange) {
  const p = pct(b.progress, b.goal);
  const h = openSheet(`<div class="bdg-detail tier-${esc(b.tier)}">
    <div class="bdg tier-${esc(b.tier)} ${b.unlocked ? 'on' : 'off'} xl"><span class="bdg-art">${badgeSvg(b.kind, b.tier, b.unlocked)}</span></div>
    <h3>${esc(badgeName(b))}</h3><span class="chip">${esc(t('bt.' + b.tier))}</span>
    <p class="mute" style="margin:10px 0">${esc(badgeDesc(b))}</p>
    <div class="bar lg"><i style="width:${p}%"></i></div>
    <p class="mute" style="font-size:13px;margin-top:6px">${num(Math.min(b.progress, b.goal))} / ${num(b.goal)}</p>
    <div class="kv"><span>${esc(t('badge.reward'))}</span><b>${icon('coin', 14)} ${num(b.reward)}</b></div>
    <div class="kv"><span>${esc(t('badge.status'))}</span><b>${b.unlocked ? esc(t('badge.unlockedOn', { d: dateStr(b.unlocked_at) })) : esc(t('badge.locked'))}</b></div>
    ${b.claimable ? `<button class="pill warm big" data-claim style="margin-top:16px">${esc(t('badge.claim', { n: num(b.reward) }))}</button>` : (b.claimed ? `<p class="mute" style="margin-top:14px">✓ ${esc(t('badge.claimed'))}</p>` : '')}
  </div>`);
  const btn = h.el.querySelector('[data-claim]');
  if (btn) btn.onclick = async () => {
    btn.disabled = true;
    try {
      const r = await api('/api/badges/claim', { id: b.id });
      setBalance(r.balance); hap('ok'); confetti(70);
      toast(t('badge.got', { n: num(r.reward) }));
      b.claimed = true; b.claimable = false;
      if (S.me.badges) S.me.badges.claimable = Math.max(0, (S.me.badges.claimable || 1) - 1);
      h.close(); document.dispatchEvent(new CustomEvent('wc:me'));
      if (onChange) onChange();
    } catch (e) { btn.disabled = false; fail(e); }
  };
}
