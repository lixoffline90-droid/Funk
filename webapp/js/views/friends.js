// Friends: list, requests, add by @username / ID.
import { api } from '../api.js';
import { t, num } from '../i18n.js';
import { esc, icon, initial, skeleton, errorHtml, emptyHtml, toast, fail, hap } from '../ui.js';
import { openUser } from './userprofile.js';
import { psAttr } from '../pstyles.js';

const rowHtml = (u, extra) => `<div class="row" data-u="${u.id}" role="button" tabindex="0"><span class="av" ${psAttr(u.style)}>${esc(initial(u.name))}</span>
  <span class="who ell">${esc(u.name)}<span class="sub">${u.username ? '@' + esc(u.username) + ' · ' : ''}${num(u.waifus)} ${esc(t('home.waifus'))}</span></span>${extra || ''}</div>`;
async function load(root) {
  root.innerHTML = '<div class="sk" style="height:56px"></div>' + skeleton(3, 60).replace('grid2', 'stack');
  try {
    const d = await api('/api/friends');
    root.innerHTML = `<div class="head-row"><h1>${esc(t('fr.title'))}</h1><button class="icon-btn" data-go="profile" aria-label="${esc(t('nav.profile'))}">${icon('back')}</button></div>
      <div class="addbox"><input class="input" id="fq" maxlength="40" placeholder="${esc(t('fr.placeholder'))}" autocapitalize="off" autocomplete="off"><button class="pill" data-add>${icon('plus', 16)} ${esc(t('fr.add'))}</button></div>
      ${d.incoming.length ? `<div class="sec"><h2>${esc(t('fr.requests'))}</h2><em class="mute" style="font-style:normal">${d.incoming.length}</em></div>${d.incoming.map(u => rowHtml(u, `<button class="pill sm" data-acc="${u.id}">${icon('check', 14)}</button><button class="icon-btn" data-rej="${u.id}" aria-label="${esc(t('common.cancel'))}">${icon('close', 16)}</button>`)).join('')}` : ''}
      <div class="sec"><h2>${esc(t('fr.title'))}</h2><em class="mute" style="font-style:normal;font-weight:800">${d.friends.length}/${d.max}</em></div>
      ${d.friends.length ? d.friends.map(u => rowHtml(u, icon('chev', 18))).join('') : emptyHtml(t('fr.empty'), t('fr.emptySub'))}
      ${d.outgoing.length ? `<div class="sec"><h2>${esc(t('fr.pending'))}</h2></div>${d.outgoing.map(u => rowHtml(u, `<span class="chip">${esc(t('fr.sent'))}</span>`)).join('')}` : ''}`;
  } catch (e) { root.innerHTML = errorHtml(e); root.querySelector('[data-act=retry]').onclick = () => load(root); }
}
export function mount(root) {
  root.onclick = async e => {
    const T = s => e.target.closest(s);
    if (T('[data-add]')) {
      const inp = root.querySelector('#fq'), q = inp.value.trim().replace(/^@/, ''); if (!q) return inp.focus();
      try { const r = await api('/api/friends/request', { q }); hap('ok'); toast(t(r.status === 'friends' ? 'fr.nowFriends' : 'fr.requestSent')); load(root); } catch (er) { fail(er); }
      return;
    }
    const a = T('[data-acc]'), r = T('[data-rej]');
    if (a || r) {
      try { await api('/api/friends/respond', { id: +(a || r).dataset[a ? 'acc' : 'rej'], accept: !!a }); hap('ok'); load(root); } catch (er) { fail(er); }
      return;
    }
    const u = T('[data-u]'); if (u) openUser(+u.dataset.u);
  };
  root.onkeydown = e => { if (e.key === 'Enter' && e.target.id === 'fq') root.querySelector('[data-add]').click(); };
  document.addEventListener('wc:friends-changed', () => { if (root.isConnected && !root.hidden) load(root); });
  return load(root);
}
