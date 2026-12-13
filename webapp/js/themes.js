import { S } from './state.js';
const tg = window.Telegram && window.Telegram.WebApp;
// sw = [bg, surface, accent, accent2] used for preview swatches
export const THEMES = [
  { id: 'auto', sw: ['#e9efea', '#182723', '#243f38', '#b3c46a'], font: 'Unbounded' },
  { id: 'sage', sw: ['#e9efea', '#f4f7f2', '#243f38', '#b3c46a'], font: 'Unbounded' },
  { id: 'sakura', sw: ['#fdeef3', '#fff7fa', '#d6457a', '#ffb3cd'], font: 'Playfair Display' },
  { id: 'midnight', sw: ['#0b1020', '#131a33', '#6ea8ff', '#9d8bff'], font: 'Playfair Display' },
  { id: 'neon', sw: ['#09060f', '#150f24', '#00f0ff', '#ff2bd6'], font: 'Orbitron' },
  { id: 'sunset', sw: ['#fff2e4', '#fffaf4', '#e4572e', '#ffb347'], font: 'Fredoka' },
  { id: 'amoled', sw: ['#000000', '#0e0e10', '#b388ff', '#5eead4'], font: 'Unbounded' },
];
export function applyTheme(id) {
  let eff = id;
  if (!THEMES.some(t => t.id === id)) eff = 'auto';
  if (eff === 'auto') {
    const dark = tg && tg.colorScheme ? tg.colorScheme === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
    eff = dark ? 'sage-dark' : 'sage';
  }
  document.documentElement.dataset.theme = eff;
  requestAnimationFrame(() => {
    const bg = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
    const m = document.querySelector('meta[name=theme-color]');
    if (m && bg) m.content = bg;
    try { if (tg && bg) { tg.setHeaderColor && tg.setHeaderColor(bg); tg.setBackgroundColor && tg.setBackgroundColor(bg); } } catch (e) { /* old client */ }
  });
}
export const FX = ['full', 'shimmer', 'sparkle', 'ring', 'lite'];
export function applyFx(fx) { document.documentElement.dataset.fx = FX.includes(fx) ? fx : 'full'; }
// Telegram fullscreen (Bot API 8.0+). Only works inside Telegram.
const DEMO_UI = new URLSearchParams(location.search).get('demo') === '1';
export const inTelegram = () => !!(tg && tg.initData) || DEMO_UI;
export const canFullscreen = () => !!(tg && tg.initData && typeof tg.requestFullscreen === 'function');
export function applyFullscreen(on) {
  if (!canFullscreen()) return;
  try {
    if (on && !tg.isFullscreen) tg.requestFullscreen();
    else if (!on && tg.isFullscreen && tg.exitFullscreen) tg.exitFullscreen();
  } catch (e) { /* not allowed / old client */ }
}
// keep header/nav out from under the status bar & gesture bar (also in fullscreen)
export function applySafeArea() {
  const r = document.documentElement.style;
  const a = (tg && tg.safeAreaInset) || {}, c = (tg && tg.contentSafeAreaInset) || {};
  r.setProperty('--sa-top', ((a.top || 0) + (c.top || 0)) + 'px');
  r.setProperty('--sa-bottom', (a.bottom || 0) + 'px');
}
export function watchTelegram() {
  if (!tg || !tg.onEvent) return;
  ['safeAreaChanged', 'contentSafeAreaChanged', 'fullscreenChanged', 'viewportChanged'].forEach(ev => { try { tg.onEvent(ev, applySafeArea); } catch (e) { /* old client */ } });
  applySafeArea();
}
export function applyAll() { applyTheme(S.settings.theme); applyFx(S.settings.fx); }
