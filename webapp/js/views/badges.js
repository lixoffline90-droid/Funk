import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num, dateStr } from '../i18n.js';
import { esc, icon, openSheet, toast, fail, hap, confetti, pct } from '../ui.js';

export const KINDS = ['collect', 'streak', 'daily_total', 'wealth', 'market_sell', 'market_buy', 'shop_buy', 'mines_win', 'tier_variety', 'favourite'];
export const badgeName = b => t('ach.' + b.kind + '.name');
export const badgeDesc = b => t('ach.' + b.kind + '.desc', { n: num(b.goal) });

export function badgeHtml(b, o = {}) {
  const p = pct(b.progress, b.goal);
  return `<button type="button" class="bdg tier-${esc(b.tier)} ${b.unlocked ? 'on' : 'off'} ${b.claimable ? 'claim' : ''}" data-badge="${esc(b.id)}" aria-label="${esc(badgeName(b) + ' ' + t('bt.' + b.tier))}">
    <span class="bdg-ring"><span class="bdg-ic">${esc(b.icon)}</span></span>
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
    <div class="bdg tier-${esc(b.tier)} ${b.unlocked ? 'on' : 'off'} xl"><span class="bdg-ring"><span class="bdg-ic">${esc(b.icon)}</span></span></div>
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
