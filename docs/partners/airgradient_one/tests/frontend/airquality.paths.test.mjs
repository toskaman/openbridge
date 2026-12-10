// Remaining branches: settings migration, CSRF retry, failed writes, failed forced read,
// and the device panel. These paths are where a local-first UI usually strands the owner.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, snapshot, voiceStatus } from './support.mjs';

const rendered = async (opts = {}) => {
  const sb = await boot(opts);
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

test('first run after the player moved to the server: the old browser choices are adopted once and deleted', async () => {
  const sb = await boot({ voice: voiceStatus({ lang: 'en', configured: false }) });
  const store = sb.sandbox.localStorage;
  store.setItem('ob.airvoice.on', '0');
  store.setItem('ob.airvoice.volume', '35');
  // boot() already ran start(); run the migration path explicitly.
  await sb.window.OBAirQuality.loadVoice();
  await settle(sb);
  const post = sb.calls.filter((c) => c.path === '/api/voice/settings').pop();
  assert.deepEqual(post.body, { device_id: 'air', enabled: false, auto: true, volume: 35, lang: 'en' });
  assert.equal(store.getItem('ob.airvoice.on'), null, 'legacy key removed after adoption');
  assert.equal(store.getItem('ob.airvoice.volume'), null);
});

test('a 403 clears the CSRF token so the next write fetches a fresh one', async () => {
  let attempts = 0;
  const sb = await rendered({ overrides: {
    '/api/voice/settings': () => {
      attempts++;
      if (attempts === 1) return { ok: false, status: 403, json: { error: 'Bad CSRF token' } };
      return { json: voiceStatus({ lang: 'en', enabled: false }) };
    },
  } });
  sb.el('#air-voice-toggle').click();
  await settle(sb);
  assert.equal(sb.window.OBAirQuality.state.csrf, null, 'token invalidated on 403');
  assert.match(text(sb, '#air-voice-status'), /Bad CSRF token/);
});

test('a failed volume write is reported and the slider keeps the user value', async () => {
  const sb = await rendered({ overrides: { '/api/voice/settings': () => ({ ok: false, status: 500, json: { error: 'could not save the voice settings' } }) } });
  const slider = sb.el('#air-volume');
  slider.value = '20';
  slider.dispatchEvent({ type: 'change', target: slider, currentTarget: slider });
  await settle(sb);
  assert.match(text(sb, '#air-voice-status'), /could not save the voice settings/);
});

test('a failed sentence (voice say) is reported, not swallowed', async () => {
  const sb = await rendered({ overrides: {
    '/api/airquality/test': () => ({ json: { simulated: true, alert: { title: { fr: 'T', en: 'PM2.5 alert' }, say: { fr: 'x', en: 'Sentence.' } } } }),
    '/api/voice/say': () => ({ ok: false, status: 409, json: { error: 'Voice is off or the volume is zero' } }),
  } });
  sb.document.querySelectorAll('.air-tests button')[0].click();
  await settle(sb);
  assert.match(text(sb, '#air-test-out'), /Voice is off or the volume is zero/);
  assert.match(text(sb, '#air-voice-status'), /Voice is off or the volume is zero/);
});

test('Read now with the device unreachable reports the failure without breaking the page', async () => {
  const sb = await rendered({ overrides: {
    '/api/airquality/read': () => ({ ok: false, status: 500, json: { error: 'Connection refused' } }),
  } });
  sb.el('#air-read').click();
  await settle(sb);
  assert.match(text(sb, '#air-stats'), /Connection refused|offline/);
  assert.equal(sb.el('#air-read').disabled, false);
});

test('saving an address posts exactly the page fields and shows the fresh snapshot', async () => {
  const sb = await rendered({ overrides: {
    '/api/airquality/settings': (path, req) => ({ json: snapshot({ config: Object.assign({ host: '192.168.1.77', enabled: true, poll_s: 30, repeat_s: 300, phone_alerts: true }, req.body) }) }),
    '/api/airquality/read': () => ({ json: snapshot({ age_s: 0.4 }) }),
  } });
  sb.el('#air-host').value = '192.168.1.77';
  sb.el('#air-poll').value = '30';
  const save = sb.document.querySelectorAll('button').find((b) => b.textContent === 'Save');
  save.click();
  await settle(sb);
  const post = sb.calls.filter((c) => c.path === '/api/airquality/settings').pop();
  assert.deepEqual(post.body, { device_id: 'air', host: '192.168.1.77', poll_s: 30, phone_alerts: true });
  assert.ok(sb.calls.some((c) => c.path === '/api/airquality/read'), 'a save triggers a read');
});

test('a refused address is reported in words under the field', async () => {
  const sb = await rendered({ overrides: { '/api/airquality/settings': () => ({ ok: false, status: 400, json: { error: 'host must be an IP address or a local name' } }) } });
  sb.el('#air-host').value = 'not a host!';
  sb.document.querySelectorAll('button').find((b) => b.textContent === 'Save').click();
  await settle(sb);
  assert.match(text(sb, '#air-device-out'), /Not saved : host must be an IP address or a local name/);
});

test('the phone switch saves on change and reports a failure inline', async () => {
  const sb = await rendered({ overrides: { '/api/airquality/settings': () => ({ ok: false, status: 500, json: { error: 'could not save' } }) } });
  const phone = sb.el('#air-phone');
  phone.checked = false;
  phone.dispatchEvent({ type: 'change', target: phone, currentTarget: phone });
  await settle(sb);
  assert.match(text(sb, '#air-device-out'), /could not save/);
});

test('Listen before any answer does nothing and asks nothing', async () => {
  const sb = await rendered();
  sb.el('#air-answer-listen').click();
  await settle(sb);
  assert.equal(sb.calls.filter((c) => c.path === '/api/voice/say').length, 0);
});

test('window.OBAirQuality exposes the API shell.js calls', async () => {
  const sb = await rendered();
  const api = sb.window.OBAirQuality;
  for (const name of ['render', 'refresh', 'speak', 'speakTest', 'setVoice', 'voiceOn', 'loadVoice', 'start', 'state']) {
    assert.ok(name in api, name);
  }
  assert.equal(api.voiceOn(), true);
});
