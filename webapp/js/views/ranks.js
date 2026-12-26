import { api } from '../api.js';
import { S } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, skeleton, errorHtml, emptyHtml, safeUrl, initial, money } from '../ui.js';

let kind = 'coins';
const KINDS = ['coins', 'waifus', 'streak', 'guilds', 'groups'];
const score = (k, v) => k === 'coins' ? money(v) : k === 'streak' ? t('ranks.days', { n: num(v) }) : num(v);
const medal = i => ['🥇', '🥈', '🥉'][i] || String(i + 1);

async function load(root) {
  const box = root.querySelector('#rk'); box.innerHTML = skeleton(6, 56).replace('grid2', 'stack');
  try {
    if (kind === 'guilds') {
      const g = await api('/api/ranks/guilds');
      const gc = c => /^#[0-9a-f]{6}$/i.test(c) ? c : '#6d4bd8';
      const row = (r, i) => `<button class="row grow${r.me ? ' me' : ''}${i < 3 ? ' podium p' + (i + 1) : ''}" data-g="${esc(r.id)}"><span class="n">${medal(i)}</span>
        <span class="av gem" style="background:${gc(r.color)}">${esc(initial(r.name))}</span>
        <span class="who ell">${esc(r.name)}${r.me ? ` <em class="you">${esc(t('ranks.you'))}</em>` : ''}<small class="mute">${icon('users', 11)} ${num(r.members)}</small></span><span class="v">${esc(t('ranks.power', { n: num(r.power) }))}</span></button>`;
      const inTopG = g.top.some(x => x.me);
      box.innerHTML = (g.top.length ? g.top.map(row).join('') : emptyHtml(t('ranks.noGuilds'), t('ranks.noGuildsSub')))
        + (!inTopG && g.me ? `<div class="gap">⋯</div>${row({ ...g.me, me: true }, g.me.rank - 1).replace(/<span class="n">[^<]*<\/span>/, `<span class="n">${num(g.me.rank)}</span>`)}` : '');
      return;
    }
    const r = await api('/api/leaderboard?kind=' + kind);
    const inTop = r.top.some(u => u.me);
    box.innerHTML = (r.top.length ? r.top.map((u, i) => `<div class="row${u.me ? ' me' : ''}${i < 3 ? ' podium p' + (i + 1) : ''}"${u.id ? ` data-tg="${esc(u.id)}" role="button" tabindex="0"` : ''}><span class="n">${medal(i)}</span>
      <span class="av">${safeUrl(u.photo) ? `<img src="${esc(safeUrl(u.photo))}" alt="" referrerpolicy="no-referrer" data-fb="${esc(initial(u.name))}">` : esc(initial(u.name))}</span>
      <span class="who ell">${esc(u.name)}${u.me ? ` <em class="you">${esc(t('ranks.you'))}</em>` : ''}</span><span class="v">${esc(score(kind, u.score))}</span></div>`).join('') : emptyHtml(t('ranks.empty')))
      + (!inTop && r.me ? `<div class="gap">⋯</div><div class="row me"><span class="n">${num(r.me.rank)}</span><span class="av">${esc(initial(S.me.name))}</span><span class="who ell">${esc(S.me.name)} <em class="you">${esc(t('ranks.you'))}</em></span><span class="v">${esc(score(kind, r.me.score))}</span></div>` : '');
  } catch (e) { box.innerHTML = errorHtml(e); }
}
export function mount(root) {
  root.innerHTML = `<div class="head-row"><h1>${esc(t('nav.ranks'))}</h1><button class="icon-btn" data-go="home" aria-label="${esc(t('nav.home'))}">${icon('back')}</button></div>
    <div class="seg">${KINDS.map(k => `<button data-k="${k}" aria-pressed="${kind === k}">${esc(k === 'groups' ? 'Groups' : t('ranks.' + k))}</button>`).join('')}</div><div id="rk"></div>`;
  root.onclick = e => {
    if (e.target.closest('[data-act=retry]')) return load(root);
    const gb = e.target.closest('[data-g]'); if (gb) return document.dispatchEvent(new CustomEvent('wc:guild', { detail: { id: gb.dataset.g } }));
    const b = e.target.closest('[data-k]'); if (!b) return;
    kind = b.dataset.k; root.querySelectorAll('[data-k]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); load(root);
  };
  return load(root);
}
