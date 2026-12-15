// Admin: Events + Characters (upload / edit). Mounted by admin.js into #ad-body.
import { api } from '../api.js';
import { t, num } from '../i18n.js';
import { esc, icon, skeleton, errorHtml, emptyHtml, openSheet, toast, fail, hap, confirmSheet, safeUrl, softBusy } from '../ui.js';

const local = ts => { const d = new Date(ts * 1000 - new Date().getTimezoneOffset() * 60000); return d.toISOString().slice(0, 16); };
const epoch = v => v ? Math.floor(new Date(v).getTime() / 1000) : 0;
const thumb = c => `<span class="thumb thumb-lg">${safeUrl(c.img) ? `<img src="${esc(safeUrl(c.img))}" alt="" loading="lazy" referrerpolicy="no-referrer" data-fb="${esc((c.name || '?')[0])}">` : esc((c.name || '?')[0])}</span>`;

/* ---------- event templates ---------- */
const TEMPLATES = [
  { k: 'diwali', title: 'Diwali Festival', sub: 'Light up the season with extra rewards', accent: '#e4572e', days: 7, mult: 2, disc: 20 },
  { k: 'holi', title: 'Holi Colours', sub: 'Splash of rewards and colourful deals', accent: '#d63fa0', days: 3, mult: 2, disc: 15 },
  { k: 'xmas', title: 'Christmas Special', sub: 'Gifts under the tree for every collector', accent: '#1f8a4c', days: 7, mult: 2, disc: 25 },
  { k: 'newyear', title: 'New Year Bash', sub: 'Start the year with a bang', accent: '#6d4bd8', days: 5, mult: 3, disc: 20 },
  { k: 'valentine', title: 'Valentine Week', sub: 'Spread the love, collect the waifus', accent: '#e0457b', days: 7, mult: 2, disc: 14 },
  { k: 'summer', title: 'Summer Splash', sub: 'Hot rewards, cool prices', accent: '#0f8b8d', days: 10, mult: 2, disc: 15 },
  { k: 'weekend', title: 'Weekend Boost', sub: 'Double daily & wheel rewards', accent: '#3f6a5b', days: 2, mult: 2, disc: 0 },
  { k: 'sale', title: 'Mega Sale', sub: 'Half price in the shop for 24 hours', accent: '#d9381e', days: 1, mult: 1, disc: 50 },
  { k: 'anniv', title: 'Anniversary Party', sub: 'Thank you for being a collector!', accent: '#b8860b', days: 7, mult: 3, disc: 30 },
];
function templatePicker(box) {
  const h = openSheet(`<h3>${esc(t('admin.tpl.title'))}</h3><p class="mute" style="margin:4px 0 12px">${esc(t('admin.tpl.sub'))}</p>
    <div class="tplgrid">${TEMPLATES.map((x, i) => `<button type="button" class="tpl" data-tpl="${i}" style="--ac:${x.accent}"><b>${esc(x.title)}</b><small>${x.mult > 1 ? '×' + x.mult + ' ' : ''}${x.disc ? '−' + x.disc + '% ' : ''}· ${x.days}d</small></button>`).join('')}</div>
    <button class="pill ghost big" data-blank style="margin-top:12px">${esc(t('admin.tpl.blank'))}</button>`, { cls: 'full' });
  h.el.onclick = e => {
    const n = Math.floor(Date.now() / 1000);
    const x = e.target.closest('[data-tpl]'), b = e.target.closest('[data-blank]');
    if (!x && !b) return;
    h.close();
    if (b) return eventForm(box, null);
    const tp = TEMPLATES[+x.dataset.tpl];
    setTimeout(() => eventForm(box, { title: tp.title, subtitle: tp.sub, img: '', accent: tp.accent, starts_at: n, ends_at: n + tp.days * 86400, daily_multiplier: tp.mult, shop_discount: tp.disc, active: true, _new: true }), 120);
  };
}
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
  if (reset) { cpage = 1; citems = []; if (list.querySelector('.row')) softBusy(list, true); else list.innerHTML = skeleton(3, 70).replace('grid2', 'stack'); }
  try {
    const r = await api(`/api/admin/chars?q=${encodeURIComponent(cq)}&page=${cpage}`);
    if (r.rarities) rarities = r.rarities;
    cpages = r.pages; citems = citems.concat(r.items);
    list.innerHTML = (citems.length ? citems.map((c, i) => `<div class="row">${thumb(c)}<span class="who ell">${esc(c.name)}<span class="sub">${esc(c.anime)} · ${esc(c.rarity)} · #${esc(c.id)}</span></span><button class="icon-btn" data-editch="${i}" aria-label="${esc(t('common.edit'))}">${icon('edit')}</button></div>`).join('') : emptyHtml(t('admin.none')))
      + (cpage < cpages ? `<button class="pill ghost more" data-morech>${esc(t('common.more'))}</button>` : '');
  } catch (e) { list.innerHTML = errorHtml(e); list.querySelector('[data-act=retry]').onclick = () => loadChars(box, true); }
  softBusy(list, false);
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

/* ---------- bundles / flash sales ---------- */
let bundleList = [];
export async function bundlesView(box) {
  box.innerHTML = skeleton(3, 90);
  try {
    bundleList = (await api('/api/admin/bundles')).items;
    box.innerHTML = `<button class="pill big" data-newbd>${icon('plus', 18)} ${esc(t('admin.newBundle'))}</button><div style="margin-top:14px">${bundleList.length ? bundleList.map((b, i) => `<div class="row"><span class="who ell">${esc(b.title)}<span class="sub">${b.active ? '●' : '○'} ${num(b.price)} · ${b.cards.length} · ${esc(t('admin.sold'))} ${num(b.sold)}${b.limit ? '/' + b.limit : ''}${b.ends_at ? ' · ⚡' : ''}</span></span>
      <button class="icon-btn" data-editbd="${i}" aria-label="${esc(t('common.edit'))}">${icon('edit')}</button><button class="icon-btn" data-delbd="${i}" aria-label="${esc(t('admin.remove'))}">${icon('trash')}</button></div>`).join('') : emptyHtml(t('admin.none'))}</div>`;
  } catch (e) { box.innerHTML = errorHtml(e); box.querySelector('[data-act=retry]').onclick = () => bundlesView(box); }
}
function bundleForm(box, b) {
  b = b || { title: '', subtitle: '', items: [], cards: [], price: '', worth: '', limit: 0, ends_at: 0, accent: '#6d4bd8', active: true };
  const picked = new Map((b.cards || []).map(c => [c.id, c]));
  const h = openSheet(`<h3>${esc(b.id ? t('admin.editBundle') : t('admin.newBundle'))}</h3>
    <div class="field"><label>${esc(t('admin.f.title'))}</label><input class="input" data-f="title" maxlength="50" value="${esc(b.title)}"></div>
    <div class="field"><label>${esc(t('admin.f.subtitle'))}</label><input class="input" data-f="subtitle" maxlength="100" value="${esc(b.subtitle)}"></div>
    <div class="field"><label>${esc(t('admin.bd.items'))}</label><div class="chosen" id="bd-sel"></div>
      <div class="search">${icon('search')}<input class="input" id="bd-q" maxlength="30" placeholder="${esc(t('admin.catalogSearch'))}"></div><div id="bd-res"></div></div>
    <div class="grid2"><div class="field"><label>${esc(t('admin.price'))}</label><input class="input" data-f="price" inputmode="numeric" value="${b.price}"></div>
    <div class="field"><label>${esc(t('admin.bd.worth'))}</label><input class="input" data-f="worth" inputmode="numeric" value="${b.worth || ''}"></div></div>
    <div class="grid2"><div class="field"><label>${esc(t('admin.bd.limit'))}</label><input class="input" data-f="limit" inputmode="numeric" value="${b.limit || 0}"></div>
    <div class="field"><label>${esc(t('admin.bd.ends'))}</label><input class="input" type="datetime-local" data-f="ends" value="${b.ends_at ? local(b.ends_at) : ''}"></div></div>
    <div class="field"><label>${esc(t('admin.f.accent'))}</label><input class="input" data-f="accent" value="${esc(b.accent || '')}"></div>
    <label class="switch-row"><input type="checkbox" data-f="active" ${b.active ? 'checked' : ''}> ${esc(t('admin.active'))}</label>
    <button class="pill big" data-save style="margin-top:14px">${esc(t('common.save'))}</button>`, { cls: 'full' });
  const f = k => h.el.querySelector(`[data-f=${k}]`), sel = h.el.querySelector('#bd-sel'), res = h.el.querySelector('#bd-res');
  const drawSel = () => { sel.innerHTML = picked.size ? [...picked.values()].map(c => `<span class="chip">${esc(c.name)} #${esc(c.id)} <button type="button" data-rmc="${esc(c.id)}" aria-label="${esc(t('admin.remove'))}">×</button></span>`).join('') : `<small class="mute">${esc(t('admin.none'))}</small>`; };
  drawSel();
  let timer;
  h.el.querySelector('#bd-q').oninput = e => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const q = e.target.value.trim(); if (q.length < 2) { res.innerHTML = ''; return; }
      try { const r = await api('/api/admin/catalog?q=' + encodeURIComponent(q)); res.innerHTML = r.items.map(c => `<div class="row">${thumb(c)}<span class="who ell">${esc(c.name)}<span class="sub">${esc(c.rarity)} · #${esc(c.id)}</span></span><button class="pill sm" data-addc='${esc(JSON.stringify({ id: c.id, name: c.name }))}'>+</button></div>`).join(''); } catch (er) { fail(er); }
    }, 350);
  };
  h.el.addEventListener('click', ev => {
    const a = ev.target.closest('[data-addc]'); if (a) { const c = JSON.parse(a.dataset.addc); if (picked.size < 8) picked.set(c.id, c); drawSel(); return; }
    const r = ev.target.closest('[data-rmc]'); if (r) { picked.delete(r.dataset.rmc); drawSel(); }
  });
  h.el.querySelector('[data-save]').onclick = async e => {
    const btn = e.currentTarget; btn.disabled = true;
    try {
      await api('/api/admin/bundles/save', { id: b.id, title: f('title').value, subtitle: f('subtitle').value, items: [...picked.keys()], price: +f('price').value, worth: +f('worth').value || 0,
        limit: +f('limit').value || 0, ends_at: epoch(f('ends').value), accent: f('accent').value.trim(), active: f('active').checked });
      hap('ok'); toast(t('admin.done')); h.close(); bundlesView(box);
    } catch (er) { btn.disabled = false; fail(er); }
  };
}

/* ---------- analytics ---------- */
let adays = 14;
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim() || '#3f6a5b';
function bars(series, labels, cols) {
  const W = 320, H = 130, pad = 18, n = labels.length, k = series.length;
  const max = Math.max(1, ...series.flat()), bw = (W - pad) / n;
  const g = series.map((s, si) => s.map((v, i) => { const h = Math.round(v / max * (H - 26)); return `<rect x="${pad + i * bw + (bw - 2) * si / k + 1}" y="${H - 16 - h}" width="${Math.max(1.5, (bw - 3) / k)}" height="${h}" rx="2" fill="${cols[si]}"><title>${v}</title></rect>`; }).join('')).join('');
  const lab = [0, Math.floor(n / 2), n - 1].map(i => `<text x="${pad + i * bw + bw / 2}" y="${H - 3}" text-anchor="middle" font-size="9" fill="currentColor" opacity=".6">${labels[i]}</text>`).join('');
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img"><text x="0" y="10" font-size="9" fill="currentColor" opacity=".6">${num(max)}</text><line x1="${pad}" x2="${W}" y1="${H - 16}" y2="${H - 16}" stroke="currentColor" opacity=".2"/>${g}${lab}</svg>`;
}
function line(vals, labels, col) {
  const W = 320, H = 130, pad = 18, n = vals.length, max = Math.max(1, ...vals), step = (W - pad - 4) / Math.max(1, n - 1);
  const pts = vals.map((v, i) => [pad + i * step, H - 16 - v / max * (H - 30)]);
  const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join('');
  const lab = [0, Math.floor(n / 2), n - 1].map(i => `<text x="${pts[i][0]}" y="${H - 3}" text-anchor="${i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle'}" font-size="9" fill="currentColor" opacity=".6">${labels[i]}</text>`).join('');
  return `<svg viewBox="0 0 ${W} ${H}" class="chart" role="img"><text x="0" y="10" font-size="9" fill="currentColor" opacity=".6">${num(max)}</text><line x1="${pad}" x2="${W}" y1="${H - 16}" y2="${H - 16}" stroke="currentColor" opacity=".2"/>
    <path d="${d}L${pts[n - 1][0]} ${H - 16}L${pts[0][0]} ${H - 16}Z" fill="${col}" opacity=".16"/><path d="${d}" fill="none" stroke="${col}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"/>${pts.map(p => `<circle cx="${p[0]}" cy="${p[1]}" r="2.4" fill="${col}"/>`).join('')}${lab}</svg>`;
}
export async function analyticsView(box) {
  box.innerHTML = skeleton(6, 80);
  try {
    const [d, gr] = await Promise.all([api('/api/admin/analytics?days=' + adays), api('/api/admin/groups?days=' + adays).catch(() => ({ items: [], total_spawns: 0, total_caught: 0 }))]);
    const labels = d.dau.map((_, i) => new Date((d.start + i * 86400) * 1000).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }));
    const a = css('--accent'), b = css('--accent2'), T = d.totals;
    const tile = (k, v) => `<div class="stat"><small>${esc(t('admin.an.' + k))}</small><b>${num(v)}</b></div>`;
    const net = T.minted - T.spent;
    box.innerHTML = `<div class="chips">${[7, 14, 30].map(n => `<button class="chip" data-days="${n}" aria-pressed="${n === adays}">${esc(t('admin.an.days', { n }))}</button>`).join('')}</div>
      <div class="grid2 stat-grid">${tile('active_1d', T.active_1d)}${tile('active_7d', T.active_7d)}${tile('active_30d', T.active_30d)}${tile('users', T.users)}${tile('circulation', T.circulation)}${tile('net', net)}${tile('guilds', T.guilds)}${tile('friendships', T.friendships)}${tile('referrals', T.referrals)}${tile('bundle_sales', T.bundle_sales)}</div>
      <div class="rcard"><h2 class="ch-t">${esc(t('admin.an.dau'))}</h2>${line(d.dau, labels, a)}</div>
      <div class="rcard"><h2 class="ch-t">${esc(t('admin.an.new'))}</h2>${bars([d.new_users], labels, [b])}</div>
      <div class="rcard"><h2 class="ch-t">${esc(t('admin.an.econ'))}</h2>${bars([d.minted, d.spent], labels, [a, b])}
        <div class="legend"><span><i style="background:${a}"></i>${esc(t('admin.an.minted'))} ${num(T.minted)}</span><span><i style="background:${b}"></i>${esc(t('admin.an.spent'))} ${num(T.spent)}</span></div></div>
      <div class="rcard"><h2 class="ch-t">${esc(t('admin.an.sources'))}</h2>${d.breakdown.length ? d.breakdown.map(w => `<div class="kv"><span>${esc(t('admin.why.' + w.why) === 'admin.why.' + w.why ? w.why : t('admin.why.' + w.why))} <em class="mute" style="font-style:normal">×${num(w.n)}</em></span><b>${w.in ? '+' + num(w.in) : ''}${w.in && w.out ? ' / ' : ''}${w.out ? '−' + num(w.out) : ''}</b></div>`).join('') : emptyHtml(t('admin.none'))}</div>
      <div class="rcard"><h2 class="ch-t">${icon('users', 16)} ${esc(t('watch.groups'))}</h2><p class="mute" style="margin:0 0 8px">${esc(t('watch.totals', { s: num(gr.total_spawns), c: num(gr.total_caught) }))}</p>${gr.items.length ? gr.items.map((r, i) => `<div class="kv"><span class="ell"><em class="mute" style="font-style:normal">${i + 1}.</em> ${esc(r.title)}</span><b>${num(r.spawns)} <small class="mute">· ${r.rate}%</small></b></div>`).join('') : emptyHtml(t('admin.none'))}</div>`;
  } catch (e) { box.innerHTML = errorHtml(e); box.querySelector('[data-act=retry]').onclick = () => analyticsView(box); }
}

export function bindExt(box) {
  if (box.__ext) return; box.__ext = true;
  box.addEventListener('click', async e => {
    const T = s => e.target.closest(s);
    if (T('[data-newev]')) return templatePicker(box);
    const ee = T('[data-editev]'); if (ee) return eventForm(box, events[+ee.dataset.editev]);
    const de = T('[data-delev]');
    if (de) {
      const ev = events[+de.dataset.delev];
      if (!await confirmSheet({ title: t('admin.remove'), text: ev.title, yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/events/delete', { id: ev.id }); toast(t('admin.done')); eventsView(box); } catch (er) { fail(er); }
      return;
    }
    if (T('[data-newbd]')) return bundleForm(box, null);
    const eb = T('[data-editbd]'); if (eb) return bundleForm(box, bundleList[+eb.dataset.editbd]);
    const db = T('[data-delbd]');
    if (db) {
      const b = bundleList[+db.dataset.delbd];
      if (!await confirmSheet({ title: t('admin.remove'), text: b.title, yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/bundles/delete', { id: b.id }); toast(t('admin.done')); bundlesView(box); } catch (er) { fail(er); }
      return;
    }
    const dy = T('[data-days]'); if (dy) { adays = +dy.dataset.days; return analyticsView(box); }
    if (T('[data-newch]')) return charForm(box, null);
    const ec = T('[data-editch]'); if (ec) return charForm(box, citems[+ec.dataset.editch]);
    if (T('[data-morech]')) { cpage++; loadChars(box, false); }
  });
}
