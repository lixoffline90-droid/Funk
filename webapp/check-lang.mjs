// Dev check: every language must have exactly the same keys as en.js, and every key used in js/ must exist.
// Run: node webapp/check-lang.mjs
import { readFileSync, readdirSync } from 'fs';
import { fileURLToPath, pathToFileURL } from 'url';
import { join, dirname } from 'path';
const root = dirname(fileURLToPath(import.meta.url));
const codes = readdirSync(join(root, 'lang')).filter(f => f.endsWith('.js')).map(f => f.slice(0, -3));
const load = async c => (await import(pathToFileURL(join(root, 'lang', c + '.js')).href)).default;
const en = await load('en'), enKeys = Object.keys(en);
let bad = 0;
for (const c of codes.filter(c => c !== 'en')) {
  const d = await load(c), k = Object.keys(d);
  const miss = enKeys.filter(x => !(x in d)), extra = k.filter(x => !(x in en));
  const ph = enKeys.filter(x => x in d && (en[x].match(/\{\w+\}/g) || []).sort().join() !== (d[x].match(/\{\w+\}/g) || []).sort().join());
  const empty = k.filter(x => !String(d[x]).trim());
  if (miss.length || extra.length || ph.length || empty.length) { bad++; console.log(`✗ ${c}`, { miss, extra, placeholders: ph, empty }); } else console.log(`✓ ${c} (${k.length} keys)`);
}
// static usage scan
const files = [];
(function walk(d) { for (const f of readdirSync(d, { withFileTypes: true })) f.isDirectory() ? walk(join(d, f.name)) : f.name.endsWith('.js') && files.push(join(d, f.name)); })(join(root, 'js'));
const used = new Set();
for (const f of files) for (const m of readFileSync(f, 'utf8').matchAll(/\bt\('([\w.]+)'/g)) used.add(m[1]);
const undefinedKeys = [...used].filter(k => !(k in en) && !k.endsWith('.'));
if (undefinedKeys.length) { bad++; console.log('✗ keys used in code but missing in en.js:', undefinedKeys); }
console.log(bad ? 'FAILED' : 'All language files are consistent.');
process.exit(bad ? 1 : 0);
