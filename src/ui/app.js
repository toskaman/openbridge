'use strict';
const discoverButton = document.querySelector('#discover');
const statusLine = document.querySelector('#status');
const devicePanel = document.querySelector('#device');
let csrfToken;
let generation = 0;
let metaSessionConfigured = false;
let metaLocal = false;
let runtimeMetaModel = 'llama3.2:3b-instruct-q4_K_M';
let inspectedDevice = null;
let metaPending = false;
const metaButton = document.querySelector('#meta-advice');
const source = () => document.querySelector('input[name="source"]:checked').value;
async function request(path, options = {}) {
  const response = await fetch(path, { cache: 'no-store', ...options });
  const result = await response.json();
  if (!response.ok) { const error = new Error(result.error || 'Request denied'); error.guide = result.guide; throw error; }
  return result;
}
function element(tag, content, className) {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = String(content);
  if (className) item.className = className;
  return item;
}
let agentEnabled = false;
let agentPlan = null;
function syncAgent() {
  const b = document.querySelector('#agent-plan');
  if (b) b.disabled = !(agentEnabled && source() === 'android' && inspectedDevice);
}
function syncMetaControl() {
  syncAgent();
  metaButton.disabled = !metaSessionConfigured || metaPending || !(source() === 'demo' || (metaLocal && source() === 'android' && inspectedDevice));
}
function resetEvidence() {
  inspectedDevice = null; syncMetaControl();
  document.querySelector('#report').replaceChildren(element('p', 'No inspection for this source.'));
}
async function inspect(device, button, selectedSource, version) {
  button.disabled = true;
  statusLine.textContent = 'Reading authorized device facts…';
  try {
    if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
    const result = await request('/api/inspect', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
      body: JSON.stringify({ device_id: device.id, source: selectedSource }),
    });
    if (version !== generation) return;
    inspectedDevice = device.id; syncMetaControl();
    const report = document.querySelector('#report');
    report.replaceChildren(element('strong', result.summary), element('p', `${result.simulated ? 'SIMULATED / SYNTHETIC' : `${result.source} / REAL READING`} · ${String(result.observed_at).slice(0, 19).replace('T', ' ')}`));
    const facts = element('div', undefined, 'evidence-facts');
    for (const evidence of result.evidence) facts.append(element('span', `${evidence.key}: ${evidence.value} · ${evidence.source}`));
    report.append(facts);
    for (const check of result.checks) {
      const row = element('div', undefined, 'check');
      const detail = element('div');
      detail.append(element('strong', check.name), element('p', check.detail));
      row.append(element('span', check.status, 'badge'), detail); report.append(row);
    }
    statusLine.textContent = result.simulated ? 'Inspection complete. Synthetic evidence only.' : 'Reading complete. No device was changed.';
  } catch (error) {
    if (version !== generation) return;
    resetEvidence(); statusLine.textContent = `Reading failed: ${error.message}. List devices again.`; csrfToken = undefined;
  } finally { button.disabled = false; }
}
function renderDevice(device, selectedSource, version) {
  const card = element('article', undefined, 'device-card');
  const top = element('div', undefined, 'device-top');
  top.append(element('span', device.transport || 'FIXTURE', 'eyebrow'), element('span', device.simulated ? 'SIMULATED' : selectedSource === 'freebox' ? 'PUBLIC IDENTITY' : (device.state === 'device' ? 'AUTHORIZED' : device.state.toUpperCase()), 'badge'));
  card.append(top, element('h3', device.name, 'device-name'));
  if (device.simulated) {
    card.append(element('p', `${device.platform} · Synthetic facts`));
    const facts = element('div', undefined, 'facts');
    for (const [value, label] of [[`${device.facts.battery_percent}%`, 'Synthetic battery'], [`${device.facts.storage_free_gb} GB`, 'Synthetic storage'], [`${device.facts.screen_timeout_seconds}s`, 'Synthetic timeout']]) {
      const fact = element('div'); fact.append(element('strong', value), element('span', label)); facts.append(fact);
    }
    card.append(facts);
  } else if (selectedSource === 'freebox') {
    card.append(element('p', 'Public gateway identity only. No pairing or access to router settings.'));
  } else card.append(element('p', device.state === 'unauthorized' ? 'Authorize USB debugging on your phone, then list devices again.' : device.state === 'offline' ? 'Device offline. Check the cable or start the emulator.' : 'Read access authorized · Private identifier hidden.'));
  if (device.capabilities.includes('inspect')) {
    const button = element('button', 'Inspect evidence →', 'secondary');
    button.addEventListener('click', () => inspect(device, button, selectedSource, version)); card.append(button);
  }
  return card;
}
for (const radio of document.querySelectorAll('input[name="source"]')) radio.addEventListener('change', () => {
  generation++; resetEvidence(); devicePanel.replaceChildren(element('p', 'Source changed. Start a new inventory.'));
  document.querySelector('#device-count').textContent = 'NOT LISTED';
  const demo = source() === 'demo';
  syncTransactionControls();
  syncMetaControl();
  document.querySelector('#meta-result').textContent = demo ? 'Synthetic facts only. Explicit request required.' : metaLocal && source() === 'android' ? 'Inspect a device first. Approved numeric facts stay on this PC for local AI review.' : 'Model requests are unavailable for this source.';
  discoverButton.textContent = demo ? 'Refresh demo ↗' : source() === 'android' ? 'List USB devices ↗' : 'Identify local Freebox ↗';
  const banner = document.querySelector('#mode-banner'); banner.classList.toggle('usb', !demo);
  banner.replaceChildren(element('strong', demo ? 'SIMULATED / DEMO' : source() === 'android' ? 'USB / READ-ONLY' : 'FREEBOX / PUBLIC IDENTITY'), element('span', demo ? 'Synthetic data. No real measurements.' : source() === 'android' ? 'Authorized ADB devices only. No writes.' : 'Documented discovery endpoint only. No pairing or router changes.'));
  statusLine.textContent = 'Source selected. Inventory has not started.';
  updateAndroidStream();
  if (guide.open) guide.close();
});

let demoState = null;
let transactionPending = false;
const consentInput = document.querySelector('#demo-consent');
const changeButton = document.querySelector('#demo-change');
const undoButton = document.querySelector('#demo-undo');
function syncTransactionControls() {
  const available = source() === 'demo' && demoState !== null && !transactionPending;
  consentInput.disabled = source() !== 'demo' || transactionPending;
  changeButton.disabled = !available || !consentInput.checked || Boolean(demoState.active);
  undoButton.disabled = !available || !demoState.active;
}
async function loadDemoState() {
  try {
    demoState = await request('/api/demo-setting');
    document.querySelector('#demo-setting-state').textContent = `SIMULATED · Screen timeout: ${demoState.current_value}s. ${demoState.active ? `Journal state: ${demoState.active.state}.` : 'No active transaction.'}`;
  } catch (error) {
    demoState = null;
    const msg = /journal/i.test(error.message) ? error.message : `Simulated journal unavailable: ${error.message}`;
    document.querySelector('#demo-setting-state').textContent = msg;
  }
  syncTransactionControls();
}
consentInput.addEventListener('change', syncTransactionControls);
async function runDemoTransaction(operation) {
  if (source() !== 'demo' || transactionPending || !demoState) return;
  if (operation === 'apply' && !consentInput.checked) return;
  transactionPending = true; syncTransactionControls();
  const target = document.querySelector('#transaction-result');
  target.textContent = 'SIMULATED transaction in progress…';
  const id = operation === 'undo' ? demoState.active?.id : `ui-${crypto.randomUUID()}`;
  try {
    if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
    const result = await request('/api/demo-transaction', {
      method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrfToken},
      body:JSON.stringify({source:'demo',device_id:'demo-android',operation,transaction_id:id,
        target:demoState.current_value === 60 ? 30 : 60,consent:consentInput.checked}),
    });
    target.textContent = `SIMULATED · ${result.state}. Original: ${result.before}s. Proposed: ${result.target}s. ${result.state === 'REVERTED' ? 'Undo verified against the saved snapshot.' : 'Synthetic read-back verified. Undo is available.'} No physical device was accessed.`;
    statusLine.textContent = `SIMULATED transaction ${result.state}. No physical device was accessed.`;
    if (result.state === 'REVERTED') consentInput.checked = false;
  } catch (error) { target.textContent = `SIMULATED operation blocked: ${error.message}. Check the saved journal state.`; }
  finally { transactionPending = false; await loadDemoState(); }
}
changeButton.addEventListener('click', () => runDemoTransaction('apply'));
undoButton.addEventListener('click', () => runDemoTransaction('undo'));
loadDemoState();

request('/api/model-status').then(state => {
  metaSessionConfigured = state.inference_available ?? state.supervised_session_configured;
  metaLocal = state.inference_mode === 'local';
  agentEnabled = state.agent_enabled === true;
  if (agentEnabled) document.querySelector('#agent-result').textContent = 'Agent ready. Inspect an authorized Android phone, choose a goal, then ask AI for a plan.';
  runtimeMetaModel = state.model_id || 'llama3.2:3b-instruct-q4_K_M';
  syncMetaControl();
  document.querySelector('#model-state').textContent = metaSessionConfigured
    ? (runtimeMetaModel.startsWith('muse-glimmer') ? 'Muse Glimmer (local) · GPU/CPU · free'
      // The Llama licence asks for this mention wherever a Llama model (OpenBridge's own one included) is used.
      : /llama|openbridge-intent/i.test(runtimeMetaModel) ? `Built with Llama · Local AI model (${runtimeMetaModel}) · free` : `Local AI model (${runtimeMetaModel}) · free`)
    : 'Local model: not started (start OpenBridge with --local-meta) · no paid model is built in';
}).catch(() => { document.querySelector('#model-state').textContent = 'Model state unavailable.'; });

metaButton.addEventListener('click', async () => {
  syncMetaControl();
  if (metaButton.disabled) return;
  const selectedSource = source();
  const deviceId = selectedSource === 'demo' ? 'demo-android' : inspectedDevice;
  const version = generation;
  const resultPanel = document.querySelector('#meta-result');
  metaButton.disabled = true;
  metaPending = true;
  resultPanel.textContent = `Requesting local AI (${runtimeMetaModel}) review… Numeric facts stay on this PC.`;
  try {
    if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
    const result = await request('/api/recommend', {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
      body: JSON.stringify({ source: selectedSource, device_id: deviceId }),
    });
    if (version !== generation) return;
    resultPanel.textContent = `${result.model_id}: ${result.proposal.summary} Evidence: ${result.proposal.evidence_refs.join(', ')}. Limits: ${result.proposal.uncertainty} Cost: $0 (local). No device action performed.`;
  } catch (error) {
    if (version === generation) resultPanel.textContent = `AI request blocked or failed: ${error.message}`;
  } finally { metaPending = false; syncMetaControl(); }
});
function inventorySignature(result) {
  return JSON.stringify(result.devices.map(device => [device.id,device.state,device.capabilities]));
}
let androidStream = null;
let lastAndroidSignature = null;
const guide = document.querySelector('#guide');
const GUIDES = {
  REQUIRES_USER_ACTION: ['Approve USB debugging on your phone', ['Unlock the phone.', 'Accept the "Allow USB debugging?" prompt (tick "Always allow from this computer" only if this is your PC).', 'If no prompt appears, unplug and reconnect the cable.']],
  WAITING_FOR_DEVICE: ['Connect your Android phone', ['Plug the phone in with a data-capable USB cable.', 'Enable Developer options › USB debugging if not already on.', 'Approve the prompt on the phone.']],
};
function guideFor(result, selectedSource) {
  if (selectedSource !== 'android') return null;
  if (result.devices.some(d => d.state === 'device')) return 'COMPLETE';
  if (result.devices.some(d => d.state === 'unauthorized')) return 'REQUIRES_USER_ACTION';
  if (result.status === 'ADB_MISSING' || result.status === 'ADB_UNAVAILABLE') return 'BLOCKED';
  return 'WAITING_FOR_DEVICE';
}
function showGuide(state) {
  if (!GUIDES[state]) { if (guide.open) guide.close(); return; }
  const [title, steps] = GUIDES[state];
  document.querySelector('#guide-state').textContent = state.replaceAll('_', ' ');
  document.querySelector('#guide-title').textContent = title;
  document.querySelector('#guide-steps').replaceChildren(...steps.map(text => element('li', text)));
  if (!guide.open) guide.show();
}
function showGuideObject(g) {
  if (!g) return;
  document.querySelector('#guide-state').textContent = `${g.issue.replaceAll('_', ' ').toUpperCase()} · ${g.vendor}`;
  document.querySelector('#guide-title').textContent = g.title;
  const items = [element('li', `Why: ${g.why}`)];
  if (g.tried && g.tried.length) items.push(element('li', `Already tried automatically: ${g.tried.join('; ')}`));
  for (const step of g.steps) items.push(element('li', step));
  items.push(element('li', g.waiting));
  document.querySelector('#guide-steps').replaceChildren(...items);
  if (!guide.open) guide.show();
}
document.querySelector('#guide-close').addEventListener('click', () => guide.close());
document.querySelector('#guide-recheck').addEventListener('click', () => discoverButton.click());
function renderInventory(result, selectedSource, version) {
  if (version !== generation) return;
  const devices = result.devices;
  if (selectedSource === 'android') lastAndroidSignature = inventorySignature(result);
  document.querySelector('#device-count').textContent = `${devices.length} ${selectedSource === 'demo' ? 'SIMULATED DEVICE' : selectedSource === 'android' ? 'ADB DEVICE(S)' : 'LOCAL GATEWAY(S)'}`;
  devicePanel.replaceChildren(...devices.map(device => renderDevice(device, selectedSource, version)));
  if (!devices.length) {
    const messages = { ADB_MISSING:'ADB is missing. Install the official Android platform tools.', ADB_UNAVAILABLE:'ADB is unavailable. Check the connection and retry.', WAITING_FOR_DEVICE:'No device detected. Connect a phone and authorize USB debugging.', GATEWAY_UNAVAILABLE:'No compatible Freebox responded. Check your local connection; no network scan was performed.' };
    devicePanel.append(element('p', messages[result.status] || 'No device available.'));
  }
  showGuide(guideFor(result, selectedSource));
  statusLine.textContent = selectedSource === 'demo' ? 'Demo loaded. No real measurements.' : selectedSource === 'freebox' ? `Gateway identification complete: ${devices.length} public identity response(s).` : `Inventory complete: ${devices.filter(d => d.state === 'device').length} authorized device(s).`;
}
function updateAndroidStream() {
  if (androidStream) { androidStream.close(); androidStream = null; }
  lastAndroidSignature = null;
  if (source() !== 'android') return;
  const stream = new EventSource('/api/device-events?source=android');
  androidStream = stream;
  const unavailable = () => {
    if (androidStream !== stream) return;
    stream.close(); androidStream = null;
    statusLine.textContent = 'Live Android updates unavailable. Manual listing remains available.';
  };
  stream.onmessage = event => {
    if (source() !== 'android' || androidStream !== stream) return;
    try {
      const result = JSON.parse(event.data);
      if (!Array.isArray(result.devices)) throw new Error('Invalid inventory event');
      if (result.type === 'unavailable') {
        resetEvidence(); renderInventory(result,'android',++generation); unavailable(); return;
      }
      const signature = inventorySignature(result);
      if (signature === lastAndroidSignature) return;
      resetEvidence(); renderInventory(result,'android',++generation);
    } catch { unavailable(); }
  };
  stream.onerror = unavailable;
}
window.addEventListener('pagehide', () => { if (androidStream) androidStream.close(); });

discoverButton.addEventListener('click', async () => {
  discoverButton.disabled = true;
  const selectedSource = source(); const version = ++generation;
  resetEvidence(); devicePanel.replaceChildren(element('p', 'Listing devices…')); statusLine.textContent = 'Listing devices…';
  if (selectedSource === 'android' && !androidStream) updateAndroidStream();
  try {
    const result = await request(`/api/devices?source=${selectedSource}`);
    renderInventory(result,selectedSource,version);
  } catch (error) { if (version === generation) statusLine.textContent = `Inventory failed: ${error.message}. Try again.`; }
  finally { discoverButton.disabled = false; }
});

const agentSteps = document.querySelector('#agent-steps');
const agentResult = document.querySelector('#agent-result');
const agentExecute = document.querySelector('#agent-execute');
const agentUndo = document.querySelector('#agent-undo');
const agentConsent = document.querySelector('#agent-consent');
function agentStep(label, text, cls) {
  const li = element('li', undefined, cls); li.append(element('strong', label + ': '), document.createTextNode(text)); agentSteps.append(li);
}
async function agentPost(path, extra) {
  if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
  return request(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken },
    body: JSON.stringify({ source: 'android', device_id: inspectedDevice, ...extra }) });
}
document.querySelector('#agent-plan').addEventListener('click', async event => {
  const button = event.currentTarget; button.disabled = true; agentPlan = null;
  agentSteps.replaceChildren(); agentExecute.hidden = true; agentUndo.hidden = true;
  document.querySelector('#agent-consent-row').hidden = true; agentConsent.checked = false;
  const goal = document.querySelector('input[name="agent-goal"]:checked').value;
  agentResult.textContent = 'Observing the phone and asking the local AI model for a plan… (about 10 s on CPU)';
  try {
    const plan = await agentPost('/api/agent-plan', { goal });
    agentStep('Observe', `ADB facts ${Object.entries(plan.facts).map(([k, v]) => k + '=' + v).join(', ')}; ${Object.keys(plan.candidates).length} allowlisted optional apps found`);
    agentStep('AI plan', `${plan.model.model_id} (${plan.model.elapsed_ms} ms, $0): ${plan.model.proposal.summary}`);
    const allowed = plan.gate.decision === 'REVIEW_REQUIRED';
    agentStep('Policy gate', `${plan.gate.decision} — ${plan.gate.reasons.join(' ')}`, allowed ? 'ok' : (plan.gate.decision === 'DENY' ? 'deny' : ''));
    agentPlan = plan;
    if (allowed) {
      document.querySelector('#agent-consent-row').hidden = false; agentExecute.hidden = false; agentExecute.disabled = true;
      agentResult.textContent = 'Review the step. Execution requires your explicit consent.';
    } else agentResult.textContent = 'No action will run. The agent stops here safely.';
  } catch (error) {
    agentResult.textContent = `Agent stopped safely: ${error.message}`;
    if (error.message.includes('recover it')) document.querySelector('#agent-recover').hidden = false;
  }
  finally { syncAgent(); }
});
agentConsent.addEventListener('change', () => { agentExecute.disabled = !agentConsent.checked || !agentPlan; });
agentExecute.addEventListener('click', async () => {
  agentExecute.disabled = true; agentResult.textContent = 'Snapshotting exact state, executing, reading back…';
  try {
    const r = await agentPost('/api/agent-execute', { plan_id: agentPlan.plan_id, consent: agentConsent.checked });
    agentStep('Act + verify', `${r.package} is now disabled-user; independent read-back verified (Android state ${r.before_code - 1} → ${r.observed_code - 1})`, 'ok');
    agentExecute.hidden = true; document.querySelector('#agent-consent-row').hidden = true; agentUndo.hidden = false;
    agentResult.textContent = 'Change verified on the phone. Undo restores the exact original state.';
  } catch (error) { agentStep('Act', error.message, 'deny'); agentResult.textContent = 'Execution blocked; original state preserved.'; }
});
agentUndo.addEventListener('click', async () => {
  agentUndo.disabled = true;
  try {
    const r = await agentPost('/api/agent-undo', { plan_id: agentPlan.plan_id });
    agentStep('Undo', `exact original state restored and verified (Android state ${r.restored_code - 1})`, 'ok');
    agentUndo.hidden = true; agentResult.textContent = 'Loop complete: plan → gate → consent → act → verify → exact Undo.';
  } catch (error) { agentStep('Undo', error.message, 'deny'); }
  finally { agentUndo.disabled = false; }
});

document.querySelector('#agent-recover').addEventListener('click', async event => {
  const button = event.currentTarget; button.disabled = true;
  try {
    const r = await agentPost('/api/agent-recover', {});
    for (const item of r.recovered) agentStep('Recover', `${item.package}: exact original state restored from the journal (Android state ${item.restored_code - 1})`, 'ok');
    button.hidden = true; agentResult.textContent = 'Recovery complete. You can plan again.';
  } catch (error) { agentStep('Recover', error.message, 'deny'); }
  finally { button.disabled = false; }
});

// ---- Device Fabric ----
const fabricTree = document.querySelector('#fabric-tree');
const fabricDetail = document.querySelector('#fabric-detail');
let fabric = null;
const REDACT = new URLSearchParams(location.search).has('redact');   // demo/privacy mode: hide household device names
let redactNames = new Map();
function displayLabel(device) {
  if (!REDACT || ['router'].includes(device.category)) return device.label;
  if (!redactNames.has(device.key)) {
    const n = [...redactNames.keys()].filter(k => (fabric.devices.find(d => d.key === k) || {}).category === device.category).length + 1;
    redactNames.set(device.key, `${device.category[0].toUpperCase()}${device.category.slice(1)} ${n}`);
  }
  return redactNames.get(device.key);
}
const ROUTER_LABEL = 'ISP Router API (e.g., Freebox OS / UPnP-IGD)';
const ROUTER_CHIP = 'Router';
function categoryLabel(c) { return c === 'router' ? ROUTER_LABEL : c; }
function chip(text, cls) { return element('span', text, cls); }
function renderFabric(snap) {
  fabric = snap;
  const devices = new Map(snap.devices.map(d => [d.key, d]));
  document.querySelector('#fabric-meta').textContent = `${snap.devices.length} DEVICE(S) · ${snap.links.length} LINK(S)${snap.elapsed_ms !== undefined ? ' · ' + snap.elapsed_ms + ' MS' : ''}`;
  const providers = document.querySelector('#fabric-providers'); providers.replaceChildren();
  for (const [name, info] of Object.entries(snap.providers || {})) {
    const ok = ['OK', 'AUTHENTICATED'].includes(info.status);
    const extra = info.instances !== undefined ? ` · ${info.instances} services` : info.devices !== undefined ? ` · ${info.devices} devices` : info.lan_hosts !== undefined ? ` · ${info.lan_hosts} active LAN hosts${info.inactive_hidden ? ' (+' + info.inactive_hidden + ' inactive hidden)' : ''}` : '';
    providers.append(element('li', `${name.toUpperCase()}: ${info.status}${info.authorization ? ' (' + info.authorization + ')' : ''}${extra}`, ok ? 'ok' : (info.status || '').match(/UNAVAILABLE|NOT_SUPPORTED|BLOCKED|ERROR|OFFLINE|STALE/) ? 'blocked' : ''));
  }
  document.querySelector('#fabric-degraded')?.remove();
  const degraded = Object.entries(snap.providers || {}).filter(([, info]) => /OFFLINE|ERROR|STALE|DEGRADED/.test(info.status || ''));
  if (degraded.length) {
    const tag = element('span', `${degraded.map(([n]) => n.toUpperCase()).join(', ')} degraded`, 'tag warn');
    tag.id = 'fabric-degraded';
    tag.title = degraded.map(([n, info]) => `${n}: ${info.status}`).join('; ');
    document.querySelector('#fabric-meta').after(tag);
  }
  const children = new Map();
  for (const link of snap.links) { if (!children.has(link.parent)) children.set(link.parent, []); children.get(link.parent).push(link); }
  const build = (parent, depth, seen) => {
    const list = element('ul');
    const groups = new Map();
    for (const link of children.get(parent) || []) { if (!groups.has(link.child)) groups.set(link.child, []); groups.get(link.child).push(link); }
    for (const [child, links] of groups) {
      const device = devices.get(child); if (!device || seen.has(child)) continue;
      const li = element('li');
      const node = element('button', undefined, 'fabric-node'); node.type = 'button'; node.setAttribute('aria-pressed', 'false');
      const cat = chip(device.category === 'router' ? ROUTER_CHIP : device.category, 'cat');
      if (device.category === 'router') cat.title = ROUTER_LABEL;
      node.append(cat, element('span', displayLabel(device)));
      if (device.possibly_same_as && device.possibly_same_as.length) node.append(chip('possible duplicate', 'grant observe'));
      const rank = { observe: 0, read: 1, control: 2 }; const perTransport = new Map();
      for (const link of links) {
        const best = link.grants.includes('control') ? 'control' : link.grants.includes('read') ? 'read' : 'observe';
        if (!perTransport.has(link.transport) || rank[best] > rank[perTransport.get(link.transport)]) perTransport.set(link.transport, best);
      }
      for (const [transport, best] of perTransport) node.append(chip(transport, 'via'), chip(best, 'grant ' + best));
      node.addEventListener('click', () => { for (const n of fabricTree.querySelectorAll('.fabric-node')) n.setAttribute('aria-pressed', 'false'); node.setAttribute('aria-pressed', 'true'); showDevice(device, links); });
      li.append(node);
      if (depth < 4) { const sub = build(child, depth + 1, new Set([...seen, child])); if (sub.childElementCount) li.append(sub); }
      list.append(li);
    }
    return list;
  };
  const root = element('li'); const pc = element('div', 'This PC (OpenBridge)', 'fabric-node'); root.append(pc, build('pc', 0, new Set()));
  fabricTree.replaceChildren(root);
  const box = snap.devices.find(d => d.category === 'router' && d.capabilities.some(c => c.name === 'lan_inventory' && c.status === 'BLOCKED'));
  document.querySelector('#freebox-authorize').hidden = !box;
}
function showDevice(device, links) {
  const table = element('table');
  const row = (k, v) => { const tr = element('tr'); tr.append(element('td', k), element('td', v)); table.append(tr); };
  row('Category', categoryLabel(device.category));
  row('Identity', device.identifier_kinds.length ? `strong: ${device.identifier_kinds.join(', ')} (pseudonymized)` : 'no strong identifier: never merged automatically');
  if (device.possibly_same_as && device.possibly_same_as.length) row('Possibly the same device as', device.possibly_same_as.map(k => displayLabel(fabric.devices.find(d => d.key === k) || { key: k, label: k, category: 'device' })).join(', ') + ' (weak signal such as a shared IP; not merged, no action can target both)');
  row('Reached via', links.map(l => `${l.transport} (${l.grants.join('/')}) from ${l.source}`).join('; '));
  for (const [k, f] of Object.entries(device.facts)) if (!(REDACT && ['model', 'security_patch'].includes(k) && device.category !== 'router')) row(k, `${Array.isArray(f.value) ? f.value.join(', ') : f.value} · ${f.sources.join(' + ')}${f.verified ? '' : ' · reported, not verified'}`);
  const caps = element('div');
  for (const c of device.capabilities) { const p = element('p'); p.append(element('strong', c.name + ' '), chip(c.status, 'status ' + c.status), document.createTextNode(` ${c.level} via ${c.via}${c.evidence ? ' · ' + c.evidence : ''}`)); caps.append(p); }
  fabricDetail.replaceChildren(element('h3', displayLabel(device)), table, element('h3', 'Capabilities'), caps.childElementCount ? caps : element('p', 'No verified capability. Observed only.'));
  if (['tv', 'media'].includes(device.category) && !(device.handles || {}).WIFI) fabricDetail.append(tvPanel(device));
  const handle = (device.handles || {}).USB || (device.handles || {}).WIFI;
  if (handle && device.capabilities.some(c => c.name === 'ble_relay')) fabricDetail.append(relayPanel(device, handle));
  if (['phone', 'tv', 'android', 'router', 'computer', 'vacuum', 'watch'].includes(device.category)) fabricDetail.append(diagnosisPanel(device));
  if (device.capabilities.some(c => c.via === 'HOME_ASSISTANT' && c.name === 'ha_control')) fabricDetail.append(haPanel(device));
  if (device.category === 'vacuum' || (device.category === 'switch' && !(device.capabilities || []).some(c => c.via === 'HOME_ASSISTANT' && c.name === 'ha_control'))) fabricDetail.append(tuyaPanel(device));
  if (['tv', 'phone', 'watch', 'android'].includes(device.category)) fabricDetail.append(remotePanel(device));
  if (device.category === 'computer') fabricDetail.append(jobPanel(device));
}
function diagnosisPanel(device) {
  // V4-01 timeline + hypotheses. Read-only; nothing here changes a device.
  const box = element('div', undefined, 'diagnosis-panel');
  const out = element('div', undefined, 'diagnosis-out');
  const probe = element('button', 'Re-measure (read-only, 3 × 10 s)', 'secondary');
  const why = element('button', 'Why did it disconnect?', 'secondary');
  const showHyp = (a) => {
    out.replaceChildren();
    if (a.verdict !== 'HYPOTHESES') { out.append(element('p', 'Unknown: not enough data. No link loss, Wi-Fi-off or WAN-down entry for this device in the timeline yet.')); return; }
    const ol = element('ol');
    for (const h of a.hypotheses) {
      const li = element('li');
      li.append(element('strong', `${h.confidence.toUpperCase()} · `), document.createTextNode(`${h.statement} — ${h.claim}. Cites ${h.cites.join(', ')}`));
      if (h.counterexamples && Object.keys(h.counterexamples).length) li.append(element('small', ` · counterexamples: ${h.counterexamples.symptoms_without_it} symptom(s) without it, ${h.counterexamples.occurrences_without_symptom} occurrence(s) without symptom`));
      ol.append(li);
    }
    out.append(element('p', `INFERRED from ${a.symptoms.length} symptom(s) in a ±${a.window_s} s window. Correlation in time, not proof.`), ol);
  };
  why.addEventListener('click', async () => {
    try { showHyp(await request(`/api/v2/hypotheses?device=${encodeURIComponent(device.key)}`)); } catch (e) { out.replaceChildren(element('p', e.message)); }
  });
  probe.addEventListener('click', async () => {
    probe.disabled = true; out.replaceChildren(element('p', 'Re-measuring… (read-only)'));
    try {
      const r = await postJson('/api/v2/execute', { primitive_id: 'diagnostic_probe', device_key: device.key, params: { device_keys: [device.key], samples: 3, interval_s: 10 } });
      if (r.state === 'BLOCKED') throw new Error(r.errors.join('; '));
      showHyp(r.result.after);
      out.prepend(element('p', `${r.result.reads.filter(x => x.verified).length}/${r.result.reads.length} reads verified · receipt ${r.transaction_id}`));
    } catch (e) { out.replaceChildren(element('p', e.message)); } finally { probe.disabled = false; }
  });
  box.append(element('h3', 'Diagnose across transports'), why, probe, out);
  return box;
}
async function postJson(path, body) {
  if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
  if (path === '/api/v2/execute' && body && !body.idempotency_key) body.idempotency_key = crypto.randomUUID();
  return request(path, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken }, body: JSON.stringify(body) });
}
const relayIds = {};
function relayPanel(device, handle) {
  let relayId = relayIds[handle] || null;
  const panel = element('div', undefined, 'relay-panel');
  const info = element('p', 'Pair the OpenBridge Companion on this device once: it becomes a screen for your controls, sends your typed or spoken requests, and (with Bluetooth LE) scans nearby Bluetooth devices for this PC.');
  const start = element('button', 'Pair the Companion', 'secondary');
  const directBtn = element('button', 'Direct sync (no code)', 'secondary'); directBtn.hidden = true;
  const directSyncPrefer = () => { try { return localStorage.getItem('openbridge.directSyncPrefer') === '1'; } catch { return false; } };
  let directFailed = false;
  const codeRow = element('div', undefined, 'relay-code'); codeRow.hidden = true;
  const label = element('label', 'Code shown on the device'); const input = document.createElement('input');
  input.inputMode = 'numeric'; input.maxLength = 6; input.autocomplete = 'off'; input.id = 'relay-code'; label.htmlFor = 'relay-code';
  const confirm = element('button', 'Pair', 'secondary'); codeRow.append(label, input, confirm);
  // QR pairing (Companion 0.17+): this PC chooses the code and shows it as a QR code; the device scans it.
  const qrRow = element('div', undefined, 'relay-qr'); qrRow.hidden = true;
  const qrImage = element('div', undefined, 'relay-qr-image');
  const qrHelp = element('p', 'On the device, tap "Scan the QR code" (or open the camera and point it here). TV or watch: type the code below on the device.');
  const qrCode = element('p', '', 'relay-qr-code');
  const typed = element('button', 'Show a code on the device instead', 'ghost small');
  qrRow.append(qrImage, qrHelp, qrCode, typed);
  let pollTimer = null;
  const stopPoll = () => { if (pollTimer) { clearTimeout(pollTimer); pollTimer = null; } };
  const paired = r => {
    stopPoll(); qrRow.hidden = true; codeRow.hidden = true; scan.hidden = false;
    directFailed = false;
    if (r && r.direct_sync === true) directBtn.hidden = false;
    const p = (r && r.declared && r.declared.permissions) || {};
    result.textContent = r.eligible_for_ble ? 'Paired. Scans are allowed by the device owner.' : `Paired. Before scanning, on the device: ${p.bluetooth_on ? '' : 'turn Bluetooth on; '}${p.BLUETOOTH_SCAN ? '' : 'allow Bluetooth scanning; '}${p.owner_enabled ? '' : 'tap "Enable scans for OpenBridge".'}`;
  };
  const poll = () => {
    pollTimer = setTimeout(async () => {
      try {
        const r = await postJson('/api/relay-pair-poll', { device_id: handle });
        if (r.state === 'PAIRED') { paired(r); return; }
        result.textContent = r.retry ? `The code typed on the device did not match. Scan the QR code or type the code again (${r.expires_in} s left).` : `Waiting for the device to scan the QR code… ${r.expires_in} s left.`;
        poll();
      } catch (error) { stopPoll(); qrRow.hidden = true; result.textContent = `Pairing stopped: ${error.message}`; showGuideObject(error.guide); }
    }, 1500);
  };
  const begin = async (qr, direct = false) => {
    stopPoll(); start.disabled = true; directBtn.disabled = true;
    result.textContent = direct ? 'Direct syncing with the Companion…' : 'Contacting the Companion over USB…';
    try {
      const r = await postJson('/api/relay-pair-start', { device_id: handle, qr: !!qr, direct: !!direct });
      if (r.relay_id) { relayId = r.relay_id; relayIds[handle] = relayId; }
      if (r.direct_sync === true) directBtn.hidden = false;
      if (r.state === 'PAIRED') {
        stopPoll(); qrRow.hidden = true; codeRow.hidden = true;
        paired(r);
        return;
      }
      if (r.state === 'SCAN_QR_ON_DEVICE') {
        codeRow.hidden = true; qrRow.hidden = false;
        qrImage.innerHTML = r.qr_svg;          // generated by this PC's server (src/runtime/qr.py), no outside content
        qrCode.textContent = r.code;
        result.textContent = `Waiting for the device to scan the QR code… ${r.expires_in} s left.`;
        poll();
      } else {
        qrRow.hidden = true; codeRow.hidden = false; input.focus();
        result.textContent = 'Enter the 6-digit code displayed by the Companion app.';
      }
    }
    catch (error) {
      if (direct) {
        directFailed = true;
        start.hidden = false;
        const msg = String((error && error.message) || '').trim();
        result.textContent = /not enabled|direct sync/i.test(msg)
          ? 'Direct sync is off on the device. Enable "Direct sync without code" in the Companion app, or use a code / QR.'
          : (msg ? `Direct sync failed (${msg}). Use a code or QR instead.` : 'Direct sync failed. Use a code or QR instead.');
        if (error && error.guide) showGuideObject(error.guide);
      } else {
        result.textContent = `Companion not reachable: ${error.message}`;
        install.hidden = false;
        showGuideObject(error.guide);
      }
    }
    finally { start.disabled = false; directBtn.disabled = false; }
  };
  typed.addEventListener('click', () => begin(false, false));
  const scan = element('button', 'Scan nearby Bluetooth (8 s)', 'secondary'); scan.hidden = !relayId;
  const install = element('button', 'Install the OpenBridge Companion on this device', 'secondary'); install.hidden = true;
  const result = element('p', '', 'muted'); result.setAttribute('role', 'status');
  start.addEventListener('click', () => (!directBtn.hidden && !directFailed && directSyncPrefer()) ? begin(false, true) : begin(true, false));
  directBtn.addEventListener('click', () => begin(false, true));
  request('/api/relay-direct-sync').then(r => {
    if (!r || !r.any_ever_paired) return;
    const serials = Array.isArray(r.known_serials) ? r.known_serials : [];
    const ids = Array.isArray(r.known_relay_ids) ? r.known_relay_ids : [];
    const handles = device && device.handles ? Object.values(device.handles) : [];
    const devRelayId = relayId || (device && (device.relay_id || (device.relay && device.relay.relay_id)));
    const matches = serials.includes(handle)
      || (device && device.serial && serials.includes(device.serial))
      || handles.some(hv => serials.includes(hv))
      || (devRelayId && ids.includes(devRelayId))
      || Boolean(device && device.paired);
    if (matches) directBtn.hidden = false;
  }).catch(() => {});
  install.addEventListener('click', async () => {
    install.disabled = true; result.textContent = 'Installing the OpenBridge Companion over USB…';
    try {
      let st = await postJson('/api/companion-install', { device_id: handle });
      for (let i = 0; i < 300 && st.state === 'RETRYING'; i++) {
        if (st.guide) showGuideObject(st.guide);
        result.textContent = `Waiting for the device (attempt ${st.attempts || 1})…`;
        await new Promise(r => setTimeout(r, 2000)); st = await request('/api/companion-install');
      }
      if (st.state === 'INSTALLED') { if (guide.open) guide.close(); install.hidden = true; result.textContent = 'Companion installed and opened on the device. Select "Pair the Companion".'; }
      else result.textContent = `Installation not completed: ${st.code || st.state}.`;
    } catch (error) { result.textContent = `Installation not started: ${error.message}`; }
    finally { install.disabled = false; }
  });
  confirm.addEventListener('click', async () => {
    confirm.disabled = true;
    try {
      paired(await postJson('/api/relay-pair-confirm', { device_id: handle, code: input.value.trim() }));
    } catch (error) { result.textContent = `Pairing refused: ${error.message}`; showGuideObject(error.guide); }
    finally { confirm.disabled = false; }
  });
  scan.addEventListener('click', async () => {
    scan.disabled = true; result.textContent = 'The device is scanning (8 s)…';
    try { const snap = await postJson('/api/relay-scan', { device_id: handle, relay_id: relayId, seconds: 8 }); renderFabric(snap);
      const updated = snap.devices.find(d => d.key === device.key);
      if (updated) { showDevice(updated, snap.links.filter(l => l.child === device.key)); fabricDetail.querySelector('.relay-panel p[role=status]').textContent = `${snap.providers.relay.devices} Bluetooth advertiser(s) added under ${displayLabel(device)} (observe only).`; }
      return; }
    catch (error) { result.textContent = `Scan not performed: ${error.message}`; showGuideObject(error.guide); }
    finally { scan.disabled = false; }
  });
  panel.append(element('h3', 'Bluetooth relay'), info, start, directBtn, install, qrRow, codeRow, scan, result);
  return panel;
}
document.querySelector('#fabric-discover').addEventListener('click', async event => {
  const button = event.currentTarget; button.disabled = true;
  document.querySelector('#fabric-meta').textContent = 'DISCOVERING…';
  try {
    if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
    renderFabric(await request('/api/fabric-discover', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken }, body: JSON.stringify({ device_id: 'fabric' }) }));
  } catch (error) { document.querySelector('#fabric-meta').textContent = 'DISCOVERY FAILED'; statusLine.textContent = `Discovery stopped: ${error.message}`; }
  finally { button.disabled = false; }
});
GUIDES.FREEBOX_PENDING = ['Approve OpenBridge on your Freebox', ['Look at the Freebox Server front-panel screen.', 'A request from "OpenBridge Device Fabric" is shown.', 'Press the right arrow to select ✓ (Yes) within a few minutes.']];
GUIDES.FREEBOX_DENIED = ['Freebox access was not granted', ['Nothing was changed. OpenBridge stays on public identity only.', 'You can retry at any time with "Authorize read-only Freebox inventory".']];
document.querySelector('#freebox-authorize').addEventListener('click', async event => {
  const button = event.currentTarget; button.disabled = true;
  try {
    if (!csrfToken) csrfToken = (await request('/api/session')).csrf_token;
    let state = (await request('/api/freebox-authorize', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken }, body: JSON.stringify({ device_id: 'freebox-local' }) })).state;
    showGuide('FREEBOX_PENDING');
    document.querySelector('#guide-steps').append(element('li', 'Read-only: LAN inventory only. Wi-Fi, DHCP, DNS and firewall stay blocked. The token is stored encrypted by Windows.'));
    for (let i = 0; i < 160 && state === 'PENDING'; i++) { await new Promise(r => setTimeout(r, 2000)); state = (await request('/api/freebox-authorization')).state; }
    if (state === 'GRANTED') { guide.close(); document.querySelector('#fabric-discover').click(); }
    else showGuide('FREEBOX_DENIED');
  } catch (error) { statusLine.textContent = `Freebox authorization stopped: ${error.message}`; }
  finally { button.disabled = false; }
});
request('/api/fabric').then(snap => { if (snap.status !== 'NOT_RUN') renderFabric(snap); }).catch(() => {});

document.querySelector('#fabric-advise').addEventListener('click', async event => {
  const button = event.currentTarget; button.disabled = true; const out = document.querySelector('#fabric-advice');
  out.textContent = 'Asking the local AI model (it sees categories and counts only)…';
  try {
    const r = await postJson('/api/fabric-advise', { device_id: 'fabric', goal: document.querySelector('#fabric-goal').value });
    if (!r.step) { out.textContent = r.summary || 'No further step available.'; return; }
    const agree = r.rule_choice ? (r.rule_choice === r.step ? ' · same as the simple rule' : ` · simple rule would pick ${r.rule_choice}`) : '';
    out.textContent = `${r.source}: next step ${r.step}. ${r.summary || ''}${agree}`;
  } catch (error) { out.textContent = `Advice unavailable: ${error.message}`; }
  finally { button.disabled = false; }
});

function tvPanel(device) {
  const panel = element('div', undefined, 'relay-panel');
  const info = element('p', 'This TV was found on your network. OpenBridge can read its details over Android debugging on your home network (ADB Wi-Fi), after you allow it on the TV.');
  const connect = element('button', 'Connect over ADB Wi-Fi', 'secondary');
  const tutorial = element('button', 'How do I enable ADB on my TV?', 'secondary');
  const result = element('p', '', 'muted'); result.setAttribute('role', 'status');
  tutorial.addEventListener('click', async () => {
    try { const r = await postJson('/api/tv-adb-connect', { device_id: device.key }); if (r.guide) showGuideObject(r.guide); else result.textContent = 'This TV already accepts debugging.'; }
    catch (error) { result.textContent = error.message; }
  });
  connect.addEventListener('click', async () => {
    connect.disabled = true; result.textContent = 'Contacting the TV on its debugging port…';
    try {
      let r = await postJson('/api/tv-adb-connect', { device_id: device.key });
      for (let i = 0; i < 40 && r.state === 'WAITING_FOR_TV_APPROVAL'; i++) {
        showGuideObject(r.guide); result.textContent = 'Waiting for you to accept on the TV…';
        await new Promise(res => setTimeout(res, 3000)); r = await postJson('/api/tv-adb-connect', { device_id: device.key });
      }
      if (r.state === 'AUTHORIZED') { if (guide.open) guide.close(); result.textContent = 'Connected. Refreshing the environment…'; document.querySelector('#fabric-discover').click(); }
      else { showGuideObject(r.guide); result.textContent = r.state === 'PORT_CLOSED' ? 'Debugging is not enabled on this TV yet. Follow the steps shown, then try again.' : `Not connected (${r.state}).`; }
    } catch (error) { result.textContent = `Connection not attempted: ${error.message}`; }
    finally { connect.disabled = false; }
  });
  panel.append(element('h3', 'Android TV connection'), info, connect, tutorial, result);
  return panel;
}

const finish = document.querySelector('#finish');
document.querySelector('#session-finish').addEventListener('click', async () => {
  const list = document.querySelector('#finish-list'); const out = document.querySelector('#finish-result'); out.textContent = '';
  try {
    const { changes } = await request('/api/session-changes');
    list.replaceChildren(...(changes.length ? changes.map(c => {
      const li = element('li'); const box = document.createElement('input'); box.type = 'checkbox'; box.checked = true; box.value = c.id; box.id = 'chg-' + c.id;
      const label = element('label'); label.htmlFor = box.id; const state = v => c.kind === 'system_package_enabled' ? ({ 0: 'default', 1: 'enabled', 3: 'disabled' }[v] ?? v) : v;
      const what = c.kind === 'system_package_enabled' && c.target && c.target.package ? ` (${c.target.package.replace('com.android.', '')})` : '';
      label.append(element('strong', c.title + what), element('small', `${REDACT ? c.kind.split('_')[0] + ' device' : c.device} · before: ${state(c.before)} → now: ${state(c.after)}`));
      li.append(box, label); return li;
    }) : [element('li', 'No settings were changed outside reversible transactions. Nothing to restore.')]));
    document.querySelector('#finish-restore').hidden = !changes.length;
    finish.showModal();
  } catch (error) { statusLine.textContent = `Session changes unavailable: ${error.message}`; }
});
document.querySelector('#finish-cancel').addEventListener('click', () => finish.close());
document.querySelector('#finish-restore').addEventListener('click', async event => {
  const button = event.currentTarget; button.disabled = true; const out = document.querySelector('#finish-result');
  const restore = [...document.querySelectorAll('#finish-list input:checked')].map(b => b.value);
  try {
    const r = await postJson('/api/session-restore', { device_id: 'session', restore });
    out.textContent = r.results.map(x => `${x.title}: ${x.state}${x.detail ? ' (' + x.detail + ')' : ''}`).join(' · ');
    button.hidden = true;
  } catch (error) { out.textContent = `Restore stopped: ${error.message}`; }
  finally { button.disabled = false; }
});

// Smartwatch (Wear OS) pairing: tutorial + owner-typed address and code; nothing is scanned.
document.querySelector('#watch-connect').addEventListener('click', async () => {
  const panel = document.querySelector('#watch-panel');
  panel.hidden = false;
  try { const r = await postJson('/api/watch-pair', { device_id: 'watch' }); if (r.guide) showGuideObject(r.guide); }
  catch (error) { document.querySelector('#watch-result').textContent = error.message; }
  document.querySelector('#watch-address').focus();
});
document.querySelector('#watch-pair').addEventListener('click', async event => {
  const button = event.currentTarget, result = document.querySelector('#watch-result');
  const address = document.querySelector('#watch-address').value.trim(), code = document.querySelector('#watch-code').value.trim();
  if (!/^\d{1,3}(\.\d{1,3}){3}:\d{2,5}$/.test(address) || !/^\d{6}$/.test(code)) { result.textContent = 'Type the IP:port and the 6-digit code shown on the watch.'; return; }
  button.disabled = true; result.textContent = 'Pairing with the watch…';
  try {
    const r = await postJson('/api/watch-pair', { device_id: 'watch', address, code });
    if (r.state === 'AUTHORIZED') { if (guide.open) guide.close(); document.querySelector('#watch-code').value = ''; result.textContent = 'Watch connected. Refreshing the environment…'; document.querySelector('#fabric-discover').click(); }
    else { result.textContent = `Not connected yet (${r.state.replaceAll('_', ' ').toLowerCase()}).`; if (r.guide) showGuideObject(r.guide); }
  } catch (error) { result.textContent = error.message; }
  finally { button.disabled = false; }
});
// ---------- V4-10 voice / text command: proposal only, the owner runs it ----------
(function voicePanel() {
  const host = document.querySelector('#fabric'); if (!host) return;
  const box = element('div', undefined, 'voice-panel');
  const lang = element('select'); for (const [v, t] of [['fr', 'Français'], ['en', 'English']]) { const o = element('option', t); o.value = v; lang.append(o); }
  const talk = element('button', 'Hold to talk (max 15 s)', 'secondary');
  const text = element('input'); text.placeholder = 'Or type: "Find Bluetooth devices through the TV"'; text.maxLength = 400;
  const go = element('button', 'Propose', 'secondary');
  const out = element('div'); out.setAttribute('role', 'status');
  let rec = null;
  const propose = async () => {
    try {
      const sid = (typeof localStorage !== 'undefined' && localStorage.getItem('openbridge.command.sessionId')) || 'default';
      const p = await postJson('/api/v2/voice/intent', { text: text.value, lang: lang.value, session_id: sid });
      out.replaceChildren();
      if (!p.intent || p.needs_target) { out.append(element('p', p.reason)); return; }
      out.append(element('p', `Proposal: ${p.says} (${p.primitive_id}). ${p.note}`));
      const consentRow = element('label', undefined, 'transaction-consent'); const c = element('input'); c.type = 'checkbox';
      consentRow.append(c, document.createTextNode(' I reviewed the transcript and approve this one step.'));
      const run = element('button', 'Run', 'secondary'); run.disabled = true; c.addEventListener('change', () => { run.disabled = !c.checked; });
      run.addEventListener('click', async () => {
        if (p.primitive_id === 'session_cleanup') { document.querySelector('#session-finish').click(); return; }
        const params = p.primitive_id === 'diagnostic_probe' ? { device_keys: [p.device_key], samples: 3, interval_s: 10 } : {};
        if (p.primitive_id === 'relay_ble_scan') { out.append(element('p', 'Choose the relay in the device panel to scan (relay id is never taken from speech).')); return; }
        const r = await postJson('/api/v2/execute', { primitive_id: p.primitive_id, device_key: p.device_key, params, consent: true });
        out.append(element('p', `${r.state}${r.verified ? ' · verified' : ''} · receipt ${r.transaction_id}`));
      });
      out.append(consentRow, run);
    } catch (e) { out.replaceChildren(element('p', e.message)); }
  };
  go.addEventListener('click', propose);
  talk.addEventListener('pointerdown', async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const ctx = new AudioContext(); const src = ctx.createMediaStreamSource(stream); const proc = ctx.createScriptProcessor(4096, 1, 1);
      const chunks = []; proc.onaudioprocess = e => chunks.push(new Float32Array(e.inputBuffer.getChannelData(0)));
      src.connect(proc); proc.connect(ctx.destination);
      rec = { stream, ctx, chunks, rate: ctx.sampleRate, t: setTimeout(() => talk.dispatchEvent(new Event('pointerup')), 15000) };
      talk.textContent = 'Listening… release to transcribe (audio only)';
    } catch (e) { out.replaceChildren(element('p', 'Microphone unavailable: type the command instead.')); }
  });
  talk.addEventListener('pointerup', async () => {
    if (!rec) return; const r = rec; rec = null; clearTimeout(r.t);
    r.stream.getTracks().forEach(t => t.stop()); await r.ctx.close(); talk.textContent = 'Hold to talk (max 15 s)';
    const all = r.chunks.reduce((a, c) => { const m = new Float32Array(a.length + c.length); m.set(a); m.set(c, a.length); return m; }, new Float32Array());
    const n = Math.floor(all.length * 16000 / r.rate); const pcm = new Int16Array(n);
    for (let i = 0; i < n; i++) pcm[i] = Math.max(-1, Math.min(1, all[Math.floor(i * r.rate / 16000)])) * 32767;
    let bin = ''; const u8 = new Uint8Array(pcm.buffer); for (let i = 0; i < u8.length; i++) bin += String.fromCharCode(u8[i]);
    out.replaceChildren(element('p', 'Transcribing speech locally…'));
    try { const t = await postJson('/api/v2/voice/transcribe', { audio_b64: btoa(bin), language: lang.value }); text.value = t.transcript; out.replaceChildren(element('p', 'Review the transcript, edit it if needed, then press Propose.')); }
    catch (e) { out.replaceChildren(element('p', `${e.message}. Type the command instead.`)); }
  });
  box.append(element('h3', 'Voice or text command'), element('p', 'Push-to-talk transcribes only the audio clip using local STT. Voice never authorizes anything: you review the transcript and press Run.'), lang, talk, text, go, out);
  host.append(box);
})();

function tuyaPanel(device) {
  const isSwitch = Boolean(device && device.category === 'switch');
  const box = element('div', undefined, 'diagnosis-panel');
  let busy = false; let undoSetting = null;
  const row = element('label', undefined, 'transaction-consent'); const c = element('input'); c.type = 'checkbox';
  row.append(c, document.createTextNode(isSwitch
    ? ' I own this smart socket / switch and approve the next selected action once.'
    : ' I own this robot and approve the next selected action once. Commands cannot be undone.'));
  const setting = element('select'); setting.setAttribute('aria-label', isSwitch ? 'Switch setting' : 'Robot setting');
  const valueHost = element('span');
  let readValue;
  if (isSwitch) {
    for (const [k, label] of [['switch_1', 'switch_1 (power)'], ['countdown_s', 'countdown_s (timer, s)']]) {
      const o = element('option', label); o.value = k; setting.append(o);
    }
    const boolSelect = element('select'); boolSelect.setAttribute('aria-label', 'Switch power value');
    for (const [label, val] of [['On (true)', 'true'], ['Off (false)', 'false']]) {
      const o = element('option', label); o.value = val; boolSelect.append(o);
    }
    const slider = element('input'); slider.type = 'range'; slider.min = '0'; slider.max = '86400'; slider.step = '60'; slider.value = '0';
    slider.setAttribute('aria-label', 'Countdown seconds slider');
    const num = element('input'); num.type = 'number'; num.min = '0'; num.max = '86400'; num.step = '1'; num.value = '0';
    num.setAttribute('aria-label', 'Countdown seconds');
    boolSelect.addEventListener('change', () => { c.checked = false; });
    slider.addEventListener('input', () => { num.value = slider.value; c.checked = false; });
    num.addEventListener('input', () => { const n = Number(num.value); if (Number.isInteger(n) && n >= 0 && n <= 86400) slider.value = String(n); c.checked = false; });
    const renderSwitchValue = () => {
      if (setting.value === 'switch_1') valueHost.replaceChildren(boolSelect);
      else valueHost.replaceChildren(slider, num, document.createTextNode(' s'));
    };
    renderSwitchValue();
    setting.addEventListener('change', () => { renderSwitchValue(); c.checked = false; });
    readValue = () => {
      if (setting.value === 'switch_1') return boolSelect.value === 'true';
      const raw = num.value.trim();
      if (!raw || !/^\d+$/.test(raw)) return null;
      const n = Number(raw);
      return Number.isInteger(n) && n >= 0 && n <= 86400 ? n : null;
    };
  } else {
    for (const v of ['suction', 'volume']) { const o = element('option', v); o.value = v; setting.append(o); }
    const value = element('select'); value.setAttribute('aria-label', 'Robot setting value');
    const opts = { suction: ['gentle', 'normal', 'strong'], volume: ['vol_mute', 'vol_normal', 'vol_max'] };
    const fill = () => { value.replaceChildren(...opts[setting.value].map(v => { const o = element('option', v); o.value = v; return o; })); };
    fill();
    setting.addEventListener('change', () => { fill(); c.checked = false; });
    value.addEventListener('change', () => { c.checked = false; });
    valueHost.append(value);
    readValue = () => value.value;
  }
  const go = element('button', 'Change with read-back', 'secondary'); const undo = element('button', 'Undo exactly', 'secondary'); undo.hidden = true;
  const out = element('p'); out.setAttribute('role', 'status');
  const lock = state => { busy = state; box.querySelectorAll('button,input,select').forEach(control => { control.disabled = state; }); };
  go.addEventListener('click', async () => {
    if (busy) return;
    if (!c.checked) { out.textContent = 'Consent required.'; return; }
    const selectedSetting = setting.value; const selectedValue = readValue();
    if (selectedValue === null) { out.textContent = 'Enter an integer countdown between 0 and 86400 seconds.'; return; }
    c.checked = false; undoSetting = null; undo.hidden = true; lock(true);
    try { const r = await postJson('/api/v2/execute', { primitive_id: 'tuya_setting', device_key: device.key, params: { setting: selectedSetting, value: selectedValue }, consent: true });
      out.textContent = `${r.state}: ${r.before} → ${r.after}${r.verified ? ' (read back)' : ''}${r.errors.length ? ' · ' + r.errors.join('; ') : ''}`;
      if (r.verified) { undoSetting = selectedSetting; undo.hidden = false; }
    } catch (e) { out.textContent = e.message; } finally { lock(false); }
  });
  undo.addEventListener('click', async () => {
    if (busy || !undoSetting) return;
    const selectedSetting = undoSetting; c.checked = false; lock(true);
    try { const r = await postJson('/api/v2/execute', { primitive_id: 'tuya_undo', device_key: device.key, params: { setting: selectedSetting }, consent: true });
      out.textContent = `${r.state}: restored ${r.after}${r.verified ? ' (exact)' : (isSwitch ? ' (NOT exact — check the switch)' : ' (NOT exact — check the robot)')}`;
      if (r.verified) { undoSetting = null; undo.hidden = true; }
    } catch (e) { out.textContent = e.message; } finally { lock(false); }
  });
  const ctl = element('div');
  const send = async (command, v) => {
    if (busy) return;
    if (!c.checked) { out.textContent = 'Consent required.'; return; }
    c.checked = false; lock(true);
    try { const r = await postJson('/api/v2/execute', { primitive_id: 'tuya_command', device_key: device.key, params: v === undefined ? { command } : { command, value: v }, consent: true });
      out.textContent = isSwitch
        ? `${command}: ${r.state}${r.verified ? ' (verified)' : ''}${r.errors.length ? ' · ' + r.errors.join('; ') : ''}`
        : `${command}${v ? ' ' + v : ''}: ${r.state} · status ${r.before} → ${r.after}${r.errors.length ? ' · ' + r.errors.join('; ') : ''}`;
    } catch (e) { out.textContent = e.message; } finally { lock(false); }
  };
  const commands = isSwitch
    ? [['Turn on', 'turn_on'], ['Turn off', 'turn_off']]
    : [['Start', 'start'], ['Pause', 'pause'], ['Dock', 'dock'], ['Find (beep)', 'seek'], ['Empty dust', 'empty_dust'],
       ['▲', 'move', 'forward'], ['▼', 'move', 'backward'], ['◀', 'move', 'turn_left'], ['▶', 'move', 'turn_right'], ['■ Stop', 'move', 'stop']];
  for (const [label, cmd, v] of commands) {
    const b = element('button', label, 'secondary'); b.addEventListener('click', () => send(cmd, v)); ctl.append(b);
  }
  box.append(
    element('h3', isSwitch ? 'Smart socket / switch' : 'Robot'),
    element('p', isSwitch
      ? 'Settings (switch_1 power toggle & countdown_s timer): reversible with exact Undo. Commands (Turn on / Turn off): fresh consent per click with read-back verification.'
      : 'Settings: reversible with exact Undo. Commands: irreversible, fresh consent for each click; manual moves stop by themselves after 1 s.'),
    setting, valueHost, row, go, undo, ctl, out
  );
  return box;
}

function haPanel(device) {
  // Home Assistant bridge: only the allowlisted actions for this device; consent per action; read back after.
  const box = element('div', undefined, 'diagnosis-panel');
  const cap = device.capabilities.find(c => c.via === 'HOME_ASSISTANT' && c.name === 'ha_control');
  if (!cap || cap.status === 'BLOCKED') { box.append(element('h3', 'Home Assistant'), element('p', 'Refused by policy: OpenBridge never unlocks a door, never moves a garage door or a gate, and never touches an alarm.')); return box; }
  const allowed = ((cap.evidence || '').match(/allowed: ([^;]+)/) || [, ''])[1].split(', ').filter(Boolean);
  const SET = ['turn_on', 'turn_off', 'set_brightness', 'set_volume', 'set_temperature'];
  const VALUE = { set_brightness: ['Brightness %', 1, 100, 50], set_volume: ['Volume %', 0, 100, 30], set_temperature: ['Target °C', 7, 30, 20] };
  let busy = false;
  const row = element('label', undefined, 'transaction-consent'); const c = element('input'); c.type = 'checkbox';
  row.append(c, document.createTextNode(' I approve the next action on this device, once.'));
  const out = element('p'); out.setAttribute('role', 'status');
  const undo = element('button', 'Undo exactly', 'secondary'); undo.hidden = true;
  const lock = s => { busy = s; box.querySelectorAll('button,input').forEach(x => { x.disabled = s; }); };
  const run = async (action, value) => {
    if (busy) return;
    if (!c.checked) { out.textContent = 'Consent required.'; return; }
    c.checked = false; lock(true);
    const prim = SET.includes(action) ? 'ha_set' : 'ha_command';
    try { const r = await postJson('/api/v2/execute', { primitive_id: prim, device_key: device.key, params: value === undefined ? { action } : { action, value }, consent: true });
      out.textContent = `${action}: ${r.state} · ${r.before} → ${r.after}${r.verified ? ' (read back)' : ''}${r.errors.length ? ' · ' + r.errors.join('; ') : ''}`;
      undo.hidden = !(prim === 'ha_set' && r.verified);
    } catch (e) { out.textContent = e.message; } finally { lock(false); }
  };
  undo.addEventListener('click', async () => {
    if (busy) return; lock(true);
    try { const r = await postJson('/api/v2/execute', { primitive_id: 'ha_undo', device_key: device.key, params: {}, consent: true });
      out.textContent = `${r.state}: restored ${r.after}${r.verified ? ' (exact)' : ' (NOT exact: check the device)'}`; if (r.verified) undo.hidden = true;
    } catch (e) { out.textContent = e.message; } finally { lock(false); }
  });
  const ctl = element('div');
  for (const a of allowed) {
    if (VALUE[a]) {
      const [label, lo, hi, def] = VALUE[a]; const n = element('input'); n.type = 'number'; n.min = lo; n.max = hi; n.value = def; n.setAttribute('aria-label', label);
      const b = element('button', label.replace(' %', '').replace(' °C', '') + ': set', 'secondary'); b.addEventListener('click', () => run(a, Number(n.value)));
      ctl.append(n, b);
    } else { const b = element('button', a.replace(/_/g, ' '), 'secondary'); b.addEventListener('click', () => run(a)); ctl.append(b); }
  }
  box.append(element('h3', 'Home Assistant'), element('p', 'Through your Home Assistant. Changes are read back; on/off, brightness, volume and temperature can be undone exactly.'), row, ctl, undo, out);
  return box;
}

function jobPanel(device) {
  // The client PC runs what the owner asks: one typed command, consent per command, output shown as returned.
  const box = element('div', undefined, 'diagnosis-panel');
  const shell = element('select'); for (const v of ['powershell', 'cmd']) { const o = element('option', v); o.value = v; shell.append(o); }
  const cmd = element('textarea'); cmd.maxLength = 2000; cmd.rows = 3; cmd.placeholder = 'Command to run on this PC';
  const row = element('label', undefined, 'transaction-consent'); const c = element('input'); c.type = 'checkbox';
  row.append(c, document.createTextNode(' I approve running exactly this command once on this PC.'));
  cmd.addEventListener('input', () => { c.checked = false; });
  shell.addEventListener('change', () => { c.checked = false; });
  shell.setAttribute('aria-label', 'Command shell');
  cmd.setAttribute('aria-label', 'Exact command to run');
  const go = element('button', 'Run on this PC', 'secondary'); const out = element('pre');
  go.addEventListener('click', async () => {
    if (!c.checked) { out.textContent = 'Consent required for this exact command.'; return; }
    const command = cmd.value; const commandShell = shell.value;
    c.checked = false; c.disabled = true; cmd.disabled = true; shell.disabled = true;
    go.disabled = true; out.textContent = 'Running…';
    try { const r = await postJson('/api/v2/execute', { primitive_id: 'pc_job', device_key: device.key, params: { command, shell: commandShell, timeout_s: 120 }, consent: true });
      const x = r.result || {}; out.textContent = `${r.state} · exit ${x.exit_code ?? '?'}${x.timed_out ? ' · TIMED OUT' : ''} · ${x.duration_s ?? '?'} s\n${x.stdout || ''}${x.stderr ? '\n[stderr]\n' + x.stderr : ''}${r.errors.length ? '\n' + r.errors.join('; ') : ''}`; }
    catch (e) { out.textContent = e.message; } finally { go.disabled = false; c.disabled = false; cmd.disabled = false; shell.disabled = false; c.checked = false; }
  });
  box.append(element('h3', 'Run a job on this PC'), element('p', 'Irreversible by nature: OpenBridge records the command hash, exit code and output; it cannot undo what the command does.'), shell, cmd, row, go, out);
  return box;
}

function remotePanel(device) {
  // Remote control, touchpad (mouse), text and apps through typed device_action calls; each click is consented by the checkbox.
  const box = element('div', undefined, 'diagnosis-panel');
  const row = element('label', undefined, 'transaction-consent'); const c = element('input'); c.type = 'checkbox';
  row.append(c, document.createTextNode(' I own this device and allow these remote actions now.'));
  const out = element('p'); out.setAttribute('role', 'status');
  const act = async (action, args) => {
    if (!c.checked) { out.textContent = 'Tick the consent box first.'; return null; }
    try { const r = await postJson('/api/v2/execute', { primitive_id: 'device_action', device_key: device.key, params: { action, args: args || {} }, consent: true });
      out.textContent = `${action}${args && args.key ? ' ' + args.key : ''}: ${r.state}${r.errors.length ? ' · ' + r.errors.join('; ') : ''}`; return r; }
    catch (e) { out.textContent = e.message; return null; }
  };
  const keys = element('div');
  const tv = device.category === 'tv';
  for (const [label, key] of [['⏻', 'power'], ['⌂', 'home'], ['↩', 'back'], ['▲', 'up'], ['◀', 'left'], ['OK', 'ok'], ['▶', 'right'], ['▼', 'down'],
      ['🔉', 'volume_down'], ['🔊', 'volume_up'], ['🔇', 'mute'], ['⏯', 'play_pause'], ...(tv ? [['CH+', 'channel_up'], ['CH−', 'channel_down'], ['Input', 'tv_input'], ['Guide', 'guide']] : [])]) {
    const b = element('button', label, 'secondary'); b.title = key; b.setAttribute('aria-label', key.replaceAll('_', ' ')); b.addEventListener('click', () => act('key', { key })); keys.append(b);
  }
  const pad = element('div', undefined, 'touchpad'); pad.title = 'Click = tap at that point of the device screen';
  pad.style.cssText = 'aspect-ratio:16/9;max-width:320px;border:1px solid currentColor;border-radius:8px;margin:.5rem 0;cursor:crosshair';
  pad.addEventListener('click', e => { const r = pad.getBoundingClientRect(); act('tap', { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height }); });
  const text = element('input'); text.placeholder = 'Type text on the device'; text.maxLength = 100;
  const send = element('button', 'Send text', 'secondary'); send.addEventListener('click', () => act('text', { text: text.value }));
  const apps = element('select'); apps.setAttribute('aria-label', 'Launchable app');
  const loadApps = element('button', 'Load apps', 'secondary'); const launch = element('button', 'Launch', 'secondary');
  loadApps.addEventListener('click', async () => {
    apps.replaceChildren();
    const r = await act('list_apps');
    if (!r) return;
    const packages = Array.isArray(r.result?.apps) ? r.result.apps.filter(a => typeof a === 'string' && /^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/.test(a)) : [];
    apps.replaceChildren(...packages.map(a => { const o = element('option', a); o.value = a; return o; }));
    if (!packages.length) out.textContent = 'No launchable apps returned. Refresh the list before launching.';
  });
  launch.addEventListener('click', () => {
    if (!apps.value) { out.textContent = 'Load and select a launchable app first.'; return; }
    act('launch_app', { package: apps.value });
  });
  const vol = element('input'); vol.type = 'number'; vol.min = 0; vol.max = 100; vol.step = 1; vol.placeholder = 'volume'; vol.setAttribute('aria-label', 'Media volume');
  const setVol = element('button', 'Set volume (exact undo)', 'secondary'); const undoVol = element('button', 'Undo volume', 'secondary');
  setVol.addEventListener('click', () => {
    const raw = vol.value.trim(); const value = Number(raw);
    if (!raw || !Number.isInteger(value) || value < 0 || value > 100) {
      out.textContent = 'Enter a whole-number volume from 0 to 100. The device may enforce a narrower range.';
      return;
    }
    act('set', { setting: 'media_volume', value });
  });
  undoVol.addEventListener('click', () => act('restore', { setting: 'media_volume' }));
  box.append(element('h3', 'Remote control'), row, keys, pad, text, send, element('br'), loadApps, apps, launch, element('br'), vol, setVol, undoVol, out);
  return box;
}
