// Rewards hub: lucky wheel, Watch & Earn (rewarded ads), referrals.
import { api, DEMO } from '../api.js';
import { S, setBalance } from '../state.js';
import { t, num, ago } from '../i18n.js';
import { openRedeem } from './redeem.js';
import { esc, icon, skeleton, errorHtml, toast, fail, hap, confetti, openLink, copyText, fmtClock } from '../ui.js';

const COLORS = ['#ff7aa8', '#ffc83d', '#5eead4', '#6ea8ff', '#b25bff', '#ff9f5a', '#42e6b0', '#ff5d6c', '#8fa8a0'];
let timers = [], rotation = 0, data = null, spinning = false;
const clearTimers = () => { timers.forEach(clearInterval); timers = []; };

/* ---------- wheel ---------- */
function drawWheel(cv, prizes) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2), s = 300;
  cv.width = cv.height = s * dpr;
  const c = cv.getContext('2d'); c.scale(dpr, dpr);
  const n = prizes.length, seg = Math.PI * 2 / n, cx = s / 2, r = s / 2 - 4;
  prizes.forEach((p, i) => {
    const a0 = -Math.PI / 2 + i * seg, a1 = a0 + seg;
    c.beginPath(); c.moveTo(cx, cx); c.arc(cx, cx, r, a0, a1); c.closePath();
    c.fillStyle = p === 0 ? '#59606b' : COLORS[i % COLORS.length]; c.fill();
    c.strokeStyle = 'rgba(255,255,255,.85)'; c.lineWidth = 2; c.stroke();
    c.save(); c.translate(cx, cx); c.rotate(a0 + seg / 2); c.textAlign = 'right'; c.textBaseline = 'middle';
    c.fillStyle = '#1b1530'; c.font = '800 17px system-ui, sans-serif';
    c.fillText(p === 0 ? '✕' : num(p), r - 16, 0); c.restore();
  });
  c.beginPath(); c.arc(cx, cx, r, 0, 7); c.strokeStyle = 'rgba(255,255,255,.9)'; c.lineWidth = 5; c.stroke();
}
function wheelHtml(w) {
  return `<div class="rcard wheel-card">
    <div class="rc-h"><span class="rc-ic">${icon('wheel', 22)}</span><div><h2>${esc(t('wheel.title'))}</h2><small>${esc(t('wheel.sub'))}</small></div></div>
    <div class="wheel"><i class="wheel-ptr"></i><div class="wheel-rot" id="wrot"><canvas id="wcv" width="300" height="300"></canvas></div><span class="wheel-hub">${icon('sparkle', 20)}</span></div>
    <button class="pill warm big" data-spin ${w.can_spin ? '' : 'disabled'}>${w.can_spin ? esc(t('wheel.spin')) : '✓ ' + esc(t('wheel.spun'))}</button>
    ${w.can_spin ? '' : `<p class="mute rc-note">${icon('clock', 14)} ${esc(t('wheel.next'))} <b data-cd="${Math.floor(w.seconds_to_reset)}">${fmtClock(w.seconds_to_reset)}</b></p>`}
    <p class="rc-result" id="wres" hidden></p></div>`;
}
function bindWheel(root) {
  const cv = root.querySelector('#wcv'); if (!cv) return;
  drawWheel(cv, data.wheel.prizes);
  const rot = root.querySelector('#wrot');
  rot.style.transform = `rotate(${rotation}deg)`;
  const btn = root.querySelector('[data-spin]');
  btn.onclick = async () => {
    if (spinning || btn.disabled) return;
    spinning = true; btn.disabled = true; btn.textContent = t('wheel.spinning'); hap('medium');
    let r;
    try { r = await api('/api/wheel/spin', {}); } catch (e) { spinning = false; fail(e); return load(root); }
    const n = data.wheel.prizes.length, segDeg = 360 / n;
    const jitter = (Math.random() - .5) * segDeg * .6;
    const spins = Math.ceil(rotation / 360) + 6;
    rotation = spins * 360 + (360 - ((r.index + .5) * segDeg + jitter));
    const lite = S.settings.fx === 'lite';
    rot.style.transition = `transform ${lite ? 1.2 : 4.6}s cubic-bezier(.12,.7,.1,1)`;
    rot.style.transform = `rotate(${rotation}deg)`;
    setTimeout(() => {
      spinning = false; rot.style.transition = 'none';
      rotation %= 360; rot.style.transform = `rotate(${rotation}deg)`;
      setBalance(r.balance); data.wheel = r.wheel;
      document.dispatchEvent(new CustomEvent('wc:refresh-me'));
      const res = root.querySelector('#wres');
      if (r.amount > 0) { hap('ok'); confetti(120); res.textContent = t('wheel.won', { n: num(r.amount) }) + (r.multiplier > 1 ? ' ×' + r.multiplier : ''); }
      else { hap('err'); res.textContent = t('wheel.lost'); }
      res.hidden = false;
      const card = root.querySelector('.wheel-card'); const keep = res.outerHTML;
      btn.disabled = true; btn.textContent = '✓ ' + t('wheel.spun');
      card.insertAdjacentHTML('beforeend', `<p class="mute rc-note">${icon('clock', 14)} ${esc(t('wheel.next'))} <b data-cd="${Math.floor(r.wheel.seconds_to_reset)}">${fmtClock(r.wheel.seconds_to_reset)}</b></p>`);
    }, lite ? 1300 : 4750);
  };
}

/* ---------- Watch & Earn ---------- */
let sdkPromise = null;
function loadSdk() {
  if (window.Adsgram) return Promise.resolve();
  if (sdkPromise) return sdkPromise;
  sdkPromise = new Promise((res, rej) => {
    const s = document.createElement('script'); s.src = 'https://sad.adsgram.ai/js/sad.min.js'; s.async = true;
    const to = setTimeout(() => rej(new Error('sdk timeout')), 9000);
    s.onload = () => { clearTimeout(to); res(); };
    s.onerror = () => { clearTimeout(to); sdkPromise = null; rej(new Error('sdk')); };
    document.head.appendChild(s);
  });
  return sdkPromise;
}
function demoAd() {
  return new Promise(resolve => {
    const el = document.createElement('div'); el.className = 'fakead';
    let left = 3;
    el.innerHTML = `<div class="fakead-in"><b>${esc(t('ads.demoTitle'))}</b><p>${esc(t('ads.demoSub'))}</p><div class="fakead-n" id="fan">${left}</div></div>`;
    document.body.appendChild(el);
    const iv = setInterval(() => { left--; const n = el.querySelector('#fan'); if (n) n.textContent = left; if (left <= 0) { clearInterval(iv); el.remove(); resolve(true); } }, 1000);
  });
}
async function playAd(blockId) {
  if (DEMO) return demoAd();
  await loadSdk();
  const ctrl = window.Adsgram.init({ blockId });
  try { const r = await ctrl.show(); return !!(r && r.done); } catch (r) { return !!(r && r.done); }
}
// Adsgram ka server callback ad khatam hone ke kuch second baad aa sakta hai,
// isliye 'ads_unconfirmed' par usi ticket se dobara claim karte hain.
async function claimAd(ticket) {
  for (let i = 0; ; i++) {
    try { return await api('/api/ads/claim', { ticket }); }
    catch (e) {
      if (e.code !== 'ads_unconfirmed' || i >= 7) throw e;
      await new Promise(r => setTimeout(r, 2000));
    }
  }
}
function adsHtml(a) {
  if (!a.enabled) return `<div class="rcard"><div class="rc-h"><span class="rc-ic">${icon('play', 22)}</span><div><h2>${esc(t('ads.title'))}</h2><small>${esc(t('ads.soonSub'))}</small></div></div><button class="pill ghost big" disabled>${esc(t('ads.soon'))}</button></div>`;
  const done = a.remaining <= 0;
  return `<div class="rcard"><div class="rc-h"><span class="rc-ic">${icon('play', 22)}</span><div><h2>${esc(t('ads.title'))}</h2><small>${esc(t('ads.sub', { n: num(a.reward) }))}</small></div>
    <span class="rc-badge">+${num(a.reward)}</span></div>
    <div class="bar lg"><i style="width:${Math.min(100, a.watched_today / Math.max(1, a.daily_limit) * 100)}%"></i></div>
    <p class="mute rc-note">${esc(t('ads.left', { a: a.remaining, b: a.daily_limit }))}</p>
    <button class="pill big" data-ad ${done || a.cooldown_left > 0 ? 'disabled' : ''}>${done ? esc(t('ads.limit')) : a.cooldown_left > 0 ? esc(t('ads.cooldown', { n: a.cooldown_left })) : icon('play', 18) + ' ' + esc(t('ads.watch', { n: num(a.reward) }))}</button></div>`;
}
function bindAds(root) {
  const btn = root.querySelector('[data-ad]'); if (!btn) return;
  const a = data.ads;
  if (a.cooldown_left > 0 && a.remaining > 0) {
    let left = a.cooldown_left;
    const iv = setInterval(() => {
      left--; const b = root.querySelector('[data-ad]');
      if (!b || !root.isConnected) return clearInterval(iv);
      if (left <= 0) { clearInterval(iv); a.cooldown_left = 0; b.disabled = false; b.innerHTML = icon('play', 18) + ' ' + esc(t('ads.watch', { n: num(a.reward) })); } else b.textContent = t('ads.cooldown', { n: left });
    }, 1000); timers.push(iv);
  }
  btn.onclick = async () => {
    if (btn.disabled) return;
    btn.disabled = true; btn.textContent = t('ads.loading');
    try {
      const st = await api('/api/ads/start', {});
      const shown = await playAd(a.block_id);
      if (!shown) { toast(t('ads.notDone'), true); return reset(); }
      const r = await claimAd(st.ticket);
      setBalance(r.balance); hap('ok'); confetti(60); toast(t('ads.got', { n: num(r.reward) }));
      data.ads = r.ads; document.dispatchEvent(new CustomEvent('wc:refresh-me'));
      root.querySelector('[data-ads-box]').innerHTML = adsHtml(r.ads); bindAds(root);
    } catch (e) { fail(e); reset(); }
    function reset() { const b = root.querySelector('[data-ad]'); if (b) { b.disabled = false; b.innerHTML = icon('play', 18) + ' ' + esc(t('ads.watch', { n: num(a.reward) })); } }
  };
}

/* ---------- referral ---------- */
function refHtml(r) {
  const link = r.links.app || r.links.bot;
  return `<div class="rcard"><div class="rc-h"><span class="rc-ic">${icon('users', 22)}</span><div><h2>${esc(t('ref.title'))}</h2><small>${esc(t('ref.sub', { a: num(r.reward_referrer), b: num(r.reward_invited) }))}</small></div></div>
    <div class="grid2 rstats"><div><b>${num(r.invited)}</b><small>${esc(t('ref.invited'))}</small></div><div><b>${icon('coin', 14)} ${num(r.earned)}</b><small>${esc(t('ref.earned'))}</small></div></div>
    ${link ? `<div class="reflink"><span class="ell">${esc(link.replace('https://', ''))}</span><button class="icon-btn" data-copy aria-label="${esc(t('ref.copy'))}">${icon('copy')}</button></div>
    <div class="grid2"><button class="pill ghost" data-copy>${icon('copy', 18)} ${esc(t('ref.copy'))}</button><button class="pill" data-share>${icon('share', 18)} ${esc(t('ref.share'))}</button></div>` : ''}
    <div class="sec" style="margin-top:16px"><h2 style="font-size:15px">${esc(t('ref.milestones'))}</h2></div>
    <div class="mile">${r.milestones.map(m => `<div class="${m.reached ? 'on' : ''}"><b>${m.n}</b><small>+${num(m.reward)}</small></div>`).join('')}</div>
    <div class="sec" style="margin-top:14px"><h2 style="font-size:15px">${esc(t('ref.recent'))}</h2></div>
    ${r.recent.length ? r.recent.map(x => `<div class="row" data-tg="${esc(x.id)}" role="button" tabindex="0"><span class="av">${esc((x.name || '?')[0].toUpperCase())}</span><span class="who ell">${esc(x.name)}</span><span class="mute" style="font-size:12px">${esc(ago(x.ts))}</span></div>`).join('') : `<p class="mute" style="text-align:center;padding:6px 0">${esc(t('ref.none'))}</p>`}</div>`;
}
function bindRef(root) {
  const link = data.referral.links.app || data.referral.links.bot;
  root.querySelectorAll('[data-copy]').forEach(b => { b.onclick = async () => { if (await copyText(link)) { hap('ok'); toast(t('ref.copied')); } }; });
  const sh = root.querySelector('[data-share]');
  if (sh) sh.onclick = () => openLink(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(t('ref.msg'))}`);
}

/* ---------- view ---------- */
function startTicker(root) {
  const iv = setInterval(() => {
    if (!root.isConnected) return clearInterval(iv);
    root.querySelectorAll('[data-cd]').forEach(el => { const l = Math.max(0, Number(el.dataset.cd) - 1); el.dataset.cd = l; el.textContent = fmtClock(l); if (l === 0 && !spinning) { clearInterval(iv); load(root); } });
  }, 1000); timers.push(iv);
}
function render(root) {
  clearTimers();
  root.innerHTML = `<h1>${esc(t('nav.rewards'))}</h1><p class="mute" style="margin:4px 0 12px">${esc(t('rw.sub'))}</p>
    ${wheelHtml(data.wheel)}<div data-ads-box>${adsHtml(data.ads)}</div>
    <button class="rdbar" data-redeem type="button"><span class="rc-ic">${icon('gift', 20)}</span><span><b>${esc(t('settings.redeem'))}</b><small>${esc(t('settings.redeemSub'))}</small></span>${icon('chev', 18)}</button>${refHtml(data.referral)}`;
  root.onclick = e => { if (e.target.closest('[data-redeem]')) openRedeem(); };
  bindWheel(root); bindAds(root); bindRef(root); startTicker(root);
}
async function load(root) {
  if (spinning) return;
  root.innerHTML = '<div class="sk" style="height:60px"></div><div class="sk" style="height:420px;margin-top:12px"></div>' + skeleton(2, 120);
  try { data = await api('/api/rewards'); render(root); }
  catch (e) { root.innerHTML = errorHtml(e); root.onclick = ev => { if (ev.target.closest('[data-act=retry]')) load(root); }; }
}
export function mount(root) { return load(root); }
