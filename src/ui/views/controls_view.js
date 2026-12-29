'use strict';
/* Custom controls (UI V2, layout v3): build your own screen for each paired Companion (TV, watch, phone):
   pages (tabs), sections, buttons, switches and sliders, a theme and a column count. Keep several profiles
   per screen and switch between them. "Generate from my devices" proposes a full screen; developers can edit
   the same screen as a JSON file (Edit as JSON, or files in the custom UI folder with optional live reload).

   Data: screens from GET /api/v2/routes + /api/fabric, actions from GET /api/v2/skills,
   profiles from GET /api/v2/control_profiles. Every edit is saved at once with
   POST /api/v2/control_profiles/save (nothing is installed by saving). "Send to …" asks for
   confirmation, then POST /api/v2/control_profiles/apply {consent: true}; the server re-checks every
   button and installs through the same owner path as the Studio. The view never runs an action itself.

   Demo mode (no paired screen needed): same editor on a simulated watch, kept in memory only,
   labelled SIMULATED, nothing reaches the runtime. */
(function (global) {
  function h(tag, props, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v === undefined || v === null || v === false) continue;
      if (k === 'class') n.className = v;
      else if (k === 'style') setStyle(n, v);                // CSSOM, not the style attribute: the CSP forbids inline styles
      else if (k === 'text') n.textContent = String(v);
      else if (k.startsWith('on')) n.addEventListener(k.slice(2), v);
      else n.setAttribute(k, v === true ? '' : String(v));
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return n;
  }
  function setStyle(n, css) {
    n.removeAttribute('style');
    for (const decl of String(css || '').split(';')) { const i = decl.indexOf(':'); if (i > 0) n.style.setProperty(decl.slice(0, i).trim(), decl.slice(i + 1).trim()); }
  }
  const svgNS = 'http://www.w3.org/2000/svg';
  function icon(name) { const sv = document.createElementNS(svgNS, 'svg'); sv.setAttribute('aria-hidden', 'true'); sv.setAttribute('class', 'ic'); const u = document.createElementNS(svgNS, 'use'); u.setAttribute('href', '#i-' + name); sv.append(u); return sv; }
  const get = path => request(path);                       // eslint-disable-line no-undef
  const post = (path, body) => postJson(path, body);        // eslint-disable-line no-undef
  const devName = d => (typeof displayLabel === 'function' ? displayLabel(d) : d.label) || d.label || d.key;   // eslint-disable-line no-undef

  const ANDROID = ['tv', 'phone', 'watch', 'android', 'tablet'];
  const CAT_ICON = { tv: 'tv', phone: 'phone', watch: 'watch', android: 'phone', tablet: 'phone', vacuum: 'vacuum', computer: 'pc', pc: 'pc', router: 'router', this_pc: 'pc' };
  const SCREEN_WORD = { tv: 'TV', watch: 'watch', phone: 'phone', tablet: 'tablet' };
  const APPS = [['com.google.android.youtube.tv', 'YouTube (TV)'], ['com.google.android.youtube', 'YouTube (phone)'], ['com.netflix.ninja', 'Netflix (TV)'], ['com.spotify.tv.android', 'Spotify (TV)'], ['com.spotify.music', 'Spotify (phone)']];
  /* Plain-language catalog over the typed skills. Anything the server offers that is not listed here
     still appears under "More actions" with fields built from its schema. */
  const ACTIONS = [
    { id: 'tv_volume_step', name: 'Volume up or down', group: 'Sound', for: ANDROID,
      fields: { direction: { label: 'Direction', options: [['up', 'Louder'], ['down', 'Quieter']], def: 'up' } },
      suggest: p => (p.direction === 'down' ? 'Volume −' : 'Volume +'), say: p => (p.direction === 'down' ? 'Turn the volume down' : 'Turn the volume up') },
    { id: 'tv_volume_set', name: 'Set the volume to a level', group: 'Sound', for: ANDROID,
      fields: { value: { label: 'Volume level', range: [0, 100], def: 15 } }, suggest: p => `Volume ${p.value}`, say: p => `Set the volume to ${p.value}` },
    { id: 'tv_wake', name: 'Turn the screen on', group: 'Screen', for: ['tv'], suggest: () => 'Screen on' },
    { id: 'tv_sleep', name: 'Turn the screen off', group: 'Screen', for: ['tv'], suggest: () => 'Screen off' },
    { id: 'app_launch', name: 'Open an app', group: 'Apps', for: ANDROID,
      fields: { package: { label: 'App', app: true, def: APPS[0][0] } },
      suggest: p => { const a = APPS.find(x => x[0] === p.package); return a ? a[1].replace(/ \(.*\)$/, '') : 'Open app'; },
      say: p => { const a = APPS.find(x => x[0] === p.package); return 'Open ' + (a ? a[1] : p.package || 'an app'); } },
    { id: 'companion_foreground', name: 'Show OpenBridge on this screen', group: 'Screen', for: ANDROID, suggest: () => 'OpenBridge' },
    { id: 'screen_capture', name: 'Take a screenshot', group: 'Screen', for: ANDROID, suggest: () => 'Screenshot' },
    { id: 'vacuum_command', name: 'Send a cleaning command', group: 'Cleaning', for: ['vacuum'],
      fields: { command: { label: 'What should it do?', options: [['start', 'Start cleaning'], ['pause', 'Pause'], ['dock', 'Go back to the dock'], ['seek', 'Find the robot (it beeps)'], ['empty_dust', 'Empty the dustbin']], def: 'start' } },
      suggest: p => ({ start: 'Start cleaning', pause: 'Pause', dock: 'Back to dock', seek: 'Find robot', empty_dust: 'Empty bin' }[p.command] || 'Vacuum'),
      say: p => ({ start: 'Start cleaning', pause: 'Pause cleaning', dock: 'Go back to the dock', seek: 'Beep so you can find it', empty_dust: 'Empty the dustbin' }[p.command] || 'Cleaning command') },
    { id: 'device_facts', name: 'Show the device status', group: 'Info', for: '*', suggest: () => 'Status' },
    { id: 'pc_open_url', name: 'Open a web page', group: 'Computer', for: ['computer', 'pc'],
      fields: { url: { label: 'Web address', text: true, placeholder: 'https://', def: 'https://' } }, suggest: () => 'Open page' },
    { id: 'retro_command', name: 'RetroArch on this PC', group: 'Games', for: ['this_pc'],
      fields: { command: { label: 'Command', options: [['PAUSE_TOGGLE', 'Pause / resume'], ['VOLUME_UP', 'Volume up'], ['VOLUME_DOWN', 'Volume down']], def: 'PAUSE_TOGGLE' } },
      suggest: p => ({ PAUSE_TOGGLE: 'Pause game', VOLUME_UP: 'Game vol +', VOLUME_DOWN: 'Game vol −' }[p.command]) },
    { id: 'ble_scan_room', name: 'Look for Bluetooth devices nearby', group: 'Info', for: ['this_pc'],
      fields: { seconds: { label: 'Scan time (seconds)', range: [1, 15], def: 8 } }, suggest: () => 'Bluetooth scan' },
    { id: 'engo_control', name: 'Control ENGO 3 smart glasses', group: 'ENGO 3 Glasses', for: ['this_pc', 'watch', 'phone'],
      fields: { op: { label: 'ENGO 3 action', options: [['next', 'Next'], ['ok', 'Open (OK)'], ['back', 'Back'], ['home', 'Home'], ['display_toggle', 'Display ON / OFF'], ['luma_up', 'Brightness +'], ['luma_down', 'Brightness −'], ['als_toggle', 'Auto-Luma (ALS)'], ['gesture_toggle', 'Tap / Gestures'], ['rotate_toggle', 'Rotate 180°'], ['privacy_cycle', 'Privacy mode'], ['lang_toggle', 'Language FR / EN'], ['units_toggle', 'Units km / mi'], ['clear', 'Clear OLED']], def: 'display_toggle' } },
      suggest: p => ({ next: 'ENGO Next', ok: 'ENGO OK', back: 'ENGO Back', home: 'ENGO Home', display_toggle: 'ENGO ON/OFF', luma_up: 'ENGO Lum +', luma_down: 'ENGO Lum −', als_toggle: 'ENGO ALS', gesture_toggle: 'ENGO Tap', rotate_toggle: 'ENGO 180°', privacy_cycle: 'ENGO Privacy', lang_toggle: 'ENGO Lang', units_toggle: 'ENGO Units', clear: 'ENGO Clear' }[p.op] || 'ENGO Control') },
  ];
  const HIDDEN = new Set(['pc_run', 'capture_send', 'capture_montage', 'file_pull', 'file_push', 'view_image', 'pc_place_file', 'pc_wallpaper', 'capability_probe']);
  const THIS_PC = { key: '__this_pc__', label: 'This PC (OpenBridge)', category: 'this_pc' };
  /* Look of layout v3 screens. Icon and color names are the protocol's (src/fabric/relay.py); the glyphs and
     swatches below are only how this preview draws them. The Companion draws its own icons. */
  const GLYPH = { power: '⏻', play: '▶', pause: '⏸', stop: '■', home: '⌂', back: '↩', up: '▲', down: '▼', left: '◀', right: '►', plus: '+', minus: '−', volume: '♪', mute: '∅', light: '✦', fan: '✣', clean: '✧', dock: '⌂', search: '⌕', tv: '▭', app: '◫', star: '★', bolt: 'ϟ', glasses: '◎', info: 'ℹ', moon: '☾', sun: '☀', lock: '⚿', bell: '♫', web: '◍' };
  const SWATCH = { cyan: '#38dbcd', violet: '#8b7cf6', green: '#34d399', amber: '#fbbf24', red: '#f87171', blue: '#60a5fa', grey: '#94a3b8' };
  const TYPES = [['button', 'Button', 'One press runs the action'], ['confirm', 'Asks first', 'The screen asks before running it'], ['toggle', 'Switch', 'On runs this action, off runs another'], ['slider', 'Slider', 'Moves one number, like the volume']];
  const LOOK_DEFAULT = { icons: Object.keys(GLYPH), colors: Object.keys(SWATCH), sizes: ['normal', 'wide'], max_columns: 3, max_section: 24, max_pages: 8, backgrounds: ['dark', 'glass', 'plain', 'light'], densities: ['compact', 'normal', 'large'], radius: [0, 28] };
  const FORM = { tv: 'tv', watch: 'watch', phone: 'phone', tablet: 'phone', android: 'phone' };
  const TEMPLATES = [
    { id: 'tv', name: 'TV remote', needs: 'tv', make: tv => [['Volume +', 'tv_volume_step', { direction: 'up' }], ['Volume −', 'tv_volume_step', { direction: 'down' }], ['Screen off', 'tv_sleep', {}], ['YouTube', 'app_launch', { package: 'com.google.android.youtube.tv' }]].map(([label, skill_id, params]) => ({ label, skill_id, device: tv.label, device_key: tv.key, params })) },
    { id: 'vacuum', name: 'Robot vacuum', needs: 'vacuum', make: v => [['Start cleaning', 'start'], ['Pause', 'pause'], ['Back to dock', 'dock'], ['Find robot', 'seek']].map(([label, command]) => ({ label, skill_id: 'vacuum_command', device: v.label, device_key: v.key, params: { command } })) },
  ];

  const C = {
    loading: false, error: '', demo: false, screens: [], devices: [], skills: {}, data: { max_buttons: 12 }, sdata: new Map(),
    screen: '', profile: '', saving: 0, savedAt: 0, dragFrom: null, look: LOOK_DEFAULT, previewPage: null,
    crowpanel: null, crowpanelPrompt: '', crowpanelReply: '', crowpanelBusy: false, crowpanelListening: false,
  };
  let root, ctx = {};

  // ---------- data ----------
  function actionOf(id) { return ACTIONS.find(a => a.id === id) || null; }
  function actionsAvailable() {
    const known = ACTIONS.filter(a => C.skills[a.id]);
    const extra = Object.values(C.skills).filter(s => !HIDDEN.has(s.skill_id) && !actionOf(s.skill_id))
      .map(s => ({ id: s.skill_id, name: s.plain || s.skill_id, group: 'More actions', for: s.targeted ? '*' : ['this_pc'], generic: true, schema: s.input }));
    return known.concat(extra);
  }
  function needsDevice(skillId) { const s = C.skills[skillId]; return s ? !!s.targeted : true; }
  function screenOf(id) { return C.screens.find(s => s.relay_id === id); }
  /* Screen ids come from the server and the URL: keep them in a Map, never as object keys. */
  function screenData(id) { return C.sdata.get(id) || { profiles: [], live: [], active: null, applied: null }; }
  /* Layout v3 is on the Companion (sections, look, switches, sliders, up to 32 buttons) unless it reported otherwise. */
  function v3Screen(id) { const s = C.sdata.get(id); return C.demo || !s || s.layout_v3 !== false; }
  function maxButtons() { return v3Screen(C.screen) ? (C.data.max_buttons || 32) : (C.data.max_buttons_legacy || 12); }
  function usesV3(p) { return !!p && (p.buttons.length > (C.data.max_buttons_legacy || 12) || p.buttons.some(b => ['toggle', 'slider'].includes(b.kind))); }
  function formOf(scr) { return (scr && FORM[scr.category]) || 'watch'; }
  function ensureScreen(id) { if (!C.sdata.has(id)) C.sdata.set(id, { profiles: [], live: [], active: null, applied: null }); return C.sdata.get(id); }
  function setScreens(obj) { C.sdata = new Map(Object.entries(obj || {}).filter(([, v]) => v && typeof v === 'object')); }
  function profileOf() { return screenData(C.screen).profiles.find(p => p.id === C.profile) || null; }
  function word(scr) { return (scr && SCREEN_WORD[scr.category]) || 'screen'; }

  async function load() {
    C.loading = true; C.error = ''; paint();
    if (C.demo) { C.loading = false; pickDefaults(); paint(); return; }
    try {
      const [fab, routes, skills, prof] = await Promise.all([get('/api/fabric').catch(() => ({ devices: [] })), get('/api/v2/routes'), get('/api/v2/skills'), get('/api/v2/control_profiles')]);
      C.devices = (fab.devices || []).filter(d => d.category !== 'ble');
      const byKey = Object.fromEntries(C.devices.map(d => [d.key, d]));
      const seen = new Set();
      C.screens = (routes.routes || []).filter(r => r.relay_id && !seen.has(r.relay_id) && seen.add(r.relay_id)).map(r => {
        const d = byKey[r.target_device] || byKey[r.relay_device] || {};
        return { relay_id: r.relay_id, label: d.key ? devName(d) : r.relay_id, category: d.category || '', online: !!r.online };
      });
      for (const rid of Object.keys(prof.screens || {})) if (!seen.has(rid)) C.screens.push({ relay_id: rid, label: rid, category: '', online: false, unpaired: true });
      C.skills = Object.fromEntries((skills.skills || []).filter(k => (prof.bindable_skills || []).includes(k.skill_id)).map(k => [k.skill_id, k]));
      C.data = { max_buttons: prof.max_buttons || 12, max_buttons_legacy: prof.max_buttons_legacy || 12, max_profiles: prof.max_profiles || 16 };
      C.look = Object.assign({}, LOOK_DEFAULT, prof.look || {});
      setScreens(prof.screens);
      C.modules = await get('/api/v2/companion_modules').catch(() => null);
      C.engoWatch = await get('/api/v2/engo_watch_controls').catch(() => null);
      C.updates = await get('/api/v2/companion/updates').catch(() => null);
      C.crowpanel = await get('/api/v2/crowpanel/status').catch(() => null);
    } catch (e) { C.error = 'Could not load your controls: ' + e.message; }
    C.loading = false; pickDefaults(); paint();
  }
  function pickDefaults() {
    if (!C.screens.some(s => s.relay_id === C.screen)) C.screen = (C.screens.find(s => s.online) || C.screens[0] || {}).relay_id || '';
    const sd = screenData(C.screen);
    if (!sd.profiles.some(p => p.id === C.profile)) C.profile = sd.active && sd.profiles.some(p => p.id === sd.active) ? sd.active : (sd.profiles[0] || {}).id || '';
  }
  function startDemo() {
    C.demo = true;
    C.devices = [{ key: 'demo-tv', label: 'Living room TV', category: 'tv' }, { key: 'demo-vac', label: 'Robot vacuum', category: 'vacuum' }];
    C.screens = [{ relay_id: 'demo-watch', label: 'Galaxy Watch', category: 'watch', online: true }, { relay_id: 'demo-tvc', label: 'Living room TV', category: 'tv', online: true }];
    C.skills = Object.fromEntries(['tv_volume_step', 'tv_volume_set', 'tv_wake', 'tv_sleep', 'app_launch', 'vacuum_command', 'device_facts'].map(id => [id, { skill_id: id, targeted: true }]));
    const p = { id: 'demo-1', name: 'Movie night', buttons: TEMPLATES[0].make(C.devices[0]).slice(0, 3) };
    C.data = { max_buttons: 32, max_buttons_legacy: 12, max_profiles: 16 };
    setScreens({ 'demo-watch': { profiles: [p], live: [], active: null, applied: null } });
    C.screen = 'demo-watch'; C.profile = 'demo-1';
    paint();
  }
  function leaveDemo() { C.demo = false; C.screen = ''; C.profile = ''; load(); }

  // ---------- saving ----------
  function digestOf(buttons, layout) { return JSON.stringify([buttons.map(clean), layout || null]); }
  let saveTimer = null;
  function queueSave() {
    const p = profileOf(); if (!p) return;
    p._dirty = true; C.saving = 1; paintStatus();
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => saveNow(p), 350);
  }
  async function saveNow(p) {
    if (C.demo) { p._dirty = false; C.saving = 0; C.savedAt = Date.now(); paintStatus(); return; }
    try {
      const r = await post('/api/v2/control_profiles/save', { relay_id: C.screen, profile_id: p.id, name: p.name, buttons: p.buttons.map(clean), layout: p.layout || null });
      Object.assign(p, r.profile, { _dirty: false }); if (!r.profile.layout) delete p.layout; C.saving = 0; C.savedAt = Date.now(); C.error = '';
    } catch (e) { C.saving = 0; C.error = 'Not saved: ' + e.message; paint(); return; }
    paintStatus();
  }
  function clean(b) {
    const o = { label: b.label, skill_id: b.skill_id, device: b.device || null, device_key: b.device_key || null, params: b.params || {} };
    if (b.kind && b.kind !== 'button') o.kind = b.kind;
    for (const k of ['page', 'section', 'icon', 'color']) if (b[k]) o[k] = b[k];
    if (b.size && b.size !== 'normal') o.size = b.size;
    if (b.kind === 'slider' && b.slider) o.slider = Object.assign({}, b.slider);
    if (b.kind === 'toggle' && b.off) o.off = { skill_id: b.off.skill_id, params: Object.assign({}, b.off.params || {}) };
    return o;
  }

  async function newProfile(seed, name, layout) {
    const sd = screenData(C.screen);
    const max = C.data.max_profiles || 16;
    if (sd.profiles.length >= max) { flash(`A screen keeps at most ${max} profiles. Delete one first.`, 'bad'); return; }
    if (!name) {
      let n = sd.profiles.length + 1, base = 'Profile ';
      while (sd.profiles.some(p => p.name.toLowerCase() === (base + n).toLowerCase())) n++;
      name = await ask('Give this profile a name you will recognise, like "Movie night" or "Cleaning".', { title: 'New profile', input: base + n, ok: 'Create' });
      if (!name || !name.trim()) return;
    }
    const buttons = (seed || []).map(clean);
    if (C.demo) {
      const p = { id: 'demo-' + Math.random().toString(16).slice(2, 8), name: name.trim(), buttons, layout: layout || undefined };
      ensureScreen(C.screen).profiles.push(p);
      C.profile = p.id; paint(); return;
    }
    try {
      const r = await post('/api/v2/control_profiles/save', { relay_id: C.screen, name: name.trim(), buttons, layout: layout || null });
      const s = ensureScreen(C.screen);
      s.profiles.push(r.profile); C.profile = r.profile.id; C.error = '';
    } catch (e) { C.error = e.message; }
    paint();
  }
  async function renameProfile() {
    const p = profileOf(); if (!p) return;
    const v = await ask('New name for this profile.', { title: 'Rename profile', input: p.name, ok: 'Rename' });
    if (!v || !v.trim() || v.trim() === p.name) return;
    const old = p.name; p.name = v.trim(); paint();
    if (C.demo) return;
    try { const r = await post('/api/v2/control_profiles/save', { relay_id: C.screen, profile_id: p.id, name: p.name, buttons: p.buttons.map(clean), layout: p.layout || null }); Object.assign(p, r.profile); }
    catch (e) { p.name = old; C.error = e.message; }
    paint();
  }
  async function duplicateProfile() {
    const p = profileOf(); if (!p) return;
    await newProfile(p.buttons, await ask('Name of the copy.', { title: 'Duplicate profile', input: p.name + ' (copy)', ok: 'Duplicate' }), p.layout);
  }
  async function deleteProfile() {
    const p = profileOf(); if (!p) return;
    const ok = await ask(`Delete "${p.name}"? Buttons already on the ${word(screenOf(C.screen))} stay there until you send another profile or remove them.`, { title: 'Delete profile', ok: 'Delete', danger: true });
    if (!ok) return;
    const s = ensureScreen(C.screen);
    if (!C.demo) { try { await post('/api/v2/control_profiles/delete', { relay_id: C.screen, profile_id: p.id }); } catch (e) { C.error = e.message; paint(); return; } }
    s.profiles = s.profiles.filter(x => x.id !== p.id);
    if (s.active === p.id) s.active = null;
    C.profile = (s.profiles[0] || {}).id || ''; paint();
  }

  // ---------- send / clear ----------
  function describe(b) {
    const a = actionOf(b.skill_id);
    const what = a ? a.name : (C.skills[b.skill_id] || {}).plain || b.skill_id;
    if (b.kind === 'slider' && b.slider) return { what: `${a ? a.name : what} (slider ${b.slider.min}-${b.slider.max})`, on: needsDevice(b.skill_id) ? (b.device || 'device') : 'this PC' };
    if (a && a.say) return { what: a.say(b.params || {}), on: needsDevice(b.skill_id) ? (b.device || 'device') : 'this PC' };
    const opt = a && a.fields ? Object.entries(a.fields).map(([k, f]) => { const v = (b.params || {})[k]; if (v === undefined) return null; if (f.options) { const o = f.options.find(x => x[0] === v); return o ? o[1] : v; } if (f.app) { const o = APPS.find(x => x[0] === v); return o ? o[1] : v; } return String(v); }).filter(Boolean).join(', ') : '';
    return { what: opt ? `${what}: ${opt}` : what, on: needsDevice(b.skill_id) ? (b.device || 'device') : 'this PC' };
  }
  async function send() {
    const p = profileOf(), scr = screenOf(C.screen); if (!p) return;
    if (p._dirty) await saveNow(p);
    const list = h('ul', { class: 'cx-confirm-list' }, p.buttons.map(b => { const d = describe(b); return h('li', {}, h('strong', { text: b.label }), h('span', { text: `${d.what} · ${d.on}` })); }));
    const ok = await ask(p.buttons.length ? `These ${p.buttons.length} button${p.buttons.length > 1 ? 's' : ''} will appear on ${scr ? scr.label : 'the screen'}. Each press runs its action once. You can change or remove them at any time.` : `This removes every button from ${scr ? scr.label : 'the screen'}.`, { title: `Send "${p.name}" to the ${word(scr)}?`, ok: 'Send', body: p.buttons.length ? list : null });
    if (!ok) return;
    if (C.demo) { const s = ensureScreen(C.screen); s.active = p.id; s.applied = { profile_id: p.id, digest: digestOf(p.buttons, p.layout) }; s.live = p.buttons.map(b => ({ label: b.label, editable: true })); flash('Sent to the simulated screen (SIMULATED).', 'ok'); paint(); return; }
    C.busy = true; paint();
    try {
      await post('/api/v2/control_profiles/apply', { relay_id: C.screen, profile_id: p.id, consent: true });
      flash(`"${p.name}" is on the ${word(scr)}.`, 'ok');
      await load();
    } catch (e) { C.error = e.message; C.busy = false; paint(); }
    C.busy = false;
  }
  async function clearScreen() {
    const scr = screenOf(C.screen);
    const ok = await ask(`Remove every button from ${scr ? scr.label : 'this screen'}? Your saved profiles are kept.`, { title: 'Remove buttons from the screen', ok: 'Remove', danger: true });
    if (!ok) return;
    if (C.demo) { const s = ensureScreen(C.screen); s.live = []; s.active = null; s.applied = null; paint(); return; }
    try { await post('/api/v2/control_profiles/clear', { relay_id: C.screen, consent: true }); flash('Buttons removed.', 'ok'); await load(); }
    catch (e) { C.error = e.message; paint(); }
  }
  async function capture() {
    const name = await ask('Name for the new profile. You can edit every button afterwards.', { title: 'Copy what is on the screen', input: 'On screen now', ok: 'Copy' });
    if (!name || !name.trim()) return;
    try {
      const r = await post('/api/v2/control_profiles/capture', { relay_id: C.screen, name: name.trim() });
      await load(); C.profile = r.profile.id;
      if (r.skipped) flash(`${r.skipped} button(s) from an approved plan could not be copied.`, '');
      paint();
    } catch (e) { C.error = e.message; paint(); }
  }

  // ---------- dialogs ----------
  function ask(message, opts) {
    opts = opts || {};
    return new Promise(resolve => {
      const back = document.activeElement;
      const dlg = h('dialog', { class: 'modal cx-modal', 'aria-label': opts.title || 'Confirm' });
      const input = opts.input !== undefined ? h('input', { maxlength: '40', 'aria-label': opts.title || 'Name', class: 'cx-input' }) : null;
      if (input) input.value = opts.input;
      const done = v => { dlg.close(); dlg.remove(); if (back && back.focus) back.focus(); resolve(v); };
      const ok = h('button', { class: opts.danger ? 'danger' : 'primary', type: 'button', onclick: () => done(input ? input.value : true) }, opts.ok || 'OK');
      dlg.append(...[h('h2', { text: opts.title || 'Confirm' }), h('p', { class: 'muted', text: message }), opts.body, input,
        h('div', { class: 'cx-modal-actions' }, h('button', { class: 'ghost', type: 'button', onclick: () => done(input ? null : false) }, 'Cancel'), ok)].filter(Boolean));
      dlg.addEventListener('cancel', e => { e.preventDefault(); done(input ? null : false); });
      if (input) input.addEventListener('keydown', e => { if (e.key === 'Enter') done(input.value); });
      document.body.append(dlg); dlg.showModal(); if (input) { input.focus(); input.select(); } else ok.focus();
    });
  }
  function flash(text, cls) {
    const box = document.getElementById('toasts'); if (!box) return;
    const t = h('div', { class: 'toast ' + (cls || ''), role: 'status', text }); box.append(t); setTimeout(() => t.remove(), 4200);
  }

  /* Button editor: device → action → options → text. Returns the button or null. */
  function editButton(initial) {
    return new Promise(resolve => {
      const back = document.activeElement;
      const b = initial ? JSON.parse(JSON.stringify(initial)) : { label: '', skill_id: '', device: null, device_key: null, params: {} };
      let labelTouched = !!(initial && initial.label);
      const devices = [THIS_PC].concat(C.devices);
      let dev = b.skill_id && !needsDevice(b.skill_id) ? THIS_PC : (devices.find(d => d.key === b.device_key) || devices.find(d => devName(d) === b.device || d.label === b.device) || null);
      if (!dev && b.device) dev = { key: b.device_key || '', label: b.device, category: '' };
      const dlg = h('dialog', { class: 'modal cx-modal cx-editor', 'aria-label': initial ? 'Edit button' : 'Add a button' });
      const body = h('div', { class: 'cx-editor-body' });
      const err = h('p', { class: 'cx-error', role: 'alert' });
      const done = v => { dlg.close(); dlg.remove(); if (back && back.focus) back.focus(); resolve(v); };
      const fits = (a, d) => (a.for === '*' ? d.category !== 'this_pc' : a.for.includes(d.category) || (!d.category && !a.for.includes('this_pc')));
      function setAction(a) {
        b.skill_id = a.id; b.params = {}; delete b.slider; delete b.off; delete b.kind;
        for (const [k, f] of Object.entries(a.fields || {})) if (f.def !== undefined) b.params[k] = f.def;
        if (a.generic) for (const [k, p] of Object.entries((a.schema || {}).properties || {})) if ((a.schema.required || []).includes(k)) b.params[k] = p.enum ? p.enum[0] : p.type === 'integer' || p.type === 'number' ? (p.minimum || 0) : '';
        suggest(); draw();
      }
      function suggest() { const a = actionOf(b.skill_id); if (!labelTouched && a && a.suggest) b.label = (a.suggest(b.params) || '').slice(0, 40); }
      /* Number options a slider can move: [name, label, min, max]. */
      function numberFields(a) {
        if (!a) return [];
        const props = ((C.skills[a.id] || {}).input || a.schema || {}).properties || {};
        const out = [];
        for (const [k, f] of Object.entries(a.fields || {})) if (f.range) out.push([k, f.label || k, f.range[0], f.range[1]]);
        for (const [k, pr] of Object.entries(props)) if (pr.type === 'integer' && !out.some(x => x[0] === k)) out.push([k, k, pr.minimum ?? 0, pr.maximum ?? 100]);
        return out;
      }
      function setKind(kind) {
        const a = actionOf(b.skill_id) || actionsAvailable().find(x => x.id === b.skill_id);
        b.kind = kind;
        if (kind === 'slider') {
          const nf = numberFields(a)[0];
          if (!nf) { b.kind = 'button'; return; }
          b.slider = b.slider && numberFields(a).some(x => x[0] === b.slider.param) ? b.slider : { param: nf[0], min: nf[2], max: nf[3], step: Math.max(1, Math.round((nf[3] - nf[2]) / 20)) };
          delete b.params[b.slider.param];
          if (!labelTouched) { b.label = b.label.replace(/\s*-?\d+$/, '') || 'Slider'; const li = dlg.querySelector('#cx-label'); if (li) li.value = b.label; }
        } else if (b.slider) { b.params[b.slider.param] = b.slider.min; delete b.slider; }
        if (kind === 'toggle' && !b.off) {
          const pair = { tv_wake: 'tv_sleep', tv_sleep: 'tv_wake' }[b.skill_id];
          const offA = actionOf(pair) || (dev ? actionsAvailable().find(x => x.id !== b.skill_id && fits(x, dev)) : null);
          b.off = offA ? { skill_id: offA.id, params: defaults(offA) } : null;
        }
        if (kind !== 'toggle') delete b.off;
        draw();
      }
      function defaults(a) { const o = {}; for (const [k, f] of Object.entries(a.fields || {})) if (f.def !== undefined) o[k] = f.def; return o; }
      function lookStep(a, n) {
        const p = profileOf() || { buttons: [] };
        const pages = [...new Set(p.buttons.map(x => x.page).filter(Boolean))], sections = [...new Set(p.buttons.map(x => x.section).filter(Boolean))];
        const nf = numberFields(a);
        const kindRow = h('fieldset', { class: 'cx-field' }, h('legend', { text: 'Type' }), h('div', { class: 'cx-choices' }, TYPES.map(([k, name, help]) => {
          const off = (k === 'slider' && !nf.length) || (['toggle', 'slider'].includes(k) && !v3Screen(C.screen));
          return h('label', { class: 'cx-choice' + ((b.kind || 'button') === k ? ' on' : '') + (off ? ' off' : ''), title: off ? (k === 'slider' && !nf.length ? 'This action has no number to slide' : 'Update the OpenBridge Companion on this screen first') : help },
            h('input', { type: 'radio', name: 'cx-kind', value: k, checked: (b.kind || 'button') === k, disabled: off, onchange: () => setKind(k) }), h('span', { text: name }));
        })));
        const extra = [];
        if (b.kind === 'slider' && b.slider) {
          const s = b.slider, f = nf.find(x => x[0] === s.param) || nf[0];
          const num = (key, lo, hi) => h('label', { class: 'cx-mini' }, key, h('input', { type: 'number', class: 'cx-input', min: lo, max: hi, value: s[key], oninput: e => { s[key] = parseInt(e.target.value, 10); drawPreview(); } }));
          extra.push(h('div', { class: 'cx-field' }, h('label', { text: 'Slider range' }), h('div', { class: 'row wrap' },
            nf.length > 1 ? h('select', { class: 'cx-input', 'aria-label': 'Number to slide', onchange: e => { const x = nf.find(y => y[0] === e.target.value); Object.assign(s, { param: x[0], min: x[2], max: x[3] }); draw(); } }, nf.map(x => h('option', { value: x[0], selected: x[0] === s.param, text: x[1] }))) : h('span', { class: 'muted small', text: f[1] }),
            num('min', f[2], f[3]), num('max', f[2], f[3]), num('step', 1, f[3] - f[2]))));
        }
        if (b.kind === 'toggle') {
          const offs = dev ? actionsAvailable().filter(x => fits(x, dev) && x.id !== 'pc_run') : [];
          const offA = b.off ? (actionOf(b.off.skill_id) || offs.find(x => x.id === b.off.skill_id)) : null;
          extra.push(h('div', { class: 'cx-field' }, h('label', { for: 'cx-off', text: 'When switched off, it should…' }),
            h('select', { id: 'cx-off', class: 'cx-input', onchange: e => { const x = offs.find(y => y.id === e.target.value); b.off = x ? { skill_id: x.id, params: defaults(x) } : null; draw(); } },
              h('option', { value: '', text: 'Choose an action', selected: !b.off }), offs.map(x => h('option', { value: x.id, selected: b.off && b.off.skill_id === x.id, text: x.name }))),
            offA && offA.fields ? Object.entries(offA.fields).filter(([, f]) => f.options).map(([k, f]) => h('select', { class: 'cx-input', 'aria-label': f.label, onchange: e => { b.off.params[k] = e.target.value; } },
              f.options.map(([val, txt]) => h('option', { value: val, selected: b.off.params[k] === val, text: txt })))) : null));
        }
        const text = (key, label, list, hint) => h('div', { class: 'cx-field cx-half' }, h('label', { for: 'cx-' + key, text: label }),
          h('input', { id: 'cx-' + key, class: 'cx-input', maxlength: String(C.look.max_section || 24), list: 'cx-' + key + '-list', value: b[key] || '', placeholder: hint, oninput: e => { b[key] = e.target.value.trim() || undefined; drawPreview(); } }),
          h('datalist', { id: 'cx-' + key + '-list' }, list.map(x => h('option', { value: x }))));
        const v3 = v3Screen(C.screen);
        return h('section', { class: 'cx-step' }, h('h3', {}, h('b', { text: String(n) }), 'Type and look'),
          kindRow, extra,
          v3 ? h('div', { class: 'row wrap cx-look-row' }, text('page', 'Page (tab)', pages, 'Optional, e.g. TV'), text('section', 'Section', sections.concat(dev && dev.category !== 'this_pc' ? [devName(dev)] : []), dev && dev.category !== 'this_pc' ? devName(dev) : 'Optional')) : null,
          v3 ? h('fieldset', { class: 'cx-field' }, h('legend', { text: 'Icon' }), h('div', { class: 'cx-icons' },
            h('button', { type: 'button', class: 'cx-ico' + (!b.icon ? ' on' : ''), 'aria-pressed': String(!b.icon), onclick: () => { delete b.icon; draw(); } }, 'none'),
            (C.look.icons || []).map(k => h('button', { type: 'button', class: 'cx-ico' + (b.icon === k ? ' on' : ''), title: k, 'aria-label': k, 'aria-pressed': String(b.icon === k), onclick: () => { b.icon = k; draw(); } }, GLYPH[k] || k)))) : null,
          v3 ? h('div', { class: 'row wrap cx-look-row' },
            h('fieldset', { class: 'cx-field' }, h('legend', { text: 'Color' }), h('div', { class: 'cx-swatches' },
              h('button', { type: 'button', class: 'cx-sw none' + (!b.color ? ' on' : ''), 'aria-label': 'Theme color', title: 'Theme color', onclick: () => { delete b.color; draw(); } }),
              (C.look.colors || []).map(k => h('button', { type: 'button', class: 'cx-sw' + (b.color === k ? ' on' : ''), style: '--sw:' + SWATCH[k], title: k, 'aria-label': k, 'aria-pressed': String(b.color === k), onclick: () => { b.color = k; draw(); } })))),
            h('fieldset', { class: 'cx-field' }, h('legend', { text: 'Size' }), h('div', { class: 'cx-choices' }, [['normal', 'Normal'], ['wide', 'Full width']].map(([k, txt]) => h('label', { class: 'cx-choice' + ((b.size || 'normal') === k ? ' on' : '') },
              h('input', { type: 'radio', name: 'cx-size', checked: (b.size || 'normal') === k, onchange: () => { b.size = k; draw(); } }), h('span', { text: txt })))))) :
            h('p', { class: 'muted small', text: 'Sections, icons, colors, switches and sliders appear once the OpenBridge Companion on this screen is updated.' }));
      }
      function fieldRow(k, f, schemaProp) {
        const id = 'cx-f-' + k, v = b.params[k];
        const set = val => { b.params[k] = val; suggest(); const li = dlg.querySelector('#cx-label'); if (li && !labelTouched) li.value = b.label; drawPreview(); };
        if (f.options || (schemaProp && schemaProp.enum)) {
          const opts = f.options || schemaProp.enum.map(x => [x, x]);
          return h('fieldset', { class: 'cx-field' }, h('legend', { text: f.label || k }), h('div', { class: 'cx-choices' }, opts.map(([val, text]) => h('label', { class: 'cx-choice' + (v === val ? ' on' : '') },
            h('input', { type: 'radio', name: id, value: val, checked: v === val, onchange: () => { set(val); draw(); } }), h('span', { text })))));
        }
        if (f.range || (schemaProp && (schemaProp.type === 'integer' || schemaProp.type === 'number'))) {
          const [min, max] = f.range || [schemaProp.minimum ?? 0, schemaProp.maximum ?? 100];
          const out = h('output', { for: id, text: v ?? min });
          return h('div', { class: 'cx-field' }, h('label', { for: id, text: f.label || k }), h('div', { class: 'cx-range' },
            h('input', { id, type: 'range', min, max, step: 1, value: v ?? min, oninput: e => { out.textContent = e.target.value; set(+e.target.value); } }), out));
        }
        if (f.app) {
          const known = APPS.some(a => a[0] === v);
          const custom = h('input', { id: id + '-pkg', class: 'cx-input', placeholder: 'App package, e.g. com.example.app', value: known ? '' : (v || ''), hidden: known, oninput: e => set(e.target.value.trim()) });
          return h('div', { class: 'cx-field' }, h('label', { for: id, text: f.label }), h('select', { id, class: 'cx-input', onchange: e => { if (e.target.value === '__other') { custom.hidden = false; custom.focus(); set(custom.value.trim()); } else { custom.hidden = true; set(e.target.value); } } },
            APPS.map(([pkg, name]) => h('option', { value: pkg, selected: v === pkg, text: name })), h('option', { value: '__other', selected: !known, text: 'Another app…' })), custom);
        }
        return h('div', { class: 'cx-field' }, h('label', { for: id, text: f.label || k }), h('input', { id, class: 'cx-input', value: v ?? '', placeholder: f.placeholder || '', maxlength: (schemaProp && schemaProp.maxLength) || 300, oninput: e => set(e.target.value) }));
      }
      const previewBtn = h('span', { class: 'cx-pill' });
      function drawPreview() {
        previewBtn.replaceChildren(...[b.icon ? h('i', { class: 'cx-glyph', text: GLYPH[b.icon] || '' }) : null, b.label || 'Button', b.kind === 'toggle' ? h('i', { class: 'cx-switch on' }) : null].filter(Boolean));
        setStyle(previewBtn, b.color ? '--accent:' + SWATCH[b.color] : '');
      }
      function draw() {
        const actions = dev ? actionsAvailable().filter(a => fits(a, dev)) : [];
        const a = actionOf(b.skill_id) || actionsAvailable().find(x => x.id === b.skill_id);
        const groups = {};
        for (const x of actions) (groups[x.group] = groups[x.group] || []).push(x);
        body.replaceChildren(
          h('section', { class: 'cx-step' }, h('h3', {}, h('b', { text: '1' }), 'Which device does it control?'),
            h('div', { class: 'cx-devices' }, devices.map(d => h('button', { type: 'button', class: 'cx-device' + (dev && dev.key === d.key ? ' on' : ''), 'aria-pressed': String(!!(dev && dev.key === d.key)),
              onclick: () => { dev = d; if (b.skill_id && !actionsAvailable().some(x => x.id === b.skill_id && fits(x, d))) { b.skill_id = ''; b.params = {}; } b.device = d.category === 'this_pc' ? null : devName(d); b.device_key = d.category === 'this_pc' ? null : d.key; draw(); } },
            icon(CAT_ICON[d.category] || 'unknown'), h('span', { text: d.category === 'this_pc' ? d.label : devName(d) }))),
              C.devices.length ? null : h('p', { class: 'muted small', text: 'No device discovered yet. Run Discover on the Devices page to see your TV, vacuum or phone here.' }))),
          dev ? h('section', { class: 'cx-step' }, h('h3', {}, h('b', { text: '2' }), 'What should the button do?'),
            actions.length ? Object.entries(groups).map(([g, list]) => h('div', { class: 'cx-group' }, h('h4', { text: g }), h('div', { class: 'cx-actions' }, list.map(x => h('button', { type: 'button', class: 'cx-action' + (b.skill_id === x.id ? ' on' : ''), 'aria-pressed': String(b.skill_id === x.id), onclick: () => setAction(x) }, x.name)))))
              : h('p', { class: 'muted small', text: 'OpenBridge has no action for this device yet.' })) : null,
          a && Object.keys(a.generic ? ((a.schema || {}).properties || {}) : (a.fields || {})).some(k => !(b.kind === 'slider' && b.slider && b.slider.param === k)) ? h('section', { class: 'cx-step' }, h('h3', {}, h('b', { text: '3' }), 'Options'),
            (a.generic ? Object.entries(a.schema.properties).map(([k, p]) => [k, { label: k }, p]) : Object.entries(a.fields).map(([k, f]) => [k, f]))
              .filter(([k]) => !(b.kind === 'slider' && b.slider && b.slider.param === k)).map(([k, f, p]) => fieldRow(k, f, p))) : null,
          a ? h('section', { class: 'cx-step' }, h('h3', {}, h('b', { text: a.fields || a.generic ? '4' : '3' }), 'Text on the button'),
            h('div', { class: 'cx-label-row' }, h('input', { id: 'cx-label', class: 'cx-input', maxlength: '40', value: b.label, 'aria-label': 'Text on the button', oninput: e => { b.label = e.target.value; labelTouched = true; drawPreview(); count.textContent = `${b.label.length}/40`; } }), previewBtn),
            h('p', { class: 'muted small' }, count)) : null,
          a ? lookStep(a, a.fields || a.generic ? 5 : 4) : null);
        count.textContent = `${b.label.length}/40`; drawPreview();
      }
      const count = h('span');
      const save = h('button', { class: 'primary', type: 'button', onclick: () => {
        b.label = (b.label || '').trim();
        if (!dev) return (err.textContent = 'Choose a device first.');
        if (!b.skill_id) return (err.textContent = 'Choose what the button does.');
        if (!b.label) return (err.textContent = 'Give the button a short text.');
        const p = profileOf();
        if (p && p.buttons.some(x => x !== initial && x.label.toLowerCase() === b.label.toLowerCase())) return (err.textContent = 'Another button already has this text.');
        if (b.skill_id === 'app_launch' && !b.params.package) return (err.textContent = 'Choose an app.');
        if (b.kind === 'slider') {
          const s = b.slider || {};
          if (![s.min, s.max, s.step].every(Number.isInteger) || s.min >= s.max || s.step < 1) return (err.textContent = 'The slider needs whole numbers with min below max and a step of 1 or more.');
        }
        if (b.kind === 'toggle' && !(b.off && b.off.skill_id)) return (err.textContent = 'Choose what the switch does when it is turned off.');
        if (!b.kind || b.kind === 'button') delete b.kind;
        if (!needsDevice(b.skill_id)) { b.device = null; b.device_key = null; }
        done(b);
      } }, initial ? 'Save button' : 'Add button');
      dlg.append(h('div', { class: 'cx-editor-head' }, h('h2', { text: initial ? 'Edit button' : 'Add a button' }), h('button', { class: 'icon-btn', type: 'button', 'aria-label': 'Close', onclick: () => done(null) }, icon('close'))),
        body, err, h('div', { class: 'cx-modal-actions' }, h('button', { class: 'ghost', type: 'button', onclick: () => done(null) }, 'Cancel'), save));
      dlg.addEventListener('cancel', e => { e.preventDefault(); done(null); });
      draw();
      document.body.append(dlg); dlg.showModal();
      const first = dlg.querySelector('.cx-device.on, .cx-device'); if (first) first.focus();
    });
  }

  // ---------- screen look (columns, theme) ----------
  function lookPanel(p) {
    const lay = p.layout || {}, th = lay.theme || {};
    const set = (fn) => { const l = JSON.parse(JSON.stringify(p.layout || { columns: 1 })); fn(l); l.theme = Object.fromEntries(Object.entries(l.theme || {}).filter(([, v]) => v !== undefined)); if (!Object.keys(l.theme).length) delete l.theme; p.layout = l; paint(); queueSave(); };
    const radios = (legend, name, opts, cur, onPick) => h('fieldset', { class: 'cx-field' }, h('legend', { text: legend }), h('div', { class: 'cx-choices' }, opts.map(([v, txt]) => h('label', { class: 'cx-choice' + (cur === v ? ' on' : '') },
      h('input', { type: 'radio', name, checked: cur === v, onchange: () => onPick(v) }), h('span', { text: txt })))));
    return h('details', { class: 'cx-look', open: C.lookOpen || null, ontoggle: e => { C.lookOpen = e.target.open; } },
      h('summary', {}, 'Screen look', h('span', { class: 'muted small', text: ` · ${lay.columns || 1} column${(lay.columns || 1) > 1 ? 's' : ''}${th.accent ? ' · ' + th.accent : ''}${th.background ? ' · ' + th.background : ''}` })),
      h('div', { class: 'cx-look-body' },
        radios('Columns', 'cx-cols', [[1, '1'], [2, '2'], [3, '3']].slice(0, C.look.max_columns || 3), lay.columns || 1, v => set(l => { l.columns = v; })),
        h('fieldset', { class: 'cx-field' }, h('legend', { text: 'Accent color' }), h('div', { class: 'cx-swatches' },
          (C.look.colors || []).map(k => h('button', { type: 'button', class: 'cx-sw' + ((th.accent || 'cyan') === k ? ' on' : ''), style: '--sw:' + SWATCH[k], title: k, 'aria-label': k, 'aria-pressed': String((th.accent || 'cyan') === k), onclick: () => set(l => { l.theme = Object.assign({}, l.theme, { accent: k }); }) })))),
        radios('Background', 'cx-bg', (C.look.backgrounds || []).map(v => [v, v[0].toUpperCase() + v.slice(1)]), th.background || 'dark', v => set(l => { l.theme = Object.assign({}, l.theme, { background: v }); })),
        radios('Density', 'cx-den', (C.look.densities || []).map(v => [v, v[0].toUpperCase() + v.slice(1)]), th.density || 'normal', v => set(l => { l.theme = Object.assign({}, l.theme, { density: v }); })),
        h('div', { class: 'cx-field' }, h('label', { for: 'cx-radius', text: 'Corner radius' }), h('div', { class: 'cx-range' },
          h('input', { id: 'cx-radius', type: 'range', min: (C.look.radius || [0, 28])[0], max: (C.look.radius || [0, 28])[1], value: th.radius ?? 16, onchange: e => set(l => { l.theme = Object.assign({}, l.theme, { radius: +e.target.value }); }) }),
          h('output', { text: th.radius ?? 16 }))),
        lay.theme ? h('button', { type: 'button', class: 'link-btn', onclick: () => set(l => { delete l.theme; }) }, 'Reset the theme') : null));
  }

  // ---------- Generate from my devices ----------
  async function generate() {
    const scr = screenOf(C.screen);
    let prop;
    if (C.demo) {
      const tv = C.devices.find(d => d.category === 'tv'), vac = C.devices.find(d => d.category === 'vacuum');
      const b = [];
      if (tv) b.push({ label: 'Screen', skill_id: 'tv_wake', device: devName(tv), device_key: tv.key, params: {}, kind: 'toggle', off: { skill_id: 'tv_sleep', params: {} }, section: devName(tv), icon: 'power', size: 'wide' },
        { label: 'Volume', skill_id: 'tv_volume_set', device: devName(tv), device_key: tv.key, params: {}, kind: 'slider', slider: { param: 'value', min: 0, max: 100, step: 5 }, section: devName(tv), icon: 'volume', size: 'wide' },
        { label: 'YouTube', skill_id: 'app_launch', device: devName(tv), device_key: tv.key, params: { package: APPS[0][0] }, section: devName(tv), icon: 'app' });
      if (vac) b.push(...TEMPLATES[1].make(vac).map((x, i) => Object.assign(x, { section: devName(vac), icon: ['play', 'pause', 'dock', 'search'][i] })));
      prop = { name: 'My devices', buttons: b, layout: { columns: formOf(scr) === 'tv' ? 3 : formOf(scr) === 'watch' ? 1 : 2 }, devices: [tv, vac].filter(Boolean).map(devName) };
    } else {
      try { prop = await post('/api/v2/control_profiles/generate', { relay_id: C.screen, form_factor: formOf(scr), name: 'My devices' }); }
      catch (e) { C.error = e.message; paint(); return; }
    }
    const sections = [...new Set(prop.buttons.map(b => b.page || b.section).filter(Boolean))];
    const list = h('ul', { class: 'cx-confirm-list' }, sections.length ? sections.map(s => h('li', {}, h('strong', { text: s }), h('span', { text: prop.buttons.filter(b => (b.page || b.section) === s).map(b => b.label).join(' · ') })))
      : prop.buttons.map(b => h('li', {}, h('strong', { text: b.label }), h('span', { text: describe(b).what }))));
    const name = await ask(`OpenBridge found ${prop.devices.length} device${prop.devices.length > 1 ? 's' : ''} with controls ready: ${prop.buttons.length} control${prop.buttons.length > 1 ? 's' : ''} are proposed. This creates a new profile; nothing is sent until you press Send.`,
      { title: 'Generate from my devices', input: prop.name, ok: 'Create the profile', body: list });
    if (!name || !name.trim()) return;
    await newProfile(prop.buttons, name.trim(), prop.layout);
  }

  // ---------- JSON (developers) ----------
  const KIND_TYPE = { toggle: 'switch', slider: 'slider', confirm: 'confirm' };
  const TYPE_KIND = { switch: 'toggle', slider: 'slider', confirm: 'confirm', button: 'button' };
  /* Same file format as src/runtime/custom_ui.py (to_file / from_file): pages > sections > controls. */
  function toFile(p) {
    const pages = [];
    for (const b of p.buttons) {
      if (!pages.length || pages[pages.length - 1].k !== (b.page || null)) pages.push({ k: b.page || null, sections: [] });
      const secs = pages[pages.length - 1].sections;
      if (!secs.length || secs[secs.length - 1].k !== (b.section || null)) secs.push({ k: b.section || null, controls: [] });
      const c = { label: b.label, action: b.skill_id };
      if (KIND_TYPE[b.kind]) c.type = KIND_TYPE[b.kind];
      if (b.device) c.device = b.device;
      if (b.params && Object.keys(b.params).length) c.options = Object.assign({}, b.params);
      if (b.slider) Object.assign(c, { slide: b.slider.param, min: b.slider.min, max: b.slider.max, step: b.slider.step });
      if (b.off) { c.off = { action: b.off.skill_id }; if (b.off.params && Object.keys(b.off.params).length) c.off.options = Object.assign({}, b.off.params); }
      for (const k of ['icon', 'color', 'size']) if (b[k] && !(k === 'size' && b[k] === 'normal')) c[k] = b[k];
      secs[secs.length - 1].controls.push(c);
    }
    const doc = { $schema: 'https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-ui.schema.json', openbridge_ui: 1, name: p.name };
    if (p.layout && p.layout.theme) doc.theme = p.layout.theme;
    if (p.layout && p.layout.columns) doc.columns = p.layout.columns;
    doc.pages = pages.map(pg => Object.assign(pg.k ? { name: pg.k } : {}, { sections: pg.sections.map(s => Object.assign(s.k ? { name: s.k } : {}, { controls: s.controls })) }));
    return doc;
  }
  /* Demo only: the server does the real checks (/api/v2/custom_ui/validate). */
  function fromFileLocal(doc) {
    if (!doc || doc.openbridge_ui !== 1 || !doc.name) throw new Error('Add "openbridge_ui": 1 and a "name"');
    const pages = doc.pages || (doc.sections ? [{ sections: doc.sections }] : [{ sections: [{ controls: doc.controls || [] }] }]);
    const buttons = [];
    for (const pg of pages) for (const s of pg.sections || []) for (const c of s.controls || []) {
      const b = { label: c.label, skill_id: c.action, device: c.device || null, device_key: null, params: c.options || {} };
      const k = TYPE_KIND[c.type || 'button']; if (!k) throw new Error(`"${c.label}": unknown type`);
      if (k !== 'button') b.kind = k;
      if (pg.name) b.page = pg.name; if (s.name) b.section = s.name;
      for (const x of ['icon', 'color', 'size']) if (c[x]) b[x] = c[x];
      if (k === 'slider') b.slider = { param: c.slide, min: c.min, max: c.max, step: c.step || 1 };
      if (k === 'toggle') b.off = { skill_id: (c.off || {}).action, params: (c.off || {}).options || {} };
      buttons.push(b);
    }
    const layout = doc.columns || doc.theme ? Object.assign({ columns: doc.columns || 1 }, doc.theme ? { theme: doc.theme } : {}) : null;
    return { ok: true, name: doc.name, buttons, layout };
  }
  function jsonEditor() {
    const p = profileOf();
    const back = document.activeElement;
    const dlg = h('dialog', { class: 'modal cx-modal cx-json', 'aria-label': 'Edit as JSON' });
    const area = h('textarea', { class: 'cx-code', spellcheck: 'false', 'aria-label': 'Screen as JSON', rows: '22' });
    area.value = JSON.stringify(p ? toFile(p) : { $schema: 'https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-ui.schema.json', openbridge_ui: 1, name: 'My screen', columns: 2, pages: [{ name: 'Main', sections: [{ name: 'Section', controls: [{ label: 'Vol +', action: 'tv_volume_step', options: { direction: 'up' }, device: (C.devices.find(d => d.category === 'tv') || {}).label || 'Android TV' }] }] }] }, null, 2);
    const out = h('p', { class: 'cx-json-status', role: 'status' });
    let last = null, timer = null;
    const done = () => { clearTimeout(timer); dlg.close(); dlg.remove(); if (back && back.focus) back.focus(); };
    async function check() {
      let doc;
      try { doc = JSON.parse(area.value); } catch (e) { last = null; out.className = 'cx-json-status bad'; out.textContent = 'Not valid JSON: ' + e.message; return; }
      try {
        last = C.demo ? fromFileLocal(doc) : await post('/api/v2/custom_ui/validate', { doc });
      } catch (e) { last = { ok: false, error: e.message }; }
      if (last.ok) { out.className = 'cx-json-status ok'; out.textContent = `✓ ${last.buttons.length} control${last.buttons.length > 1 ? 's' : ''}${last.pages && last.pages.filter(Boolean).length ? ' on ' + last.pages.filter(Boolean).length + ' page(s)' : ''}. Apply to use it.`; }
      else { out.className = 'cx-json-status bad'; out.textContent = last.error; }
    }
    area.addEventListener('input', () => { clearTimeout(timer); last = null; out.className = 'cx-json-status'; out.textContent = 'Checking…'; timer = setTimeout(check, 450); });
    area.addEventListener('keydown', e => { if (e.key === 'Tab') { e.preventDefault(); const s = area.selectionStart; area.setRangeText('  ', s, area.selectionEnd, 'end'); } });
    const apply = h('button', { class: 'primary', type: 'button', onclick: async () => {
      if (!last) await check();
      if (!last || !last.ok) return;
      if (p) { p.name = last.name; p.buttons = last.buttons; if (last.layout) p.layout = last.layout; else delete p.layout; done(); paint(); queueSave(); }
      else { done(); await newProfile(last.buttons, last.name, last.layout); }
    } }, p ? 'Apply to this profile' : 'Create the profile');
    const download = h('button', { class: 'ghost', type: 'button', onclick: () => {
      const a = h('a', { href: URL.createObjectURL(new Blob([area.value], { type: 'application/json' })), download: ((p && p.name) || 'my-screen').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') + '.obui.json' });
      document.body.append(a); a.click(); a.remove();
    } }, 'Download');
    const copy = h('button', { class: 'ghost', type: 'button', onclick: () => { if (navigator.clipboard) navigator.clipboard.writeText(area.value).then(() => flash('Copied.', 'ok')); } }, 'Copy');
    const load = h('label', { class: 'ghost small cx-file-pick' }, 'Open a file…', h('input', { type: 'file', accept: '.json,application/json', hidden: true, onchange: e => { const f = e.target.files[0]; if (!f) return; f.text().then(x => { area.value = x; area.dispatchEvent(new Event('input')); }); } }));
    dlg.append(
      h('div', { class: 'cx-editor-head' }, h('h2', { text: 'Edit as JSON' }), h('button', { class: 'icon-btn', type: 'button', 'aria-label': 'Close', onclick: done }, icon('close'))),
      h('p', { class: 'muted small' }, 'Pages are tabs on the Companion, sections group controls, "type" is button, confirm, switch or slider. ',
        h('a', { href: '/api/v2/custom_ui/schema', target: '_blank', rel: 'noopener' }, 'JSON Schema'), ' (VS Code completes it through the "$schema" line) · ',
        h('a', { href: 'https://github.com/toskaman/openbridge/blob/main/docs/CUSTOM_CONTROLS.md#custom-ui-files', target: '_blank', rel: 'noopener' }, 'Guide'), '.'),
      area, out,
      h('div', { class: 'cx-modal-actions' }, load, copy, download, h('button', { class: 'ghost', type: 'button', onclick: done }, 'Cancel'), apply));
    dlg.addEventListener('cancel', e => { e.preventDefault(); done(); });
    document.body.append(dlg); dlg.showModal(); area.focus();
    check();
  }

  // ---------- custom UI files on this PC ----------
  async function filesDialog() {
    let st;
    try { st = await get('/api/v2/custom_ui'); } catch (e) { C.error = 'Custom UI folder: ' + e.message; paint(); return; }
    const p = profileOf(), scr = screenOf(C.screen);
    const back = document.activeElement;
    const dlg = h('dialog', { class: 'modal cx-modal cx-files', 'aria-label': 'Custom UI files' });
    const done = () => { dlg.close(); dlg.remove(); if (back && back.focus) back.focus(); };
    async function use(file) {
      try { const r = await post('/api/v2/custom_ui/import', { relay_id: C.screen, file }); done(); await load(); C.profile = r.profile.id; paint(); flash(`"${r.profile.name}" imported from ${file}.`, 'ok'); }
      catch (e) { flash(e.message, 'bad'); }
    }
    async function exportNow() {
      try { const r = await post('/api/v2/custom_ui/export', { relay_id: C.screen, profile_id: p.id }); done(); await load(); flash(`Saved as ${r.file}. Edit it in any editor, then import it again or turn on live reload.`, 'ok'); }
      catch (e) { flash(e.message, 'bad'); }
    }
    async function setLive(on) {
      if (on) {
        const ok = await ask(`From now on, every time ${p.file} is saved, this profile is updated${screenData(C.screen).active === p.id ? ` and sent to ${scr ? scr.label : 'the screen'} again` : ''}. OpenBridge still checks every control; a file with an error is ignored and the screen keeps the last good version.`, { title: 'Turn on live reload?', ok: 'Turn on' });
        if (!ok) return;
      }
      try { await post('/api/v2/control_profiles/live', { relay_id: C.screen, profile_id: p.id, live: on, consent: true }); done(); await load(); flash(on ? 'Live reload is on.' : 'Live reload is off.', 'ok'); }
      catch (e) { flash(e.message, 'bad'); }
    }
    dlg.append(
      h('div', { class: 'cx-editor-head' }, h('h2', { text: 'Custom UI files' }), h('button', { class: 'icon-btn', type: 'button', 'aria-label': 'Close', onclick: done }, icon('close'))),
      h('p', { class: 'muted small' }, 'Each ', h('code', { text: '*.obui.json' }), ' file in this folder is one screen. Edit them with any editor (VS Code checks them with the JSON Schema).'),
      h('p', {}, h('code', { class: 'cx-path', text: st.folder || 'unavailable' })),
      p ? h('div', { class: 'cx-live' }, h('h3', { text: `This profile: ${p.name}` }),
        p.file ? h('p', { class: 'small' }, 'Linked to ', h('code', { text: p.file }), p.file_error ? h('span', { class: 'cx-bad', text: ' · last save refused: ' + p.file_error }) : null) : h('p', { class: 'muted small', text: 'Not linked to a file yet.' }),
        h('div', { class: 'row wrap' },
          h('button', { type: 'button', class: 'ghost small', onclick: exportNow }, p.file ? 'Write it to the file again' : 'Save it as a file'),
          p.file ? h('label', { class: 'row wrap cx-module' }, h('input', { type: 'checkbox', checked: !!p.live || null, onchange: e => setLive(e.target.checked) }), h('span', { text: 'Live reload when the file is saved' })) : null)) : null,
      h('h3', { text: 'Files in the folder' }),
      st.files.length ? h('ul', { class: 'cx-file-list' }, st.files.map(f => h('li', { class: f.valid ? '' : 'bad' },
        h('div', {}, h('strong', { text: f.name || f.file }), h('small', { class: 'muted', text: f.valid ? ` ${f.file} · ${f.controls} controls${f.pages > 1 ? ' · ' + f.pages + ' pages' : ''}` : ` ${f.file} · ${f.error}` })),
        h('button', { type: 'button', class: 'ghost small', disabled: !f.valid || null, onclick: () => use(f.file) }, `Use on this ${word(scr)}`))))
        : h('p', { class: 'muted small', text: 'No file yet. Save a profile as a file, or copy an example from docs/examples/custom-ui in the OpenBridge repository.' }),
      h('div', { class: 'cx-modal-actions' }, h('button', { class: 'ghost', type: 'button', onclick: done }, 'Close')));
    dlg.addEventListener('cancel', e => { e.preventDefault(); done(); });
    document.body.append(dlg); dlg.showModal();
  }

  // ---------- button list ----------
  async function addButton() {
    const p = profileOf(); if (!p) return;
    if (p.buttons.length >= maxButtons()) { flash(`This screen shows at most ${maxButtons()} buttons.`, 'bad'); return; }
    const b = await editButton(null);
    if (!b) return;
    p.buttons.push(b); paint(); queueSave();
  }
  async function editAt(i) {
    const p = profileOf(); const b = await editButton(p.buttons[i]);
    if (!b) return;
    p.buttons[i] = b; paint(); queueSave();
  }
  function removeAt(i) {
    const p = profileOf(); const [gone] = p.buttons.splice(i, 1); paint(); queueSave();
    undoToast(`Removed "${gone.label}".`, () => { p.buttons.splice(i, 0, gone); paint(); queueSave(); });
  }
  function move(i, j) { const p = profileOf(); if (j < 0 || j >= p.buttons.length) return; const [b] = p.buttons.splice(i, 1); p.buttons.splice(j, 0, b); paint(); queueSave(); const el = root.querySelector(`[data-row="${j}"] .cx-row-main`); if (el) el.focus(); }
  function undoToast(text, undo) {
    const box = document.getElementById('toasts'); if (!box) return;
    const t = h('div', { class: 'toast', role: 'status' }, text, ' ', h('button', { class: 'link-btn', type: 'button', onclick: () => { t.remove(); undo(); } }, 'Undo'));
    box.append(t); setTimeout(() => t.remove(), 6000);
  }

  // ---------- painting ----------
  function screenList() {
    return h('nav', { class: 'cx-screens', 'aria-label': 'Screens' }, h('h2', { class: 'cx-side-title', text: 'Screens' }),
      C.screens.map(s => {
        const sd = screenData(s.relay_id), n = sd.profiles.length;
        return h('button', { type: 'button', class: 'cx-screen' + (s.relay_id === C.screen ? ' on' : ''), 'aria-current': s.relay_id === C.screen ? 'true' : null,
          onclick: () => { C.screen = s.relay_id; C.profile = ''; pickDefaults(); paint(); } },
        h('span', { class: 'cx-screen-ico' }, icon(CAT_ICON[s.category] || 'unknown')),
        h('span', { class: 'cx-screen-text' }, h('strong', { text: s.label }), h('small', { text: (s.unpaired ? 'Not paired' : s.online ? 'Online' : 'Offline') + ' · ' + (n ? `${n} profile${n > 1 ? 's' : ''}` : 'no profile yet') })),
        h('i', { class: 'cx-dot ' + (s.online ? 'on' : 'off'), 'aria-hidden': 'true' }));
      }),
      C.demo ? h('button', { type: 'button', class: 'ghost small cx-demo-btn', onclick: leaveDemo }, 'Leave the demo') : null);
  }
  function statusOf(p) {
    const sd = screenData(C.screen);
    if (!p) return null;
    if (p._dirty || C.saving) return ['Saving…', 'muted'];
    const applied = sd.applied && sd.applied.profile_id === p.id;
    const same = applied && (C.demo ? sd.applied.digest === digestOf(p.buttons, p.layout) : sd.applied.digest === p.digest);
    const liveMatch = sd.live && sd.live.length === p.buttons.length && sd.live.every((l, i) => l.label === p.buttons[i].label);
    if (applied && same && liveMatch) return [`On the ${word(screenOf(C.screen))} now`, 'ok'];
    if (applied) return ['Changed since you sent it', 'warn'];
    return [`Not on the ${word(screenOf(C.screen))}`, 'muted'];
  }
  let statusEl = null;
  function paintStatus() {
    if (!statusEl) return;
    const s = statusOf(profileOf());
    statusEl.replaceChildren(...(s ? [h('i', { class: 'cx-dot ' + s[1], 'aria-hidden': 'true' }), s[0]] : []));
    statusEl.className = 'cx-status ' + (s ? s[1] : '');
  }
  function profileBar() {
    const sd = screenData(C.screen), scr = screenOf(C.screen);
    return h('div', { class: 'cx-profiles' },
      h('div', { class: 'cx-tabs', role: 'tablist', 'aria-label': 'Profiles' },
        sd.profiles.map(p => h('button', { type: 'button', role: 'tab', class: 'cx-tab' + (p.id === C.profile ? ' on' : ''), 'aria-selected': String(p.id === C.profile),
          onclick: () => { C.profile = p.id; paint(); } }, p.name, sd.active === p.id ? h('i', { class: 'cx-dot ok', title: `Last sent to the ${word(scr)}`, 'aria-label': '(on screen)' }) : null)),
        h('button', { type: 'button', class: 'cx-tab cx-tab-new', onclick: () => newProfile() }, icon('plus'), 'New profile')));
  }
  function editor() {
    const p = profileOf(), scr = screenOf(C.screen), sd = screenData(C.screen);
    if (!p) {
      const tvs = C.devices.filter(d => d.category === 'tv'), vacs = C.devices.filter(d => d.category === 'vacuum');
      return h('section', { class: 'cx-empty panel' }, h('h2', { text: `Create your first profile for ${scr ? scr.label : 'this screen'}` }),
        h('p', { class: 'muted', text: 'A profile is a set of buttons. Make one for each moment ("Movie night", "Cleaning") and switch in one click.' }),
        h('div', { class: 'cx-starts' },
          h('button', { type: 'button', class: 'cx-start cx-start-gen', onclick: generate }, icon('auto'), h('strong', { text: 'Generate from my devices' }), h('small', { text: 'A full screen from what OpenBridge found; adjust it after' })),
          h('button', { type: 'button', class: 'cx-start', onclick: () => newProfile([]) }, icon('plus'), h('strong', { text: 'Start empty' }), h('small', { text: 'Add your buttons one by one' })),
          h('button', { type: 'button', class: 'cx-start', onclick: jsonEditor }, h('span', { class: 'cx-code-ico', text: '{ }' }), h('strong', { text: 'Paste a JSON screen' }), h('small', { text: 'For developers: a .obui.json file' })),
          TEMPLATES.map(t => { const d = (t.needs === 'tv' ? tvs : vacs)[0]; return h('button', { type: 'button', class: 'cx-start', disabled: !d, title: d ? null : `No ${t.needs === 'tv' ? 'TV' : 'robot vacuum'} discovered yet`, onclick: () => newProfile(t.make(d), t.name) }, icon(t.needs), h('strong', { text: t.name }), h('small', { text: d ? `Ready-made buttons for ${devName(d)}` : 'Discover the device first' })); }),
          sd.live && sd.live.some(l => l.editable) ? h('button', { type: 'button', class: 'cx-start', onclick: capture }, icon('watch'), h('strong', { text: 'Copy what is on the screen' }), h('small', { text: 'Edit the buttons OpenBridge made for you' })) : null));
    }
    const max = maxButtons();
    statusEl = h('span', { class: 'cx-status' });
    const rows = [];
    p.buttons.forEach((b, i) => {
      const prev = p.buttons[i - 1] || {};
      if (i === 0 ? (b.page || b.section) : (b.page !== prev.page || b.section !== prev.section))
        rows.push(h('li', { class: 'cx-group-head', 'aria-hidden': 'true' }, b.page ? h('span', { class: 'cx-chip', text: b.page }) : null, h('span', { text: b.section || (b.page ? '' : 'No section') })));
      rows.push(row(b, i));
    });
    const list = h('ol', { class: 'cx-list', 'aria-label': 'Buttons, in screen order' }, rows);
    function row(b, i) {
      const d = describe(b);
      const kind = { toggle: 'Switch', slider: 'Slider', confirm: 'Asks first' }[b.kind];
      return h('li', { class: 'cx-row', 'data-row': i, draggable: 'true',
        ondragstart: e => { C.dragFrom = i; e.dataTransfer.effectAllowed = 'move'; e.currentTarget.classList.add('dragging'); },
        ondragend: e => e.currentTarget.classList.remove('dragging'),
        ondragover: e => { e.preventDefault(); e.currentTarget.classList.add('over'); },
        ondragleave: e => e.currentTarget.classList.remove('over'),
        ondrop: e => { e.preventDefault(); e.currentTarget.classList.remove('over'); if (C.dragFrom !== null && C.dragFrom !== i) move(C.dragFrom, i); C.dragFrom = null; } },
      h('span', { class: 'cx-grip', 'aria-hidden': 'true', title: 'Drag to reorder' }, '⋮⋮'),
      h('button', { type: 'button', class: 'cx-row-main', onclick: () => editAt(i), 'aria-label': `Edit ${b.label}` },
        h('strong', {}, b.icon ? h('i', { class: 'cx-glyph', style: b.color ? 'color:' + SWATCH[b.color] : null, text: GLYPH[b.icon] || '' }) : null, b.label, kind ? h('em', { class: 'cx-kind', text: kind }) : null),
        h('small', { text: b.kind === 'slider' && b.slider ? `${d.what.replace(/:.*$/, '')} · ${b.slider.min}-${b.slider.max} · ${d.on}` : b.kind === 'toggle' && b.off ? `On: ${d.what} · Off: ${describe({ skill_id: b.off.skill_id, params: b.off.params, device: b.device }).what} · ${d.on}` : `${d.what} · ${d.on}` })),
      h('span', { class: 'cx-row-tools' },
        h('button', { type: 'button', class: 'icon-btn tiny', 'aria-label': `Move ${b.label} up`, disabled: i === 0, onclick: () => move(i, i - 1) }, '↑'),
        h('button', { type: 'button', class: 'icon-btn tiny', 'aria-label': `Move ${b.label} down`, disabled: i === p.buttons.length - 1, onclick: () => move(i, i + 1) }, '↓'),
        h('button', { type: 'button', class: 'icon-btn tiny cx-del', 'aria-label': `Remove ${b.label}`, onclick: () => removeAt(i) }, icon('close'))));
    }
    const head = h('div', { class: 'cx-edit-head' },
      h('div', {}, h('h2', { text: p.name }), statusEl, p.file ? h('small', { class: 'cx-file muted', title: p.file_error || null }, (p.live ? '⟳ Live from ' : 'From ') + p.file, p.file_error ? h('b', { class: 'cx-bad', text: ' · last save has an error' }) : null) : null),
      h('div', { class: 'cx-edit-tools' },
        h('button', { type: 'button', class: 'ghost small', onclick: jsonEditor, title: 'Edit this screen as a JSON file' }, '{ } Edit as JSON'),
        C.demo ? null : h('button', { type: 'button', class: 'ghost small', onclick: filesDialog, title: 'Custom UI files on this PC' }, 'Files'),
        h('button', { type: 'button', class: 'ghost small', onclick: renameProfile }, 'Rename'),
        h('button', { type: 'button', class: 'ghost small', onclick: duplicateProfile }, 'Duplicate'),
        h('button', { type: 'button', class: 'ghost small cx-danger', onclick: deleteProfile }, 'Delete')));
    const legacy = !v3Screen(C.screen) && usesV3(p);
    const upd = updateBanner(scr);
    const panel = h('section', { class: 'panel cx-editor-panel', 'aria-label': 'Profile buttons' }, head,
      upd,
      legacy ? h('p', { class: 'mode-banner warn', role: 'status', text: `The OpenBridge Companion on this ${word(scr)} is older: it shows up to ${C.data.max_buttons_legacy || 12} plain buttons. Update it to see switches, sliders, sections and more buttons.` }) : null,
      p.buttons.length ? list : h('p', { class: 'cx-none muted', text: 'No buttons yet. Add the first one: pick a device, pick what it does, done.' }),
      h('div', { class: 'cx-add-row' },
        h('button', { type: 'button', class: 'cx-add', disabled: p.buttons.length >= max, onclick: addButton }, icon('plus'), 'Add a button'),
        h('span', { class: 'muted small', text: `${p.buttons.length} of ${max} buttons` })),
      v3Screen(C.screen) ? lookPanel(p) : null,
      v3Screen(C.screen) && !C.demo ? deviceEditToggle() : null);
    setTimeout(paintStatus);
    return panel;
  }
  // A newer Companion is ready on this PC: say so on the screen's page and install it over adb in one click.
  function updateBanner(scr) {
    if (C.demo || !C.updates || !C.updates.available) return null;
    const u = (C.updates.screens || []).find(x => x.relay_id === C.screen);
    if (!u || !['update_available', 'unknown'].includes(u.state)) return null;
    const to = C.updates.available.version_name, from = u.installed || 'an older version';
    const run = async () => {
      const ok = await ask(`OpenBridge installs Companion ${to} on this ${word(scr)} over USB (or Wi-Fi debugging). The pairing and your screens are kept. The app restarts once.`, { title: 'Update the Companion?', ok: 'Update' });
      if (!ok) return;
      try { await post('/api/v2/companion/update', { relay_id: C.screen, consent: true }); flash(`Installing Companion ${to}… keep the ${word(scr)} connected.`, 'ok'); setTimeout(load, 15000); }
      catch (e) { flash(e.message, 'bad'); }
    };
    return h('div', { class: 'mode-banner cx-update', role: 'status' },
      h('span', { text: `Companion ${to} is ready (this ${word(scr)} runs ${from}).` }),
      u.can_install ? h('button', { type: 'button', class: 'ghost small', onclick: run }, 'Update now')
        : h('span', { class: 'muted small', text: ` Connect it with USB or Wi-Fi debugging, run Discover, then update.` }));
  }

  // Layout v3 Companions can edit their own layout (move, restyle, remove, add from the devices found).
  function deviceEditToggle() {
    const sd = screenData(C.screen), scr = screenOf(C.screen), on = sd.device_edit !== false;
    async function set(allowed) {
      try { await post('/api/v2/control_profiles/device_edit', { relay_id: C.screen, allowed }); await load(); flash(allowed ? `The ${word(scr)} can edit its own layout.` : `Editing from the ${word(scr)} is off.`, 'ok'); }
      catch (e) { flash(e.message, 'bad'); }
    }
    return h('div', { class: 'cx-live cx-device-edit' }, h('h3', { text: 'Edit from the screen' }),
      h('label', { class: 'row wrap cx-module' }, h('input', { type: 'checkbox', checked: on || null, onchange: e => set(e.target.checked) }),
        h('span', { text: `Let the ${word(scr)} edit this layout (Edit button on the Companion)` })),
      h('p', { class: 'muted small', text: 'It can move, restyle and remove controls, add ones made from your devices, or regenerate the screen. Every change is checked and saved here, in the active profile.' }));
  }

  function preview() {
    const p = profileOf(), scr = screenOf(C.screen), sd = screenData(C.screen);
    const cat = scr && ['tv', 'phone', 'tablet'].includes(scr.category) ? (scr.category === 'tablet' ? 'phone' : scr.category) : 'watch';
    const buttons = p ? p.buttons : [];
    const v3 = v3Screen(C.screen), lay = (v3 && p && p.layout) || {}, th = lay.theme || {};
    const face = h('div', { class: `watch-face cx-face cx-bg-${th.background || 'dark'} cx-den-${th.density || 'normal'}`,
      style: `--accent:${SWATCH[th.accent || 'cyan']};--radius:${th.radius ?? 16}px;--cols:${cat === 'watch' ? 1 : (lay.columns || (cat === 'tv' ? 3 : 1))}` });
    const pages = v3 ? [...new Set(buttons.map(b => b.page || ''))] : [''];
    const page = pages.includes(C.previewPage) ? C.previewPage : pages[0];
    if (pages.length > 1) face.append(h('div', { class: 'cx-ptabs', role: 'tablist' }, pages.map(pg => h('button', { type: 'button', role: 'tab', class: 'cx-ptab' + (pg === page ? ' on' : ''), 'aria-selected': String(pg === page), onclick: () => { C.previewPage = pg; paint(); } }, pg || 'Main'))));
    const grid = h('div', { class: 'cx-grid' });
    let lastSection = null;
    buttons.forEach((b, i) => {
      if (v3 && (b.page || '') !== page) return;
      if (v3 && b.section && b.section !== lastSection) grid.append(h('p', { class: 'cx-sec', text: b.section }));
      lastSection = v3 ? b.section : null;
      const color = v3 && b.color ? `--btn:${SWATCH[b.color]}` : null;
      const glyph = v3 && b.icon ? h('i', { class: 'cx-glyph', text: GLYPH[b.icon] || '' }) : null;
      const cls = 'watch-btn cx-btn' + (v3 && b.size === 'wide' ? ' wide' : '') + (v3 && b.kind ? ' k-' + b.kind : '');
      if (v3 && b.kind === 'slider' && b.slider) {
        const mid = Math.round((b.slider.min + b.slider.max) / 2 / (b.slider.step || 1)) * (b.slider.step || 1);
        grid.append(h('button', { type: 'button', class: cls, style: color, title: 'Edit this slider', onclick: () => editAt(i) }, h('span', { class: 'cx-btn-top' }, glyph, b.label, h('small', { text: String(mid) })),
          h('span', { class: 'cx-track' }, h('span', { class: 'cx-fill', style: `width:${Math.round((mid - b.slider.min) * 100 / Math.max(1, b.slider.max - b.slider.min))}%` }))));
      } else {
        grid.append(h('button', { type: 'button', class: cls, style: color, title: 'Edit this button', onclick: () => editAt(i) }, glyph, b.label, v3 && b.kind === 'toggle' ? h('i', { class: 'cx-switch on' }) : null));
      }
    });
    face.append(grid);
    if (!buttons.length) face.append(h('span', { class: 'muted small', text: 'Your buttons appear here' }));
    const live = (sd.live || []).filter(Boolean);
    const differs = p && live.length && !(live.length === buttons.length && live.every((l, i) => l.label === buttons[i].label));
    return h('aside', { class: 'panel cx-preview', 'aria-label': 'Preview' },
      h('div', { class: 'cx-preview-head' }, h('h2', { text: 'Preview' }), h('span', { class: 'muted small', text: scr ? scr.label : '' })),
      h('div', { class: 'target-device ' + cat }, face),
      p ? h('button', { type: 'button', class: 'primary cx-send', disabled: C.busy || C.saving || (scr && scr.unpaired) || null, onclick: send }, icon('verified'), `Send to the ${word(scr)}`) : null,
      p && !v3 && usesV3(p) ? h('p', { class: 'muted small cx-bad', text: 'Sending needs the current OpenBridge Companion on this screen (switches, sliders or more than 12 buttons).' }) : null,
      scr && scr.unpaired ? h('p', { class: 'muted small', text: 'This screen is not paired right now. Pair it again to send buttons.' }) : null,
      scr && !scr.online && !scr.unpaired && !C.demo ? h('p', { class: 'muted small', text: `The ${word(scr)} is offline. Sending needs it switched on, with the OpenBridge Companion open.` }) : null,
      live.length ? h('div', { class: 'cx-live' }, h('h3', { text: `On the ${word(scr)} now` }),
        h('p', { class: 'cx-live-list' }, live.map(l => h('span', { class: 'cx-chip' + (l.editable ? '' : ' locked'), title: l.editable ? null : 'From an approved plan or a saved skill', text: l.label }))),
        h('div', { class: 'row wrap' },
          differs && live.some(l => l.editable) && !C.demo ? h('button', { type: 'button', class: 'ghost small', onclick: capture }, 'Copy into a new profile') : null,
          h('button', { type: 'button', class: 'ghost small cx-danger', onclick: clearScreen }, 'Remove from screen'))) : null,
      modulesPanel(),
      engoWatchPanel(),
      h('p', { class: 'muted small cx-note', text: 'Saving never changes the screen. Buttons appear only when you press Send, and each press runs its action once.' }));
  }
  // ---------- ENGO 3 Watch Controls (rendered ONLY when a Wear OS watch is detected) ----------
  async function setEngoWatch(action, page, relayId) {
    try {
      const r = await post('/api/v2/engo_watch_controls', Object.assign({ action, consent: true }, page ? { page } : {}, relayId ? { relay_id: relayId } : {}));
      flash(r.hidden ? 'ENGO 3 controls removed from watch.' : `ENGO 3 controls (${r.title || r.page}) sent to watch.`, 'ok');
      await load();
    } catch (e) { C.error = 'ENGO watch controls: ' + e.message; paint(); }
  }
  function engoWatchPanel() {
    if (C.demo || !C.engoWatch || !C.engoWatch.watch_detected) return null;
    const scr = screenOf(C.screen);
    const paired = C.engoWatch.paired_watches || [];
    const target = paired.find(w => w.relay_id === C.screen) || paired[0];
    if (scr && scr.category && scr.category !== 'watch' && !paired.some(w => w.relay_id === C.screen)) return null;
    const pages = C.engoWatch.pages || [{ id: 'main', title: 'ENGO 3' }, { id: 'screens', title: 'Screens' }, { id: 'display', title: 'Optics & Settings' }, { id: 'align', title: 'Optical Alignment' }];
    const activePage = target ? (C.engoWatch.active_pages || {})[target.relay_id] : null;
    return h('div', { class: 'cx-live cx-engo-watch', 'data-engo-watch': '1' },
      h('h3', { text: 'ENGO 3 on Watch' }),
      !target ? h('p', { class: 'muted small', text: 'Wear OS watch detected — pair OpenBridge Companion on the watch first to push ENGO 3 controls.' })
        : h('div', { class: 'row wrap' },
            pages.map(pg => h('button', { type: 'button', class: (activePage === pg.id ? 'primary' : 'ghost') + ' small',
              onclick: () => setEngoWatch('show', pg.id, target.relay_id) }, pg.title)),
            activePage ? h('button', { type: 'button', class: 'ghost small cx-danger', onclick: () => setEngoWatch('hide', null, target.relay_id) }, 'Hide ENGO') : null));
  }
  // ---------- optional modules (Oracle...) per screen ----------
  async function setModule(name, on) {
    if (name === '__proto__' || name === 'constructor' || name === 'prototype') return;
    try {
      await post('/api/v2/companion_modules', { relay_id: C.screen, module: name, enabled: on, consent: true });
      if (C.modules && C.modules.screens) {
        C.modules.screens = Object.fromEntries(Object.entries(C.modules.screens).map(([id, s]) =>
          id === C.screen ? [id, { ...s, modules: Object.fromEntries([...Object.entries(s.modules || {}), [name, on]]) }] : [id, s]));
      }
      flash(on ? 'Module turned on.' : 'Module turned off.', 'ok');
    } catch (e) { C.error = 'Could not change the module: ' + e.message; }
    paint();
  }
  function modulesPanel() {
    if (C.demo || !C.modules) return null;
    const s = (C.modules.screens || {})[C.screen];
    const defs = C.modules.modules || {};
    if (!s) return null;
    return h('div', { class: 'cx-live cx-modules' }, h('h3', { text: 'Modules' }),
      !s.modules ? h('p', { class: 'muted small', text: s.online ? 'This Companion is too old for modules: update it to 0.14.0 or later.' : 'Offline: open the OpenBridge Companion to change its modules.' }) : null,
      s.modules ? Object.keys(defs).filter(name => name in s.modules).map(name => h('label', { class: 'row wrap cx-module' },
        h('input', { type: 'checkbox', checked: !!s.modules[name] || null, onchange: e => setModule(name, e.target.checked) }),
        h('span', { text: defs[name] }))) : null);
  }
  // ---------- Elecrow CrowPanel 4.3" Hub ----------
  async function askCrowPanel(text) {
    const q = String(text || '').trim();
    if (!q || C.crowpanelBusy) return;
    C.crowpanelBusy = true; C.crowpanelPrompt = q; paint();
    try {
      const r = await post('/api/v2/crowpanel/ask', { text: q });
      C.crowpanelReply = r.reply || (r.ok ? 'Done' : 'Error');
      C.crowpanel = await get('/api/v2/crowpanel/status').catch(() => C.crowpanel);
    } catch (e) { C.crowpanelReply = e.message; }
    C.crowpanelBusy = false; paint();
  }
  async function execCrowPanel(deviceKey, primitiveId, params) {
    if (C.crowpanelBusy) return;
    C.crowpanelBusy = true; paint();
    try {
      const r = await post('/api/v2/crowpanel/execute', { device_key: deviceKey, primitive_id: primitiveId, params: params || {} });
      C.crowpanelReply = r.message || r.state || 'Executed';
      C.crowpanel = await get('/api/v2/crowpanel/status').catch(() => C.crowpanel);
    } catch (e) { C.crowpanelReply = e.message; }
    C.crowpanelBusy = false; paint();
  }
  function dictateCrowPanel() {
    const SR = global.SpeechRecognition || global.webkitSpeechRecognition;
    if (!SR) { C.crowpanelReply = 'Browser speech recognition unavailable here'; paint(); return; }
    try {
      const rec = new SR();
      rec.lang = (navigator.language || 'fr').toLowerCase().startsWith('fr') ? 'fr-FR' : 'en-US';
      rec.interimResults = false; rec.maxAlternatives = 1;
      C.crowpanelListening = true; paint();
      rec.onresult = (ev) => {
        const txt = ((ev.results[0] && ev.results[0][0] && ev.results[0][0].transcript) || '').trim();
        C.crowpanelListening = false;
        if (txt) C.crowpanelPrompt = txt;
        paint();
      };
      rec.onerror = (ev) => { C.crowpanelListening = false; C.crowpanelReply = String(ev.error || 'Voice error'); paint(); };
      rec.onend = () => { if (C.crowpanelListening) { C.crowpanelListening = false; paint(); } };
      rec.start();
    } catch (e) { C.crowpanelListening = false; C.crowpanelReply = e.message; paint(); }
  }
  function crowpanelHubPanel() {
    if (C.demo || !C.crowpanel || !C.crowpanel.enabled) return null;
    const hub = C.crowpanel.hub || { devices: [], device_count: 0 };
    const devs = (hub.devices || []).slice(0, 6);
    const health = C.crowpanel.health || {};
    const scan = health.last_scan_at ? ` · last scan ${health.last_scan_at}` : ' · no scan yet';
    const state = health.state === 'NO_PANEL' ? 'NO_PANEL · ' : '';
    const meta = `${state}${health.crowpanel_ip || C.crowpanel.crowpanel_ip ? `CrowPanel ${health.crowpanel_ip || C.crowpanel.crowpanel_ip}` : 'Bridge'} · Port ${C.crowpanel.port} · ${hub.device_count || 0} devices${scan}`;
    return h('section', { class: 'panel cx-crowpanel', 'data-crowpanel-hub': '1' },
      h('div', { class: 'cx-preview-head' },
        h('div', {}, h('h2', { text: 'Elecrow CrowPanel 4.3" Hub' }), h('p', { class: 'muted small', text: 'Push custom buttons or answers directly to your CrowPanel touchscreen.' })),
        h('span', { class: 'cx-chip', text: meta })),
      h('div', { class: 'row wrap' },
        h('input', { id: 'cx-crow-input', type: 'text', value: C.crowpanelPrompt, placeholder: 'Ask or request CrowPanel buttons',
          oninput: e => { C.crowpanelPrompt = e.target.value; },
          onkeydown: e => { if (e.key === 'Enter') { e.preventDefault(); askCrowPanel(C.crowpanelPrompt); } } }),
        h('button', { type: 'button', class: 'ghost small', disabled: C.crowpanelBusy || null, onclick: dictateCrowPanel }, C.crowpanelListening ? 'Listening…' : 'Dictate'),
        h('button', { type: 'button', class: 'primary small', disabled: C.crowpanelBusy || null, onclick: () => askCrowPanel(C.crowpanelPrompt) }, 'Send to CrowPanel')),
      h('div', { class: 'row wrap' },
        h('button', { type: 'button', class: 'ghost small', disabled: C.crowpanelBusy || null,
          onclick: () => askCrowPanel("met moi tout les boutons pour controler l'aspirateur, la TV, le PC, mon telephone, des lumieres") }, 'Vacuum + TV + PC + Phone + Lights'),
        h('button', { type: 'button', class: 'ghost small', disabled: C.crowpanelBusy || null, onclick: () => askCrowPanel('remets tout') }, 'Show all devices'),
        h('button', { type: 'button', class: 'ghost small', disabled: C.crowpanelBusy || null, onclick: () => askCrowPanel('scan') }, 'Scan LAN'),
        h('button', { type: 'button', class: 'ghost small', disabled: C.crowpanelBusy || null, onclick: () => load() }, 'Refresh Hub')),
      C.crowpanelReply ? h('p', { class: 'muted small', role: 'status', text: C.crowpanelReply }) : null,
      devs.length ? h('div', { class: 'cx-crow-grid' },
        devs.map(d => h('div', { class: 'cx-crow-dev' },
          h('strong', { text: `${d.name} (${d.category || 'device'})` }),
          h('div', { class: 'row wrap' }, (d.actions || []).slice(0, 4).map(a =>
            h('button', { type: 'button', class: 'ghost small', disabled: C.crowpanelBusy || null,
              onclick: () => execCrowPanel(d.key, a.primitive_id, a.params) }, a.label)))))) : null);
  }

  function emptyState() {
    return h('section', { class: 'cx-empty panel cx-noscreen' },
      h('span', { class: 'cx-big-ico' }, icon('watch')),
      h('h2', { text: 'Pair a screen to put your own buttons on it' }),
      h('p', { class: 'muted', text: 'Install the OpenBridge Companion on your TV, watch or phone and pair it with this PC. Then come back here to build its buttons.' }),
      h('div', { class: 'row wrap cx-center' },
        h('button', { type: 'button', class: 'primary', 'data-action': 'connect' }, icon('plus'), 'Connect a screen'),
        h('button', { type: 'button', class: 'ghost', onclick: startDemo }, 'Try the editor with a demo watch')),
      h('p', { class: 'muted small', text: 'The demo is SIMULATED: nothing is saved or sent to a device.' }));
  }
  function paint() {
    if (!root) return;
    const focusId = document.activeElement && document.activeElement.id;
    statusEl = null;
    const banner = C.demo ? h('p', { class: 'mode-banner sim', role: 'status' }, h('strong', { text: 'SIMULATED DEMO' }), ' A demo watch and TV. Nothing is saved or sent to a real device.') : null;
    const error = C.error ? h('p', { class: 'mode-banner bad', role: 'alert' }, C.error, ' ', h('button', { type: 'button', class: 'link-btn', onclick: () => { C.error = ''; paint(); } }, 'Dismiss')) : null;
    const crow = crowpanelHubPanel();
    if (C.loading && !C.screens.length) { root.replaceChildren(h('p', { class: 'muted', text: 'Loading your screens…' })); return; }
    if (!C.screens.length) { root.replaceChildren(...[banner, error, crow, emptyState()].filter(Boolean)); return; }
    root.replaceChildren(...[banner, error, crow,
      h('div', { class: 'cx-layout' }, screenList(),
        h('div', { class: 'cx-main' }, profileBar(), h('div', { class: 'cx-work' }, editor(), preview())))].filter(Boolean));
    if (focusId) { const f = document.getElementById(focusId); if (f) f.focus({ preventScroll: true }); }
  }

  function render(arg, context) {
    ctx = context || {};
    root = document.getElementById('controls-root');
    if (arg) C.screen = decodeURIComponent(arg);
    if (C.demo) { paint(); return; }
    load();
  }
  global.OBViews = global.OBViews || {};
  global.OBViews.controls = { render, _state: C, _actions: ACTIONS };
})(window);
