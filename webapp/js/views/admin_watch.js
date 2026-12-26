// Admin: Mail composer and the Security (suspicious activity) page. Mounted by admin.js into #ad-body.
import { api } from '../api.js';
import { t, num, ago } from '../i18n.js';
import { esc, icon, skeleton, errorHtml, emptyHtml, openSheet, toast, fail, hap, confirmSheet } from '../ui.js';
import { mailItem, KINDS } from './mail.js';

let mails = [];
export async function mailAdminView(box) {
  box.innerHTML = skeleton(3, 90).replace('grid2', 'stack');
  try {
    mails = (await api('/api/admin/mail')).items;
    box.innerHTML = `<button class="pill big" data-newmail>${icon('plus', 16)} ${esc(t('mail.compose'))}</button>
      <div class="maillist" style="margin-top:12px">${mails.length ? mails.map((m, i) => `<div class="mailrow">${mailItem({ ...m, new: false })}<button class="icon-btn" data-delmail="${i}" aria-label="${esc(t('admin.remove'))}">${icon('trash', 16)}</button></div>`).join('') : emptyHtml(t('mail.empty'))}</div>`;
  } catch (e) { box.innerHTML = errorHtml(e); box.querySelector('[data-act=retry]').onclick = () => mailAdminView(box); }
}
function mailForm(box) {
  const h = openSheet(`<h3>${esc(t('mail.compose'))}</h3>
    <label class="fld"><span>${esc(t('mail.f.title'))}</span><input class="input" id="m-title" maxlength="80"></label>
    <label class="fld"><span>${esc(t('mail.f.body'))}</span><textarea class="input" id="m-body" rows="5" maxlength="1500"></textarea></label>
    <div class="seg sm">${Object.keys(KINDS).map((k, i) => `<button data-mk="${k}" aria-pressed="${i === 0}">${esc(t('mail.k.' + k))}</button>`).join('')}</div>
    <div class="grid2"><label class="fld"><span>${esc(t('mail.f.link'))}</span><input class="input" id="m-link" placeholder="https://… / tab:shop"></label>
    <label class="fld"><span>${esc(t('mail.f.label'))}</span><input class="input" id="m-label" maxlength="24"></label></div>
    <label class="fld"><span>${esc(t('mail.f.image'))}</span><input class="input" id="m-img" placeholder="https://…"></label>
    <div class="grid2"><label class="fld"><span>${esc(t('mail.f.days'))}</span><input class="input" id="m-days" type="number" min="0" max="365" value="0"></label>
    <label class="fld chk"><input type="checkbox" id="m-pin"> <span>${esc(t('mail.f.pin'))}</span></label></div>
    <button class="pill big" data-send>${esc(t('mail.send'))}</button>`, { cls: 'full', label: t('mail.compose') });
  let kind = 'news';
  const f = id => h.el.querySelector('#' + id);
  h.el.onclick = async e => {
    const k = e.target.closest('[data-mk]');
    if (k) { kind = k.dataset.mk; h.el.querySelectorAll('[data-mk]').forEach(x => x.setAttribute('aria-pressed', String(x === k))); return; }
    const s = e.target.closest('[data-send]'); if (!s) return;
    s.disabled = true;
    try {
      await api('/api/admin/mail/send', { title: f('m-title').value.trim(), body: f('m-body').value.trim(), kind, link: f('m-link').value.trim(), label: f('m-label').value.trim(), image: f('m-img').value.trim(), days: Math.max(0, Math.floor(+f('m-days').value || 0)), pinned: f('m-pin').checked });
      hap('ok'); toast(t('mail.sent')); h.close(); mailAdminView(box);
    } catch (er) { s.disabled = false; fail(er); }
  };
}

let wdays = 7;
export async function watchView(box) {
  box.innerHTML = skeleton(3, 110).replace('grid2', 'stack');
  try {
    const [s, g] = await Promise.all([api('/api/admin/suspicious'), api('/api/admin/groups?days=' + wdays)]);
    const sev = n => n >= 70 ? 'hi' : n >= 40 ? 'mid' : 'lo';
    box.innerHTML = `<div class="rcard"><h2 class="ch-t">${icon('alert', 16)} ${esc(t('watch.title'))}</h2><p class="mute" style="margin:0 0 10px">${esc(t('watch.sub', { n: num(s.earn_limit) }))}</p>
      ${s.items.length ? s.items.map(u => `<div class="susp ${sev(u.score)}"><div class="sh"><b class="ell" data-tg="${esc(u.id)}" role="button" tabindex="0">${esc(u.name)} ›</b><span class="sc">${u.score}</span></div>
        <small class="mute">${u.username ? '@' + esc(u.username) + ' · ' : ''}ID ${u.id} · ${icon('coin', 12)} ${num(u.balance)}</small>
        <ul>${u.reasons.map(r => `<li><b>${esc(t('watch.k.' + r.kind) === 'watch.k.' + r.kind ? r.text : t('watch.k.' + r.kind))}</b> ${r.kind === 'earn' ? '+' : '×'}${num(r.n)}${r.detail ? ` <em class="mute" style="font-style:normal">${esc(r.detail)}</em>` : ''}</li>`).join('')}</ul>
        <div class="grid2"><button class="pill ghost sm" data-wban="${u.id}" data-name="${esc(u.name)}">${icon('lock', 14)} ${esc(t('admin.ban'))}</button><button class="pill ghost sm" data-wok="${u.id}">${icon('check', 14)} ${esc(t('watch.ok'))}</button></div></div>`).join('') : `<div class="empty"><b>${esc(t('watch.clean'))}</b></div>`}</div>
      <div class="rcard"><h2 class="ch-t">${icon('users', 16)} ${esc(t('watch.groups'))}</h2>
        <div class="chips">${[1, 7, 30].map(n => `<button class="chip" data-wd="${n}" aria-pressed="${n === wdays}">${esc(t('admin.an.days', { n }))}</button>`).join('')}</div>
        <p class="mute" style="margin:2px 0 8px">${esc(t('watch.totals', { s: num(g.total_spawns), c: num(g.total_caught) }))}</p>
        ${g.items.length ? g.items.map((r, i) => `<div class="kv"><span class="ell"><em class="mute" style="font-style:normal">${i + 1}.</em> ${esc(r.title)}</span><b>${num(r.spawns)} <small class="mute">· ${r.rate}%</small></b></div>`).join('') : emptyHtml(t('admin.none'))}</div>`;
  } catch (e) { box.innerHTML = errorHtml(e); box.querySelector('[data-act=retry]').onclick = () => watchView(box); }
}

export function bindWatch(box) {
  if (box.__watch) return; box.__watch = true;
  box.addEventListener('click', async e => {
    const T = s => e.target.closest(s);
    if (T('[data-newmail]')) return mailForm(box);
    const dm = T('[data-delmail]');
    if (dm) {
      const m = mails[+dm.dataset.delmail];
      if (!await confirmSheet({ title: t('admin.remove'), text: m.title, yes: t('admin.remove'), danger: true })) return;
      try { await api('/api/admin/mail/delete', { id: m.id }); toast(t('admin.done')); mailAdminView(box); } catch (er) { fail(er); } return;
    }
    const wb = T('[data-wban]');
    if (wb) {
      if (!await confirmSheet({ title: t('admin.ban'), text: wb.dataset.name, yes: t('admin.ban'), danger: true })) return;
      try { await api('/api/admin/user/ban', { id: +wb.dataset.wban, ban: true }); toast(t('admin.done')); watchView(box); } catch (er) { fail(er); } return;
    }
    const wo = T('[data-wok]');
    if (wo) { try { await api('/api/admin/suspicious/dismiss', { id: +wo.dataset.wok }); hap('ok'); watchView(box); } catch (er) { fail(er); } return; }
    const wd = T('[data-wd]'); if (wd) { wdays = +wd.dataset.wd; watchView(box); }
  });
}
