// WCAG 2.1 contrast for the colours the Air quality view actually uses.
// Tokens are read from the shipped stylesheet (src/ui/style.css), not retyped by hand.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const normalize = (p) => {
  const m = /^\/([a-zA-Z])\/(.*)$/.exec(String(p));
  return m ? `${m[1].toUpperCase()}:/${m[2]}` : String(p);
};
const ROOT = normalize(process.env.UI_ROOT || fileURLToPath(new URL('../../../../../../', import.meta.url)));
const css = readFileSync(`${ROOT}/src/ui/style.css`, 'utf8');

const token = (name) => {
  let from = 0;
  while (from <= css.length) {
    const at = css.indexOf(name, from);
    if (at < 0) break;
    const m = /^\s*:\s*(#[0-9a-fA-F]{3,8})/.exec(css.slice(at + name.length));
    if (m) return m[1];
    from = at + name.length;
  }
  throw new Error(`token ${name} not found`);
};
const hex = (h) => {
  const s = h.replace('#', '');
  const n = s.length === 3 ? s.split('').map((c) => c + c).join('') : s;
  return [0, 2, 4].map((i) => parseInt(n.slice(i, i + 2), 16));
};
const blend = (fg, alpha, bg) => fg.map((c, i) => Math.round(c * alpha + bg[i] * (1 - alpha)));
const lin = (c) => { const s = c / 255; return s <= 0.04045 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4); };
const lum = (rgb) => 0.2126 * lin(rgb[0]) + 0.7152 * lin(rgb[1]) + 0.0722 * lin(rgb[2]);
const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };

const bg = hex(token('--bg'));
const surface = hex(token('--surface'));
const panel = hex(token('--surface-2'));
const text = hex(token('--text'));
const text2 = hex(token('--text-2'));
const muted = hex(token('--muted'));
const danger = hex('#ff8a80');
const warn = hex('#f0b64a');
const amber = hex('#e0a326');
const green = hex('#2fbf71');
const dangerBg = blend(hex('#e0483a'), 0.10, surface);

const rows = [
  ['stat value, banner title', text, surface, 4.5],
  ['banner sub-text', text2, surface, 4.5],
  ['stat label / small note (.muted)', muted, surface, 4.5],
  ['card sub-text on a panel', muted, panel, 4.5],
  ['danger value .air-danger strong', danger, surface, 4.5],
  ['warning value .air-warn strong', warn, surface, 4.5],
  ['danger banner sub-text', text2, dangerBg, 4.5],
  ['voice dot (state indicator, non-text)', amber, surface, 3],
  ['answer left border (non-text)', green, surface, 3],
];

const out = [];
let failed = 0;
for (const [what, fg, b, min] of rows) {
  const r = ratio(fg, b);
  const ok = r >= min;
  if (!ok) failed++;
  out.push({ what, fg: '#' + fg.map((c) => c.toString(16).padStart(2, '0')).join(''), bg: '#' + b.map((c) => c.toString(16).padStart(2, '0')).join(''), ratio: Number(r.toFixed(2)), min, ok });
}
const asJson = process.argv.includes('--json');
if (asJson) console.log(JSON.stringify(out, null, 2));
else {
  console.log('| Element | Foreground | Background | Ratio | Required | Result |');
  console.log('| :--- | :--- | :--- | ---: | ---: | :--- |');
  for (const r of out) console.log(`| ${r.what} | ${r.fg} | ${r.bg} | ${r.ratio}:1 | ${r.min}:1 | ${r.ok ? 'PASS' : 'FAIL'} |`);
  console.log(`\n${out.length - failed}/${out.length} pass`);
}
process.exitCode = failed ? 1 : 0;
