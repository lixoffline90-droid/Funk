// Guilds: your guild (members, daily chest) or browse / create.
import { api } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, initial, skeleton, errorHtml, emptyHtml, toast, fail, hap, confetti, confirmSheet, openSheet } from '../ui.js';
import { openUser } from './userprofile.js';
import { psAttr } from '../pstyles.js';

const gc = c => (/^#[0-9a-f]{6}$/i.test(c || '') ? c : '#6d4bd8');
const badge = g => `<span class="gemb" style="--gc:${gc(g.color)}">${esc(initial(g.name))}</span>`;
let q = '', timer;

function memberRow(m, g, mine) {
  return `<div class="row" data-u="${m.id}" role="button" tabindex="0"><span class="av" ${psAttr(m.style)}>${esc(initial(m.name))}</span>
    <span class="who ell">${esc(m.name)}${m.role === 'owner' ? ` <em class="you">${esc(t('guild.owner'))}</em>` : ''}<span class="sub">${num(m.waifus)} ${esc(t('home.waifus'))}</span></span>
    ${mine && g.owner_id === S.me.id && m.id !== S.me.id ? `<button class="icon-btn" data-kick="${m.id}" aria-label="${esc(t('guild.kick'))}">${icon('close', 16)}</button>` : icon('chev', 18)}</div>`;
}
function guildCard(g, mine) {
  return `<div class="gcard" style="--gc:${gc(g.color)}">${badge(g)}<div style="flex:1;min-width:0"><h2 class="ell">${esc(g.name)}</h2><small class="ell">${esc(g.desc || '')}</small>
    <div class="gstats"><span>${icon('users', 13)} ${g.members}/${g.max}</span><span>${icon('star', 13)} ${num(g.power)}</span><span>${icon('gift', 13)} ${num(g.chest)}</span></div></div></div>`;
}
function myView(root, g) {
  root.innerHTML = `<div class="head-row"><h1>${esc(t('guild.title'))}</h1><button class="icon-btn" data-go="profile" aria-label="${esc(t('nav.profile'))}">${icon('back')}</button></div>
    ${guildCard(g)}
    <button class="pill warm big" data-chest style="margin:12px 0" ${g.chest_ready ? '' : 'disabled'}>${icon('gift', 18)} ${g.chest_ready ? esc(t('guild.chest', { n: num(g.chest) })) : '✓ ' + esc(t('guild.chestDone'))}</button>
    <p class="mute" style="text-align:center;font-size:12.5px;margin:-4px 0 8px">${esc(t('guild.chestHint', { n: num(S.guildPer || 50) }))}</p>
    <div class="sec"><h2>${esc(t('guild.members'))}</h2></div>${g.list.map(m => memberRow(m, g, true)).join('')}
    <button class="pill ghost big" data-leave style="margin-top:14px">${esc(t('guild.leave'))}</button>`;
}
async function browse(root, info) {
  root.innerHTML = `<div class="head-row"><h1>${esc(t('guild.title'))}</h1><button class="icon-btn" data-go="profile" aria-label="${esc(t('nav.profile'))}">${icon('back')}</button></div>
    <button class="pill big" data-create>${icon('plus', 18)} ${esc(t('guild.create', { n: num(info.cost) }))}</button>
    <div class="search" style="margin-top:12px">${icon('search')}<input class="input" id="gq" maxlength="30" value="${esc(q)}" placeholder="${esc(t('guild.search'))}"><span></span></div><div id="gl"></div>`;
  const list = root.querySelector('#gl');
  const run = async () => {
    list.innerHTML = skeleton(3, 80).replace('grid2', 'stack');
    try {
      const r = await api('/api/guilds?q=' + encodeURIComponent(q));
      list.innerHTML = r.items.length ? r.items.map(g => `<div class="gjoin">${guildCard(g)}<button class="pill sm" data-join="${esc(g.id)}" ${g.members >= g.max ? 'disabled' : ''}>${esc(t(g.members >= g.max ? 'guild.full' : 'guild.join'))}</button></div>`).join('') : emptyHtml(t('guild.none'));
    } catch (e) { list.innerHTML = errorHtml(e); }
  };
  root.querySelector('#gq').oninput = e => { clearTimeout(timer); timer = setTimeout(() => { q = e.target.value.trim(); run(); }, 350); };
  run();
}
function createSheet(info, root) {
  const h = openSheet(`<h3>${esc(t('guild.create', { n: num(info.cost) }))}</h3>
    <div class="field"><label>${esc(t('guild.name'))}</label><input class="input" data-f="name" maxlength="20"></div>
    <div class="field"><label>${esc(t('guild.desc'))}</label><input class="input" data-f="desc" maxlength="80"></div>
    <div class="field"><label>${esc(t('admin.f.accent'))}</label><input class="input" data-f="color" type="color" value="#6d4bd8" style="padding:4px;height:46px"></div>
    <button class="pill big" data-ok>${esc(t('guild.createBtn'))}</button>`);
  const f = k => h.el.querySelector(`[data-f=${k}]`);
  h.el.querySelector('[data-ok]').onclick = async e => {
    const b = e.currentTarget; b.disabled = true;
    try { const r = await api('/api/guild/create', { name: f('name').value, desc: f('desc').value, color: f('color').value }); setBalance(r.balance); hap('ok'); confetti(80); h.close(); load(root); }
    catch (er) { b.disabled = false; fail(er); }
  };
}
async function load(root) {
  root.innerHTML = skeleton(3, 100).replace('grid2', 'stack');
  try {
    const r = await api('/api/guild');
    S.guildPer = r.chest_per_member;
    if (r.guild) myView(root, r.guild); else await browse(root, r);
    root._info = r;
  } catch (e) { root.innerHTML = errorHtml(e); root.querySelector('[data-act=retry]').onclick = () => load(root); }
}
export function mount(root, opts = {}) {
  root.onclick = async e => {
    const T = s => e.target.closest(s);
    if (T('[data-create]')) return createSheet(root._info, root);
    const j = T('[data-join]');
    if (j) { try { await api('/api/guild/join', { id: j.dataset.join }); hap('ok'); toast(t('guild.joined')); load(root); } catch (er) { fail(er); } return; }
    if (T('[data-leave]')) { if (await confirmSheet({ title: t('guild.leave'), text: t('guild.leaveAsk'), yes: t('guild.leave'), danger: true })) { try { await api('/api/guild/leave', {}); load(root); } catch (er) { fail(er); } } return; }
    if (T('[data-chest]')) { try { const r = await api('/api/guild/chest', {}); setBalance(r.balance); hap('ok'); confetti(70); toast(t('daily.got', { n: num(r.amount) })); load(root); } catch (er) { fail(er); } return; }
    const k = T('[data-kick]');
    if (k) { e.stopPropagation(); if (await confirmSheet({ title: t('guild.kick'), text: '', yes: t('guild.kick'), danger: true })) { try { await api('/api/guild/kick', { user_id: +k.dataset.kick }); load(root); } catch (er) { fail(er); } } return; }
    const u = T('[data-u]'); if (u) openUser(+u.dataset.u);
  };
  return load(root);
}
// view another guild (from a profile tag / link)
export async function openGuild(id) {
  const h = openSheet(skeleton(3, 90).replace('grid2', 'stack'), { cls: 'full' });
  try {
    const { guild: g } = await api('/api/guild/view?id=' + encodeURIComponent(id));
    h.el.innerHTML = `${guildCard(g)}${!g.joined ? `<button class="pill big" data-join style="margin:12px 0" ${g.members >= g.max ? 'disabled' : ''}>${esc(t('guild.join'))}</button>` : ''}<div class="sec"><h2>${esc(t('guild.members'))}</h2></div>${g.list.map(m => memberRow(m, g, false)).join('')}`;
    h.el.onclick = async e => {
      const u = e.target.closest('[data-u]'); if (u) return openUser(+u.dataset.u);
      if (e.target.closest('[data-join]')) { try { await api('/api/guild/join', { id }); hap('ok'); toast(t('guild.joined')); h.close(); document.dispatchEvent(new CustomEvent('wc:go', { detail: { tab: 'guild', force: true } })); } catch (er) { fail(er); } }
    };
  } catch (e) { h.el.innerHTML = errorHtml(e); }
}
