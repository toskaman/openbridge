'use strict';
/* Ask OpenBridge — Command Center P0. Self-contained: own fetch + CSRF + i18n.
   Every stage renders only on a real backend event; nothing is simulated. */
(function () {
  const root = document.getElementById('ask-root');
  if (!root) return;

  /* Owner rule: rendered UI is English throughout. French is accepted as
     REQUEST text only (request-language selector below, neutral EN/FR codes). */
  const STRINGS = {
    title: 'Ask OpenBridge', tagline: 'Tell your devices what you want. OpenBridge or your active AI model will find or learn a way.',
    ask: 'Ask', placeholder: 'Try: Start my vacuum',
    quality: 'AI quality',
    requestLang: 'Request', local: 'local', cloud: 'cloud', ready: 'ready', notReady: 'not ready',
    notConfigured: 'no AI connected', disabled: 'connected AI disabled',
    consent: 'I allow my connected AI for this request (kill switch on; OpenBridge bills nothing).',
    estimate: 'estimate', cost: 'cost', needConsent: 'Your connected AI runs outside this PC: consent is required for Pro.',
    stUnderstand: 'Understanding request', stDevices: 'Identifying devices',
    stSkills: 'Checking available skills', stPreview: 'Preview ready',
    stApproval: 'Awaiting approval', stExecute: 'Executing', stVerified: 'Verification completed',
    approve: 'Approve & execute', approved: 'Approved', executing: 'Executing…',
    outcome: 'Outcome', skill: 'Skill', devices: 'Devices', model: 'Model',
    timeTaken: 'Time taken', evidence: 'Evidence', state: 'State', answer: 'Answer', source: 'Source',
    clarification: 'One question before I act', unsupported: 'Not supported',
    escalation: 'Needs a stronger model or setup step', reasons: 'Reasons',
    emptyAsk: 'Type what you want first, or pick an example.',
    suggestions: 'Try', recents: 'Recent', error: 'Request failed',
    micTitle: 'Voice input arrives in P1; text only for now',
    micReady: 'Record a voice command (local STT)', micStop: 'Stop and transcribe',
    micBusy: 'Transcribing…', micDenied: 'Microphone unavailable in this browser',
    partial: 'Partial success', failed: 'Failed',
    modelSettings: 'Model settings', modelReady: 'Local · model ready', modelOff: 'Local AI model unavailable',
    modelChecking: 'Checking model…', modelHint: 'Devices stay usable without a model; start OpenBridge with --local-meta to enable requests.',
    cloudNeeded: 'This request may send the request text to the AI you connected, outside this PC. A hosted provider bills you directly.',
    contextLabel: 'Active device', resetContext: 'Reset context', chooseDevice: 'Choose a device',
  };
  const motion = (type, extra) => document.dispatchEvent(new CustomEvent('ob:motion', { detail: Object.assign({ type }, extra || {}) }));
  let reqLang = (navigator.language || 'en').toLowerCase().startsWith('fr') ? 'fr' : 'en';
  const t = (k) => STRINGS[k] || k;

  let csrf;
  async function req(path, body) {
    const opt = body === undefined ? {} : { method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrf },
      body: JSON.stringify(body) };
    const r = await fetch(path, { cache: 'no-store', ...opt });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(data.error || `HTTP ${r.status}`); e.status = r.status; throw e; }
    return data;
  }
  async function post(path, body) {
    if (!csrf) csrf = (await req('/api/session')).csrf_token;
    try {
      return await req(path, body);
    } catch (e) {
      if (e.status === 403) { csrf = (await req('/api/session')).csrf_token; return req(path, body); }
      throw e;
    }
  }

  const SUGGESTIONS = [
    'Scan for bluetooth devices',
    'Start my vacuum',
    'Set living room TV volume to 10',
  ];
  const SESSION_KEY = 'openbridge.command.sessionId';
  function loadSessionId() {
    try {
      const saved = (localStorage.getItem(SESSION_KEY) || '').trim();
      if (saved) return saved;
      localStorage.setItem(SESSION_KEY, 'default');
    } catch { /* private mode: fall back to default session */ }
    return 'default';
  }
  let sessionId = loadSessionId(), activeContext = null;
  let tiers = null, quality = 'auto', cloudConsent = false, running = false, crowpanelInfo = null;

  function el(tag, text, cls) {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = String(text);
    if (cls) n.className = cls;
    return n;
  }

  /* AI quality: one compact choice. Low and Medium are free and run on this PC; High (Pro) is the AI the owner
     connected by hand in Settings → Connected AI. No paid model is built in.
     The real model ids, readiness and estimates still come from /api/v2/command/tiers (shown on each option). */
  const QUALITY = [
    { q: 'auto', name: 'Auto', cost: 'Free', sub: 'Local first', cls: 'free' },
    { q: 'low', name: 'Fast', cost: 'Free', sub: 'On this PC', cls: 'free' },
    { q: 'medium', name: 'Smart', cost: 'Free', sub: 'On this PC', cls: 'free' },
    { q: 'high', name: 'Pro', cost: 'Your AI', sub: 'Connected AI', cls: 'byo' },
  ];
  function tierReady(q) {
    if (!tiers) return null;
    if (q === 'auto') return ['low', 'medium'].some(k => (tiers[k] || {}).ready) || tierReady('high');
    const i = tiers[q] || {};
    return q === 'high' ? !!(i.configured && i.enabled) : !!i.ready;
  }
  function cloudPossible() {
    // Consent only when the request could reach a connected AI that runs outside this PC.
    const hi = tiers && tiers.high;
    if (quality === 'high') return !(hi && hi.configured && hi.execution === 'local');
    return quality === 'auto' && !!(hi && hi.configured && hi.enabled && hi.execution !== 'local');
  }
  function modelLine() {
    const line = el('p', undefined, 'ask-model');
    const dot = el('span', undefined, 'dot');
    let text = t('modelChecking'), ok = false;
    if (tiers) {
      ok = !!tierReady('auto');
      text = ok ? t('modelReady') : t('modelOff');
    }
    dot.className = 'dot ' + (ok ? 'ok' : tiers ? 'warn' : '');
    line.append(dot, el('span', text));
    if (tiers && !ok) line.append(el('small', t('modelHint'), 'muted'));
    return line;
  }
  function qualityPicker() {
    const box = el('div', undefined, 'ask-quality');
    box.setAttribute('role', 'radiogroup');
    box.setAttribute('aria-label', t('quality'));
    box.append(el('span', t('quality'), 'ask-label'));
    for (const o of QUALITY) {
      const info = (tiers || {})[o.q] || {};
      const ready = tierReady(o.q);
      const b = el('button', undefined, `ask-tier ${o.cls}${quality === o.q ? ' active' : ''}${ready === false ? ' off' : ''}`);
      b.type = 'button';
      b.setAttribute('role', 'radio');
      b.setAttribute('aria-checked', quality === o.q ? 'true' : 'false');
      const top = el('span', undefined, 'tier-top');
      top.append(el('strong', o.name), el('span', o.cost, 'tier-cost ' + o.cls));
      const model = o.q === 'auto' ? o.sub : o.q === 'high' ? (info.configured ? `${info.provider} · ${String(info.model || '').split(':')[0]}${info.execution === 'local' ? '' : ' · remote'}` : 'Connect in Settings')
        : o.q === 'low' && info.official && info.official_ready === false && info.fallback
          ? `${String(info.fallback.model).split(':')[0]} (OpenBridge model not installed)${ready === false ? ' · not ready' : ''}`
          : `${(info.model || o.sub).split(':')[0]}${ready === false ? ' · not ready' : ''}`;
      b.append(top, el('span', model, 'tier-sub'));
      b.title = o.q === 'auto' ? 'Uses the free local models first; your connected AI only when allowed.'
        : o.q === 'high' ? (info.configured ? `Connected AI ${info.provider} · ${info.model} · ${info.endpoint}` : 'No AI connected: Settings → Connected AI')
        : `${o.cost} · ${o.sub}${info.model ? ' · ' + info.model : ''}${ready === false ? ' · not ready' : ''}`;
      b.onclick = () => { quality = o.q; render(); };
      box.append(b);
    }
    return box;
  }
  // Persistent nodes: re-rendering the controls never loses the typed text, the progress or the result.
  const keep = { input: null, context: null, stages: null, result: null, devList: null };
  function contextDeviceLabel(ctx) {
    if (!ctx || typeof ctx !== 'object') return '';
    return String(
      ctx.device_label || ctx.label || ctx.active_device_label || ctx.device_name ||
      (ctx.device && (ctx.device.label || ctx.device.name)) ||
      ctx.device_key || ctx.active_device_key || ''
    ).trim();
  }
  function contextDeviceRoom(ctx) {
    if (!ctx || typeof ctx !== 'object') return '';
    return String(
      ctx.room || ctx.device_room || ctx.active_room ||
      (ctx.device && ctx.device.room) || ''
    ).trim();
  }
  function clearClarificationChips() {
    if (!keep.result) return;
    for (const node of keep.result.querySelectorAll('.ask-clarify-chips')) node.remove();
  }
  function renderContext() {
    if (!keep.context) return;
    keep.context.replaceChildren();
    if (!(activeContext && activeContext.active)) {
      keep.context.hidden = true;
      return;
    }
    const label = contextDeviceLabel(activeContext);
    const room = contextDeviceRoom(activeContext);
    keep.context.hidden = false;
    const summary = `${t('contextLabel')}: ${label || '?'}${room ? ` (${room})` : ''}`;
    keep.context.append(el('span', summary, 'tag ask-context-pill'));
    const resetBtn = el('button', t('resetContext'), 'chip-btn ask-context-reset');
    resetBtn.type = 'button';
    resetBtn.onclick = () => resetContext(resetBtn);
    keep.context.append(resetBtn);
  }
  function setActiveContext(raw) {
    if (raw && typeof raw === 'object' && Object.prototype.hasOwnProperty.call(raw, 'context')) {
      activeContext = raw.context && typeof raw.context === 'object' ? raw.context : null;
    } else {
      activeContext = raw && typeof raw === 'object' ? raw : null;
    }
    renderContext();
  }
  async function refreshContext() {
    try {
      const data = await req(`/api/v2/command/context?session_id=${encodeURIComponent(sessionId)}`);
      setActiveContext(data);
    } catch {
      /* best-effort context hydration */
    }
  }
  async function resetContext(btn) {
    if (btn) btn.disabled = true;
    try {
      await post('/api/v2/command/context/reset', { session_id: sessionId });
      activeContext = null;
      clearClarificationChips();
      renderContext();
    } catch (e) {
      if (btn) btn.disabled = false;
      resultBox().append(el('p', `${t('error')}: ${e.message}`, 'ask-error'));
    }
  }
  function render() {
    const typed = keep.input ? keep.input.value : '';
    root.replaceChildren();
    root.classList.add('ask-v2');
    const head = el('div', undefined, 'ask-head');
    const h = el('div'); h.append(el('h2', t('title'), 'ask-kicker'));
    h.firstChild.id = 'ask-title';
    const langBox = el('div', undefined, 'ask-lang');
    langBox.setAttribute('role', 'group');
    langBox.setAttribute('aria-label', 'Request language');
    for (const l of ['en', 'fr']) {
      const b = el('button', l.toUpperCase(), 'lang-btn' + (reqLang === l ? ' active' : ''));
      b.type = 'button'; b.setAttribute('aria-pressed', reqLang === l ? 'true' : 'false');
      b.title = l === 'en' ? 'I will type in English' : 'I will type in French';
      b.onclick = () => { reqLang = l; render(); };
      langBox.append(b);
    }
    head.append(h, modelLine(), langBox);
    root.append(head);

    const form = el('div', undefined, 'ask-composer');
    const input = document.createElement('input');
    input.id = 'ask-input'; input.maxLength = 2000; input.placeholder = t('placeholder');
    input.setAttribute('aria-label', t('title'));
    input.autocomplete = 'off';
    input.value = typed;
    keep.input = input;
    const ask = el('button', t('ask'), 'primary ask-go');
    ask.type = 'button';
    const submit = () => {
      if (input.value.trim() || running) { run(input.value); return; }
      stages().replaceChildren();
      resultBox().append(el('p', t('emptyAsk'), 'muted'));
      input.focus();
    };
    ask.onclick = submit;
    ask.insertAdjacentHTML('beforeend', '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13M13 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>');
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter') submit(); });
    const mic = el('button', undefined, 'ghost ask-mic');
    mic.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
    mic.type = 'button';
    const canMic = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.AudioContext);
    mic.disabled = !canMic;
    mic.title = t(canMic ? 'micReady' : 'micDenied');
    mic.setAttribute('aria-label', mic.title);
    mic.onclick = () => toggleMic(input, mic);
    const askCrow = crowpanelInfo && crowpanelInfo.enabled ? el('button', 'CrowPanel', 'ghost') : null;
    if (askCrow) {
      askCrow.type = 'button';
      askCrow.title = 'Send directly to Elecrow CrowPanel 4.3';
      askCrow.onclick = () => runCrowPanel(input.value);
      form.append(input, mic, ask, askCrow);
    } else {
      form.append(input, mic, ask);
    }
    root.append(form);

    keep.context = keep.context || el('div', undefined, 'ask-context ask-suggest');
    renderContext();
    root.append(keep.context);

    const sug = el('div', undefined, 'ask-suggest');
    sug.append(el('span', t('suggestions'), 'ask-label'));
    for (const s of SUGGESTIONS) {
      const b = el('button', s, 'chip-btn');
      b.type = 'button'; b.onclick = () => { input.value = s; input.focus(); };
      sug.append(b);
    }
    root.append(sug);

    root.append(qualityPicker());
    // Approval only when this request could actually reach a connected AI outside this PC; never assumed.
    if (cloudPossible()) {
      const consentRow = el('label', undefined, 'ask-consent');
      const cb = document.createElement('input');
      cb.type = 'checkbox'; cb.checked = cloudConsent;
      cb.onchange = () => { cloudConsent = cb.checked; };
      const txt = el('span');
      txt.append(el('strong', t('cloudNeeded')), document.createElement('br'), document.createTextNode(t('consent')));
      consentRow.append(cb, txt);
      root.append(consentRow);
    } else cloudConsent = false;

    keep.stages = keep.stages || el('ol', undefined, 'ask-stages');
    keep.result = keep.result || el('div', undefined, 'ask-result');
    root.append(keep.stages, keep.result);

    const foot = el('div', undefined, 'ask-foot');
    const dev = el('div', undefined, 'ask-devices');
    const devHead = el('div', undefined, 'ask-dev-head');
    devHead.append(el('span', 'From devices', 'ask-label'));
    const check = el('button', 'Check devices', 'chip-btn');
    check.type = 'button'; check.onclick = () => checkDevices();
    devHead.append(check);
    keep.devList = keep.devList || el('div', undefined, 'ask-dev-list');
    dev.append(devHead, keep.devList);
    foot.append(dev);
    const rec = recentList();
    if (rec.length) {
      const box = el('div', undefined, 'ask-recents');
      box.append(el('span', t('recents'), 'ask-label'));
      for (const r of rec.slice(0, 4)) {
        const b = el('button', `${r.text} → ${r.skill || r.state}`, 'chip-btn');
        b.type = 'button'; b.onclick = () => { input.value = r.text; input.focus(); };
        box.append(b);
      }
      foot.append(box);
    }
    root.append(foot);
  }

  function stages() { return root.querySelector('.ask-stages'); }
  function stage(key) {
    for (const x of stages().querySelectorAll('li.active')) x.className = 'done';
    const li = el('li', t(key), 'active');
    stages().append(li);
    return li;
  }
  function settleStages(failed) {
    for (const x of stages().querySelectorAll('li.active')) x.className = failed ? 'failed' : 'done';
  }
  /* Requests that ask for a new control surface ("put X controls on my Y") are capability creation: they go to the
     Studio, which previews and asks approval before anything is installed. Deterministic, shown as such. */
  const CREATE_RX = /\b(create|make|build|put|add|cr[ée]e[rz]?|fais|mets|met|mettre|ajoute|affiche)\b.*\b(control|controls|panel|button|buttons|remote|dashboard|screen|écran|ecran|interface|commandes?|panneau|boutons?|t[ée]l[ée]commande|tableau de bord)\b|\b(put|mets|met|mettre)\b.*\b(on|sur)\b.*\b(my|ma|mon)\b.*\b(watch|montre|phone|t[ée]l[ée]phone|tv|t[ée]l[ée]|screen|écran)\b|\b(want|veux|voudrais)\b.*\b(button|bouton|controls?|commandes?)\b/i;
  function studioLink(text) { return '#/studio/' + encodeURIComponent(text.trim()); }
  function friendly(box, message, text) {
    const card = el('div', undefined, 'ask-card warn');
    if (/no READY route/i.test(message)) {
      card.append(el('h3', 'No connected device can do this yet'),
        el('p', 'OpenBridge understood the request, but no device that can run it is ready right now (offline, not paired, or missing a permission). Nothing was sent.'));
      const row = el('div', undefined, 'ask-actions');
      const dev = el('a', 'Check my devices', 'button ghost small'); dev.href = '#/devices';
      row.append(dev);
      if (CREATE_RX.test(text)) { const st = el('a', 'Build it in the Studio', 'button primary small'); st.href = studioLink(text); row.append(st); }
      if (crowpanelInfo && crowpanelInfo.enabled) {
        const cp = el('button', 'Send to CrowPanel', 'button ghost small'); cp.type = 'button'; cp.onclick = () => runCrowPanel(text); row.append(cp);
      }
      card.append(row);
    } else {
      card.className = 'ask-card bad';
      card.append(el('h3', t('error')), el('p', message));
    }
    card.append(el('small', 'Details: ' + message, 'muted'));
    box.append(card);
  }
  function resultBox() {
    const b = root.querySelector('.ask-result');
    b.replaceChildren();
    return b;
  }
  function kv(box, k, v) {
    const row = el('div', undefined, 'ask-kv');
    row.append(el('span', t(k), 'k'), el('span', String(v), 'v'));
    box.append(row);
  }
  async function checkDevices() {
    const list = root.querySelector('.ask-dev-list');
    list.replaceChildren(el('span', '…', 'muted'));
    try {
      const data = await req('/api/v2/companion/commands?poll=1');
      list.replaceChildren();
      const items = (data && data.pending) || [];
      if (!items.length) { list.append(el('span', 'No commands from devices.', 'muted')); return; }
      for (const it of items.slice(0, 12)) {
        const row = el('div', undefined, 'ask-dev-row');
        const d = it.intent || {};
        row.append(el('span', it.text || '', 'ask-dev-text'));
        row.append(el('span', `${d.status || '?'}${d.skill_id ? ' · ' + d.skill_id : ''}`, 'tag'));
        const load = el('button', 'Load', 'ghost small');
        load.type = 'button';
        load.onclick = () => {
          const input = document.getElementById('ask-input');
          if (input) { input.value = it.text || ''; input.focus(); }
        };
        row.append(load);
        list.append(row);
      }
    } catch (e) {
      list.replaceChildren(el('span', `${t('error')}: ${e.message}`, 'ask-error'));
    }
  }

  function recentList() {
    try { return JSON.parse(localStorage.getItem('ask-openbridge-recents') || '[]'); }
    catch { return []; }
  }
  function pushRecent(text, skill, state) {
    try {
      const list = [{ text, skill, state }, ...recentList()].slice(0, 8);
      localStorage.setItem('ask-openbridge-recents', JSON.stringify(list));
    } catch { /* private mode: recents simply do not persist */ }
  }

  /* Device-side voice, PC flavor: record PCM16 16 kHz in the browser, transcribe with
     local STT, fill the same input for owner review. Nothing auto-runs. */
  let rec = null;
  const WORKLET = "registerProcessor('ob-cap',class extends AudioWorkletProcessor{"
    + "process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}});";
  function pcm16b64(chunks, inRate) {
    let n = 0;
    for (const c of chunks) n += c.length;
    const flat = new Float32Array(n);
    let o = 0;
    for (const c of chunks) { flat.set(c, o); o += c.length; }
    const step = Math.max(1, Math.round(inRate / 16000));
    const out = new Int16Array(Math.floor(n / step));
    for (let i = 0; i < out.length; i++) {
      let s = 0;
      for (let k = 0; k < step; k++) s += flat[i * step + k] || 0;
      const v = Math.max(-1, Math.min(1, s / step));
      out[i] = v < 0 ? v * 32768 : v * 32767;
    }
    const bytes = new Uint8Array(out.buffer);
    let bin = '';
    for (let i = 0; i < bytes.length; i += 8192)
      bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 8192));
    return btoa(bin);
  }
  function micState(mic, cls, title) {
    mic.classList.toggle('recording', cls === 'recording');
    mic.disabled = cls === 'busy';
    mic.title = t(title); mic.setAttribute('aria-label', t(title));
  }
  async function toggleMic(input, mic) {
    if (rec) { stopMic(input, mic); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
      const ctx = new AudioContext();
      await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: 'application/javascript' })));
      const src = ctx.createMediaStreamSource(stream);
      const node = new AudioWorkletNode(ctx, 'ob-cap');
      const chunks = [];
      let lastLevelAt = 0;
      node.port.onmessage = (e) => {
        chunks.push(e.data);
        const now = performance.now();
        if (now - lastLevelAt > 50) {   // live mic level for the orb, only while really recording
          lastLevelAt = now;
          let sum = 0; const c = e.data;
          for (let i = 0; i < c.length; i++) sum += c[i] * c[i];
          motion('voice_level', { level: Math.min(1, Math.sqrt(sum / Math.max(1, c.length)) * 4) });
        }
      };
      src.connect(node);
      rec = { ctx, stream, node, chunks, timer: setTimeout(() => stopMic(input, mic), 15000) };
      micState(mic, 'recording', 'micStop');
      motion('voice_capture_started');
    } catch (e) {
      motion('voice_denied');
      resultBox().append(el('p', `${t('error')}: ${e.message || e}`, 'ask-error'));
    }
  }
  async function stopMic(input, mic) {
    const r = rec; rec = null;
    if (!r) return;
    clearTimeout(r.timer);
    motion('voice_capture_stopped');
    micState(mic, 'busy', 'micBusy');
    try {
      r.node.disconnect();
      const rate = r.ctx.sampleRate;
      const chunks = r.chunks;
      r.stream.getTracks().forEach((tr) => tr.stop());
      await r.ctx.close();
      if (!chunks.length) throw new Error('no audio captured');
      const data = await post('/api/v2/voice/transcribe', { audio_b64: pcm16b64(chunks, rate), language: reqLang });
      input.value = (data.transcript || '').trim();
      input.dataset.voice = '1';
      input.focus();
    } catch (e) {
      resultBox().append(el('p', `${t('error')}: ${e.message || e}`, 'ask-error'));
    } finally {
      micState(mic, '', 'micReady');
    }
  }
  /* Spoken outcome on this PC, only for requests that started by voice. */
  function speak(text) {
    try {
      if (!('speechSynthesis' in window) || !text) return;
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(String(text).slice(0, 200));
      u.lang = reqLang === 'fr' ? 'fr-FR' : 'en-US';
      u.onstart = () => motion('speech_started');
      u.onend = u.onerror = () => motion('speech_ended');
      speechSynthesis.speak(u);
    } catch { /* silent: speech is a courtesy, never load-bearing */ }
  }

  async function runCrowPanel(text) {
    const clean = String(text || '').trim();
    if (!clean) return;
    stages().replaceChildren();
    const box = resultBox();
    const card = el('div', undefined, 'ask-card');
    card.append(el('h3', 'CrowPanel 4.3"'), el('p', 'Sending to Elecrow CrowPanel…', 'muted'));
    box.append(card);
    try {
      const res = await post('/api/v2/crowpanel/ask', { text: clean });
      card.replaceChildren(el('h3', 'CrowPanel 4.3"'));
      kv(card, 'outcome', res.reply || (res.ok ? 'Sent' : 'Failed'));
      if (res.mode) kv(card, 'skill', `crowpanel:${res.mode}`);
      if (res.hub && Array.isArray(res.hub.devices)) {
        kv(card, 'devices', res.hub.devices.slice(0, 6).map(d => d.name).join(', ') || 'none');
      }
      if (res.ok) pushRecent(clean, 'crowpanel', res.mode || 'sent');
    } catch (e) {
      card.className = 'ask-card bad';
      card.replaceChildren(el('h3', t('error')), el('p', e.message));
    }
  }

  async function run(text, opts) {
    const force = opts === true || !!(opts && opts.force);
    const selectedDeviceKey = (opts && typeof opts === 'object' && opts.selectedDeviceKey) ? opts.selectedDeviceKey : null;
    const cleanText = String(text || '').trim();
    if (running || !cleanText) return;
    if (!force && CREATE_RX.test(cleanText)) {
      stages().replaceChildren();
      const box = resultBox();
      const card = el('div', undefined, 'ask-card studio');
      card.append(el('h3', 'This is a new capability'),
        el('p', 'You are asking for controls of one device on another screen. The Capability Studio finds the devices, previews the controls and installs nothing until you approve.'));
      const row = el('div', undefined, 'ask-actions');
      const go = el('a', 'Open in the Studio', 'button primary small'); go.href = studioLink(cleanText);
      const cpBtn = crowpanelInfo && crowpanelInfo.enabled ? el('button', 'Send to CrowPanel', 'ghost small') : null;
      if (cpBtn) { cpBtn.type = 'button'; cpBtn.onclick = () => runCrowPanel(cleanText); }
      const anyway = el('button', 'Ask the model anyway', 'ghost small'); anyway.type = 'button'; anyway.onclick = () => run(cleanText, true);
      if (cpBtn) row.append(go, cpBtn, anyway);
      else row.append(go, anyway);
      card.append(row, el('small', 'Recognised by OpenBridge wording rules, not by a model.', 'muted'));
      box.append(card);
      return;
    }
    running = true;
    const inputEl = keep.input || document.getElementById('ask-input');
    const byVoice = !!(inputEl && inputEl.dataset.voice === '1');
    if (inputEl) inputEl.dataset.voice = '';
    stages().replaceChildren(); resultBox();
    const t0 = performance.now();
    try {
      stage('stUnderstand');
      const parseBody = {
        text: cleanText,
        lang: reqLang,
        quality,
        cloud_consent: cloudConsent,
        session_id: sessionId,
      };
      if (selectedDeviceKey) parseBody.selected_device_key = selectedDeviceKey;
      const parsed = await post('/api/v2/command/parse', parseBody);
      if (parsed && Object.prototype.hasOwnProperty.call(parsed, 'context')) {
        setActiveContext(parsed.context);
      }
      const d = parsed.intent;
      if (d.status === 'needs_clarification') {
        const box = resultBox();
        box.append(el('h3', t('clarification')));
        box.append(el('p', d.clarifying_question || ''));
        if (Array.isArray(parsed.candidates) && parsed.candidates.length > 0) {
          const chips = el('div', undefined, 'ask-clarify-chips ask-suggest');
          chips.append(el('span', t('chooseDevice'), 'ask-label'));
          for (const cand of parsed.candidates) {
            if (!cand || typeof cand !== 'object') continue;
            const label = String(cand.label || cand.device_key || '').trim();
            if (!label) continue;
            const room = cand.room ? String(cand.room).trim() : '';
            const chipText = room ? `${label} (${room})` : label;
            const chip = el('button', chipText, 'chip-btn ask-candidate-chip');
            chip.type = 'button';
            chip.onclick = () => {
              if (running) return;
              clearClarificationChips();
              run(label, { force: true, selectedDeviceKey: cand.device_key });
            };
            chips.append(chip);
          }
          box.append(chips);
        }
        pushRecent(cleanText, null, d.status);
        if (byVoice) speak(d.clarifying_question || t('clarification'));
        return;
      }
      if (d.status === 'unsupported' || d.status === 'escalation_required') {
        const box = resultBox();
        box.append(el('h3', t(d.status === 'unsupported' ? 'unsupported' : 'escalation')));
        box.append(el('p', `${t('reasons')}: ${(d.ambiguities || []).join(' · ')}`));
        pushRecent(cleanText, null, d.status);
        if (byVoice) speak(`${t(d.status === 'unsupported' ? 'unsupported' : 'escalation')}. ${(d.ambiguities || []).join('. ')}`);
        return;
      }
      if (d.status !== 'resolved') {
        resultBox().append(el('p', `${t('error')}: ${d.status}`));
        return;
      }
      stage('stDevices'); stage('stSkills');
      const prev = await post('/api/v2/command/approve', { intent: d, session_id: sessionId });
      if (prev && Object.prototype.hasOwnProperty.call(prev, 'context')) {
        setActiveContext(prev.context);
      } else {
        await refreshContext();
      }
      stage('stPreview');
      const box = resultBox();
      kv(box, 'outcome', d.outcome || '');
      kv(box, 'skill', d.skill_id);
      kv(box, 'devices', prev.device_keys.join(', '));
      kv(box, 'model', (d.provenance || {}).model_id || '?');
      if (prev.route) kv(box, 'evidence', `route ${prev.route.selected_route_id} (${prev.route.rule})`);
      const u = parsed.usage && parsed.usage.usage;
      kv(box, 'cost', parsed.cloud_used
        ? `connected AI ${parsed.provider || ''} · billed by your provider${u ? ` (${u.prompt_tokens}+${u.completion_tokens} tok)` : ''}`
        : '$0.00 · ' + t('local'));
      stage('stApproval');
      motion('proposal_ready', { text: 'Preview ready · nothing has run yet' });
      motion('permission_requested', { text: 'Waiting for your approval · nothing has run yet' });
      const btn = el('button', t('approve'), 'primary');
      btn.type = 'button';
      btn.onclick = async () => {
        btn.disabled = true; btn.textContent = t('executing');
        try {
          stage('stExecute');
          const rc = await post('/api/v2/command/execute', {
            intent: d, consent: true, preview: prev, session_id: sessionId });
          if (rc && Object.prototype.hasOwnProperty.call(rc, 'context')) {
            setActiveContext(rc.context);
          } else {
            await refreshContext();
          }
          stage('stVerified');
          kv(box, 'state', rc.state || '?');
          kv(box, 'evidence', rc.transaction_id || '?');
          if (rc.answer) {   // help.tutorial: steps read from the guides on the PC, validated there
            kv(box, 'answer', rc.answer.title || '');
            const steps = el('ol', undefined, 'ask-help-steps');
            for (const step of rc.answer.facts || []) steps.append(el('li', step));
            for (const step of rc.answer.steps || []) steps.append(el('li', step));
            box.append(steps);
            kv(box, 'source', rc.answer.source || '');
          }
          kv(box, 'timeTaken', `${Math.round(performance.now() - t0)} ms`);
          btn.textContent = t('approved');
          settleStages(false);
          pushRecent(cleanText, d.skill_id, rc.state);
          if (byVoice) speak(rc.answer ? rc.answer.spoken : `${t('approved')}. ${rc.state || ''}`);
        } catch (e) {
          settleStages(true);
          kv(box, 'failed', e.message);
          btn.disabled = false; btn.textContent = t('approve');
        }
      };
      box.append(btn);
      pushRecent(cleanText, d.skill_id, 'preview');
      if (byVoice) speak(`${d.outcome || d.skill_id}. ${t('stApproval')}`);
    } catch (e) {
      settleStages(true);
      friendly(resultBox(), e.message, cleanText);
    } finally {
      settleStages(false);
      running = false;
    }
  }

  async function boot() {
    render();
    try { tiers = await req('/api/v2/command/tiers'); } catch { tiers = null; }
    try { crowpanelInfo = await req('/api/v2/crowpanel/status'); } catch { crowpanelInfo = null; }
    await refreshContext();
    render();
    const nav = document.getElementById('ask-nav');
    if (nav) nav.onclick = () => {
      if (!location.hash.startsWith('#/home')) location.hash = '#/home';
      document.getElementById('ask-openbridge').scrollIntoView({ behavior: 'smooth', block: 'start' });
      const i = document.getElementById('ask-input');
      if (i) setTimeout(() => i.focus({ preventScroll: true }), 350);
    };
  }
  boot();
})();
