// Accessibility of the Air quality page: live regions, accessible names, colour use, motion.
// Read with: this is a spoken-alert product, so a status that only changes colour is a failure.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, snapshot, alert, SRC, read } from './support.mjs';

const rendered = async (opts = {}) => {
  const sb = await boot(opts);
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

const interactive = (sb) => [
  ...sb.document.querySelectorAll('#air-root button'),
  ...sb.document.querySelectorAll('#air-root input'),
];

function accessibleName(sb, el) {
  const aria = el.getAttribute('aria-label');
  if (aria) return aria;
  const id = el.id;
  if (id) {
    for (const label of sb.document.querySelectorAll('label')) {
      if (label.getAttribute('for') === id) return label.textContent;
    }
  }
  const title = el.getAttribute('title');
  if (title) return title;
  return el.textContent;
}

test('the status banner is a polite live region from the first paint', async () => {
  const sb = await boot({});
  const banner = sb.el('#air-banner');
  assert.equal(banner.getAttribute('role'), 'status');
  assert.equal(banner.getAttribute('aria-live'), 'polite');
});

test('every control on the page has an accessible name', async () => {
  const sb = await rendered();
  const unnamed = interactive(sb).filter((el) => !String(accessibleName(sb, el) || '').trim());
  assert.deepEqual(unnamed.map((el) => el.id || el.tagName), []);
});

test('the mute button renames itself when the voice state changes', async () => {
  const sb = await rendered();
  const button = sb.el('#air-voice-toggle');
  assert.equal(button.textContent.trim(), 'Mute voice');
  assert.equal(button.getAttribute('title'), 'Mute the air quality voice now');
});

test('status changes are also written in words, never colour alone', async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 640, rco2: 1925 }, alerts: [alert('co2', 'danger', 1925), alert('pm25', 'warning', 640)], state: 'danger' }) });
  const body = text(sb, '#air-root');
  assert.match(body, /CO2 danger/);
  assert.match(body, /above 500: vape or smoke/);
  assert.match(body, /danger: open everything/);
});

test('the alarm state is not exposed as an assertive alert, only as a polite status', { todo: 'AUDIT-F-10: a danger reading uses role=status' }, async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 20, rco2: 1925 }, alerts: [alert('co2', 'danger', 1925)], state: 'danger' }) });
  assert.equal(sb.el('#air-banner').getAttribute('role'), 'alert');
});

test('an identical refresh rebuilds the banner nodes: a screen reader hears the same alert again', { todo: 'AUDIT-F-11: replaceChildren on every 10 s poll re-announces an unchanged alert' }, async () => {
  const sb = await rendered({ snapshotData: snapshot({ metrics: { pm02: 640, rco2: 1925 }, alerts: [alert('co2', 'danger', 1925)], state: 'danger' }) });
  const banner = sb.el('#air-banner');
  const before = banner.childNodes.slice();
  const beforeText = banner.textContent;
  await sb.window.OBAirQuality.refresh(false);
  await settle(sb);
  const after = banner.childNodes.slice();
  assert.equal(banner.textContent, beforeText, 'the text did not change');
  assert.notEqual(after[0], before[0], 'but every node was replaced (test asserts the current churn)');
  assert.equal(banner.getAttribute('aria-atomic'), 'true');
});

test('the banner carries no aria-atomic, so only the changed node is read out (evidence)', async () => {
  const sb = await rendered();
  assert.equal(sb.el('#air-banner').getAttribute('aria-atomic'), null);
});

test('the voice state dot is decorative and does not add an empty stop for screen readers', { todo: 'AUDIT-F-12: .air-dot has no aria-hidden' }, async () => {
  const sb = await rendered();
  assert.equal(sb.el('#air-voicebar .air-dot').getAttribute('aria-hidden'), 'true');
});

test('the volume slider exposes its value as a percentage and has a label', async () => {
  const sb = await rendered();
  const slider = sb.el('#air-volume');
  assert.equal(slider.getAttribute('type'), 'range');
  assert.ok(accessibleName(sb, slider).trim().length > 0);
  assert.equal(text(sb, '#air-volume-out'), '80 %');
});

test('the answer area is a live region so the reply is read without a focus move', async () => {
  const sb = await rendered();
  const answer = sb.el('#air-answer');
  assert.equal(answer.getAttribute('role'), 'status');
  assert.equal(answer.getAttribute('aria-live'), 'polite');
});

test('reduced motion is honoured: the stylesheet collapses every animation and transition', () => {
  const css = read(SRC.css);
  assert.match(css, /@media \(prefers-reduced-motion: ?reduce\)/);
  // The rule may collapse with `animation:none` / `transition:none` or with a .01ms duration.
  assert.match(css, /animation:(none|\.01ms)!important/);
  assert.match(css, /transition:(none|\.01ms)!important/);
  // The view itself must not add motion on top of that.
  const air = css.slice(css.indexOf('Air quality page'), css.indexOf('/* command.css */'));
  assert.doesNotMatch(air, /@keyframes|animation:/);
});

test('colour contrast of the tokens this view uses meets WCAG AA', { todo: 'AUDIT a11y: at least one token pair used by this view is below 4.5:1; see logs/07-frontend/30_contrast.txt' }, async () => {
  const { execFileSync } = await import('node:child_process');
  const { fileURLToPath } = await import('node:url');
  const out = execFileSync(process.execPath, [fileURLToPath(new URL('scripts/contrast.mjs', import.meta.url))], {
    env: Object.assign({}, process.env, { UI_ROOT: process.env.UI_ROOT || '' }),
    encoding: 'utf8',
  });
  assert.match(out, /9\/9 pass/);
});
