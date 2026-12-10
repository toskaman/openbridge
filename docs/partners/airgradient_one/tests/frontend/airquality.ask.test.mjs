// The "Ask about the air" box: question, answer, Listen, and the failure path.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { boot, settle, text, snapshot, voiceStatus } from './support.mjs';

const ANSWER = { intent: 'level', lang: 'en', level: 'good', text: 'The air is good right now.', say: 'The air is good right now.', numbers: false };

const rendered = async ({ lang = 'en', voice = voiceStatus({ lang }), answer = ANSWER, overrides = {} } = {}) => {
  const sb = await boot({
    lang, voice,
    overrides: Object.assign({
      '/api/airquality/ask': () => ({ json: answer }),
      '/api/voice/settings': (path, req) => ({ json: Object.assign({}, voice, req.body) }),
      '/api/voice/say': () => ({ json: { queued: true, voice } }),
    }, overrides),
  });
  sb.window.OBAirQuality.render();
  await settle(sb);
  return sb;
};

const ask = async (sb, question) => {
  sb.el('#air-question').value = question;
  const form = sb.document.querySelectorAll('form')[0];
  form.dispatchEvent({ type: 'submit', target: form, currentTarget: form, preventDefault() {} });
  await settle(sb);
};

test('an empty question focuses the field and sends nothing', async () => {
  const sb = await rendered();
  await ask(sb, '   ');
  assert.equal(sb.calls.filter((c) => c.path === '/api/airquality/ask').length, 0);
  assert.equal(sb.document.activeElement, sb.el('#air-question'));
});

test('a question is posted with the interface language and the answer replaces the placeholder', async () => {
  const sb = await rendered();
  await ask(sb, 'How is the air?');
  const call = sb.calls.find((c) => c.path === '/api/airquality/ask');
  assert.deepEqual(call.body, { device_id: 'air', text: 'How is the air?', lang: 'en' });
  assert.equal(text(sb, '#air-answer'), 'The air is good right now.');
  assert.equal(sb.el('#air-answer').dataset.intent, 'level');
  assert.equal(sb.el('#air-answer-listen').hidden, false);
});

test('Listen is offered only after an answer and asks the PC player for that sentence', async () => {
  const sb = await rendered();
  assert.equal(sb.el('#air-answer-listen').hidden, true);
  await ask(sb, 'How is the air?');
  sb.el('#air-answer-listen').click();
  await settle(sb);
  const said = sb.calls.filter((c) => c.path === '/api/voice/say').pop();
  assert.equal(said.body.text, ANSWER.say);
  assert.equal(said.body.lang, 'en');
});

test('with automatic announcements off the answer stays written, and Listen still works', async () => {
  const sb = await rendered({ voice: voiceStatus({ lang: 'en', auto: false }) });
  await ask(sb, 'How is the air?');
  assert.equal(sb.calls.filter((c) => c.path === '/api/voice/say').length, 0, 'no automatic speech');
  assert.equal(text(sb, '#air-answer'), ANSWER.text);
  sb.el('#air-answer-listen').click();
  await settle(sb);
  assert.equal(sb.calls.filter((c) => c.path === '/api/voice/say').length, 1, 'Listen is explicit');
});

test('with the voice on and automatic announcements on, the answer is spoken once', async () => {
  const sb = await rendered();
  await ask(sb, 'How is the air?');
  const says = sb.calls.filter((c) => c.path === '/api/voice/say');
  assert.equal(says.length, 1);
  assert.equal(says[0].body.text, ANSWER.say);
});

test('Listen with the voice off explains instead of failing silently', async () => {
  const sb = await rendered({ voice: voiceStatus({ lang: 'en', enabled: false }) });
  await ask(sb, 'How is the air?');
  sb.el('#air-answer-listen').click();
  await settle(sb);
  assert.equal(sb.calls.filter((c) => c.path === '/api/voice/say').length, 0);
  assert.match(text(sb, '#air-answer'), /voice is off/i);
});

test('a refused question shows the server error in the answer area', async () => {
  const sb = await rendered({ overrides: { '/api/airquality/ask': () => ({ ok: false, status: 400, json: { error: 'text must be 1 to 300 characters' } }) } });
  await ask(sb, 'x');
  assert.match(text(sb, '#air-answer'), /^Not answered : text must be 1 to 300 characters$/);
  assert.equal(sb.el('#air-answer-listen').hidden, true);
});

test('the four example chips fill the field and ask immediately', async () => {
  const sb = await rendered();
  const chips = sb.document.querySelectorAll('.air-chips button');
  assert.equal(chips.length, 4);
  chips[3].click();
  await settle(sb);
  assert.equal(sb.el('#air-question').value, 'Should I open the windows?');
  const call = sb.calls.find((c) => c.path === '/api/airquality/ask');
  assert.equal(call.body.text, 'Should I open the windows?');
});

test('the question field is capped at the API limit (300 characters)', async () => {
  const sb = await rendered();
  assert.equal(sb.el('#air-question').getAttribute('maxlength'), '300');
});

test('the page speaks the sentence in the language the server answered in', async () => {
  // docs/AIR_QUALITY.md:48-49: an English question gets an English answer even on a French page.
  const sb = await rendered({ lang: 'fr', answer: Object.assign({}, ANSWER, { lang: 'en' }) });
  await ask(sb, 'Is there smoke?');
  const said = sb.calls.filter((c) => c.path === '/api/voice/say').pop();
  assert.equal(said.body.lang, 'en', 'spoken form follows the answer language, not the page language');
});
