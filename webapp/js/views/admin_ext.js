// Admin: Events + Characters (upload / edit). Mounted by admin.js into #ad-body.
import { api } from '../api.js';
import { t, num } from '../i18n.js';
import { esc, icon, skeleton, errorHtml, emptyHtml, openSheet, toast, fail, hap, confirmSheet, safeUrl } from '../ui.js';

const local = ts => { const d = new Date(ts * 1000 - new Date().getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); };
const epoch = v => v ? Math.floor(new Date(v).getTime() / 1000) : 0;
const thumb = c => `<span class="thumb thumb-lg">${safeUrl(c.img) ? `<img src="${esc(safeUrl(c.img))}" alt="" loading="lazy" referrerpolicy="no-referrer" data-fb="${esc((c.name || '?')[0])}">` : esc((c.name || '?')[0])}</span>`;

/* ---------- events ---------- */
let events = [];
export async function eventsView(box) {
  box.innerHTML = skeleton(3, 90);
  try {
    events = (await api('/api/admin/events')).items;
    const now = Date.now() / 1000;
    const status = e => !e.active || e.ends_at <= now ? ['ended', '○'] : e.starts_at > now ? ['soon', '◔'] : ['live', '●'];
    box.innerHTML = `<button class="pill big" data-newev>${icon('plus', 18)} ${esc(t('admin.newEvent'))}</button><div style="margin-top:14px">${events.length ? events.map((e, i) => {
      const s = status(e);
      return `<div class="row"><span class="who ell">${esc(e.title)}<span class="sub">${s[1]} ${esc(t('admin.e.' + s[0]))}${e.daily_multiplier > 1 ? ' · ×' + e.daily_multiplier : ''}${e.shop_discount ? ' · −' + e.shop_discount + '%' : ''}</span></span>
      <button class="icon-btn" data-editev="${i}" aria-label="${esc(t('common.edit'))}">${icon('edit')}</button><button class="icon-btn" data-delev="${i}" aria-label="${esc(t('admin.remove'))}">${icon('trash')}</button></div>`;
    }).join('') : emptyHtml(t('admin.none'))}</div>`;
  } catch (e) { box.innerHTML = errorHtml(e); box.querySelector('[data-act=retry]').onclick = () => eventsView(box); }
}
function eventForm(box, ev) {
  const n = Math.floor(Date.now() / 1000);
  ev = ev || { title: '', subtitle: '', img: '', accent: '#e4572e', starts_at: n, ends_at: n + 7 * 86400, daily_multiplier: 1, shop_discount: 0, active: true };
  const h = openSheet(`<h3>${esc(ev.id ? t('admin.editEvent') : t('admin.newEvent'))}</h3>
    <div class="field"><label>${esc(t('admin.f.title'))}</label><input class="input" data-f="title" maxlength="60" value="${esc(ev.title)}"></div>
    <div class="field"><label>${esc(t('admin.f.subtitle'))}</label><input class="input" data-f="subtitle" maxlength="120" value="${esc(ev.subtitle)}"></div>
    <div class="field"><label>${esc(t('admin.f.img'))}</label><input class="input" data-f="img" inputmode="url" placeholder="https://…" value="${esc(ev.img)}"></div>
    <div class="grid2"><div class="field"><label>${esc(t('admin.e.starts'))}</label><input class="input" type="datetime-local" data-f="starts" value="${local(ev.starts_at)}"></div>
    <div class="field"><label>${esc(t('admin.e.ends'))}</label><input class="input" type="datetime-local" data-f="ends" value="${local(ev.ends_at)}"></div></div>
    <div class="grid2"><div class="field"><label>${esc(t('admin.e.mult'))}</label><input class="input" data-f="mult" inputmode="numeric" value="${ev.daily_multiplier}"></div>
    <div class="field"><label>${esc(t('admin.e.disc'))}</label><input class="input" data-f="disc" inputmode="numeric" value="${ev.shop_discount}"></div></div>
    <div class="field"><label>${esc(t('admin.f.accent'))}</label><input class="input" data-f="accent" value="${esc(ev.accent)}"></div>
    <label class="switch-row"><input type="checkbox" data-f="active" ${ev.active ? 'checked' : ''}> ${esc(t('admin.active'))}</label>
    <button class="pill big" data-save style="margin-top:14px">${esc(t('common.save'))}</button>`, { cls: 'full' });
  const f = k => h.el.querySelector(`[data-f=${k}]`);
  h.el.querySelector('[data-save]').onclick = async e => {
    const b = e.currentTarget; b.disabled = true;
    try {
      await api('/api/admin/events/save', { id: ev.id, title: f('title').value, subtitle: f('subtitle').value, img: f('img').value.trim(), accent: f('accent').value.trim(),
        starts_at: epoch(f('starts').value), ends_at: epoch(f('ends').value), daily_multiplier: +f('mult').value || 1, shop_discount: +f('disc').value || 0, active: f('active').checked });
      hap('ok'); toast(t('admin.done')); h.close(); eventsView(box);
    } catch (er) { b.disabled = false; fail(er); }
  };
}

/* ---------- characters ---------- */
let rarities = [], cq = '', cpage = 1, cpages = 1, citems = [], ctimer;
export async function charsView(box) {
  box.innerHTML = `<button class="pill big" data-newch>${icon('plus', 18)} ${esc(t('admin.c.new'))}</button>
    <div class="search" style="margin-top:12px">${icon('search')}<input class="input" id="chq" type="search" maxlength="40" value="${esc(cq)}" placeholder="${esc(t('admin.c.search'))}" aria-label="${esc(t('admin.c.search'))}"></div><div id="chl"></div>`;
  box.querySelector('#chq').oninput = e => { clearTimeout(ctimer); ctimer = setTimeout(() => { cq = e.target.value.trim(); loadChars(box, true); }, 350); };
  loadChars(box, true);
}
async function loadChars(box, reset) {
  const list = box.querySelector('#chl'); if (!list) return;
  if (reset) { cpage = 1; citems = []; list.innerHTML = skeleton(3, 70).replace('grid2', 'stack'); }
  try {
    const r = await api(`/api/admin/chars?q=${encodeURIComponent(cq)}&page=${cpage}`);
    if (r.rarities) rarities = r.rarities;
    cpages = r.pages; citems = citems.concat(r.items);
    list.innerHTML = (citems.length ? citems.map((c, i) => `<div class="row">${thumb(c)}<span class="who ell">${esc(c.name)}<span class="sub">${esc(c.anime)} · ${esc(c.rarity)} · #${esc(c.id)}</span></span><button class="icon-btn" data-editch="${i}" aria-label="${esc(t('common.edit'))}">${icon('edit')}</button></div>`).join('') : emptyHtml(t('admin.none')))
      + (cpage < cpages ? `<button class="pill ghost more" data-morech>${esc(t('common.more'))}</button>` : '');
  } catch (e) { list.innerHTML = errorHtml(e); list.querySelector('[data-act=retry]').onclick = () => loadChars(box, true); }
}
function charForm(box, c) {
  const cur = c ? rarities.find(r => r.text === c.rarity) : null;
  const h = openSheet(`<h3>${esc(c ? t('admin.c.edit') + ' #' + c.id : t('admin.c.new'))}</h3>
    ${c ? '' : ''}<div class="field"><label>${esc(t('admin.c.img'))}</label><input class="input" data-f="img" inputmode="url" placeholder="https://…" value="${esc(c ? c.img : '')}"></div>
    <div class="field"><label>${esc(t('admin.c.name'))}</label><input class="input" data-f="name" maxlength="60" value="${esc(c ? c.name : '')}"></div>
    <div class="field"><label>${esc(t('admin.c.anime'))}</label><input class="input" data-f="anime" maxlength="80" value="${esc(c ? c.anime : '')}"></div>
    <div class="field"><label>${esc(t('admin.c.rarity'))}</label><select class="input" data-f="rarity">${rarities.map(r => `<option value="${r.n}" ${(cur ? cur.n === r.n : r.n === 1) ? 'selected' : ''}>${esc(r.emoji + ' ' + r.name)}</option>`).join('')}</select></div>
    <button class="pill big" data-save style="margin-top:14px">${esc(t('common.save'))}</button>`, { cls: 'full' });
  const f = k => h.el.querySelector(`[data-f=${k}]`);
  h.el.querySelector('[data-save]').onclick = async e => {
    const b = e.currentTarget; b.disabled = true;
    try {
      const r = await api('/api/admin/chars/save', { id: c ? c.id : undefined, img: f('img').value.trim(), name: f('name').value, anime: f('anime').value, rarity: +f('rarity').value });
      hap('ok');
      toast(c ? t('admin.c.saved') : t(r.channel === false ? 'admin.c.noChannel' : 'admin.c.added', { id: r.item.id }));
      h.close(); loadChars(box, true);
    } catch (er) { b.disabled = false; fail(er); }
  };
}

export function bindExt(box) {
  if (box.__ext) return; box.__ext = true;
  box.addEventListener('click', async e => {
    const T = s => e.target.closest(s);
    if (T('[data-newev]')) return eventForm(box, null);
    const ee = T('[data-editev]'); if (ee) return eventForm(box, events[+ee.dataset.editev]);
    const de = T('[data-delev]');
    if (de) {
      const ev = events[+de.dataset.delev];
      if (!await confirmSheet({ title: t('admin.remove'), text: ev.title, yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/events/delete', { id: ev.id }); toast(t('admin.done')); eventsView(box); } catch (er) { fail(er); }
      return;
    }
    if (T('[data-newch]')) return charForm(box, null);
    const ec = T('[data-editch]'); if (ec) return charForm(box, citems[+ec.dataset.editch]);
    if (T('[data-morech]')) { cpage++; loadChars(box, false); }
  });
}
