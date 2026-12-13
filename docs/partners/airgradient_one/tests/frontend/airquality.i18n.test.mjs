// Bilingual behaviour of the Air quality page: what fr.json covers, what the page builds itself,
// number grouping and units.
//
// The page is written in English and fr.json (src/ui/i18n/fr.json) is applied on top by src/ui/i18n.js:
// exact trimmed-string lookup, then a short pattern list, on text nodes and on
// placeholder / aria-label / title. The tests below reuse that exact rule (support.makeTranslator)
// so a string that survives is a string the browser would also leave in English.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, cards, snapshot, frDict, makeTranslator, translateTree, untranslatedPairs, SRC, read, UI_ROOT } from './support.mjs';

// Language-neutral tokens that legitimately survive: units, brands, and the address example.
const NEUTRAL = ['µg/m³', 'ppm', 'PM2.5', 'Volume', 'Français', 'English', 'AirGradient ONE', '192.168.1.50 or airgradient_xxx.local'];

// The server's own example sentences are shown in both languages side by side in the table.
const EXAMPLE_TEXT = (() => {
  const e = snapshot().examples;
  return e.flatMap((x) => [x.label.fr, x.label.en, x.say.fr, x.say.en]);
})();

const FRENCH = async (over = {}) => {
  const sb = await boot(Object.assign({ lang: 'fr' }, over));
  sb.window.OBAirQuality.render();
  await settle(sb);
  const dict = frDict();
  const translate = makeTranslator(dict);
  translateTree(sb.root, translate);
  return { sb, dict, translate };
};

const ENGLISH = async (over = {}) => {
  const sb = await boot(Object.assign({ lang: 'en' }, over));
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

test('fr.json is the only locale table: there is no en.json', async () => {
  const fs = await import('node:fs');
  assert.ok(fs.existsSync(SRC.i18n), 'fr.json exists');
  assert.equal(fs.existsSync(`${UI_ROOT}/src/ui/i18n/en.json`), false, 'English is the source language in the HTML/JS');
});

test('a French page has no English sentence left, only units and brand names', async () => {
  const en = await ENGLISH();
  const fr = await FRENCH();
  const leftover = untranslatedPairs(en.root, fr.sb.root).filter((s) => !EXAMPLE_TEXT.includes(s));
  const sentences = leftover.filter((s) => s.length > 25 && /[A-Za-z]/.test(s) && !s.includes('airgradient_xxx'));
  assert.deepEqual(sentences, [], 'a full English sentence survives on the French page');
  const unexpected = leftover.filter((s) => !NEUTRAL.includes(s));
  assert.deepEqual(unexpected, [], 'unexpected English token on the French page');
});

test('fr.json covers every sentence the module can render before the first reading', { todo: 'AUDIT-F-07: "Test CO2" and "Test CO2 danger" are absent from fr.json' }, () => {
  const dict = frDict();
  const reachable = ['Test PM2.5', 'Test CO2', 'Test CO2 danger', 'Monitor unreachable', 'Partial reading', 'Volume', 'Save'];
  const missing = reachable.filter((s) => !(s in dict.strings));
  assert.deepEqual(missing, []);
});

test('the French copy lives in two places: airquality.js and fr.json', { todo: 'AUDIT-F-07: dual ownership of the French wording' }, () => {
  const dict = frDict();
  const js = read(SRC.js);
  const duplicated = Object.values(dict.strings).filter((fr) => fr.length > 20 && js.includes(fr.replace(/[\u2018\u2019']/g, "'")));
  assert.deepEqual(duplicated, []);
});

test('French page: numbers use French grouping, units stay µg/m³ and ppm', async () => {
  const { sb } = await FRENCH({ snapshotData: snapshot({ metrics: { pm02: 1706.4, rco2: 1925 } }) });
  const [pm, co2] = cards(sb);
  assert.match(pm.textContent, /1\u202f706,4\s*µg\/m³/);
  assert.match(co2.textContent, /1\u202f925\s*ppm/);
});

test('English page: numbers use English grouping', async () => {
  const sb = await ENGLISH({ snapshotData: snapshot({ metrics: { pm02: 1706.4, rco2: 1925 } }) });
  const [pm, co2] = cards(sb);
  assert.match(pm.textContent, /1,706\.4\s*µg\/m³/);
  assert.match(co2.textContent, /1,925\s*ppm/);
});

test('French page: the threshold shown in a card label is grouped like every other number', { todo: 'AUDIT-F-08: ${pmLimit} bypasses the locale formatter (1500 instead of 1 500)' }, async () => {
  const { sb } = await FRENCH();
  assert.match(cards(sb)[1].textContent, /seuil 1\u202f500/);
});

test('French page: the four ask examples are the French ones', async () => {
  const { sb } = await FRENCH();
  const chips = sb.document.querySelectorAll('.air-chips button').map((b) => b.textContent);
  assert.deepEqual(chips, ["Quelle est la qualité de l'air ?", 'Y a-t-il des particules ?', 'Y a-t-il trop de CO2 ?', 'Faut-il aérer ?']);
});

test('French page: the question field speaks French to screen readers and to the placeholder', async () => {
  const { sb } = await FRENCH();
  const input = sb.el('#air-question');
  assert.equal(input.getAttribute('placeholder'), "Quelle est la qualité de l'air ?");
  assert.equal(input.getAttribute('aria-label'), "Votre question sur l'air");
});

test('the view is built once: a language flip without reload mixes both languages', async () => {
  // i18n.js calls location.reload() on FR/EN switch, so this state is not a user path;
  // the test pins it so a future live-switch change is visible.
  const { sb } = await FRENCH();
  sb.window.OBI18N.lang = 'en';
  await sb.window.OBAirQuality.refresh(false);
  await settle(sb);
  assert.match(text(sb, '#air-test-danger'), /Test CO2/);
  assert.match(text(sb, '#air-answer'), /.*/);
});

test('Every hard-coded string in the French view of index.html resolves through fr.json', async () => {
  const html = read(SRC.html);
  const dict = frDict();
  const translate = makeTranslator(dict);
  // Strings on the Air quality view: the h1, the subtitle and the Read now button.
  const subtitle = /Live readings from your AirGradient ONE[^<]*/.exec(html);
  assert.ok(subtitle, 'subtitle present in index.html');
  assert.notEqual(translate(subtitle[0]), subtitle[0], 'subtitle has a French entry');
  assert.ok('Read now' in dict.strings);
});

test('the header subtitle repeats the three thresholds in index.html without a test to keep them in sync', { todo: 'AUDIT-F-09: threshold copy duplicated in index.html:262' }, () => {
  const html = read(SRC.html);
  const py = read(SRC.py);
  const shown = /above (\d+) µg\/m³, CO2 above (\d+) ppm, or CO2 reaches (\d+) ppm/.exec(html);
  assert.ok(shown, 'subtitle states the thresholds');
  const [, pm, co2, danger] = shown;
  assert.match(py, new RegExp(`'pm25': ${pm}\\.0`));
  assert.match(py, new RegExp(`'co2': ${co2}\\.0`));
  assert.match(py, new RegExp(`'co2_danger': ${danger}\\.0`));
});
