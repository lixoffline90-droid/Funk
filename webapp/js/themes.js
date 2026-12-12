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
export function applyFx(fx) { document.documentElement.dataset.fx = fx === 'lite' ? 'lite' : 'full'; }
export function applyAll() { applyTheme(S.settings.theme); applyFx(S.settings.fx); }
