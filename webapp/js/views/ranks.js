import { api } from '../api.js';
import { S } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, skeleton, errorHtml, emptyHtml, safeUrl, initial, money } from '../ui.js';

let kind = 'coins';
const KINDS = ['coins', 'waifus', 'streak'];
const score = (k, v) => k === 'coins' ? money(v) : k === 'streak' ? t('ranks.days', { n: num(v) }) : num(v);
const medal = i => ['🥇', '🥈', '🥉'][i] || String(i + 1);

async function load(root) {
  const box = root.querySelector('#rk'); box.innerHTML = skeleton(6, 56).replace('grid2', 'stack');
  try {
    const r = await api('/api/leaderboard?kind=' + kind);
    const inTop = r.top.some(u => u.me);
    box.innerHTML = (r.top.length ? r.top.map((u, i) => `<div class="row${u.me ? ' me' : ''}${i < 3 ? ' podium p' + (i + 1) : ''}"><span class="n">${medal(i)}</span>
      <span class="av">${safeUrl(u.photo) ? `<img src="${esc(safeUrl(u.photo))}" alt="" referrerpolicy="no-referrer" data-fb="${esc(initial(u.name))}">` : esc(initial(u.name))}</span>
      <span class="who ell">${esc(u.name)}${u.me ? ` <em class="you">${esc(t('ranks.you'))}</em>` : ''}</span><span class="v">${esc(score(kind, u.score))}</span></div>`).join('') : emptyHtml(t('ranks.empty')))
      + (!inTop && r.me ? `<div class="gap">⋯</div><div class="row me"><span class="n">${num(r.me.rank)}</span><span class="av">${esc(initial(S.me.name))}</span><span class="who ell">${esc(S.me.name)} <em class="you">${esc(t('ranks.you'))}</em></span><span class="v">${esc(score(kind, r.me.score))}</span></div>` : '');
  } catch (e) { box.innerHTML = errorHtml(e); }
}
export function mount(root) {
  root.innerHTML = `<div class="head-row"><h1>${esc(t('nav.ranks'))}</h1><button class="icon-btn" data-go="home" aria-label="${esc(t('nav.home'))}">${icon('back')}</button></div>
    <div class="seg">${KINDS.map(k => `<button data-k="${k}" aria-pressed="${kind === k}">${esc(t('ranks.' + k))}</button>`).join('')}</div><div id="rk"></div>`;
  root.onclick = e => {
    if (e.target.closest('[data-act=retry]')) return load(root);
    const b = e.target.closest('[data-k]'); if (!b) return;
    kind = b.dataset.k; root.querySelectorAll('[data-k]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); load(root);
  };
  return load(root);
}
