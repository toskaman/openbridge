'use strict';
/* Air quality and spoken alerts (PC view).
   Reads the local AirGradient ONE through this PC's server (`/api/airquality`), shows the last measurements and
   gives the owner the controls of the PC voice. The OpenBridge process itself speaks through a small local player
   (`/api/voice`), so the alerts keep working when this page is closed; this page is a remote control, not the
   player. The voice follows the interface language, which is saved on the PC so the closed page does not matter.
   Nothing here writes to the sensor, and the sentences come from the server (`examples`), never from a copy in
   this file. */
(function (global) {
  const $ = (s, r = document) => r.querySelector(s);
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v === null ? d : v; } catch { return d; } },
  };
  // Old browser settings, read once to migrate them to the PC. After that the server is the only owner.
  const LEGACY = { on: 'ob.airvoice.on', vol: 'ob.airvoice.volume', auto: 'ob.airvoice.auto', spoken: 'ob.airvoice.spoken' };
  const state = { snap: null, csrf: null, built: false, voice: null, voiceError: null, voiceLoading: false, timer: null };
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

  // ---- voice on this PC (the OpenBridge process plays it) ----
  function enabled() { return !!(state.voice && state.voice.enabled); }
  function auto() { return !!(state.voice && state.voice.auto); }
  function volume() { return state.voice ? Math.max(0, Math.min(100, Number(state.voice.volume) || 0)) / 100 : 0; }

  async function loadVoice() {
    try {
      let voice = await getJson('/api/voice');
      state.voice = voice;   // kept even when the migration below fails: a voice that is on must not read as off
      if (!voice.configured) {
        // First run after the player moved to the server: adopt the old browser choices once, then delete them.
        const legacy = {
          enabled: store.get(LEGACY.on, '1') === '1',
          auto: store.get(LEGACY.auto, '1') === '1',
          volume: Math.max(0, Math.min(100, Number(store.get(LEGACY.vol, '80')) || 0)),
          lang: lang(),
        };
        const r = await postJson('/api/voice/settings', Object.assign({ device_id: 'air' }, legacy));
        voice = await r.json();
        for (const key of Object.values(LEGACY)) { try { localStorage.removeItem(key); } catch { /* private window */ } }
      }
      state.voice = voice;
      state.voiceError = null;
    } catch (error) {
      state.voiceError = error.message;
    }
    syncVoiceUI();
    updateVoiceStatus();
  }

  async function patchVoice(patch) {
    try {
      const r = await postJson('/api/voice/settings', Object.assign({ device_id: 'air' }, patch));
      state.voice = await r.json();
      state.voiceError = null;
    } catch (error) { state.voiceError = error.message; }
    syncVoiceUI();
    updateVoiceStatus();
  }

  async function speak(text, language) {
    // Explicit speech (a test, an answer, the confirmation): the PC player does the sound, never this page.
    if (!text || !enabled() || volume() <= 0) return false;
    try {
      const r = await postJson('/api/voice/say', { device_id: 'air', text, lang: language === 'en' ? 'en' : 'fr' });
      const doc = await r.json();
      if (doc.voice) state.voice = doc.voice;
      state.voiceError = null;
      updateVoiceStatus();
      return true;
    } catch (error) {
      state.voiceError = error.message;
      updateVoiceStatus();
      return false;
    }
  }

  // ---- data ----
  function format(value, language, digits = 0) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
    return Number(value).toLocaleString(language === 'fr' ? 'fr-FR' : 'en-US', { maximumFractionDigits: digits, minimumFractionDigits: digits });
  }
  function levelClass(level) { return level === 'danger' ? 'air-danger' : level === 'warning' ? 'air-warn' : 'air-ok'; }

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
  }

  function schedule() {
    clearTimeout(state.timer);
    const every = document.hidden ? 30000 : 10000;
    state.timer = setTimeout(async () => { try { await refresh(false); } finally { schedule(); } }, every);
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
      h('span', { class: 'air-voicebar-state' }, h('span', { class: 'air-dot', 'aria-hidden': 'true' }), h('span', { id: 'air-voice-state' })),
      button);
  }

  function syncVoiceUI() {
    const on = enabled();
    const box = $('#air-voice-on');
    if (box) box.checked = on;
    const autoBox = $('#air-voice-auto');
    if (autoBox) autoBox.checked = auto();
    const langSel = $('#air-voice-lang');
    if (langSel && state.voice && state.voice.lang) langSel.value = state.voice.lang;
    const slider = $('#air-volume');
    if (slider && document.activeElement !== slider) slider.value = String(Math.round(volume() * 100));
    const out = $('#air-volume-out');
    if (out) out.textContent = `${Math.round(volume() * 100)} %`;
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

  async function setVoice(on) {
    const was = enabled();
    try {
      const r = await postJson('/api/voice/settings', { device_id: 'air', enabled: !!on });
      state.voice = await r.json();
      state.voiceError = null;
    } catch (error) { state.voiceError = error.message; }
    // The settings endpoint stops the current sentence when enabled becomes false.
    syncVoiceUI();
    updateVoiceStatus();
    // A neutral sentence only when this server owns the speaker. When another process owns it, the status
    // already says so and a failed sentence must not look like a settings error.
    if (on && !was && (!state.voice || state.voice.owner !== false)) {
      speak(english() ? 'Voice on. The air quality alerts will be spoken by this PC.'
        : "Voix activée. Les alertes de qualité de l'air seront dites par ce PC.", lang());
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
    listen.addEventListener('click', () => {
      if (!last) return;
      if (!enabled()) { out.textContent = english ? 'The PC voice is off. Turn it on to hear the answer.' : "La voix du PC est coupée. Activez-la pour entendre la réponse."; return; }
      speak(last.say, last.lang);
    });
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
        if (enabled() && auto()) speak(last.say, last.lang);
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
    autoBox.addEventListener('change', () => { patchVoice({ auto: autoBox.checked }); });
    const slider = h('input', { type: 'range', id: 'air-volume', min: '0', max: '100', step: '5' });
    slider.value = String(Math.round(volume() * 100));
    const out = h('output', { id: 'air-volume-out', text: `${slider.value} %` });
    slider.addEventListener('input', () => { out.textContent = `${slider.value} %`; });
    slider.addEventListener('change', () => { patchVoice({ volume: Number(slider.value) }); });
    const status = h('p', { class: 'muted small', id: 'air-voice-status', role: 'status' });
    async function installVoice(lang) {
      const btn = $(lang === 'fr' ? '#air-install-fr' : '#air-install-en');
      if (btn) btn.disabled = true;
      try {
        const r = await postJson('/api/tts/install', { device_id: 'air', lang });
        const doc = await r.json();
        if (doc && doc.lang) { state.voice = doc; if (doc.status) state.voice.voices = doc.status; }
        syncVoiceUI(); updateVoiceStatus();
        let failures = 0;
        for (let i = 0; i < 80; i++) {   // background download: poll until this language leaves `installing`
          const installing = (state.voice && state.voice.installing) || [];
          if (!installing.includes(lang)) break;
          await new Promise(res => setTimeout(res, 3000));
          try { state.voice = await getJson('/api/voice'); failures = 0; }
          catch (e) { if (++failures >= 3) { state.voiceError = e.message; break; } continue; }
          syncVoiceUI(); updateVoiceStatus();
        }
      } catch (e) { state.voiceError = `${english() ? 'Install failed' : 'Installation échouée'}: ${e.message}`; }
      finally { if (btn) btn.disabled = false; syncVoiceUI(); updateVoiceStatus(); }
    }
    const installFr = h('button', { class: 'ghost small', type: 'button', id: 'air-install-fr', hidden: true },
      english() ? 'Install the French voice (63 MB)' : 'Installer la voix française (63 Mo)');
    installFr.addEventListener('click', () => installVoice('fr'));
    const install = h('button', { class: 'ghost small', type: 'button', id: 'air-install-en', hidden: true },
      english() ? 'Install the English voice (63 MB)' : 'Installer la voix anglaise (63 Mo)');
    install.addEventListener('click', () => installVoice('en'));
    const langSel = h('select', { id: 'air-voice-lang' },
      h('option', { value: 'fr', text: english() ? 'French — Siwis (Piper)' : 'Français — Siwis (Piper)' }),
      h('option', { value: 'en', text: english() ? 'English — Amy (Piper)' : 'Anglais — Amy (Piper)' }));
    langSel.addEventListener('change', () => { patchVoice({ lang: langSel.value }); });
    const langRow = h('div', { class: 'air-row' },
      h('label', { for: 'air-voice-lang', text: english() ? 'Spoken voice language' : 'Langue de la voix parlée' }), langSel);
    const sttStatus = h('p', { class: 'muted small', id: 'air-stt-status', role: 'status' });
    const sttInstallLabel = () => english() ? 'Install voice recognition (75 MB)' : 'Installer la reconnaissance vocale (75 Mo)';
    const sttInstall = h('button', { class: 'ghost small', type: 'button', id: 'air-stt-install', hidden: true }, sttInstallLabel());
    function renderStt(doc) {
      if (!doc) return;
      if (doc.available) {
        sttStatus.textContent = english() ? 'Voice recognition ready' : 'Reconnaissance vocale prête';
        sttInstall.hidden = true;
      } else if (!doc.package) {
        sttStatus.textContent = english()
          ? 'Run scripts/setup/setup.ps1 -WithVoice once to enable local voice recognition.'
          : 'Exécutez scripts/setup/setup.ps1 -WithVoice une fois pour activer la reconnaissance vocale locale.';
        sttInstall.hidden = true;
      } else {
        sttStatus.textContent = english()
          ? 'Voice recognition model not installed yet.'
          : 'Modèle de reconnaissance vocale pas encore installé.';
        sttInstall.textContent = sttInstallLabel();
        sttInstall.hidden = false;
      }
    }
    async function refreshStt() {
      const doc = await getJson('/api/v2/voice/stt/status');
      renderStt(doc);
    }
    sttInstall.addEventListener('click', async () => {
      sttInstall.disabled = true;
      sttInstall.textContent = english() ? 'Downloading the voice model...' : 'Téléchargement du modèle vocal...';
      try {
        await postJson('/api/v2/voice/stt/install', {});
        await refreshStt();
      } catch (e) {
        sttStatus.textContent = e.message;
        sttInstall.textContent = sttInstallLabel();
      } finally {
        sttInstall.disabled = false;
      }
    });
    refreshStt().catch(() => {});
    const tests = h('div', { class: 'row wrap air-tests' },
      h('button', { class: 'secondary small', type: 'button', onclick: () => speakTest('pm25') }, 'Test PM2.5'),
      h('button', { class: 'secondary small', type: 'button', id: 'air-test-co2', onclick: () => speakTest('co2') }, 'Test CO2'),
      h('button', { class: 'secondary small', type: 'button', id: 'air-test-danger', onclick: () => speakTest('co2_danger') }, 'Test CO2 danger'));
    const testOut = h('p', { class: 'muted small', id: 'air-test-out', role: 'status' });
    return h('section', { class: 'panel air-voice', 'aria-labelledby': 'air-voice-title' },
      h('h2', { id: 'air-voice-title', text: 'Voice alerts on this PC' }),
      h('p', { class: 'muted', text: 'The OpenBridge process speaks on this PC through a small local player, even when this page is closed. Nothing is sent to a cloud. On Android, the paired Companion speaks with its own engine and its own volume.' }),
      h('label', { class: 'toggle-row', for: 'air-voice-on' }, on, h('span', {}, h('strong', { text: 'Speak the air quality alerts' }), h('small', { text: 'A sentence only when a threshold is crossed, then at most once every five minutes while it lasts.' }))),
      h('label', { class: 'toggle-row', for: 'air-voice-auto' }, autoBox, h('span', {}, h('strong', { text: 'Automatic announcements' }), h('small', { text: 'Off: alerts and answers stay silent. Test and Listen still speak.' }))),
      h('div', { class: 'air-row' }, h('label', { for: 'air-volume', text: 'Volume' }), slider, out),
      langRow,
      h('p', { class: 'muted small', text: english()
        ? 'The spoken voice language is remembered by this PC, even with the page closed, and can differ from the interface language. A missing voice downloads in the background (about 63 MB). Each phone keeps its own language.'
        : 'La langue de la voix parlée est mémorisée par ce PC, même page fermée, et peut différer de la langue de l’interface. Une voix absente se télécharge en arrière-plan (environ 63 Mo). Chaque téléphone garde sa langue.' }),
      tests, testOut, status, installFr, install, sttStatus, sttInstall);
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
    const out = $('#air-test-out');
    try {
      // The server plays a fixed, labelled sample. A test is the owner's explicit press, so it works while
      // the main voice stays off; it never changes the switch, the volume or the language.
      const r = await postJson('/api/voice/test', { device_id: 'air', scenario, lang: lang() });
      const doc = await r.json();
      const alert = doc.alert || {};
      const sentence = (alert.say || {})[lang()];
      if (!sentence) throw new Error(english() ? 'The server sent no spoken sentence.' : "Le serveur n'a pas envoyé de phrase parlée.");
      if (doc.voice) state.voice = doc.voice;
      syncVoiceUI();
      updateVoiceStatus();
      const title = (alert.title || {})[lang()] || scenario;
      const shown = sentence.replace(/^Test\.\s*/, '');   // the spoken sentence keeps its "Test" label
      const reason = doc.voice && doc.voice.error ? doc.voice.error
        : (doc.voice && doc.voice.owner === false ? (english() ? 'another OpenBridge process controls the voice' : 'un autre processus OpenBridge contrôle la voix')
          : (english() ? 'voice is off or the volume is zero' : 'voix coupée ou volume à zéro'));
      const note = doc.queued
        ? (enabled() ? '' : (english() ? ' The test is on its way; alerts stay off.' : ' Le test part sur le PC ; les alertes restent coupées.'))
        : ` (${reason})`;
      if (out) out.textContent = `TEST · ${title} : « ${shown} »${note}`;
    } catch (error) { if (out) out.textContent = `${english() ? 'Test not played' : 'Test non joué'}: ${error.message}`; }
  }

  function updateVoiceStatus() {
    const status = $('#air-voice-status');
    if (!status) return;
    const tts = (state.voice && state.voice.voices) || (state.snap && state.snap.tts) || null;
    const voice = state.voice;
    const fr = lang() === 'fr';
    const parts = [];
    parts.push(enabled() ? (auto() ? (fr ? 'Voix active, automatique.' : 'Voice on, automatic.') : (fr ? 'Voix active, test et réponses seulement.' : 'Voice on, tests and answers only.'))
      : (fr ? 'Voix désactivée.' : 'Voice off.'));
    if (!enabled()) parts.push(fr ? 'Les réponses restent écrites.' : 'Answers stay written.');
    if (voice && voice.owner === false && enabled()) parts.push(fr ? 'Un autre processus OpenBridge contrôle la voix sur ce PC.' : 'Another OpenBridge process controls the voice on this PC.');
    if (voice && !voice.available) parts.push(fr ? 'Aucune sortie audio trouvée sur ce PC.' : 'No audio output found on this PC.');
    if (voice && voice.speaking) parts.push(fr ? 'Phrase en cours.' : 'Speaking now.');
    if (voice && voice.error) parts.push(`${fr ? 'Erreur du lecteur' : 'Player error'} : ${voice.error}`);
    if (voice && voice.last_engine) {
      parts.push(fr ? `Dernière phrase : ${voice.last_engine === 'piper' ? 'Piper' : 'voix Windows'}`
        : `Last sentence: ${voice.last_engine === 'piper' ? 'Piper' : 'Windows voice'}`);
    }
    if (state.voiceError) parts.push(`${fr ? 'Erreur de voix' : 'Voice error'} : ${state.voiceError}`);
    if (tts && tts.languages) {
      for (const [code, info] of Object.entries(tts.languages)) {
        const name = fr ? (code === 'fr' ? 'Français' : 'Anglais') : (code === 'fr' ? 'French' : 'English');
        const size = `${Math.round(info.bytes / 1048576)} ${fr ? 'Mo' : 'MB'}`;
        const engine = info.installed ? `${info.label} (Piper, ${size}, ${fr ? 'voix neuronale locale' : 'local neural voice'})` : info.engine === 'sapi' ? (fr ? 'voix Windows' : 'Windows voice') : (fr ? 'non installée' : 'not installed');
        parts.push(`${name}${fr ? ' : ' : ': '}${engine}`);
      }
    }
    if (voice && Array.isArray(voice.installing)) {
      for (const code of voice.installing) {
        const name = fr ? (code === 'fr' ? 'Français' : 'Anglais') : (code === 'fr' ? 'French' : 'English');
        parts.push(`${name} : ${fr ? 'téléchargement en cours…' : 'downloading…'}`);
      }
    }
    if (voice && voice.install_errors) {
      for (const [code, msg] of Object.entries(voice.install_errors)) {
        const name = fr ? (code === 'fr' ? 'Français' : 'Anglais') : (code === 'fr' ? 'French' : 'English');
        parts.push(`${name} : ${fr ? 'installation échouée' : 'install failed'} (${msg})`);
      }
    }
    status.textContent = parts.join(' · ');
    for (const code of ['fr', 'en']) {
      const btn = $(`#air-install-${code}`);
      if (!btn) continue;
      const info = tts && tts.languages && tts.languages[code];
      const installingNow = !!(voice && Array.isArray(voice.installing) && voice.installing.includes(code));
      btn.hidden = !(info && !info.installed);
      btn.disabled = installingNow;
      if (installingNow) btn.textContent = fr ? 'Téléchargement…' : 'Downloading…';
    }
  }

  function update() {
    const snap = state.snap;
    if (!snap) return;
    const english = lang() === 'en';
    const config = snap.config || {};   // absent when the very first load failed
    const banner = $('#air-banner');
    if (banner) {
      const worst = (snap.alerts || [])[0];
      const poll = Math.max(15, Number(config.poll_s) || 15);
      const hasMetrics = !!(snap.metrics && Object.keys(snap.metrics).length);
      const stale = hasMetrics && (snap.online === false || snap.age_s === null || snap.age_s === undefined || snap.age_s > poll * 3 + 20);
      banner.className = `air-banner ${stale ? 'air-warn' : levelClass(worst ? worst.level : 'ok')}`;
      let title = english ? 'Air is fine' : "L'air est correct";
      let sub = '';
      if (!hasMetrics) {
        title = english ? 'No reading yet' : 'Pas encore de relevé';
        sub = snap.error || (english ? 'Press Read now, or check the monitor address.' : 'Appuyez sur Lire maintenant, ou vérifiez l’adresse du moniteur.');
      } else if (stale && config.enabled === false) {
        title = english ? 'Automatic reading is off' : 'Lecture automatique désactivée';
        sub = english ? 'The values below are old. Press Read now to refresh them.'
          : 'Les valeurs ci-dessous sont anciennes. Appuyez sur Lire maintenant pour les actualiser.';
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
      // A danger interrupts a screen reader; every other state waits its turn.
      const danger = banner.classList.contains('air-danger');
      banner.setAttribute('role', danger ? 'alert' : 'status');
      banner.setAttribute('aria-live', danger ? 'assertive' : 'polite');
      // Only a changed text is written: rewriting the same alert at every poll makes a screen reader say it again.
      const [head, detail] = [$('strong', banner), $('span', banner)];
      if (head.textContent !== title) head.textContent = title;
      if (detail.textContent !== sub) detail.textContent = sub;
    }
    const stats = $('#air-stats');
    if (stats) {
      const m = snap.metrics || {};
      const card = (label, value, unit, sub, cls) => h('div', { class: `stat ${cls || ''}` }, h('span', { class: 'stat-label', text: label }), h('strong', {}, h('span', { text: value }), unit ? h('small', { text: ' ' + unit }) : null), h('small', { text: sub }));
      const pm = m.pm02, co2 = m.rco2;
      // The numbers come from the server snapshot, not from a second copy in this page.
      const t = snap.thresholds || {};
      const pmLimit = Number(t.pm25) || 500, co2Limit = Number(t.co2) || 1500, dangerLimit = Number(t.co2_danger) || 1800;
      const shown = limit => format(limit, lang(), 0);
      stats.replaceChildren(
        card('PM2.5', format(pm, lang(), 1), 'µg/m³', pm === undefined ? (english ? 'not read yet' : 'pas encore lu') : (Number(pm) > pmLimit ? (english ? `above ${shown(pmLimit)}: vape or smoke` : `au-dessus de ${shown(pmLimit)} : vape ou fumée`) : (english ? `limit ${shown(pmLimit)}` : `seuil ${shown(pmLimit)}`)), Number(pm) > pmLimit ? 'air-warn' : ''),
        card('CO2', format(co2, lang(), 0), 'ppm', co2 === undefined ? (english ? 'not read yet' : 'pas encore lu') : (Number(co2) >= dangerLimit ? (english ? 'danger: open everything' : 'danger : ouvrez tout') : Number(co2) > co2Limit ? (english ? `above ${shown(co2Limit)}: air the room` : `au-dessus de ${shown(co2Limit)} : aérez`) : (english ? `limit ${shown(co2Limit)}` : `seuil ${shown(co2Limit)}`)), Number(co2) >= dangerLimit ? 'air-danger' : Number(co2) > co2Limit ? 'air-warn' : ''),
        card(english ? 'Read' : 'Relevé', snap.age_s === null || snap.age_s === undefined ? '—' : `${Math.round(snap.age_s)} s`, '', snap.online ? (english ? 'AirGradient ONE online' : 'AirGradient ONE en ligne') + (snap.host ? ` · ${snap.host}` : '') : (snap.error || (english ? 'offline' : 'hors ligne'))));
      const co2Button = $('#air-test-co2');
      if (co2Button) co2Button.textContent = `${english ? 'Test' : 'Tester'} CO2 ${co2Limit}`;
      const dangerButton = $('#air-test-danger');
      if (dangerButton) dangerButton.textContent = `${english ? 'Test' : 'Tester'} CO2 ${dangerLimit}`;
    }
    const host = $('#air-host'); if (host && document.activeElement !== host) host.value = config.host || '';
    const poll = $('#air-poll'); if (poll && document.activeElement !== poll) poll.value = String(config.poll_s || 15);
    const phone = $('#air-phone'); if (phone) phone.checked = config.phone_alerts !== false;
    renderExamples();
    updateVoiceStatus();
    // A test or another server changes the player while this page stays open. Refresh the voice card so
    // "speaking" and "owner" do not stay stale after a sample ends.
    if (!state.voiceLoading) {
      state.voiceLoading = true;
      loadVoice().finally(() => { state.voiceLoading = false; });
    }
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
    // The PC keeps the last interface language: sync it on every page load, not only on the air view.
    loadVoice();
    schedule();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
  global.OBAirQuality = { render, refresh, speak, speakTest, setVoice, voiceOn: enabled, loadVoice, start, state };
})(window);
