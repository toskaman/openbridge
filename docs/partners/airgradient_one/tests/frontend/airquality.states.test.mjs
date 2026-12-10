// State handling of the Air quality page: loading, no device, offline, stale, error, alerts, disabled polling.
// Every assertion runs the shipped src/ui/airquality.js in a DOM shim; nothing here is a copy of the page.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, cards, snapshot, alert, rejections } from './support.mjs';

const rendered = async (opts) => {
  const sb = await boot(opts);
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

test('loading: the first paint is a named wait state, not a blank card', async () => {
  const sb = await boot({});
  const banner = sb.el('#air-banner');
  assert.equal(banner.getAttribute('role'), 'status');
  assert.equal(banner.getAttribute('aria-live'), 'polite');
  assert.match(banner.textContent, /Waiting for the first reading/);
  assert.equal(sb.el('#air-stats').childNodes.length, 0);
});

test('happy path: PM2.5, CO2 and the read age come from the server snapshot', async () => {
  const sb = await rendered({});
  const [pm, co2, read] = cards(sb);
  assert.match(pm.textContent, /^PM2\.5\s*12\.4\s*µg\/m³/);
  assert.match(co2.textContent, /^CO2\s*640\s*ppm/);
  assert.match(read.textContent, /^Read\s*4\s*s/);
  assert.match(text(sb, '#air-banner'), /^Air is fine/);
  assert.equal(sb.el('#air-banner').className, 'air-banner air-ok');
});

test('thresholds displayed are the server thresholds, not a copy in the page', async () => {
  const sb = await rendered({ snapshotData: snapshot({ thresholds: { pm25: 400, co2: 1200, co2_danger: 2500 } }) });
  assert.match(cards(sb)[0].textContent, /limit 400/);
  assert.match(text(sb, '#air-test-co2'), /1200/);
  assert.match(text(sb, '#air-test-danger'), /2500/);
});

test('warning level: a PM2.5 breach says so in words beside the number', async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 640, rco2: 500 }, alerts: [alert('pm25', 'warning', 640)], state: 'warning' }) });
  const [pm] = cards(sb);
  assert.match(pm.textContent, /above 500: vape or smoke/);
  assert.match(text(sb, '#air-banner'), /PM2\.5 alert/);
});

test('warning level uses the warning colour class, never the danger class', { todo: 'AUDIT-F-05: PM2.5 warning is painted with .air-danger' }, async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 640, rco2: 500 }, alerts: [alert('pm25', 'warning', 640)], state: 'warning' }) });
  assert.equal(cards(sb)[0].className.trim(), 'stat air-warn');
});

test('danger level: CO2 at or above 1800 shows the danger banner and sentence', async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 20, rco2: 1925 }, alerts: [alert('co2', 'danger', 1925)], state: 'danger' }) });
  const banner = sb.el('#air-banner');
  assert.equal(banner.className, 'air-banner air-danger');
  assert.match(banner.textContent, /CO2 danger · danger/);
  const [, co2] = cards(sb);
  assert.equal(co2.className, 'stat air-danger');
  assert.match(co2.textContent, /1,925\s*ppm/);
});

test('two alerts at once: the banner leads with the worst and keeps both sentences', async () => {
  const alerts = [alert('co2', 'danger', 1925), alert('pm25', 'warning', 640)];
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 640, rco2: 1925 }, alerts, state: 'danger' }) });
  const body = text(sb, '#air-banner');
  assert.match(body, /CO2 danger/);
  assert.ok(body.includes(alerts[0].text.en), 'danger sentence present');
  assert.ok(body.includes(alerts[1].text.en), 'warning sentence present');
});

test('stale reading: a lost sensor never leaves a green all-clear on screen', async () => {
  const sb = await rendered({ snapshotData: snapshot({ age_s: 420 }) });
  const banner = sb.el('#air-banner');
  assert.equal(banner.className, 'air-banner air-warn');
  assert.match(banner.textContent, /Monitor unreachable/);
  assert.match(banner.textContent, /Last reading 420 s ago/);
});

test('offline: the server error is shown next to the age', async () => {
  const sb = await rendered({ snapshotData: snapshot({ online: false, error: 'Connection refused' }) });
  assert.match(text(sb, '#air-banner'), /Connection refused/);
});

test('no device yet: names the state and points at Read now', async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: {}, online: false, age_s: null }) });
  assert.match(text(sb, '#air-banner'), /No reading yet/);
  assert.match(text(sb, '#air-banner'), /Press Read now/);
});

test('partial reading: a missing metric is named instead of a partial all-clear', async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { rco2: 400 } }) });
  assert.match(text(sb, '#air-banner'), /Partial reading/);
  assert.match(text(sb, '#air-banner'), /PM2\.5 not measured/);
});

test('first-load failure without a snapshot: the error cannot be displayed (uncaught TypeError)', async () => {
  // Evidence for AUDIT-F-01: a 503 leaves snap.config undefined and update() dereferences it at line 373.
  const sb = await boot({ overrides: { '/api/airquality': () => ({ ok: false, status: 503, json: { error: 'Air quality monitor is not running' } }) } });
  let caught = null;
  try { await sb.window.OBAirQuality.refresh(false); } catch (error) { caught = error; }
  assert.ok(caught, 'the failure must surface');
  assert.equal(caught.constructor.name, 'TypeError');
  assert.match(String(caught.message), /poll_s/);
  // The user-visible result: the wait banner never changes and no stats are drawn.
  assert.match(text(sb, '#air-banner'), /Waiting for the first reading/);
  assert.equal(cards(sb).length, 0);
});

test('first-load failure shows the server error (desired)', { todo: 'AUDIT-F-01: banner stays on "Waiting for the first reading"' }, async () => {
  const sb = await boot({ overrides: { '/api/airquality': () => ({ ok: false, status: 503, json: { error: 'Air quality monitor is not running' } }) } });
  try { await sb.window.OBAirQuality.refresh(false); } catch { /* the defect */ }
  assert.match(text(sb, '#air-banner'), /Air quality monitor is not running/);
});

test('polling switched off in the config is visible on the page (desired)', { todo: 'AUDIT-F-06: config.enabled=false still reads as "Monitor unreachable"' }, async () => {
  const sb = await rendered({ snapshotData: snapshot({ age_s: 900, config: { host: '192.168.1.50', enabled: false, poll_s: 15, repeat_s: 300, phone_alerts: true } }) });
  assert.match(text(sb, '#air-root'), /polling (is )?off|reading paused|désactiv/i);
});

test('examples table is rendered from the server answer, never from a sentence copy in the page', async () => {
  const custom = [{ key: 'pm25', level: 'warning', title: { fr: 'A', en: 'B' }, label: { fr: 'L-fr', en: 'L-en' }, say: { fr: 'S-fr', en: 'S-en' } }];
  const sb = await rendered({ snapshotData: snapshot({ examples: custom }) });
  const rows = sb.document.querySelectorAll('#air-examples tr');
  assert.equal(rows.length, 1);
  assert.equal(rows[0].textContent, 'L-enS-frS-en');
});

test('examples missing: the page asks for an update instead of inventing sentences', async () => {
  const sb = await rendered({ snapshotData: snapshot({ examples: [] }) });
  assert.match(text(sb, '#air-examples'), /The server did not send the examples/);
});

test('Read now forces a device read and survives a failing read', async () => {
  const sb = await boot({});
  sb.window.OBAirQuality.render();
  await settle(sb);
  sb.el('#air-read').click();
  await settle(sb);
  assert.ok(sb.calls.some((c) => c.path === '/api/airquality/read' && c.method === 'POST'));
  assert.equal(sb.el('#air-read').disabled, false);
});
