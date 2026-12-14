// Profile styles: colours for the profile header, public profile and share card.
export const PS = {
  default: null,
  sakura: { c: ['#ff9ac1', '#d6468b', '#7a1f5c'], ink: '#fff', frame: '#ffe0ef' },
  midnight: { c: ['#2a3f8f', '#10163f', '#3b2a7a'], ink: '#fff', frame: '#9fb4ff' },
  sunset: { c: ['#ffa05a', '#e4572e', '#7a2b6b'], ink: '#fff', frame: '#ffe1b0' },
  aurora: { c: ['#2de2b0', '#1b7f9e', '#5b3fd6'], ink: '#fff', frame: '#b9fff0' },
  royal: { c: ['#8a5be8', '#3b1f87', '#16093f'], ink: '#fff', frame: '#e1c8ff' },
  gold: { c: ['#ffd76a', '#c9921a', '#6b4308'], ink: '#2b1a00', frame: '#fff1b8' },
  galaxy: { c: ['#3a2584', '#6a2bb5', '#07061a'], ink: '#fff', frame: '#d6b8ff', stars: true },
  neon: { c: ['#00f0ff', '#7a00ff', '#ff00a8'], ink: '#fff', frame: '#ffffff' },
  diamond: { c: ['#c8f7ff', '#6ea8ff', '#9a7bff'], ink: '#10223d', frame: '#ffffff' },
};
export const PS_IDS = Object.keys(PS);
export function psCss(id) {
  const p = PS[id];
  if (!p) return '';
  const stars = p.stars ? 'radial-gradient(1.5px 1.5px at 20% 30%,#fff,transparent),radial-gradient(1px 1px at 70% 20%,#fff,transparent),radial-gradient(1.5px 1.5px at 85% 70%,#fff,transparent),radial-gradient(1px 1px at 40% 80%,#fff,transparent),' : '';
  return `background:${stars}linear-gradient(135deg,${p.c[0]},${p.c[1]} 55%,${p.c[2]});color:${p.ink};--frame:${p.frame}`;
}
export const psAttr = id => (PS[id] ? ` style="${psCss(id)}" data-ps="${id}"` : '');
