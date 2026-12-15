// Mailbox: announcements from the admins.
import { api } from '../api.js';
import { S } from '../state.js';
import { t, ago } from '../i18n.js';
import { esc, icon, safeUrl, openSheet, skeleton, errorHtml, emptyHtml, openLink } from '../ui.js';

export const KINDS = { news: 'sparkle', event: 'gift', update: 'refresh', gift: 'gift', warning: 'alert' };
export const mailItem = m => `<article class="mail k-${esc(m.kind)}${m.new ? ' new' : ''}${m.pinned ? ' pinned' : ''}">
    <span class="mxi">${icon(KINDS[m.kind] || 'mail', 20)}</span>
    <div class="mxb"><div class="mxt"><b>${esc(m.title)}</b>${m.new ? `<i class="nw">${esc(t('mail.new'))}</i>` : ''}</div>
      <small class="mute">${m.pinned ? icon('pin', 11) + ' ' : ''}${esc(t('mail.k.' + m.kind))} · ${esc(ago(m.created_at))}</small>
      ${safeUrl(m.image) ? `<img class="mimg" src="${esc(safeUrl(m.image))}" alt="" loading="lazy" referrerpolicy="no-referrer">` : ''}
      <p>${esc(m.body)}</p>
      ${m.link ? `<button class="pill sm" data-ml="${esc(m.link)}">${esc(m.label || t('mail.open'))}</button>` : ''}</div></article>`;

export async function openMail() {
  const h = openSheet(skeleton(3, 96).replace('grid2', 'stack'), { cls: 'full', label: t('mail.title') });
  try {
    const r = await api('/api/mail');
    h.el.innerHTML = `<h3>${icon('mail', 20)} ${esc(t('mail.title'))}</h3>
      <div class="maillist">${r.items.length ? r.items.map(mailItem).join('') : emptyHtml(t('mail.empty'), t('mail.emptySub'))}</div>`;
    if (r.unread || S.me.mail_unread) {
      api('/api/mail/read', {}).then(() => { S.me.mail_unread = 0; document.dispatchEvent(new CustomEvent('wc:me')); }).catch(() => {});
    }
  } catch (e) { h.el.innerHTML = errorHtml(e); }
  h.el.onclick = e => {
    const b = e.target.closest('[data-ml]'); if (!b) return;
    const l = b.dataset.ml;
    h.close();
    if (l.startsWith('tab:')) document.dispatchEvent(new CustomEvent('wc:go', { detail: { tab: l.slice(4) } }));
    else openLink(l);
  };
}
