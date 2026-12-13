// Profile share card: drawn on a canvas, then sent to the user's bot chat / shared / saved.
import { api, DEMO } from '../api.js';
import { S } from '../state.js';
import { t, num } from '../i18n.js';
import { esc, icon, openSheet, toast, fail, hap, safeUrl, initial } from '../ui.js';

const TIER = { common: '#9fb3ad', rare: '#4aa3ff', epic: '#b25bff', legendary: '#ffc83d', mythic: '#ff4fa3', event: '#42e6b0' };
const W = 1080, H = 1350;
function loadImg(url) {
  return new Promise(res => {
    const u = safeUrl(url); if (!u) return res(null);
    const im = new Image(); im.crossOrigin = 'anonymous'; im.referrerPolicy = 'no-referrer';
    const to = setTimeout(() => res(null), 6000);
    im.onload = () => { clearTimeout(to); res(im); };
    im.onerror = () => { clearTimeout(to); res(null); };
    im.src = u;
  });
}
const rr = (c, x, y, w, h, r) => { c.beginPath(); c.moveTo(x + r, y); c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r); c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath(); };
function fit(c, text, max) { let s = String(text); while (c.measureText(s).width > max && s.length > 3) s = s.slice(0, -2); return s === String(text) ? s : s + '…'; }

export async function buildCard() {
  const m = S.me, fav = (m.favourites || []).slice(0, 3);
  const css = getComputedStyle(document.documentElement);
  const ac = css.getPropertyValue('--accent').trim() || '#3f6a5b', ac2 = css.getPropertyValue('--accent2').trim() || '#ffc83d';
  const [photo, ...imgs] = await Promise.all([loadImg(m.photo), ...fav.map(f => loadImg(f.img))]);
  const cv = document.createElement('canvas'); cv.width = W; cv.height = H;
  const c = cv.getContext('2d');
  const g = c.createLinearGradient(0, 0, W, H); g.addColorStop(0, '#15121f'); g.addColorStop(1, '#0b0a12'); c.fillStyle = g; c.fillRect(0, 0, W, H);
  const glow = (x, y, r, col) => { const rg = c.createRadialGradient(x, y, 0, x, y, r); rg.addColorStop(0, col); rg.addColorStop(1, 'transparent'); c.fillStyle = rg; c.fillRect(0, 0, W, H); };
  glow(W * .85, 120, 620, ac + '99'); glow(60, H * .75, 560, ac2 + '55');
  c.textBaseline = 'alphabetic';
  c.fillStyle = '#fff'; c.font = '800 40px system-ui, sans-serif'; c.fillText('✦ ' + t('app.name').toUpperCase(), 72, 110);
  // avatar + name
  c.save(); c.beginPath(); c.arc(150, 260, 80, 0, 7); c.clip();
  if (photo) c.drawImage(photo, 70, 180, 160, 160); else { c.fillStyle = ac; c.fillRect(70, 180, 160, 160); c.fillStyle = '#fff'; c.font = '800 84px system-ui'; c.textAlign = 'center'; c.fillText(initial(m.name), 150, 288); c.textAlign = 'left'; }
  c.restore();
  c.strokeStyle = ac2; c.lineWidth = 6; c.beginPath(); c.arc(150, 260, 83, 0, 7); c.stroke();
  c.fillStyle = '#fff'; c.font = '800 68px system-ui, sans-serif'; c.fillText(fit(c, m.name, 740), 262, 252);
  c.fillStyle = 'rgba(255,255,255,.65)'; c.font = '600 34px system-ui, sans-serif'; c.fillText(m.username ? '@' + m.username : t('share.collector'), 264, 306);
  // stats
  const stats = [[num(m.balance), t('common.balance')], [num(m.waifus), t('home.waifus')], ['#' + num(m.rank), t('nav.ranks')], [num((m.daily || {}).streak || 0), t('profile.streak')]];
  stats.forEach((s, i) => {
    const x = 72 + i * 236;
    rr(c, x, 400, 220, 150, 28); c.fillStyle = 'rgba(255,255,255,.08)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 2; c.stroke();
    c.textAlign = 'center'; c.fillStyle = '#fff'; c.font = '800 44px system-ui'; c.fillText(fit(c, s[0], 196), x + 110, 470);
    c.fillStyle = 'rgba(255,255,255,.6)'; c.font = '600 26px system-ui'; c.fillText(fit(c, s[1], 196), x + 110, 518); c.textAlign = 'left';
  });
  // favourites
  c.fillStyle = ac2; c.font = '800 34px system-ui'; c.fillText('★ ' + t('profile.showcase').toUpperCase(), 72, 640);
  const cw = 296, chh = 440;
  fav.forEach((f, i) => {
    const x = 72 + i * (cw + 40), y = 672, col = TIER[f.tier] || TIER.common;
    c.save(); rr(c, x, y, cw, chh, 30); c.clip();
    if (imgs[i]) { const im = imgs[i], k = Math.max(cw / im.width, chh / im.height); c.drawImage(im, x + (cw - im.width * k) / 2, y + (chh - im.height * k) / 2, im.width * k, im.height * k); }
    else { const pg = c.createLinearGradient(x, y, x + cw, y + chh); pg.addColorStop(0, col); pg.addColorStop(1, '#1b1730'); c.fillStyle = pg; c.fillRect(x, y, cw, chh); c.fillStyle = 'rgba(255,255,255,.85)'; c.font = '800 120px system-ui'; c.textAlign = 'center'; c.fillText(initial(f.name), x + cw / 2, y + chh / 2 + 40); c.textAlign = 'left'; }
    const sh = c.createLinearGradient(0, y + chh - 150, 0, y + chh); sh.addColorStop(0, 'transparent'); sh.addColorStop(1, 'rgba(0,0,0,.85)'); c.fillStyle = sh; c.fillRect(x, y + chh - 150, cw, 150);
    c.fillStyle = '#fff'; c.font = '800 30px system-ui'; c.fillText(fit(c, f.name, cw - 28), x + 16, y + chh - 50);
    c.fillStyle = 'rgba(255,255,255,.75)'; c.font = '600 22px system-ui'; c.fillText(fit(c, f.rarity, cw - 28), x + 16, y + chh - 18);
    c.restore();
    c.lineWidth = 7; c.strokeStyle = col; rr(c, x, y, cw, chh, 30); c.stroke();
  });
  if (!fav.length) { c.fillStyle = 'rgba(255,255,255,.5)'; c.font = '600 34px system-ui'; c.fillText(t('profile.addFav'), 72, 760); }
  c.fillStyle = 'rgba(255,255,255,.55)'; c.font = '700 32px system-ui'; c.textAlign = 'center';
  c.fillText(m.bot ? `t.me/${m.bot}` : t('app.name'), W / 2, H - 70); c.textAlign = 'left';
  return cv;
}

export async function openShareCard() {
  const h = openSheet(`<h3>${esc(t('share.title'))}</h3><div class="sharebox" id="shb"><div class="sk" style="aspect-ratio:4/5"></div><p class="mute" style="text-align:center;margin-top:8px">${esc(t('share.make'))}</p></div>`, { cls: 'full', label: t('share.title') });
  let cv;
  try { cv = await buildCard(); } catch (e) { h.close(); return fail(e); }
  const url = cv.toDataURL('image/jpeg', 0.86);
  const blob = await new Promise(r => cv.toBlob(r, 'image/jpeg', 0.86));
  const box = h.el.querySelector('#shb'); if (!box) return;
  box.innerHTML = `<img class="sharepv" src="${url}" alt="">
    <button class="pill big" data-send>${icon('share', 18)} ${esc(t('share.send'))}</button>
    <button class="pill ghost big" data-save style="margin-top:8px">${icon('download', 18)} ${esc(t('share.save'))}</button>`;
  box.querySelector('[data-send]').onclick = async e => {
    const b = e.currentTarget; b.disabled = true;
    try { await api('/api/share/card', { image: url }); hap('ok'); toast(t('share.sent')); h.close(); } catch (er) { b.disabled = false; fail(er); }
  };
  box.querySelector('[data-save]').onclick = async () => {
    const file = new File([blob], 'waifu-catcher-profile.jpg', { type: 'image/jpeg' });
    try { if (navigator.canShare && navigator.canShare({ files: [file] })) { await navigator.share({ files: [file] }); return; } } catch (e) { if (e && e.name === 'AbortError') return; }
    const a = document.createElement('a'); a.href = url; a.download = 'waifu-catcher-profile.jpg'; document.body.appendChild(a); a.click(); a.remove();
  };
}
