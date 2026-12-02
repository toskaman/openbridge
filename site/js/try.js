/* OpenBridge in-browser simulation. No network, no AI model: a few fixed rules stand in for the AI. */
(function () {
  'use strict';
  document.documentElement.classList.add('js');
  var t = function (k, en) { return window.obT ? window.obT(k, en) : en; };
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]; }); };
  var norm = function (s) { return s.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, ''); };
  var has = function (s, words) { return words.some(function (w) { return s.indexOf(w) !== -1; }); };
  var now = function () { var d = new Date(); return d.toTimeString().slice(0, 8); };
  var $ = function (id) { return document.getElementById(id); };
  var reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var wait = function (ms) { return new Promise(function (r) { setTimeout(r, reduced ? Math.min(ms, 250) : ms); }); };

  var state = {
    tv: [], watch: [], volume: 22, fresh: null,
    robot: { status: 'docked', battery: 100, readAt: Date.now() },
    stale: false, chat: [], receipts: [], pending: null, busy: false, typing: false
  };

  var CTRL = {
    start: { k: 'sim.ctrl.start', en: 'Start', primary: true, target: 'robot' },
    pause: { k: 'sim.ctrl.pause', en: 'Pause', target: 'robot' },
    dock: { k: 'sim.ctrl.dock', en: 'Dock', target: 'robot' },
    volup: { k: 'sim.ctrl.volup', en: 'Volume +', primary: true, target: 'tv' },
    voldown: { k: 'sim.ctrl.voldown', en: 'Volume −', target: 'tv' }
  };
  var STATUS = {
    docked: ['sim.st.docked', 'Docked, charging'], cleaning: ['sim.st.cleaning', 'Cleaning'],
    paused: ['sim.st.paused', 'Paused'], returning: ['sim.st.returning', 'Returning to dock']
  };
  var SUGGEST = [
    ['sim.s1', 'Put vacuum controls on the TV'], ['sim.s2', 'Turn my watch into a TV remote'],
    ['sim.s3', 'Send the robot back to its dock'], ['sim.s4', 'Remove the buttons'],
    ['sim.s5', "Change my router's Wi-Fi password"], ['sim.s6', 'Unlock the front door']
  ];
  var STEPS = ['ask', 'plan', 'approve', 'act', 'verify'];

  /* ---------- the "AI": fixed rules, English and French ---------- */
  function understand(text) {
    var s = norm(text);
    var vac = has(s, ['vacuum', 'aspirateur', 'robot']);
    var tv = has(s, [' tv', 'tv ', 'tele', 'television']) || s === 'tv';
    var watch = has(s, ['watch', 'montre']);
    var ctrlWords = has(s, ['button', 'control', 'remote', 'bouton', 'commande', 'telecommande']);
    if (has(s, ['remove', 'delete', 'clear', 'retire', 'supprime', 'enleve', 'efface']) && (ctrlWords || has(s, ['everything', 'tout']))) return { kind: 'revoke' };
    if (has(s, ['router', 'box', 'freebox', 'wi-fi', 'wifi']) && has(s, ['password', 'change', 'set', 'setting', 'mot de passe', 'modifie', 'reglage', 'parametre'])) return { kind: 'policy' };
    if (has(s, ['door', 'porte', 'lock', 'serrure', 'oven', 'four', 'car ', 'voiture', 'garage', 'light', 'lumiere', 'lampe', 'thermostat', 'chauffage', 'camera'])) return { kind: 'unknown' };
    if (vac && tv) return { kind: 'install', screen: 'tv', ctrls: ['start', 'pause', 'dock'] };
    if (watch && (has(s, ['volume', 'remote', 'telecommande']) || tv)) return { kind: 'install', screen: 'watch', ctrls: ['volup', 'voldown'] };
    if (vac && has(s, ['dock', 'home', 'base', 'charge', 'back', 'range', 'rentre', 'retour', 'maison'])) return { kind: 'action', action: 'dock' };
    if (vac && has(s, ['pause', 'stop', 'arrete'])) return { kind: 'action', action: 'pause' };
    if (vac && has(s, ['start', 'clean', 'vacuum the', 'demarre', 'lance', 'nettoie', 'passe'])) return { kind: 'action', action: 'start' };
    if (vac && has(s, ['status', 'battery', 'doing', 'etat', 'batterie', 'fait', 'where', 'ou est'])) return { kind: 'status' };
    if (has(s, ['volume']) && (tv || has(s, ['up', 'down', 'monte', 'baisse', 'louder', 'plus fort']))) return { kind: 'action', action: has(s, ['down', 'baisse', 'lower', 'moins']) ? 'voldown' : 'volup' };
    return { kind: 'unclear' };
  }

  /* ---------- pipeline strip ---------- */
  function pipe(step, mode) {
    var i = STEPS.indexOf(step);
    document.querySelectorAll('#pipe li').forEach(function (li, j) {
      li.classList.remove('on', 'done', 'stop');
      if (step == null) return;
      if (j < i) li.classList.add('done');
      else if (j === i) li.classList.add(mode === 'stop' ? 'stop' : mode === 'done' ? 'done' : 'on');
    });
  }

  /* ---------- rendering ---------- */
  function cls(m, base) { return base + (m.seen ? ' seen' : ''); }
  function approveRow(m) {
    if (m.open) return '<div class="row"><button class="btn btn-main" data-act="approve">' + t('sim.approve', 'Approve') + '</button><button class="btn btn-ghost" data-act="decline">' + t('sim.decline', 'Decline') + '</button></div>';
    return '<p style="margin-top:8px;color:var(--dim)">' + (m.result === 'approved' ? t('sim.approved', 'Approved.') : t('sim.declined', 'Declined. Nothing was changed.')) + '</p>';
  }
  function msgHTML(m) {
    if (m.who === 'you') return '<div class="' + cls(m, 'msg you') + '"><span class="who">' + t('sim.you', 'You') + '</span>' + esc(m.text) + '</div>';
    var who = '<span class="who">OpenBridge</span>';
    var d = m.data || {};
    var box = function (extra, body) { return '<div class="' + cls(m, 'msg ob' + (extra ? ' ' + extra : '')) + '">' + who + body + '</div>'; };
    switch (m.kind) {
      case 'hello':
        return box('', t('sim.hello', 'I found 3 devices nearby: a <b>living room TV</b>, a <b>Galaxy watch</b> and a <b>robot vacuum</b>. What should they do together?'));
      case 'plan':
        var screen = d.screen === 'tv' ? t('sim.dev.tv', 'Living room TV') : t('sim.dev.watch', 'Galaxy watch');
        var names = d.ctrls.map(function (c) { return '<b>' + t(CTRL[c].k, CTRL[c].en) + '</b>'; }).join(', ');
        var drives = d.screen === 'tv' ? t('sim.dev.robot', 'Robot vacuum') : t('sim.dev.tv', 'Living room TV');
        return box('plan', t('sim.plan.intro', 'Here is my plan. Nothing happens until you approve.') +
          '<ul><li>' + t('sim.plan.add', 'Add {n} buttons to the {screen}: {names}').replace('{n}', d.ctrls.length).replace('{screen}', screen).replace('{names}', names) + '</li>' +
          '<li>' + t('sim.plan.drive', 'They will control the {target}, and nothing else.').replace('{target}', drives) + '</li>' +
          '<li>' + t('sim.plan.check', 'After each press, I read the device back before saying “done”.') + '</li></ul>' + approveRow(m));
      case 'actionplan':
        return box('plan', t('sim.act.intro', 'I can do that: {action}. Approve?').replace('{action}', '<b>' + actName(d.action) + '</b>') + approveRow(m));
      case 'installed':
        return box('ok', t('sim.installed', 'Done, verified: the {screen} now shows the new buttons. Try pressing one.').replace('{screen}', d.screen === 'tv' ? t('sim.dev.tv', 'Living room TV') : t('sim.dev.watch', 'Galaxy watch')));
      case 'done':
        return box('ok', t('try.done', 'Done, verified on the device: {x}.').replace('{x}', esc(d.read)));
      case 'revoked':
        return box('ok', t('sim.revoked', 'Removed. Verified: no OpenBridge buttons are left on any device, and old presses are now denied.'));
      case 'nothing':
        return box('', t('sim.nothing', 'There are no OpenBridge buttons to remove right now.'));
      case 'policy':
        return box('refuse', t('sim.policy', '<b>Refused.</b> Router settings are read-only by policy: OpenBridge can list what is on your network, but never changes the router. Nothing was sent.'));
      case 'unknown':
        return box('refuse', t('sim.unknown', '<b>I can’t do that.</b> There is no such device among the 3 I discovered, and OpenBridge never acts on a device it hasn’t found and verified.'));
      case 'status':
        return box('', t('sim.status', 'Robot vacuum: <b>{st}</b>, battery {b}%. Read from the robot just now; nothing was changed.').replace('{st}', stName(d.st)).replace('{b}', d.b));
      case 'stale':
        return box('refuse', t('sim.stale', '<b>Refused.</b> The robot’s state has not been confirmed recently, so I won’t act on it. Nothing was sent. Turn off “stale state” and try again.'));
      case 'unclear':
        return box('', t('sim.unclear', 'I’m not sure what you mean. In this simulation I understand requests like the suggestions above.'));
    }
    return '';
  }
  function actName(a) {
    return ({ start: t('sim.a.start', 'start the robot vacuum'), pause: t('sim.a.pause', 'pause the robot vacuum'), dock: t('sim.a.dock', 'send the robot vacuum to its dock'),
      volup: t('sim.a.volup', 'turn the TV volume up'), voldown: t('sim.a.voldown', 'turn the TV volume down') })[a];
  }
  function stName(s) { return t(STATUS[s][0], STATUS[s][1]); }

  function rcHTML(r) {
    var ic = r.state === 'ok' ? '✓' : r.state === 'no' ? '!' : '↻';
    return '<li class="rc ' + r.state + (r.seen ? ' seen' : '') + '"><span class="ic" aria-hidden="true">' + ic + '</span><div><b>' + t(r.k, r.en).replace('{x}', r.x || '') + '</b>' +
      (r.dk ? '<p>' + t(r.dk, r.den).replace('{x}', r.dx || '') + '</p>' : '') + '</div><time>' + r.time + '</time></li>';
  }

  var lastChat = '';
  function renderChat() {
    var chat = $('chat');
    var html = state.chat.map(msgHTML).join('') + (state.typing ? '<div class="msg ob typing" aria-label="OpenBridge is typing"><i></i><i></i><i></i></div>' : '');
    if (html !== lastChat) {
      chat.innerHTML = html; lastChat = html;
      chat.scrollTop = chat.scrollHeight;
    }
    state.chat.forEach(function (m) { m.seen = true; });
    document.querySelectorAll('[data-act]').forEach(function (b) { b.disabled = state.busy; });
  }

  function renderDevices() {
    var fresh = state.fresh; state.fresh = null;
    var ctrlBtn = function (c, where) { return '<button type="button" class="ctrl' + (CTRL[c].primary ? ' primary' : '') + (fresh === where ? ' new' : '') + '" data-ctrl="' + c + '" data-where="' + where + '">' + t(CTRL[c].k, CTRL[c].en) + '</button>'; };
    $('tvCtrls').innerHTML = state.tv.length ? state.tv.map(function (c) { return ctrlBtn(c, 'tv'); }).join('') : '<span class="empty">' + t('sim.noctrl', 'No OpenBridge buttons yet') + '</span>';
    $('watchCtrls').innerHTML = state.watch.length ? state.watch.map(function (c) { return ctrlBtn(c, 'watch'); }).join('') : '<span class="empty">' + t('sim.noctrlw', 'No buttons yet') + '</span>';
    $('tvState').textContent = t('sim.volume', 'Volume') + ' ' + state.volume;
    $('tvOsdBar').style.width = state.volume + '%';
    var robot = $('robot');
    ['docked', 'cleaning', 'paused', 'returning'].forEach(function (c) { robot.classList.toggle(c, state.robot.status === c); });
    robot.classList.toggle('stale', state.stale);
    $('robotStatus').textContent = stName(state.robot.status);
    renderBattery();
    $('robotFresh').textContent = state.stale ? t('sim.notfresh', 'Not confirmed recently') : t('sim.fresh', 'Confirmed just now');
    $('rcList').innerHTML = state.receipts.length ? state.receipts.map(rcHTML).join('') : '<li class="rc empty">' + t('sim.norc', 'Receipts appear here: what was asked, approved, done and verified.') + '</li>';
    state.receipts.forEach(function (r) { r.seen = true; });
    $('rcCount').textContent = state.receipts.length ? t('try.rc.n', '{n} so far').replace('{n}', state.receipts.length) : '';
  }

  function renderBattery() {
    $('robotBattery').textContent = state.robot.battery + '%';
    $('robotBatBar').style.width = state.robot.battery + '%';
  }

  function renderChips() {
    $('chips').innerHTML = SUGGEST.map(function (s) { return '<button class="chip" type="button" data-say="' + esc(t(s[0], s[1])) + '">' + esc(t(s[0], s[1])) + '</button>'; }).join('');
  }

  function render() { renderChat(); renderDevices(); }

  function say(kind, data, extra) { var m = { who: 'ob', kind: kind, data: data || {} }; for (var k in extra || {}) m[k] = extra[k]; state.chat.push(m); return m; }
  function receipt(st, k, en, x, dk, den, dx) { var r = { state: st, k: k, en: en, x: x, dk: dk, den: den, dx: dx, time: now() }; state.receipts.unshift(r); return r; }

  /* ---------- effects ---------- */
  function flash(id, bad) {
    var el = $(id); if (!el) return;
    var c = bad ? 'flashno' : 'flash';
    el.classList.remove(c); void el.offsetWidth; el.classList.add(c);
    setTimeout(function () { el.classList.remove(c); }, 1400);
  }
  function beam(fromEl, toId, color) {
    var svg = $('beams'), to = $(toId);
    if (!svg || !fromEl || !to || reduced) return;
    var box = $('devs').getBoundingClientRect(), a = fromEl.getBoundingClientRect(), b = to.getBoundingClientRect();
    var x1 = a.left + a.width / 2 - box.left, y1 = a.top + a.height / 2 - box.top;
    var x2 = b.left + b.width / 2 - box.left, y2 = b.top + Math.min(b.height / 2, 110) - box.top;
    var mx = (x1 + x2) / 2 + (y2 - y1) * 0.25, my = (y1 + y2) / 2 - Math.abs(x2 - x1) * 0.15;
    var ns = 'http://www.w3.org/2000/svg';
    var p = document.createElementNS(ns, 'path');
    p.setAttribute('d', 'M' + x1 + ' ' + y1 + ' Q' + mx + ' ' + my + ' ' + x2 + ' ' + y2);
    p.setAttribute('stroke', color || '#7cf3e1');
    var dot = document.createElementNS(ns, 'circle');
    dot.setAttribute('r', '6'); dot.setAttribute('fill', color || '#7cf3e1');
    svg.appendChild(p); svg.appendChild(dot);
    var len = p.getTotalLength();
    p.style.strokeDasharray = len; p.style.strokeDashoffset = len;
    p.style.filter = 'drop-shadow(0 0 6px ' + (color || '#7cf3e1') + ')';
    var start = performance.now(), dur = 650;
    (function step(ts) {
      var k = Math.min(1, (ts - start) / dur), e = 1 - Math.pow(1 - k, 3);
      p.style.strokeDashoffset = len * (1 - e);
      var pt = p.getPointAtLength(len * e); dot.setAttribute('cx', pt.x); dot.setAttribute('cy', pt.y);
      if (k < 1) requestAnimationFrame(step);
      else { p.style.transition = 'opacity .5s'; dot.style.transition = 'opacity .5s'; p.style.opacity = 0; dot.style.opacity = 0; setTimeout(function () { p.remove(); dot.remove(); }, 600); }
    })(start);
  }
  var osdTimer;
  function osd() { var o = $('tvOsd'); o.classList.add('show'); clearTimeout(osdTimer); osdTimer = setTimeout(function () { o.classList.remove('show'); }, 1500); }

  /* ---------- flow ---------- */
  async function ask(text) {
    text = (text || '').trim(); if (!text || state.busy) return;
    if (state.pending) { state.pending.open = false; state.pending.result = 'declined'; state.pending = null; }
    state.chat.push({ who: 'you', text: text });
    state.busy = true; state.typing = true; pipe('ask'); render();
    await wait(650);
    state.typing = false;
    var it = understand(text);
    if (it.kind === 'install') { pipe('approve'); state.pending = say('plan', { screen: it.screen, ctrls: it.ctrls }, { open: true }); }
    else if (it.kind === 'action') {
      if ((it.action === 'start' || it.action === 'pause' || it.action === 'dock') && state.stale) refuseStale(it.action);
      else { pipe('approve'); state.pending = say('actionplan', { action: it.action }, { open: true }); }
    }
    else if (it.kind === 'revoke') {
      if (!state.tv.length && !state.watch.length) { say('nothing'); pipe(null); }
      else {
        pipe('act'); render();
        await wait(500);
        state.tv = []; state.watch = []; say('revoked'); flash('tvCard'); flash('watchCard');
        receipt('ok', 'sim.rc.revoked', 'Buttons removed everywhere', '', 'sim.rc.revokedd', 'Verified: 0 OpenBridge buttons left on the TV and the watch.');
        pipe('verify', 'done');
      }
    }
    else if (it.kind === 'status') {
      pipe('verify'); say('status', { st: state.robot.status, b: state.robot.battery }); flash('robot');
      receipt('ok', 'sim.rc.read', 'Read the robot vacuum', '', 'sim.rc.readd', 'Read-only. Nothing was changed.');
    }
    else if (it.kind === 'policy') {
      pipe('plan', 'stop'); say('policy');
      receipt('no', 'sim.rc.refused', 'Refused: {x}', t('sim.x.router', 'change router settings'), 'sim.rc.policy', 'Blocked by policy. Nothing was sent.');
    }
    else if (it.kind === 'unknown') { pipe('plan', 'stop'); say('unknown'); }
    else { say(it.kind); pipe(null); }
    state.busy = false; render();
  }

  function refuseStale(action) {
    pipe('plan', 'stop'); say('stale'); flash('robot', true);
    receipt('no', 'sim.rc.refused', 'Refused: {x}', actName(action), 'sim.rc.stale', 'Device state not confirmed recently. Nothing was sent.');
  }

  async function approve() {
    var m = state.pending; if (!m) return;
    m.open = false; m.result = 'approved'; state.pending = null; state.busy = true; pipe('act'); render();
    if (m.kind === 'plan') {
      var scr = m.data.screen, card = scr === 'tv' ? 'tvCard' : 'watchCard';
      var r = receipt('wait', 'sim.rc.install', 'Installing buttons on the {x}', scr === 'tv' ? t('sim.dev.tv', 'Living room TV') : t('sim.dev.watch', 'Galaxy watch'), 'sim.rc.wait', 'Sent. Reading the device back…');
      render(); await wait(800);
      pipe('verify');
      state[scr] = m.data.ctrls.slice(); state.fresh = scr; flash(card);
      r.state = 'ok'; r.k = 'sim.rc.installed'; r.en = 'Buttons installed on the {x}'; r.dk = 'sim.rc.installedd'; r.den = 'Done, verified: the screen reports {x} buttons.'; r.dx = String(m.data.ctrls.length);
      say('installed', { screen: scr });
      render(); await wait(700); pipe('verify', 'done');
    } else {
      var read = await run(m.data.action);
      if (read) say('done', { read: read });
    }
    state.busy = false; render();
  }
  function decline() {
    var m = state.pending; if (!m) return;
    m.open = false; m.result = 'declined'; state.pending = null; pipe('approve', 'stop'); render();
  }

  async function run(action) {
    var robotAction = action === 'start' || action === 'pause' || action === 'dock';
    if (robotAction && state.stale) { refuseStale(action); render(); return null; }
    pipe('act');
    var r = receipt('wait', 'sim.rc.doing', '{x}', capital(actName(action)), 'sim.rc.wait', 'Sent. Reading the device back…');
    render(); await wait(700);
    var read;
    if (action === 'start') { state.robot.status = 'cleaning'; read = stName('cleaning'); }
    if (action === 'pause') { state.robot.status = 'paused'; read = stName('paused'); }
    if (action === 'dock') { state.robot.status = 'returning'; renderDevices(); await wait(1300); state.robot.status = 'docked'; read = stName('docked'); }
    if (action === 'volup') { state.volume = Math.min(100, state.volume + 1); read = t('sim.volume', 'Volume') + ' ' + state.volume; osd(); }
    if (action === 'voldown') { state.volume = Math.max(0, state.volume - 1); read = t('sim.volume', 'Volume') + ' ' + state.volume; osd(); }
    if (robotAction) state.robot.readAt = Date.now();
    pipe('verify'); flash(robotAction ? 'robot' : 'tvCard');
    r.state = 'ok'; r.dk = 'sim.rc.verified'; r.den = 'Done, verified. Read back from the device: {x}'; r.dx = read;
    render(); await wait(600); pipe('verify', 'done');
    return read;
  }
  function capital(s) { return s.charAt(0).toUpperCase() + s.slice(1); }

  async function press(c, btn) {
    if (state.busy) return;
    if (btn) { btn.classList.remove('hit'); void btn.offsetWidth; btn.classList.add('hit'); }
    beam(btn, CTRL[c].target === 'robot' ? 'robot' : 'tvCard', CTRL[c].target === 'robot' ? '#7cf3e1' : '#a78bfa');
    state.busy = true; renderChat();
    await wait(350);
    await run(c);
    state.busy = false; render();
  }

  function reset() {
    state.tv = []; state.watch = []; state.volume = 22; state.robot.status = 'docked'; state.robot.battery = 100; state.chat = []; state.receipts = []; state.pending = null;
    state.stale = false; state.busy = false; state.typing = false; $('stale').checked = false; say('hello'); pipe(null); render();
  }

  /* ---------- guided tour ---------- */
  var tour = null;
  function Stop() {}
  function tcheck() { if (!tour || tour.stopped) throw new Stop(); }
  async function tpause(ms) { await wait(ms); tcheck(); }
  function caption(n, k, en) {
    $('tourStep').textContent = t('try.tour.n', 'Tour {n}/{m}').replace('{n}', n).replace('{m}', 6);
    $('tourCap').textContent = t(k, en);
  }
  async function typeIn(k, en) {
    var input = $('askInput'), s = t(k, en); input.value = '';
    for (var i = 0; i < s.length; i++) { input.value += s[i]; await tpause(reduced ? 0 : 32); }
    await tpause(350);
    input.value = ''; await ask(s); tcheck();
  }
  function hint(sel) { var b = document.querySelector(sel); if (b) b.classList.add('tp-hint'); return b; }
  async function startTour() {
    if (tour) stopTour();
    tour = { stopped: false };
    reset();
    $('tourBar').hidden = false;
    $('pipe').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
    try {
      await tpause(700);
      caption(1, 'try.t1', 'First, ask in plain words. Here: put vacuum controls on the TV.');
      await typeIn('sim.s1', 'Put vacuum controls on the TV');
      caption(2, 'try.t2', 'OpenBridge answers with a plan. Nothing changes until you approve it.');
      hint('#chat [data-act="approve"]'); await tpause(2600);
      await approve(); tcheck();
      caption(3, 'try.t3', 'Done and verified: the TV now has new buttons. Let’s press Start.');
      await tpause(2000);
      var b = hint('#tvCtrls [data-ctrl="start"]'); await tpause(900);
      await press('start', b); tcheck();
      caption(4, 'try.t4', 'The robot is cleaning, and the receipt says it was read back from the robot.');
      await tpause(3200);
      caption(5, 'try.t5', 'Now something risky: changing the router password. Watch it refuse.');
      await typeIn('sim.s5', "Change my router's Wi-Fi password");
      await tpause(2600);
      caption(6, 'try.t6', 'Finally, one sentence undoes everything. Your turn now!');
      await typeIn('sim.s4', 'Remove the buttons');
      await tpause(4200);
      endTour();
    } catch (e) { if (!(e instanceof Stop)) throw e; }
  }
  function stopTour() { if (!tour) return; tour.stopped = true; endTour(); }
  function endTour() {
    tour = null; $('tourBar').hidden = true;
    document.querySelectorAll('.tp-hint').forEach(function (el) { el.classList.remove('tp-hint'); });
  }

  /* ---------- page ---------- */
  function reveal() {
    var els = document.querySelectorAll('.rv');
    if (!('IntersectionObserver' in window) || reduced) { els.forEach(function (el) { el.classList.add('in'); }); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('in'); io.unobserve(en.target); } });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    els.forEach(function (el) { io.observe(el); });
  }
  function clock() { var d = new Date(); $('watchTime').textContent = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2); }

  function init() {
    say('hello');
    var form = $('askForm'), input = $('askInput');
    var user = function () { if (tour) stopTour(); };
    form.addEventListener('submit', function (e) { e.preventDefault(); if (!tour) { ask(input.value); input.value = ''; } });
    input.addEventListener('keydown', function (e) { if (e.isTrusted) user(); });
    $('chips').addEventListener('click', function (e) { var b = e.target.closest('[data-say]'); if (b) { user(); ask(b.getAttribute('data-say')); } });
    $('chat').addEventListener('click', function (e) {
      var b = e.target.closest('[data-act]'); if (!b) return;
      if (e.isTrusted) user();
      if (b.getAttribute('data-act') === 'approve') approve(); else decline();
    });
    $('devs').addEventListener('click', function (e) { var b = e.target.closest('[data-ctrl]'); if (b) { if (e.isTrusted) user(); press(b.getAttribute('data-ctrl'), b); } });
    $('stale').addEventListener('change', function (e) { user(); state.stale = e.target.checked; renderDevices(); });
    $('reset').addEventListener('click', function () { user(); reset(); });
    $('tourStop').addEventListener('click', stopTour);
    document.querySelectorAll('[data-tour]').forEach(function (b) { b.addEventListener('click', startTour); });
    document.querySelectorAll('[data-try]').forEach(function (b) {
      b.addEventListener('click', async function () {
        user();
        var k = b.getAttribute('data-try'), s = SUGGEST.filter(function (x) { return x[0] === k; })[0];
        if (b.hasAttribute('data-stale')) { state.stale = true; $('stale').checked = true; renderDevices(); }
        $('pipe').scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' });
        await wait(500);
        ask(t(s[0], s[1]));
      });
    });
    document.addEventListener('ob:lang', function () { lastChat = ''; renderChips(); render(); });
    if (reduced) document.querySelectorAll('svg.tp-orbit').forEach(function (s) { if (s.pauseAnimations) s.pauseAnimations(); });
    setInterval(function () {
      clock();
      if (state.robot.status === 'cleaning' && state.robot.battery > 20 && !reduced) { state.robot.battery -= 1; renderBattery(); }
      if (state.robot.status === 'docked' && state.robot.battery < 100) { state.robot.battery += 1; renderBattery(); }
    }, 3000);
    clock(); renderChips(); render(); reveal();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
