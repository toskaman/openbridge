// Spec-to-code traceability for docs/AIR_QUALITY.md, restricted to the claims a page can satisfy.
// Each test names the sentence it checks so the AUDIT.md table can cite it.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, snapshot, alert, SRC, read, UI_ROOT } from './support.mjs';

const DOCS = `${UI_ROOT}/docs/AIR_QUALITY.md`;
const py = () => read(SRC.py);
const server = () => read(SRC.server);
const js = () => read(SRC.js);

const rendered = async (opts = {}) => {
  const sb = await boot(opts);
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

test('docs:51 "three sample sentences in examples" — the API returns three labelled examples', async () => {
  const snap = snapshot();
  assert.equal(snap.examples.length, 3);
  for (const e of snap.examples) {
    assert.ok(e.label.fr && e.label.en && e.say.fr && e.say.en, 'each example has a bilingual label and sentence');
    assert.equal(e.example, true);
  }
  const sb = await rendered();
  assert.equal(sb.document.querySelectorAll('#air-examples tr').length, 3);
});

test('docs:11-15 thresholds match src/airquality.py THRESHOLDS', () => {
  const src = py();
  assert.match(src, /THRESHOLDS = \{'pm25': 500\.0, 'co2': 1500\.0, 'co2_danger': 1800\.0\}/);
  const docs = read(DOCS);
  assert.match(docs, /PM2\.5 \*\*above 500 µg\/m³\*\* \| warning/);
  assert.match(docs, /CO2 \*\*above 1500 ppm\*\* \| warning/);
  assert.match(docs, /CO2 \*\*1800 ppm or more\*\* \| danger/);
});

test('docs:21-23 "5 % below its threshold" matches RELEASE_RATIO', () => {
  assert.match(py(), /RELEASE_RATIO = 0\.95/);
  assert.match(read(DOCS), /ends 5 % below its threshold/);
});

test('docs:66 "Test PM2.5, Test CO2 1500, Test CO2 1800" — the three buttons exist with server thresholds', async () => {
  const sb = await rendered();
  const labels = sb.document.querySelectorAll('.air-tests button').map((b) => b.textContent);
  assert.deepEqual(labels, ['Test PM2.5', 'Test CO2 1500', 'Test CO2 1800']);
});

test('docs:67 "the test is labelled TEST" — the only output of a TEST press starts with TEST', async () => {
  const sentence = { fr: 'x', en: 'Sentence.' };
  const sb = await rendered({ overrides: {
    '/api/airquality/test': () => ({ json: { simulated: true, alert: { title: { fr: 'T', en: 'PM2.5 alert' }, say: sentence } } }),
    '/api/voice/say': () => ({ json: { queued: true } }),
  } });
  sb.document.querySelectorAll('.air-tests button')[0].click();
  await settle(sb);
  assert.match(text(sb, '#air-test-out'), /^TEST · /);
});

test('docs:63 "Mute voice button at the top of the page" — it is the first block of the view', async () => {
  const sb = await rendered();
  assert.equal(sb.el('#air-root').childNodes[0].id, 'air-voicebar');
  assert.equal(sb.el('#air-voice-toggle').tagName, 'BUTTON');
});

test('docs:59-60 "the OpenBridge process speaks, not the browser tab" — the page never plays audio', () => {
  const src = js();
  assert.doesNotMatch(src, /new Audio\(|\.play\(\)|speechSynthesis/);
  assert.match(src, /\/api\/voice\/say/);
});

test('docs:116-117 the voice API used by the page is the documented one', () => {
  const src = js();
  for (const route of ['/api/voice', '/api/voice/settings', '/api/voice/say']) assert.ok(src.includes(route), route);
  const pySrc = server();
  for (const route of ['/api/voice', '/api/voice/settings', '/api/voice/say', '/api/voice/stop']) assert.ok(pySrc.includes(`'${route}'`), route);
});

test('docs:113 the settings route accepts exactly the fields the page sends', () => {
  const pySrc = server();
  assert.match(pySrc, /for k in \('host', 'enabled', 'poll_s', 'repeat_s', 'phone_alerts'\) if k in body/);
  const src = js();
  assert.match(src, /saveSettings\(\{ host: host\.value\.trim\(\), poll_s: Number\(poll\.value\), phone_alerts: phone\.checked \}\)/);
});

test('docs:114 the three test scenarios are the ones the API accepts', async () => {
  assert.match(server(), /samples = \{'pm25': \{'pm02': 560\.0\}, 'co2': \{'rco2': 1650\.0\}, 'co2_danger': \{'rco2': 1925\.0\}\}/);
  const sb = await rendered();
  for (const button of sb.document.querySelectorAll('.air-tests button')) button.click();
  await settle(sb);
  const posted = sb.calls.filter((c) => c.path === '/api/airquality/test').map((c) => c.body.scenario);
  assert.deepEqual(posted, ['pm25', 'co2', 'co2_danger']);
});

test('docs:48 "100 phrasings" is the number of questions in the phrase list', () => {
  const phrases = read(`${SRC.py.replace(/airquality\.py$/, 'airquality_phrases.py')}`);
  const count = (phrases.match(/^\s{4}\("/gm) || []).length;
  assert.equal(count, 100);
});

test('docs:57 "the page shows the last PM2.5, CO2, the read time and the address" — the address of a discovered monitor is not shown', { todo: 'AUDIT-F-03: snapshot.host (mDNS result) is never rendered' }, async () => {
  const sb = await rendered({ snapshotData: snapshot({ host: '192.168.1.77', config: { host: '', enabled: true, poll_s: 15, repeat_s: 300, phone_alerts: true } }) });
  assert.match(text(sb, '#air-root'), /192\.168\.1\.77/);
});

test('docs:57-58 an address typed by the owner is shown back in the Address field', async () => {
  const sb = await rendered({ snapshotData: snapshot({ config: { host: '192.168.1.50', enabled: true, poll_s: 15, repeat_s: 300, phone_alerts: true } }) });
  assert.equal(sb.el('#air-host').value, '192.168.1.50');
});

test('docs:128-132 limits: one monitor, and the page keeps no long-term history', () => {
  const src = js();
  assert.doesNotMatch(src, /localStorage\.setItem\(.*history|chart|sparkline/i);
  assert.match(read(DOCS), /One monitor per OpenBridge instance/);
  assert.match(read(DOCS), /There is no long-term air quality log yet/);
});
