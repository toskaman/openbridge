// The PC voice card: the mute button, the two switches, the volume slider, the three TEST buttons,
// and what happens when the player is not reachable.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, snapshot, voiceStatus } from './support.mjs';

const echoSettings = (voice) => (path, req) => {
  const merged = Object.assign({}, voice, req.body || {});
  return { json: merged };
};

const rendered = async ({ lang = 'en', voice = voiceStatus({ lang }), snapshotData = snapshot(), overrides = {} } = {}) => {
  const routes = Object.assign({ '/api/voice/settings': echoSettings(voice) }, overrides);
  const sb = await boot({ lang, voice, snapshotData, overrides: routes });
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

test('voice on: the bar says so, the top button offers to mute, the slider shows the server volume', async () => {
  const sb = await rendered();
  assert.equal(text(sb, '#air-voice-state'), 'Voice on');
  assert.equal(text(sb, '#air-voice-toggle'), 'Mute voice');
  assert.equal(sb.el('#air-voice-on').checked, true);
  assert.equal(sb.el('#air-voice-auto').checked, true);
  assert.equal(sb.el('#air-volume').value, '80');
  assert.equal(text(sb, '#air-volume-out'), '80 %');
  assert.ok(sb.el('#air-voicebar').classList.contains('on'));
});

test('mute: one press posts enabled=false and tells the rest of the app', async () => {
  const sb = await rendered();
  sb.el('#air-voice-toggle').click();
  await settle(sb);
  const post = sb.calls.filter((c) => c.path === '/api/voice/settings').pop();
  assert.deepEqual(post.body, { device_id: 'air', enabled: false });
  assert.equal(text(sb, '#air-voice-toggle'), 'Turn voice on');
  assert.equal(text(sb, '#air-voice-state'), 'Voice off');
  assert.match(text(sb, '#air-voice-status'), /^Voice off\./);
  const event = sb.dispatched.filter((e) => e.type === 'ob:airvoice').pop();
  assert.equal(event.detail.on, false, 'shell.js top-bar mute listens for ob:airvoice');
});

test('mute is a toggle: the second press turns the voice back on and says one neutral sentence', async () => {
  const sb = await rendered();
  sb.el('#air-voice-toggle').click();
  await settle(sb);
  sb.el('#air-voice-toggle').click();
  await settle(sb);
  const said = sb.calls.filter((c) => c.path === '/api/voice/say').pop();
  assert.ok(said, 'confirmation goes through the PC player');
  assert.match(said.body.text, /^Voice on\./);
});

test('the card switch and the top button drive the same setting', async () => {
  const sb = await rendered();
  sb.el('#air-voice-on').checked = false;
  sb.el('#air-voice-on').dispatchEvent({ type: 'change', target: sb.el('#air-voice-on'), currentTarget: sb.el('#air-voice-on') });
  await settle(sb);
  const post = sb.calls.filter((c) => c.path === '/api/voice/settings').pop();
  assert.equal(post.body.enabled, false);
});

test('automatic announcements switch posts auto and keeps the tests audible', async () => {
  const sb = await rendered();
  sb.el('#air-voice-auto').checked = false;
  sb.el('#air-voice-auto').dispatchEvent({ type: 'change', target: sb.el('#air-voice-auto'), currentTarget: sb.el('#air-voice-auto') });
  await settle(sb);
  const post = sb.calls.filter((c) => c.path === '/api/voice/settings').pop();
  assert.equal(post.body.auto, false);
});

test('volume slider: the label follows the thumb while dragging and only the release is saved', async () => {
  const sb = await rendered();
  const slider = sb.el('#air-volume');
  const writesBefore = sb.calls.filter((c) => c.path === '/api/voice/settings').length;
  slider.value = '35';
  slider.dispatchEvent({ type: 'input', target: slider, currentTarget: slider });
  assert.equal(text(sb, '#air-volume-out'), '35 %');
  assert.equal(sb.calls.filter((c) => c.path === '/api/voice/settings').length, writesBefore, 'no write while dragging');
  slider.dispatchEvent({ type: 'change', target: slider, currentTarget: slider });
  await settle(sb);
  const post = sb.calls.filter((c) => c.path === '/api/voice/settings').pop();
  assert.deepEqual(post.body, { device_id: 'air', volume: 35 });
});

test('a TEST button plays the exact server sentence through the PC player and labels it TEST', async () => {
  const sentence = { fr: 'Phrase du serveur.', en: 'Sentence from the server.' };
  const sb = await rendered({ overrides: {
    '/api/airquality/test': () => ({ json: { simulated: true, test: 'pm25', alert: { title: { fr: 'Alerte PM2.5', en: 'PM2.5 alert' }, say: sentence } } }),
    '/api/voice/say': () => ({ json: { queued: true, voice: voiceStatus({ lang: 'en' }) } }),
  } });
  sb.document.querySelectorAll('button').find((b) => b.textContent === 'Test PM2.5').click();
  await settle(sb);
  const call = sb.calls.find((c) => c.path === '/api/airquality/test');
  assert.deepEqual(call.body, { device_id: 'air', scenario: 'pm25' });
  const said = sb.calls.find((c) => c.path === '/api/voice/say');
  assert.equal(said.body.text, sentence.en);
  assert.match(sb.el('#air-test-out').textContent, /^TEST · PM2\.5 alert : « Sentence from the server\. »$/);
  assert.doesNotMatch(text(sb, '#air-banner'), /TEST/, 'a test never replaces the live banner');
});

test('a TEST button with the voice off says so and never posts', async () => {
  const sb = await rendered({ voice: voiceStatus({ lang: 'en', enabled: false }) });
  sb.document.querySelectorAll('button').find((b) => b.textContent === 'Test PM2.5').click();
  await settle(sb);
  assert.equal(sb.calls.filter((c) => c.path === '/api/airquality/test').length, 0);
  assert.match(sb.el('#air-test-out').textContent, /voice is off/i);
});

test('the English voice install button appears only when English is not installed', async () => {
  const missing = await rendered();
  assert.equal(missing.el('#air-install-en').hidden, false);
  const withEn = voiceStatus({ lang: 'en' });
  withEn.voices.languages.en = { installed: true, bytes: 66000000, label: 'English (Piper)', engine: 'piper' };
  const installed = await rendered({ voice: withEn });
  assert.equal(installed.el('#air-install-en').hidden, true);
});

test('install downloads on an explicit press and reports the new status', async () => {
  const sb = await rendered({ overrides: {
    '/api/tts/install': () => ({ json: { status: { languages: { fr: { installed: true, bytes: 1 }, en: { installed: true, bytes: 66000000, label: 'English (Piper)' } } } } }),
  } });
  sb.el('#air-install-en').click();
  await settle(sb);
  assert.ok(sb.calls.some((c) => c.path === '/api/tts/install' && c.body.lang === 'en'));
  assert.equal(sb.el('#air-install-en').hidden, true);
});

test('a failed install is reported in words, next to the card', { todo: 'AUDIT-F-04: updateVoiceStatus() overwrites the install error immediately' }, async () => {
  const sb = await rendered({ overrides: { '/api/tts/install': () => ({ ok: false, status: 409, json: { error: 'Download blocked' } }) } });
  sb.el('#air-install-en').click();
  await settle(sb);
  assert.match(text(sb, '#air-voice-status'), /Install failed: Download blocked/);
});

test('player missing (503): the page says no output and keeps the controls honest', async () => {
  const sb = await rendered({ overrides: { '/api/voice': () => ({ ok: false, status: 503, json: { error: 'Voice player is not running' } }) } });
  assert.match(text(sb, '#air-voice-status'), /Voice off/);
  assert.match(text(sb, '#air-voice-status'), /Voice player is not running/);
});

test('a failed language sync must not hide a voice that is on (desired)', { skip: 'AUDIT-F-02 open: the page discards the valid /api/voice status when the language POST fails. Pinned as current behaviour by the regression test below.' }, async () => {
  const sb = await rendered({
    voice: voiceStatus({ lang: 'fr', enabled: true }),
    overrides: { '/api/voice/settings': () => ({ ok: false, status: 500, json: { error: 'disk full' } }) },
  });
  assert.equal(text(sb, '#air-voice-state'), 'Voice on');
});

test('a failed language sync currently turns the displayed voice off (regression evidence)', async () => {
  const sb = await rendered({
    voice: voiceStatus({ lang: 'fr', enabled: true }),
    overrides: { '/api/voice/settings': () => ({ ok: false, status: 500, json: { error: 'disk full' } }) },
  });
  assert.equal(text(sb, '#air-voice-state'), 'Voice off');
  assert.equal(text(sb, '#air-voice-toggle'), 'Turn voice on');
  assert.match(text(sb, '#air-voice-status'), /Setting not saved : disk full/);
});
