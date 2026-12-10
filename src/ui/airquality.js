'use strict';
/* Air quality and spoken alerts (PC view).
   Reads the local AirGradient ONE through this PC's server (`/api/airquality`), shows the last measurements and
   speaks the alert sentences with a voice generated on this PC (`/api/tts`, Piper or Windows speech). The voice
   switch and the volume are per-browser conveniences (localStorage); the voice language is the interface language,
   and the server keeps the device address and whether paired Companions also speak. Nothing here writes to the
   sensor, and the sentences come from the server (`examples`), never from a copy in this file. */
(function (global) {
  const $ = (s, r = document) => r.querySelector(s);
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch { /* private window: this page only */ } },
  };
  const KEYS = { on: 'ob.airvoice.on', vol: 'ob.airvoice.volume', auto: 'ob.airvoice.auto', spoken: 'ob.airvoice.spoken' };
  const state = { snap: null, csrf: null, built: false, queue: [], playing: false, audio: null, audioUrl: null,
    playToken: 0, timer: null, unlocked: false };
  // One owner for the PC language: the interface language. There is no second voice-language setting.
  function lang() { return (global.OBI18N && global.OBI18N.lang) === 'en' ? 'en' : 'fr'; }
  function english() { return lang() === 'en'; }

  function h(tag, props, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === 'class') n.className = v;
      else if (k === 'text') n.textContent = String(v);
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? '' : String(v));
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return n;
  }
  async function getJson(path) {
    const r = await fetch(path, { cache: 'no-store' });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  }
  async function postJson(path, body) {
    if (!state.csrf) state.csrf = (await getJson('/api/session')).csrf_token;
    const r = await fetch(path, { cache: 'no-store', method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': state.csrf }, body: JSON.stringify(body) });
    if (!r.ok) {
      const d = await r.json().catch(() => ({}));
      const error = new Error(d.error || `HTTP ${r.status}`);
      error.status = r.status;
      if (r.status === 403) state.csrf = null;
      throw error;
    }
    return r;
  }

  // ---- voice on this PC ----
  function enabled() { return store.get(KEYS.on, '0') === '1'; }
  function auto() { return store.get(KEYS.auto, '1') === '1'; }
  function volume() { return Math.max(0, Math.min(100, Number(store.get(KEYS.vol, '80')) || 0)) / 100; }

  function unlock() {
    if (state.unlocked) return;
    state.unlocked = true;
    try {
      const Ctx = global.AudioContext || global.webkitAudioContext;
      if (!Ctx) return;
      const ctx = new Ctx();
      const buffer = ctx.createBuffer(1, 1, 22050);
      const src = ctx.createBufferSource();
      src.buffer = buffer; src.connect(ctx.destination); src.start(0);
      ctx.resume();
      setTimeout(() => ctx.close && ctx.close(), 400);
    } catch { /* the audio element still gets its user gesture from the toggle click */ }
  }
  global.addEventListener('pointerdown', unlock, { once: true });
  global.addEventListener('keydown', unlock, { once: true });

  function deviceVoice(text, language) {
    if (!('speechSynthesis' in global) || !text) return;
    try {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text.slice(0, 400));
      u.lang = language === 'en' ? 'en-US' : 'fr-FR';
      u.volume = volume();
      const voices = speechSynthesis.getVoices().filter(v => (v.lang || '').toLowerCase().startsWith(language));
      if (voices.length) u.voice = voices[0];
      speechSynthesis.speak(u);
    } catch { /* nothing else to try */ }
  }

  async function speak(text, language, options = {}) {
    if (!text) return;
    const language_ = language === 'en' ? 'en' : 'fr';
    if (!options.force && !enabled()) return;
    const volume_ = volume();
    if (volume_ <= 0 && !options.force) return;
    state.queue.push({ text, lang: language_, force: !!options.force });
    if (!state.playing) drain();
  }

  function stopSpeaking() {
    // The mute button must stop the sentence that is playing, not only the next one.
    state.playToken += 1;
    state.queue.length = 0;
    state.playing = false;
    if (state.audio) { try { state.audio.pause(); } catch { /* already stopped */ } state.audio = null; }
    if (state.audioUrl) { try { URL.revokeObjectURL(state.audioUrl); } catch { /* gone */ } state.audioUrl = null; }
    if ('speechSynthesis' in global) { try { speechSynthesis.cancel(); } catch { /* no browser voice */ } }
  }

  async function drain() {
    const item = state.queue.shift();
    if (!item) { state.playing = false; return; }
    state.playing = true;
    const token = state.playToken;
    try {
      const r = await postJson('/api/tts', { device_id: 'air', text: item.text, lang: item.lang });
      const blob = await r.blob();
      if (token !== state.playToken) return;                // muted while the WAV was being made
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.volume = volume();
      state.audio = audio;
      state.audioUrl = url;
      const done = () => {
        try { URL.revokeObjectURL(url); } catch { /* gone */ }
        if (state.audio === audio) state.audio = null;
        if (state.audioUrl === url) state.audioUrl = null;
        drain();
      };
      audio.addEventListener('ended', done, { once: true });
      audio.addEventListener('error', done, { once: true });
      const played = audio.play();
      if (played && played.catch) played.catch(() => {
        if (token !== state.playToken) { done(); return; }
        done(); deviceVoice(item.text, item.lang);
      });
      return;
    } catch (error) {
      if (token !== state.playToken) return;                // muted: no browser fallback either
      // No local engine for this language, or the request was refused: the browser voice is the fallback.
      deviceVoice(item.text, item.lang);
    }
    drain();
  }

  function spokenMarks() { try { return JSON.parse(store.get(KEYS.spoken, '{}')) || {}; } catch { return {}; } }
  function saveMarks(marks) {
    const now = Date.now();
    for (const k of Object.keys(marks)) if (now - marks[k].at > 6 * 3600 * 1000) delete marks[k];
    store.set(KEYS.spoken, JSON.stringify(marks));
  }

  // ---- data ----
  function format(value, language, digits = 0) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
    return Number(value).toLocaleString(language === 'fr' ? 'fr-FR' : 'en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
  }
  function levelClass(level) { return level === 'danger' ? 'air-danger' : level === 'warning' ? 'air-warn' : 'air-ok'; }

  function announce(snap) {
    if (!enabled() || !auto() || !snap || !Array.isArray(snap.alerts)) return;
    const marks = spokenMarks();
    const active = new Set(snap.alerts.map(a => a.key));
    let dropped = false;
    for (const key of Object.keys(marks)) {
      if (!active.has(key)) { delete marks[key]; dropped = true; }   // released: the next episode speaks at once
    }
    // No sound and no mark while the volume is at zero: raising it later must not be swallowed by a mark.
    if (!snap.alerts.length || volume() <= 0 || snap.age_s === null
        || snap.age_s > Math.max(180, (snap.config.poll_s || 15) * 4)) {
      if (dropped) saveMarks(marks);
      return;
    }
    const now = Date.now();
    // Anti-spam: a persisting alert is said at most once every five minutes, even with an old stored value.
    const repeat = Math.max(300, Number(snap.config.repeat_s) || 300) * 1000;
    for (const alert of snap.alerts) {
      const mark = marks[alert.key];
      const worse = alert.level === 'danger' && (!mark || mark.level !== 'danger');
      const due = !mark || worse || now - mark.at >= repeat;
      if (!due) {
        if (mark && mark.level !== alert.level) marks[alert.key] = { level: alert.level, at: mark.at };
        continue;
      }
      marks[alert.key] = { level: alert.level, at: now };
      speak((alert.say || alert.text)[lang()], lang());
    }
    saveMarks(marks);
  }

  async function refresh(force) {
    try {
      if (force) {
        const r = await postJson('/api/airquality/read', { device_id: 'air' });
        state.snap = await r.json();
      } else state.snap = await getJson('/api/airquality');
    } catch (error) {
      state.snap = Object.assign({}, state.snap || {}, { error: error.message, online: false });
    }
    update();
    announce(state.snap);
  }

  function schedule() {
    clearTimeout(state.timer);
    const every = document.hidden ? 30000 : 10000;
    state.timer = setTimeout(async () => { await refresh(false); schedule(); }, every);
  }

  // ---- view ----
  function mount() {
    const host = $('#air-root');
    if (!host || state.built) return;
    state.built = true;
    const banner = h('div', { class: 'air-banner air-ok', id: 'air-banner', role: 'status', 'aria-live': 'polite' }, h('strong', { text: 'Waiting for the first reading' }), h('span', { text: 'The AirGradient ONE is read on your own network.' }));
    const stats = h('div', { class: 'stats air-stats', id: 'air-stats' });
    const voiceCard = voicePanel();
    const thresholdCard = h('section', { class: 'panel' }, h('h2', { text: 'Thresholds' }),
      h('p', { class: 'muted', text: 'The voice says these sentences when a reading crosses them. They come from the server; the values are examples, not a reading.' }),
      h('table', { class: 'air-table' },
        h('thead', {}, h('tr', {},
          h('th', { text: english() ? 'Example (fixed value)' : 'Exemple (valeur fixe)' }),
          h('th', { text: 'Français' }), h('th', { text: 'English' }))),
        h('tbody', { id: 'air-examples' },
          h('tr', {}, h('td', { colspan: '3', text: english() ? 'Loading the examples…' : 'Chargement des exemples…' })))));
    const deviceCard = devicePanel();
    host.replaceChildren(voiceBar(), banner, stats, askPanel(), h('div', { class: 'air-grid' }, voiceCard, deviceCard), thresholdCard);
    syncVoiceUI();
    update();
  }

  function voiceBar() {
    const button = h('button', { class: 'secondary small', id: 'air-voice-toggle', type: 'button' });
    button.addEventListener('click', () => setVoice(!enabled()));
    return h('div', { class: 'air-voicebar', id: 'air-voicebar', role: 'group',
      'aria-label': english() ? 'Voice on this PC' : 'Voix sur ce PC' },
      h('span', { class: 'air-voicebar-state' }, h('span', { class: 'air-dot' }), h('span', { id: 'air-voice-state' })),
      button);
  }

  function syncVoiceUI() {
    const on = enabled();
    const box = $('#air-voice-on');
    if (box) box.checked = on;
    const bar = $('#air-voicebar');
    if (bar) bar.classList.toggle('on', on);
    const label = $('#air-voice-state');
    if (label) label.textContent = on ? (english() ? 'Voice on' : 'Voix active') : (english() ? 'Voice off' : 'Voix coupée');
    const button = $('#air-voice-toggle');
    if (button) {
      button.textContent = on ? (english() ? 'Mute voice' : 'Couper la voix') : (english() ? 'Turn voice on' : 'Activer la voix');
      button.title = on ? (english() ? 'Mute the air quality voice now' : "Couper la voix de la qualité de l'air maintenant")
        : (english() ? 'Turn the air quality voice on' : "Activer la voix de la qualité de l'air");
    }
    try { document.dispatchEvent(new CustomEvent('ob:airvoice', { detail: { on } })); } catch { /* old browser */ }
  }

  function setVoice(on) {
    const changed = enabled() !== on;
    store.set(KEYS.on, on ? '1' : '0');
    if (!on) stopSpeaking();           // the button also silences the sentence already playing
    syncVoiceUI();
    updateVoiceStatus();
    if (on && changed) {
      unlock();
      // A neutral sentence, never a sample alert: the owner just asked to hear the voice again.
      speak(english() ? 'Voice on. The air quality alerts will be spoken.'
        : "Voix activée. Les alertes de qualité de l'air seront dites.", lang(), { force: true });
    }
  }

  function askPanel() {
    const english = lang() === 'en';
    const examples = english
      ? ['How is the air?', 'Are there particles?', 'Is there too much CO2?', 'Should I open the windows?']
      : ["Quelle est la qualité de l'air ?", 'Y a-t-il des particules ?', 'Y a-t-il trop de CO2 ?', 'Faut-il aérer ?'];
    const input = h('input', { id: 'air-question', type: 'text', maxlength: '300', autocomplete: 'off',
      placeholder: examples[0], 'aria-label': english ? 'Your question about the air' : "Votre question sur l'air" });
    const askBtn = h('button', { class: 'primary small', type: 'submit' }, english ? 'Ask' : 'Demander');
    const listen = h('button', { class: 'ghost small', type: 'button', id: 'air-answer-listen', hidden: true }, english ? 'Listen' : 'Écouter');
    const out = h('p', { class: 'air-answer', id: 'air-answer', role: 'status', 'aria-live': 'polite' });
    let last = null;
    const chips = h('div', { class: 'air-chips' });
    for (const q of examples) {
      chips.append(h('button', { class: 'ghost small', type: 'button', text: q, onclick: () => { input.value = q; run(); } }));
    }
    listen.addEventListener('click', () => { if (last) { unlock(); speak(last.say, last.lang, { force: true }); } });
    async function run() {
      const text = input.value.trim();
      if (!text) { input.focus(); return; }
      askBtn.disabled = true;
      out.textContent = english ? 'Reading the last measurement…' : 'Je lis le dernier relevé…';
      try {
        const r = await postJson('/api/airquality/ask', { device_id: 'air', text, lang: lang() });
        last = await r.json();
        out.textContent = last.text;
        out.dataset.intent = last.intent || '';
        listen.hidden = false;
        if (enabled()) speak(last.say, last.lang, { force: true });
      } catch (error) {
        out.textContent = `${english ? 'Not answered' : 'Pas de réponse'} : ${error.message}`;
      } finally { askBtn.disabled = false; }
    }
    const form = h('form', { class: 'air-ask-form', onsubmit: (event) => { event.preventDefault(); run(); } }, input, askBtn);
    return h('section', { class: 'panel air-ask', 'aria-labelledby': 'air-ask-title' },
      h('h2', { id: 'air-ask-title', text: english ? 'Ask about the air' : "Demander à propos de l'air" }),
      h('p', { class: 'muted', text: english
        ? 'Ask in your own words. The answer says if the air is good, medium or bad, and what to do. No numbers.'
        : "Posez la question avec vos mots. La réponse dit si l'air est bon, moyen ou mauvais, et quoi faire. Sans chiffres." }),
      form, chips, out, listen);
  }

  function voicePanel() {
    const on = h('input', { type: 'checkbox', id: 'air-voice-on' });
    on.checked = enabled();
    on.addEventListener('change', () => setVoice(on.checked));
    const autoBox = h('input', { type: 'checkbox', id: 'air-voice-auto' });
    autoBox.checked = auto();
    autoBox.addEventListener('change', () => { store.set(KEYS.auto, autoBox.checked ? '1' : '0'); updateVoiceStatus(); });
    const slider = h('input', { type: 'range', id: 'air-volume', min: '0', max: '100', step: '5' });
    slider.value = String(Math.round(volume() * 100));
    const out = h('output', { id: 'air-volume-out', text: `${slider.value} %` });
    slider.addEventListener('input', () => { out.textContent = `${slider.value} %`; store.set(KEYS.vol, slider.value); if (state.audio) state.audio.volume = volume(); });
    slider.addEventListener('change', () => { unlock(); store.set(KEYS.vol, slider.value); });
    const status = h('p', { class: 'muted small', id: 'air-voice-status', role: 'status' });
    const install = h('button', { class: 'ghost small', type: 'button', id: 'air-install-en', hidden: true }, 'Install the English voice (63 MB)');
    install.addEventListener('click', async () => {
      install.disabled = true; install.textContent = 'Downloading the voice…';
      try { const r = await postJson('/api/tts/install', { device_id: 'air', lang: 'en' }); state.snap = Object.assign({}, state.snap || {}, { tts: (await r.json()).status }); }
      catch (e) { status.textContent = `Install failed: ${e.message}`; }
      finally { install.disabled = false; }
      updateVoiceStatus();
    });
    const tests = h('div', { class: 'row wrap air-tests' },
      h('button', { class: 'secondary small', type: 'button', onclick: () => speakTest('pm25') }, 'Test PM2.5'),
      h('button', { class: 'secondary small', type: 'button', id: 'air-test-co2', onclick: () => speakTest('co2') }, 'Test CO2'),
      h('button', { class: 'secondary small', type: 'button', id: 'air-test-danger', onclick: () => speakTest('co2_danger') }, 'Test CO2 danger'));
    const testOut = h('p', { class: 'muted small', id: 'air-test-out', role: 'status' });
    return h('section', { class: 'panel air-voice', 'aria-labelledby': 'air-voice-title' },
      h('h2', { id: 'air-voice-title', text: 'Voice alerts on this PC' }),
      h('p', { class: 'muted', text: 'The sentence is generated on this PC (Piper, a small neural voice). Nothing is sent to a cloud. On Android, the paired Companion speaks with its own engine and its own volume.' }),
      h('label', { class: 'toggle-row', for: 'air-voice-on' }, on, h('span', {}, h('strong', { text: 'Speak the air quality alerts' }), h('small', { text: 'A sentence only when a threshold is crossed, then at most once every five minutes while it lasts.' }))),
      h('label', { class: 'toggle-row', for: 'air-voice-auto' }, autoBox, h('span', {}, h('strong', { text: 'Automatic announcements' }), h('small', { text: 'Off: alerts and answers stay silent. Test and Listen still speak.' }))),
      h('div', { class: 'air-row' }, h('label', { for: 'air-volume', text: 'Volume' }), slider, out),
      h('p', { class: 'muted small', text: 'The PC voice follows the interface language (FR / EN at the top). Each phone keeps its own language.' }),
      tests, testOut, status, install);
  }

  function devicePanel() {
    const english = lang() === 'en';
    const host = h('input', { id: 'air-host', placeholder: '192.168.1.50 or airgradient_xxx.local', autocomplete: 'off', spellcheck: 'false' });
    const save = h('button', { class: 'secondary small', type: 'button' }, 'Save');
    const poll = h('input', { id: 'air-poll', type: 'number', min: '5', max: '120', step: '5' });
    const phone = h('input', { type: 'checkbox', id: 'air-phone' });
    const out = h('p', { class: 'muted small', role: 'status', id: 'air-device-out' });
    save.addEventListener('click', async () => {
      save.disabled = true;
      try { await saveSettings({ host: host.value.trim(), poll_s: Number(poll.value), phone_alerts: phone.checked }); out.textContent = english ? 'Saved. Reading the device…' : "Enregistré. Lecture de l'appareil…"; await refresh(true); }
      catch (e) { out.textContent = `${english ? 'Not saved' : 'Non enregistré'} : ${e.message}`; }
      finally { save.disabled = false; }
    });
    phone.addEventListener('change', () => saveSettings({ phone_alerts: phone.checked }).catch(e => { out.textContent = e.message; }));
    return h('section', { class: 'panel', 'aria-labelledby': 'air-device-title' },
      h('h2', { id: 'air-device-title', text: 'AirGradient ONE' }),
      h('p', { class: 'muted', text: 'Read-only, on your local network. Leave the address empty to find the monitor through mDNS.' }),
      h('label', { class: 'ai-field', for: 'air-host' }, h('span', { text: 'Address' }), host),
      h('div', { class: 'air-row' }, h('label', { for: 'air-poll', text: english ? 'Read interval (s)' : 'Intervalle de lecture (s)' }), poll, save),
      h('label', { class: 'toggle-row', for: 'air-phone' }, phone, h('span', {}, h('strong', { text: 'Also speak on paired phones' }), h('small', { text: 'Sent through the signed Companion channel; each phone keeps its own switch and volume.' }))),
      out);
  }

  async function saveSettings(patch) {
    const r = await postJson('/api/airquality/settings', Object.assign({ device_id: 'air' }, patch));
    state.snap = await r.json();
    update();
  }

  async function speakTest(scenario) {
    unlock();
    const out = $('#air-test-out');
    try {
      const r = await postJson('/api/airquality/test', { device_id: 'air', scenario });
      const doc = await r.json();
      const alert = doc.alert;
      const sentence = (alert.say || alert.text)[lang()];
      if (out) out.textContent = `TEST · ${alert.title[lang()]} : « ${sentence} »`;
      await speak(sentence, lang(), { force: true });
    } catch (error) { if (out) out.textContent = `Test not played: ${error.message}`; }
  }

  function updateVoiceStatus() {
    const status = $('#air-voice-status');
    if (!status) return;
    const tts = (state.snap && state.snap.tts) || null;
    const fr = lang() === 'fr';
    const parts = [];
    parts.push(enabled() ? (auto() ? (fr ? 'Voix active, automatique.' : 'Voice on, automatic.') : (fr ? 'Voix active, test et réponses seulement.' : 'Voice on, tests and answers only.'))
      : (fr ? 'Voix désactivée.' : 'Voice off.'));
    if (!enabled()) parts.push(fr ? 'Les réponses restent écrites.' : 'Answers stay written.');
    if (tts && tts.languages) {
      for (const [code, info] of Object.entries(tts.languages)) {
        const name = fr ? (code === 'fr' ? 'Français' : 'Anglais') : (code === 'fr' ? 'French' : 'English');
        const size = `${Math.round(info.bytes / 1048576)} ${fr ? 'Mo' : 'MB'}`;
        const engine = info.installed ? `${info.label} (Piper, ${size})` : info.engine === 'sapi' ? (fr ? 'voix Windows' : 'Windows voice') : (fr ? 'non installée' : 'not installed');
        parts.push(`${name}${fr ? ' : ' : ': '}${engine}`);
      }
    }
    status.textContent = parts.join(' · ');
    const install = $('#air-install-en');
    if (install) install.hidden = !(tts && tts.languages && tts.languages.en && !tts.languages.en.installed);
  }

  function update() {
    const snap = state.snap;
    if (!snap) return;
    const english = lang() === 'en';
    const banner = $('#air-banner');
    if (banner) {
      const worst = (snap.alerts || [])[0];
      const poll = Math.max(15, Number(snap.config.poll_s) || 15);
      const hasMetrics = !!(snap.metrics && Object.keys(snap.metrics).length);
      const stale = hasMetrics && (snap.online === false || snap.age_s === null || snap.age_s === undefined || snap.age_s > poll * 3 + 20);
      banner.className = `air-banner ${stale ? 'air-warn' : levelClass(worst ? worst.level : 'ok')}`;
      let title = english ? 'Air is fine' : "L'air est correct";
      let sub = '';
      if (!hasMetrics) {
        title = english ? 'No reading yet' : 'Pas encore de relevé';
        sub = snap.error || (english ? 'Press Read now, or check the monitor address.' : 'Appuyez sur Lire maintenant, ou vérifiez l’adresse du moniteur.');
      } else if (stale) {
        // A lost sensor must never leave a green "air is fine" on screen.
        title = english ? 'Monitor unreachable' : 'Moniteur injoignable';
        sub = (snap.error ? `${snap.error}. ` : '') + (snap.age_s === null || snap.age_s === undefined
          ? (english ? 'No reading has arrived yet.' : 'Aucun relevé reçu pour le moment.')
          : (english ? `Last reading ${Math.round(snap.age_s)} s ago. Check the monitor and its address.`
            : `Dernier relevé il y a ${Math.round(snap.age_s)} s. Vérifiez le moniteur et son adresse.`));
      } else if (worst) {
        title = worst.level === 'danger' ? `${worst.title[lang()]} · danger` : worst.title[lang()];
        sub = snap.alerts.map(a => a.text[lang()]).join(' ');
      } else if (snap.metrics && (!('pm02' in snap.metrics) || !('rco2' in snap.metrics))) {
        // The monitor drops a negative sentinel: never show a green all-clear on half a reading.
        const gone = ['pm02', 'rco2'].filter(k => !(k in snap.metrics)).map(k => k === 'pm02' ? 'PM2.5' : 'CO2');
        title = english ? 'Partial reading' : 'Relevé partiel';
        sub = gone.join(english ? ' and ' : ' et ') + (english
          ? ' not measured right now; the other value is under its threshold.'
          : ' non mesuré pour le moment ; l’autre valeur est sous son seuil.');
      } else {
        sub = english ? 'PM2.5 and CO2 are below the alert thresholds.' : 'Le PM2.5 et le CO2 sont sous les seuils d’alerte.';
      }
      banner.replaceChildren(h('strong', { text: title }), h('span', { text: sub }));
    }
    const stats = $('#air-stats');
    if (stats) {
      const m = snap.metrics || {};
      const card = (label, value, unit, sub, cls) => h('div', { class: `stat ${cls || ''}` }, h('span', { class: 'stat-label', text: label }), h('strong', {}, h('span', { text: value }), unit ? h('small', { text: ' ' + unit }) : null), h('small', { text: sub }));
      const pm = m.pm02, co2 = m.rco2;
      // The numbers come from the server snapshot, not from a second copy in this page.
      const t = snap.thresholds || {};
      const pmLimit = Number(t.pm25) || 500, co2Limit = Number(t.co2) || 1500, dangerLimit = Number(t.co2_danger) || 1800;
      stats.replaceChildren(
        card('PM2.5', format(pm, lang(), 1), 'µg/m³', pm === undefined ? (english ? 'not read yet' : 'pas encore lu') : (Number(pm) > pmLimit ? (english ? `above ${pmLimit}: vape or smoke` : `au-dessus de ${pmLimit} : vape ou fumée`) : (english ? `limit ${pmLimit}` : `seuil ${pmLimit}`)), Number(pm) > pmLimit ? 'air-danger' : ''),
        card('CO2', format(co2, lang(), 0), 'ppm', co2 === undefined ? (english ? 'not read yet' : 'pas encore lu') : (Number(co2) >= dangerLimit ? (english ? 'danger: open everything' : 'danger : ouvrez tout') : Number(co2) > co2Limit ? (english ? `above ${co2Limit}: air the room` : `au-dessus de ${co2Limit} : aérez`) : (english ? `limit ${co2Limit}` : `seuil ${co2Limit}`)), Number(co2) >= dangerLimit ? 'air-danger' : Number(co2) > co2Limit ? 'air-warn' : ''),
        card(english ? 'Read' : 'Relevé', snap.age_s === null || snap.age_s === undefined ? '—' : `${Math.round(snap.age_s)} s`, '', snap.online ? (english ? 'AirGradient ONE online' : 'AirGradient ONE en ligne') : (snap.error || (english ? 'offline' : 'hors ligne'))));
      const co2Button = $('#air-test-co2');
      if (co2Button) co2Button.textContent = `${english ? 'Test' : 'Tester'} CO2 ${co2Limit}`;
      const dangerButton = $('#air-test-danger');
      if (dangerButton) dangerButton.textContent = `${english ? 'Test' : 'Tester'} CO2 ${dangerLimit}`;
    }
    const host = $('#air-host'); if (host && document.activeElement !== host) host.value = snap.config.host || '';
    const poll = $('#air-poll'); if (poll && document.activeElement !== poll) poll.value = String(snap.config.poll_s);
    const phone = $('#air-phone'); if (phone) phone.checked = snap.config.phone_alerts !== false;
    renderExamples();
    updateVoiceStatus();
  }

  function renderExamples() {
    // The page renders the sentences the server builds, so the voice, the page and the docs cannot drift.
    const body = $('#air-examples');
    if (!body) return;
    const examples = state.snap && state.snap.examples;
    if (!Array.isArray(examples) || !examples.length) {
      if (body.dataset.missing !== '1') {
        body.replaceChildren(h('tr', {}, h('td', { colspan: '3', text: lang() === 'en'
          ? 'The server did not send the examples. Update OpenBridge and reload this page.'
          : 'Le serveur n’a pas envoyé les exemples. Mettez OpenBridge à jour et rechargez cette page.' })));
        body.dataset.missing = '1';
      }
      return;
    }
    delete body.dataset.missing;
    const signature = JSON.stringify(examples.map(e => [e.label && e.label[lang()], e.say && e.say.fr, e.say && e.say.en]));
    if (body.dataset.signature === signature) return;
    body.dataset.signature = signature;
    body.replaceChildren(...examples.map(e => h('tr', {},
      h('td', { text: (e.label && e.label[lang()]) || e.key }),
      h('td', { text: (e.say && e.say.fr) || '' }),
      h('td', { text: (e.say && e.say.en) || '' }))));
  }

  function wire() {
    const read = $('#air-read');
    if (read && !read.dataset.wired) {
      read.dataset.wired = '1';
      read.addEventListener('click', () => { read.disabled = true; refresh(true).finally(() => { read.disabled = false; }); });
    }
  }

  function render() { mount(); wire(); refresh(false); }

  function start() {
    mount();
    schedule();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
  global.OBAirQuality = { render, refresh, speak, speakTest, announce, setVoice, voiceOn: enabled, start, state };
})(window);
