import test from 'node:test';
import assert from 'node:assert/strict';

import * as core from '../../xr/webxr-openbridge/src/core.mjs';
import {
  SPATIAL_ROLES,
  DEMO_ACTS,
  HEADSET_PROFILES,
  detectHeadsetProfile,
  UNAVAILABLE,
  NEVER_BIND,
  MIN_INTERVAL_S,
  SLIDER_BURST,
  MAX_IDEMPOTENCY_KEY_LEN,
  MAX_CONTROLS_PER_PAGE,
  CapabilityGuards,
  AnchorResolver,
  VolumeDialController,
  GazeDetector,
  DynamicControlBuilder,
} from '../../xr/webxr-openbridge/src/core.mjs';
import {
  MAX_CROWPANEL_TILES,
  OpenBridgeSpatialClient,
  toWebSocketUrl,
  isTlsContext,
  classifyNetworkError,
  classifyCrowPanelGroup,
  enforceCrowPanelTiles,
  isSimulatedSnapshot,
} from '../../xr/webxr-openbridge/src/openbridge-client.mjs';

function targetAtDeg(id, deg) {
  const rad = (deg * Math.PI) / 180;
  return { id, position: [Math.sin(rad), 0, -Math.cos(rad)] };
}

test('core exports & frozen constants cover 100% of module surface', () => {
  const expectedExports = [
    'AnchorResolver',
    'CapabilityGuards',
    'DEMO_ACTS',
    'DynamicControlBuilder',
    'GazeDetector',
    'HEADSET_PROFILES',
    'MAX_CONTROLS_PER_PAGE',
    'MAX_IDEMPOTENCY_KEY_LEN',
    'MIN_INTERVAL_S',
    'NEVER_BIND',
    'SLIDER_BURST',
    'SPATIAL_ROLES',
    'UNAVAILABLE',
    'VolumeDialController',
    'detectHeadsetProfile',
  ];
  assert.deepEqual(Object.keys(core).sort(), expectedExports);

  assert.deepEqual(SPATIAL_ROLES, ['VIEWER', 'DEMO_OPERATOR', 'OWNER']);
  assert.equal(Object.isFrozen(SPATIAL_ROLES), true);

  assert.deepEqual(DEMO_ACTS, [
    'ACT_1_SPATIAL_WAKE',
    'ACT_2_GAZE_MULTI_PC',
    'ACT_3_HAND_TANGIBLE',
    'ACT_4_DIGITAL_TWIN_CROWPANEL',
    'ACT_5_HONEST_REFUSAL',
  ]);
  assert.equal(Object.isFrozen(DEMO_ACTS), true);

  assert.deepEqual(UNAVAILABLE, ['BLOCKED', 'UNSUPPORTED', 'NOT_SUPPORTED']);
  assert.equal(Object.isFrozen(UNAVAILABLE), true);
  assert.deepEqual(NEVER_BIND, ['pc_run', 'ui_generate']);
  assert.equal(Object.isFrozen(NEVER_BIND), true);

  assert.equal(MIN_INTERVAL_S, 0.5);
  assert.equal(SLIDER_BURST, 8);
  assert.equal(MAX_IDEMPOTENCY_KEY_LEN, 96);
  assert.equal(MAX_CONTROLS_PER_PAGE, 12);
});

test('CapabilityGuards.isUnavailable detects BLOCKED, UNSUPPORTED, NOT_SUPPORTED and negative flags', () => {
  assert.equal(CapabilityGuards.UNAVAILABLE, UNAVAILABLE);

  for (const status of ['BLOCKED', 'UNSUPPORTED', 'NOT_SUPPORTED', ' blocked ', 'not_supported']) {
    assert.equal(CapabilityGuards.isUnavailable(status), true);
    assert.equal(CapabilityGuards.isUnavailable({ status }), true);
    assert.equal(CapabilityGuards.isUnavailable({ state: status }), true);
    assert.equal(CapabilityGuards.isUnavailable({ availability: status }), true);
  }

  assert.equal(CapabilityGuards.isUnavailable({ blocked: true }), true);
  assert.equal(CapabilityGuards.isUnavailable({ supported: false }), true);
  assert.equal(CapabilityGuards.isUnavailable({ available: false }), true);

  assert.equal(CapabilityGuards.isUnavailable('AVAILABLE'), false);
  assert.equal(CapabilityGuards.isUnavailable('UNKNOWN'), false);
  assert.equal(CapabilityGuards.isUnavailable(null), false);
  assert.equal(CapabilityGuards.isUnavailable({ status: 'READY', available: true }), false);
});

test('CapabilityGuards.canControl enforces Never Infer Upward, roles, frozen state and NEVER_BIND', () => {
  // Never Infer Upward: absent / unknown / non-controllable statuses always fail
  assert.equal(CapabilityGuards.canControl(null), false);
  assert.equal(CapabilityGuards.canControl({}), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle' }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'UNKNOWN', available: true }), false);

  for (const status of ['BLOCKED', 'UNSUPPORTED', 'NOT_SUPPORTED', 'READ_ONLY', 'OFFLINE', 'DENIED', 'UNVERIFIED']) {
    assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status }, { role: 'OWNER' }), false);
  }

  // Negative capability flags override positive status
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'AVAILABLE', read_only: true }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'AVAILABLE', writable: false }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'AVAILABLE', controllable: false }), false);

  // Positive proof works for OWNER
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'AVAILABLE' }, { role: 'OWNER' }), true);
  assert.equal(CapabilityGuards.canControl({ primitive: 'pc_open_url', available: true }, { role: 'OWNER' }), true);

  // Frozen & VIEWER strictly deny control
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'AVAILABLE' }, { role: 'OWNER', frozen: true }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'light_toggle', status: 'AVAILABLE' }, { role: 'VIEWER' }), false);

  // NEVER_BIND denied even for OWNER
  assert.equal(CapabilityGuards.canControl({ primitive: 'pc_run', status: 'AVAILABLE' }, { role: 'OWNER' }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'ui_generate', status: 'AVAILABLE' }, { role: 'OWNER' }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'host.pc_run_cmd', status: 'AVAILABLE' }, { role: 'OWNER' }), false);

  // DEMO_OPERATOR allowlist and blocked tokens
  assert.equal(CapabilityGuards.canControl({ primitive: 'media_set', status: 'READY' }, { role: 'DEMO_OPERATOR' }), true);
  assert.equal(CapabilityGuards.canControl({ primitive: 'esphome.relay_1', status: 'ENABLED' }, { role: 'DEMO_OPERATOR' }), true);
  assert.equal(CapabilityGuards.canControl({ primitive: 'crowpanel_page', status: 'OK' }, { role: 'DEMO_OPERATOR' }), true);
  assert.equal(CapabilityGuards.canControl({ primitive: 'esphome_restart', status: 'AVAILABLE' }, { role: 'DEMO_OPERATOR' }), false);
  assert.equal(CapabilityGuards.canControl({ primitive: 'pc_open_url', status: 'AVAILABLE' }, { role: 'DEMO_OPERATOR' }), false);
  assert.equal(CapabilityGuards.canControl({ status: 'AVAILABLE' }, { role: 'DEMO_OPERATOR' }), false);
});

test('CapabilityGuards.canUndo and explainRefusal require explicit undo proof and give honest reasons', () => {
  // Never Infer Upward: AVAILABLE alone does not prove undoability
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE' }), false);
  assert.equal(CapabilityGuards.canUndo(null), false);

  // Explicit positive undo proofs
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE', undo: true }), true);
  assert.equal(CapabilityGuards.canUndo({ status: 'READY', can_undo: true }), true);
  assert.equal(CapabilityGuards.canUndo({ status: 'OK', undo_primitive: 'media_undo' }), true);
  assert.equal(CapabilityGuards.canUndo({ available: true, undo_status: 'SUPPORTED' }), true);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE' }, { role: 'DEMO_OPERATOR', reversible: true }), true);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE' }, { role: 'OWNER', undo_token: 'undo-42' }), true);

  // Blocks on unavailable, irreversible, VIEWER, frozen, or bad undo_status
  assert.equal(CapabilityGuards.canUndo({ status: 'BLOCKED', undo: true }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'UNSUPPORTED', undo: true }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'NOT_SUPPORTED', undo: true }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE', undo: true, irreversible: true }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE', undo: true }, { irreversible: true }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE', undo: true, undo_status: 'UNSUPPORTED' }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE', undo: true }, { role: 'VIEWER' }), false);
  assert.equal(CapabilityGuards.canUndo({ status: 'AVAILABLE', undo: true }, { role: 'OWNER', frozen: true }), false);

  // Refusal explanations
  assert.match(CapabilityGuards.explainRefusal({}, { frozen: true }), /lecture seule figée/i);
  assert.match(CapabilityGuards.explainRefusal({}, { role: 'VIEWER' }), /VIEWER/);
  assert.match(CapabilityGuards.explainRefusal({ primitive: 'pc_run' }, { role: 'OWNER' }), /NEVER_BIND/);
  assert.match(CapabilityGuards.explainRefusal(null, { role: 'OWNER' }), /Capacité absente/);
  assert.match(CapabilityGuards.explainRefusal({ status: 'NOT_SUPPORTED' }, { role: 'OWNER' }), /NOT_SUPPORTED/);
  assert.match(CapabilityGuards.explainRefusal({ primitive: 'pc_open_url', status: 'AVAILABLE' }, { role: 'DEMO_OPERATOR' }), /DEMO_OPERATOR/);
  assert.match(CapabilityGuards.explainRefusal({ status: 'UNKNOWN' }, { role: 'OWNER' }), /UNKNOWN/);
});

test('AnchorResolver resolves exact device_key and fallback label + identifier_kinds on key rotation', () => {
  const snapshot = {
    devices: [
      {
        key: 'dev-pc-1',
        label: 'Workstation',
        category: 'pc',
        identifier_kinds: ['mdns', 'mac'],
        last_seen: 1700000000,
      },
      {
        key: 'dev-lamp-new',
        label: 'Desk Lamp',
        category: 'light',
        identifier_kinds: ['esphome_id', 'mac'],
        last_seen: 1700000010,
      },
    ],
  };

  // Exact device_key match
  const exact = AnchorResolver.resolveAnchor(
    { anchor_id: 'a1', device_key: 'dev-pc-1', label: 'Old Label', identifier_kinds: [] },
    snapshot
  );
  assert.equal(exact.resolved, true);
  assert.equal(exact.resolution_status, 'exact');
  assert.equal(exact.resolved_device_key, 'dev-pc-1');
  assert.equal(exact.rotated, false);
  assert.equal(exact.has_conflict, false);
  assert.deepEqual(exact.device.identifier_kinds, ['mac', 'mdns']);

  // Fallback label + intersecting identifier_kinds after key rotation
  const rotated = AnchorResolver.resolveAnchor(
    { anchor_id: 'a2', device_key: 'dev-lamp-old', label: 'Desk Lamp', identifier_kinds: ['mac'] },
    snapshot
  );
  assert.equal(rotated.resolved, true);
  assert.equal(rotated.resolution_status, 'fallback_label_kind');
  assert.equal(rotated.resolved_device_key, 'dev-lamp-new');
  assert.equal(rotated.rotated, true);
  assert.equal(rotated.has_conflict, false);

  // Disjoint identifier_kinds or missing label stays unresolved
  const disjoint = AnchorResolver.resolveAnchor(
    { anchor_id: 'a3', device_key: 'dev-lamp-old', label: 'Desk Lamp', identifier_kinds: ['ble_uuid'] },
    snapshot
  );
  assert.equal(disjoint.resolved, false);
  assert.equal(disjoint.resolution_status, 'unresolved');
  assert.equal(disjoint.resolved_device_key, null);
});

test('AnchorResolver strictly guards possibly_same_as, possible_duplicates, ambiguity and ownership conflicts', () => {
  const snapshotWithConflicts = {
    devices: [
      { key: 'dev-a', label: 'CrowPanel', identifier_kinds: ['mac'], possibly_same_as: ['dev-b'] },
      { key: 'dev-b', label: 'CrowPanel Alt', identifier_kinds: ['mac'] },
      { key: 'dev-c', label: 'Speaker', identifier_kinds: ['mdns'] },
      { key: 'dev-d', label: 'Speaker Dup', identifier_kinds: ['mdns'] },
      { key: 'dev-amb-1', label: 'Twin Light', identifier_kinds: ['esphome'] },
      { key: 'dev-amb-2', label: 'Twin Light', identifier_kinds: ['esphome'] },
      { key: 'dev-owned', label: 'Main PC', identifier_kinds: ['mac'] },
    ],
    possible_duplicates: [['dev-c', 'dev-d']],
  };

  // extractConflictMap builds symmetric edges from possibly_same_as & possible_duplicates
  const conflictMap = AnchorResolver.extractConflictMap(snapshotWithConflicts);
  assert.deepEqual([...conflictMap.get('dev-a')], ['dev-b']);
  assert.deepEqual([...conflictMap.get('dev-b')], ['dev-a']);
  assert.deepEqual([...conflictMap.get('dev-c')], ['dev-d']);
  assert.deepEqual([...conflictMap.get('dev-d')], ['dev-c']);

  const rows = AnchorResolver.resolveAnchors(
    [
      // Exact match on device with possibly_same_as keeps exact binding while flagging conflict
      { anchor_id: 'exact-conflict', device_key: 'dev-a', label: 'CrowPanel', identifier_kinds: ['mac'] },
      // Rotated anchor targeting possibly_same_as candidate MUST NOT rebind
      { anchor_id: 'rot-same-as', device_key: 'dev-a-old', label: 'CrowPanel', identifier_kinds: ['mac'] },
      // Rotated anchor targeting possible_duplicates candidate MUST NOT rebind
      { anchor_id: 'rot-dup', device_key: 'dev-c-old', label: 'Speaker', identifier_kinds: ['mdns'] },
      // Ambiguous label + identifier_kinds MUST NOT rebind
      { anchor_id: 'rot-amb', device_key: 'dev-amb-old', label: 'Twin Light', identifier_kinds: ['esphome'] },
      // Exact owner + rotated challenger competing for dev-owned
      { anchor_id: 'owner-exact', device_key: 'dev-owned', label: 'Main PC', identifier_kinds: ['mac'] },
      { anchor_id: 'challenger-rot', device_key: 'dev-owned-old', label: 'Main PC', identifier_kinds: ['mac'] },
    ],
    snapshotWithConflicts
  );

  const byId = Object.fromEntries(rows.map((r) => [r.anchor_id, r]));

  assert.equal(byId['exact-conflict'].resolved, true);
  assert.equal(byId['exact-conflict'].resolution_status, 'exact');
  assert.equal(byId['exact-conflict'].has_conflict, true);
  assert.deepEqual(byId['exact-conflict'].conflict_keys, ['dev-b']);

  assert.equal(byId['rot-same-as'].resolved, false);
  assert.equal(byId['rot-same-as'].resolution_status, 'conflict');
  assert.deepEqual(byId['rot-same-as'].conflict_keys, ['dev-a', 'dev-b']);

  assert.equal(byId['rot-dup'].resolved, false);
  assert.equal(byId['rot-dup'].resolution_status, 'conflict');
  assert.deepEqual(byId['rot-dup'].conflict_keys, ['dev-c', 'dev-d']);

  assert.equal(byId['rot-amb'].resolved, false);
  assert.equal(byId['rot-amb'].resolution_status, 'ambiguous');
  assert.deepEqual(byId['rot-amb'].conflict_keys, ['dev-amb-1', 'dev-amb-2']);

  assert.equal(byId['owner-exact'].resolved, true);
  assert.equal(byId['challenger-rot'].resolved, false);
  assert.equal(byId['challenger-rot'].resolution_status, 'conflict');
  assert.deepEqual(byId['challenger-rot'].conflict_keys, ['dev-owned']);

  // Two rotated anchors competing for the same unclaimed device: only first claims it
  const sharedClaimSnapshot = {
    devices: [{ key: 'dev-solo', label: 'Solo', identifier_kinds: ['mac'] }],
  };
  const sharedRows = AnchorResolver.resolveAnchors(
    [
      { anchor_id: 'first', device_key: 'old-1', label: 'Solo', identifier_kinds: ['mac'] },
      { anchor_id: 'second', device_key: 'old-2', label: 'Solo', identifier_kinds: ['mac'] },
    ],
    sharedClaimSnapshot
  );
  assert.equal(sharedRows[0].resolved, true);
  assert.equal(sharedRows[0].resolution_status, 'fallback_label_kind');
  assert.equal(sharedRows[1].resolved, false);
  assert.equal(sharedRows[1].resolution_status, 'conflict');
});

test('VolumeDialController quantizes to 5%, commits on release, respects syncExternalVolume and wrist delta', () => {
  assert.equal(VolumeDialController.STEP_PERCENT, 5);
  assert.equal(VolumeDialController.MIN_INTERVAL_S, 0.5);
  assert.equal(VolumeDialController.SLIDER_BURST, 8);
  assert.equal(VolumeDialController.MAX_IDEMPOTENCY_KEY_LEN, 96);

  let nowS = 1000;
  const dispatched = [];
  const dial = new VolumeDialController({
    initialVolume: 48, // snaps to 50
    deviceKey: 'pc:studio/main',
    clock: () => nowS,
    onDispatch: (cmd) => dispatched.push(cmd),
  });

  assert.equal(dial.committedVolume, 50);
  assert.equal(dial.snap(42), 40);
  assert.equal(dial.snap(43), 45);
  assert.equal(dial.snap(-25), 0);
  assert.equal(dial.snap(140), 100);
  assert.equal(dial.snap(Number.NaN), 50);

  // Drag previews without dispatching until release
  assert.equal(dial.beginDrag(), 50);
  const step1 = dial.setDragValue(63);
  assert.deepEqual(step1, { volume: 65, dirty: true, dispatched: false });
  assert.equal(dispatched.length, 0);
  assert.equal(dial.committedVolume, 50);

  // Wrist delta relative to drag start (50 + 25 = 75)
  const wrist = dial.applyWristDelta(Math.PI / 4);
  assert.deepEqual(wrist, { volume: 75, dirty: true, dispatched: false });

  // External sync is ignored during active drag
  assert.equal(dial.syncExternalVolume(20), 75);
  assert.equal(dial.committedVolume, 50);

  // Commit happens on release
  const rel = dial.release();
  assert.equal(dial.dragging, false);
  assert.equal(rel.dispatched, true);
  assert.equal(rel.volume, 75);
  assert.equal(dial.committedVolume, 75);
  assert.equal(dispatched.length, 1);
  assert.equal(rel.command.primitive, 'media_set');
  assert.deepEqual(rel.command.args, { setting: 'volume', volume: 75 });
  assert.equal(rel.command.slider, true);
  assert.equal(rel.command.consent, true);

  // Unchanged release does not dispatch
  const noop = dial.release();
  assert.equal(noop.dispatched, false);
  assert.equal(noop.unchanged, true);
  assert.equal(noop.command, null);

  // External sync applies when idle
  assert.equal(dial.syncExternalVolume(32), 30);
  assert.equal(dial.committedVolume, 30);
  assert.equal(dial.previewVolume, 30);
});

test('VolumeDialController enforces SLIDER_BURST = 8, MIN_INTERVAL_S = 0.5, resetBurst and idempotency_key <= 96', () => {
  let nowS = 500;
  const longKey = `device/${'x'.repeat(180)}?unsafe=true`;
  const dial = new VolumeDialController({
    initialVolume: 0,
    deviceKey: longKey,
    clock: () => nowS,
  });

  const keys = new Set();
  // Burst of 8 commits at the exact same timestamp succeeds
  for (let i = 1; i <= SLIDER_BURST; i += 1) {
    const res = dial.commit(i * 5);
    assert.equal(res.dispatched, true, `burst commit #${i} should succeed`);
    assert.equal(res.throttled, false);
    assert.ok(res.command.idempotency_key.length > 0);
    assert.ok(res.command.idempotency_key.length <= MAX_IDEMPOTENCY_KEY_LEN);
    assert.match(res.command.idempotency_key, /^[A-Za-z0-9_.:-]+$/);
    keys.add(res.command.idempotency_key);
  }
  assert.equal(keys.size, SLIDER_BURST);

  // 9th immediate commit is throttled with retryAfterS = 0.5
  const blocked = dial.commit(45);
  assert.equal(blocked.dispatched, false);
  assert.equal(blocked.throttled, true);
  assert.equal(blocked.retryAfterS, 0.5);
  assert.equal(blocked.command, null);

  // Half interval still throttled with retryAfterS = 0.25
  nowS += 0.25;
  const half = dial.commit(45);
  assert.equal(half.dispatched, false);
  assert.equal(half.throttled, true);
  assert.equal(half.retryAfterS, 0.25);

  // Full MIN_INTERVAL_S (0.5s total) refills 1 token
  nowS += 0.25;
  const refilled = dial.commit(45);
  assert.equal(refilled.dispatched, true);
  assert.equal(refilled.throttled, false);
  assert.ok(refilled.command.idempotency_key.length <= MAX_IDEMPOTENCY_KEY_LEN);

  // resetBurst restores immediate burst capacity
  dial.resetBurst();
  const afterReset = dial.commit(50);
  assert.equal(afterReset.dispatched, true);
});

test('GazeDetector implements 10°/14° cone hysteresis, dwell_in, dwell_out, closest-target selection and pin', () => {
  assert.equal(GazeDetector.INNER_CONE_DEG, 10);
  assert.equal(GazeDetector.OUTER_CONE_DEG, 14);
  assert.equal(GazeDetector.DWELL_IN_S, 0.22);
  assert.equal(GazeDetector.DWELL_OUT_S, 0.45);

  const origin = [0, 0, 0];
  const forward = [0, 0, -1];

  // Angle utility edge cases
  assert.ok(Math.abs(GazeDetector.angleBetweenDeg(origin, forward, [0, 0, -2])) < 1e-9);
  assert.ok(Math.abs(GazeDetector.angleBetweenDeg(origin, forward, [1, 0, 0]) - 90) < 1e-9);
  assert.equal(GazeDetector.angleBetweenDeg(origin, [0, 0, 0], [0, 0, -1]), 180);
  assert.equal(GazeDetector.angleBetweenDeg(origin, forward, [0, 0, 0]), 0);

  const gaze = new GazeDetector();

  // Outside 10° inner cone (12°) does not trigger candidate
  let state = gaze.update(origin, forward, [targetAtDeg('pc1', 12)], 0.0);
  assert.equal(state.activeId, null);
  assert.equal(state.candidateId, null);

  // Inside 10° inner cone (6°) starts dwell_in timer (0.22s)
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 6)], 1.0);
  assert.equal(state.activeId, null);
  assert.equal(state.candidateId, 'pc1');
  assert.equal(state.dwellProgress, 0);

  // Halfway through dwell_in
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 6)], 1.11);
  assert.equal(state.activeId, null);
  assert.equal(state.candidateId, 'pc1');
  assert.ok(Math.abs(state.dwellProgress - 0.5) < 1e-6);

  // Reaches dwell_in (0.22s) -> activates
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 6)], 1.22);
  assert.equal(state.activeId, 'pc1');
  assert.equal(state.candidateId, null);
  assert.equal(state.dwellProgress, 1);

  // Hysteresis: moving to 12° (between 10° and 14° outer cone) stays active indefinitely
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 12)], 5.0);
  assert.equal(state.activeId, 'pc1');
  assert.equal(state.exitProgress, 0);

  // Moving outside 14° outer cone (16°) starts dwell_out timer (0.45s)
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 16)], 5.0);
  assert.equal(state.activeId, 'pc1');
  assert.equal(state.exitProgress, 0);

  state = gaze.update(origin, forward, [targetAtDeg('pc1', 16)], 5.225);
  assert.equal(state.activeId, 'pc1');
  assert.ok(Math.abs(state.exitProgress - 0.5) < 1e-6);

  // Returning inside 14° cancels dwell_out
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 13)], 5.3);
  assert.equal(state.activeId, 'pc1');
  assert.equal(state.exitProgress, 0);

  // Leaving outside 14° for full dwell_out (0.45s) deactivates
  gaze.update(origin, forward, [targetAtDeg('pc1', 20)], 6.0);
  state = gaze.update(origin, forward, [targetAtDeg('pc1', 20)], 6.45);
  assert.equal(state.activeId, null);

  // Closest target inside inner cone wins
  state = gaze.update(origin, forward, [targetAtDeg('pc-far', 8), targetAtDeg('pc-near', 2)], 7.0);
  assert.equal(state.candidateId, 'pc-near');

  // Pin locks target regardless of gaze angle; togglePin and reset work deterministically
  assert.equal(gaze.pin('pc2'), 'pc2');
  state = gaze.update(origin, forward, [targetAtDeg('pc2', 90)], 10.0);
  assert.equal(state.activeId, 'pc2');
  assert.equal(state.pinnedId, 'pc2');
  assert.equal(state.pinned, true);

  assert.equal(gaze.togglePin('pc2'), null);
  assert.equal(gaze.pinnedId, null);
  assert.equal(gaze.togglePin('pc3'), 'pc3');
  assert.equal(gaze.pin(''), null);

  gaze.reset();
  assert.equal(gaze.activeId, null);
  assert.equal(gaze.candidateId, null);
  assert.equal(gaze.pinnedId, null);
});

test('DynamicControlBuilder enforces <= 12 controls/page, filters NEVER_BIND and respects CapabilityGuards', () => {
  assert.equal(DynamicControlBuilder.MAX_CONTROLS_PER_PAGE, 12);
  assert.equal(DynamicControlBuilder.NEVER_BIND, NEVER_BIND);
  assert.equal(DynamicControlBuilder.isNeverBind('pc_run'), true);
  assert.equal(DynamicControlBuilder.isNeverBind('ui_generate'), true);
  assert.equal(DynamicControlBuilder.isNeverBind('host.pc_run_cmd'), true);
  assert.equal(DynamicControlBuilder.isNeverBind('panel_ui_generate'), true);
  assert.equal(DynamicControlBuilder.isNeverBind('light_toggle'), false);

  const capabilities = [
    { primitive: 'pc_run', status: 'AVAILABLE' },
    { primitive: 'ui_generate', status: 'AVAILABLE' },
    { primitive: 'agent.pc_run', status: 'AVAILABLE' },
    { primitive: 'xr_ui_generate', status: 'AVAILABLE' },
  ];

  for (let i = 0; i < 26; i += 1) {
    capabilities.push({
      id: `ctrl-${i}`,
      primitive: i === 0 ? 'media_set' : i === 1 ? 'light_desk' : 'crowpanel_scene',
      label: `Control ${i}`,
      device_key: `dev-${i}`,
      status: 'AVAILABLE',
      undo: i === 0,
    });
  }

  // Requesting pageSize > 12 is strictly clamped to 12
  const built = DynamicControlBuilder.build(capabilities, { role: 'DEMO_OPERATOR', pageSize: 50 });
  assert.equal(built.filteredNeverBind, 4);
  assert.equal(built.totalControls, 26);
  assert.equal(built.pageSize, 12);
  assert.equal(built.pageCount, 3);
  assert.equal(built.pages.every((page) => page.length <= MAX_CONTROLS_PER_PAGE), true);
  assert.equal(built.getPage(0).length, 12);
  assert.equal(built.getPage(1).length, 12);
  assert.equal(built.getPage(2).length, 2);
  assert.deepEqual(built.getPage(-3), built.getPage(0));
  assert.deepEqual(built.getPage(99), built.getPage(2));

  // Kind inference & undo propagation
  assert.equal(built.controls[0].kind, 'slider');
  assert.equal(built.controls[0].controllable, true);
  assert.equal(built.controls[0].undoable, true);
  assert.equal(built.controls[0].reason, null);
  assert.equal(built.controls[1].kind, 'toggle');
  assert.equal(built.controls[2].kind, 'button');

  // Object-map input, unavailable filtering, and frozen/VIEWER readonly downgrade
  const mapBuilt = DynamicControlBuilder.build(
    {
      light_main: 'AVAILABLE',
      pc_run: 'AVAILABLE',
      sensor_temp: { status: 'NOT_SUPPORTED', label: 'Temp' },
      custom_btn: { status: 'READY', control_type: 'button' },
    },
    { role: 'OWNER', includeUnavailable: true }
  );
  assert.equal(mapBuilt.filteredNeverBind, 1);
  assert.equal(mapBuilt.totalControls, 3);
  const sensor = mapBuilt.controls.find((c) => c.primitive === 'sensor_temp');
  assert.equal(sensor.controllable, false);
  assert.equal(sensor.kind, 'readonly');
  assert.match(sensor.reason, /NOT_SUPPORTED/);

  // includeUnavailable: false omits non-controllable controls; items/capabilities wrappers supported
  const filteredOnly = DynamicControlBuilder.build(
    {
      items: [
        { primitive: 'light_main', status: 'AVAILABLE' },
        { primitive: 'light_dead', status: 'BLOCKED' },
      ],
    },
    { role: 'DEMO_OPERATOR', includeUnavailable: false }
  );
  assert.equal(filteredOnly.totalControls, 1);
  assert.equal(filteredOnly.controls[0].primitive, 'light_main');

  const emptyBuilt = DynamicControlBuilder.build(
    { capabilities: [{ primitive: 'light_main', status: 'AVAILABLE' }] },
    { role: 'VIEWER', includeUnavailable: false }
  );
  assert.equal(emptyBuilt.totalControls, 0);
  assert.equal(emptyBuilt.pageCount, 0);
  assert.deepEqual(emptyBuilt.getPage(0), []);
});

test('CapabilityGuards supports EsphomeLight + Undo and smart plug controls for DEMO_OPERATOR', () => {
  const lightCap = {
    primitive: 'EsphomeLight',
    status: 'AVAILABLE',
    reversible: true,
    undo: true,
    undo_primitive: 'EsphomeLight',
  };
  assert.equal(CapabilityGuards.canControl(lightCap, { role: 'DEMO_OPERATOR' }), true);
  assert.equal(CapabilityGuards.canUndo(lightCap, { role: 'DEMO_OPERATOR' }), true);
  assert.equal(CapabilityGuards.canControl({ primitive: 'plug_desk', status: 'AVAILABLE' }, { role: 'DEMO_OPERATOR' }), true);
  assert.equal(CapabilityGuards.canControl({ primitive: 'EsphomeLight', status: 'BLOCKED' }, { role: 'DEMO_OPERATOR' }), false);
});

test('toWebSocketUrl & isTlsContext convert http->ws and https->wss reliably', () => {
  assert.equal(toWebSocketUrl('http://192.168.1.10:8788', '/spatial/v1/ws?token=abc'), 'ws://192.168.1.10:8788/spatial/v1/ws?token=abc');
  assert.equal(toWebSocketUrl('https://192.168.1.10:8788/', '/spatial/v1/ws?token=abc'), 'wss://192.168.1.10:8788/spatial/v1/ws?token=abc');
  assert.equal(toWebSocketUrl('wss://quest.local:8788', '/spatial/v1/ws'), 'wss://quest.local:8788/spatial/v1/ws');
  assert.equal(toWebSocketUrl('ws://quest.local:8788', 'spatial/v1/ws'), 'ws://quest.local:8788/spatial/v1/ws');
  assert.equal(
    toWebSocketUrl('', '/spatial/v1/ws', { protocol: 'https:', host: '192.168.1.20:8788', origin: 'https://192.168.1.20:8788' }),
    'wss://192.168.1.20:8788/spatial/v1/ws'
  );
  assert.equal(
    toWebSocketUrl('', '/spatial/v1/ws', { protocol: 'https:', host: '192.168.1.20:8788' }),
    'wss://192.168.1.20:8788/spatial/v1/ws'
  );
  assert.equal(
    toWebSocketUrl('', '/spatial/v1/ws', { protocol: 'http:', host: '192.168.1.20:8788' }),
    'ws://192.168.1.20:8788/spatial/v1/ws'
  );

  assert.equal(isTlsContext('https://192.168.1.10:8788'), true);
  assert.equal(isTlsContext('wss://192.168.1.10:8788'), true);
  assert.equal(isTlsContext('http://192.168.1.10:8788'), false);
  assert.equal(isTlsContext('', { protocol: 'https:' }), true);
  assert.equal(isTlsContext('', { protocol: 'http:' }), false);
});

test('classifyNetworkError guides Quest Browser users on self-signed HTTPS TLS errors', () => {
  const httpsErr = classifyNetworkError(new TypeError('Failed to fetch'), { baseUrl: 'https://192.168.1.42:8788' });
  assert.equal(httpsErr.tlsError, true);
  assert.equal(httpsErr.code, 'tls_certificate_untrusted');
  assert.match(httpsErr.userMessage, /https:\/\/192\.168\.1\.42:8788\/spatial\/v1\/health/);
  assert.match(httpsErr.userMessage, /Quest Browser/i);

  const explicitCertErr = classifyNetworkError(new Error('ERR_CERT_AUTHORITY_INVALID'), { baseUrl: 'http://127.0.0.1:8788' });
  assert.equal(explicitCertErr.tlsError, true);
  assert.equal(explicitCertErr.code, 'tls_certificate_untrusted');

  const plainHttpErr = classifyNetworkError(new TypeError('Failed to fetch'), { baseUrl: 'http://192.168.1.42:8788' });
  assert.equal(plainHttpErr.tlsError, false);
  assert.equal(plainHttpErr.code, 'Failed to fetch');
});

test('enforceCrowPanelTiles enforces MAX_CROWPANEL_TILES = 8 and wm/audio mutual exclusion', () => {
  assert.equal(MAX_CROWPANEL_TILES, 8);
  assert.equal(classifyCrowPanelGroup({ id: 'wm_grid', primitive: 'crowpanel_wm' }), 'wm');
  assert.equal(classifyCrowPanelGroup({ id: 'vol_main', primitive: 'media_set' }), 'audio');
  assert.equal(classifyCrowPanelGroup({ id: 'desk_light', primitive: 'EsphomeLight' }), null);

  const rawTiles = [
    { id: 'wm-1', label: 'WM Split', primitive: 'crowpanel_wm', group: 'wm', on: true },
    { id: 'audio-1', label: 'Audio Mute', primitive: 'media_set', group: 'audio', on: true },
    { id: 'light-1', label: 'Ampoule', primitive: 'EsphomeLight', on: true },
    ...Array.from({ length: 10 }, (_, i) => ({ id: `extra-${i}`, label: `Extra ${i}`, primitive: 'crowpanel_tile' })),
  ];

  const preferWm = enforceCrowPanelTiles(rawTiles, { preferredGroup: 'wm', maxTiles: 20 });
  assert.equal(preferWm.tiles.length, 8);
  assert.equal(preferWm.activeGroup, 'wm');
  assert.equal(preferWm.tiles[0].on, true);
  assert.equal(preferWm.tiles[1].on, false);
  assert.equal(preferWm.tiles[2].on, true);

  const preferAudio = enforceCrowPanelTiles(rawTiles, { preferredGroup: 'audio' });
  assert.equal(preferAudio.activeGroup, 'audio');
  assert.equal(preferAudio.tiles[0].on, false);
  assert.equal(preferAudio.tiles[1].on, true);
  assert.equal(preferAudio.tiles[2].on, true);
});

test('OpenBridgeSpatialClient handles health TLS metadata, deleteAnchor, director/act & director/privacy', async () => {
  const calls = [];
  const mockFetch = async (url, init = {}) => {
    calls.push({ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null });
    if (url.endsWith('/spatial/v1/health')) {
      return {
        ok: true,
        status: 200,
        text: async () => JSON.stringify({ status: 'ok', version: '1.0', tls: true, cert_sha256: 'AA:BB:CC:DD' }),
      };
    }
    if (url.includes('/spatial/v1/anchors/')) {
      return { ok: true, status: 200, text: async () => JSON.stringify({ deleted: true }) };
    }
    if (url.endsWith('/spatial/v1/director/act') || url.endsWith('/spatial/v1/director/privacy')) {
      return { ok: true, status: 200, text: async () => JSON.stringify({ ok: true }) };
    }
    return { ok: false, status: 404, text: async () => JSON.stringify({ error: 'not_found' }) };
  };

  const client = new OpenBridgeSpatialClient({
    baseUrl: 'https://192.168.1.55:8788',
    fetchImpl: mockFetch,
    WebSocketImpl: null,
    EventSourceImpl: null,
  });

  try {
    const health = await client.fetchHealth();
    assert.equal(health.ok, true);
    assert.equal(health.tls, true);
    assert.equal(health.certSha256, 'AA:BB:CC:DD');
    assert.equal(client.tlsEnabled, true);
    assert.equal(client.certSha256, 'AA:BB:CC:DD');

    // Simulate paired live session
    client.token = 'tok-123';
    client.role = 'DEMO_OPERATOR';
    client.frozenReadOnly = false;

    const delRes = await client.deleteAnchor('anchor/desk 1');
    assert.equal(delRes.ok, true);
    assert.equal(calls.at(-1).method, 'DELETE');
    assert.equal(calls.at(-1).url, 'https://192.168.1.55:8788/spatial/v1/anchors/anchor%2Fdesk%201');

    const actRes = await client.setAct('ACT_3_HAND_TANGIBLE');
    assert.equal(actRes.ok, true);
    assert.equal(calls.at(-1).url, 'https://192.168.1.55:8788/spatial/v1/director/act');
    assert.deepEqual(calls.at(-1).body, { act: 'ACT_3_HAND_TANGIBLE' });

    const privRes = await client.setPrivacyMode(true);
    assert.equal(privRes.ok, true);
    assert.equal(calls.at(-1).url, 'https://192.168.1.55:8788/spatial/v1/director/privacy');
    assert.deepEqual(calls.at(-1).body, { privacy_mode: true });

    assert.equal(isSimulatedSnapshot({ multi_pc: { simulated: true } }), true);
  } finally {
    client.destroy();
  }
});

test('HEADSET_PROFILES & detectHeadsetProfile detect Quest 2, Quest 3/3S, Quest 1 and honor manual override', () => {
  assert.equal(Object.isFrozen(HEADSET_PROFILES), true);
  assert.equal(Object.isFrozen(HEADSET_PROFILES.quest3), true);
  assert.equal(Object.isFrozen(HEADSET_PROFILES.quest2), true);
  assert.equal(Object.isFrozen(HEADSET_PROFILES.quest1), true);

  assert.equal(HEADSET_PROFILES.quest3.label, 'Tier 3 — Quest 3 / 3S');
  assert.equal(HEADSET_PROFILES.quest3.passthrough, 'Passthrough Couleur');
  assert.equal(HEADSET_PROFILES.quest3.maxDrawCalls, 130);
  assert.equal(HEADSET_PROFILES.quest3.grayscaleContrast, false);

  assert.equal(HEADSET_PROFILES.quest2.label, 'Tier 2 — Quest 2');
  assert.equal(HEADSET_PROFILES.quest2.shortLabel, 'Tier 2 · Quest 2 NB');
  assert.equal(HEADSET_PROFILES.quest2.passthrough, 'Passthrough NB');
  assert.equal(HEADSET_PROFILES.quest2.maxDrawCalls, 80);
  assert.equal(HEADSET_PROFILES.quest2.grayscaleContrast, true);
  assert.equal(HEADSET_PROFILES.quest2.targetHz, 72);
  assert.equal(HEADSET_PROFILES.quest2.preferredSessionMode, 'immersive-ar');
  assert.equal(HEADSET_PROFILES.quest2.fallbackSessionMode, 'immersive-vr');

  assert.equal(HEADSET_PROFILES.quest1.label, 'Tier 1 — Quest 1');
  assert.equal(HEADSET_PROFILES.quest1.passthrough, 'Proxy / VR fallback');
  assert.equal(HEADSET_PROFILES.quest1.maxDrawCalls, 60);
  assert.equal(HEADSET_PROFILES.quest1.grayscaleContrast, false);
  assert.equal(HEADSET_PROFILES.quest1.targetHz, 72);

  const uaQuest2 = 'Mozilla/5.0 (X11; Linux x86_64; Quest 2) AppleWebKit/537.36 OculusBrowser/33.0 Chrome/124.0 VR Safari/537.36';
  const uaQuest3 = 'Mozilla/5.0 (X11; Linux x86_64; Quest 3) AppleWebKit/537.36 OculusBrowser/34.0 Chrome/126.0 VR Safari/537.36';
  const uaQuest3S = 'Mozilla/5.0 (X11; Linux x86_64; Quest 3S) AppleWebKit/537.36 OculusBrowser/35.0 Chrome/128.0 VR Safari/537.36';
  const uaQuest1 = 'Mozilla/5.0 (X11; Linux x86_64; Quest) AppleWebKit/537.36 OculusBrowser/23.0 Chrome/104.0 VR Safari/537.36';
  const uaDesktop = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36';

  assert.equal(detectHeadsetProfile(uaQuest2), HEADSET_PROFILES.quest2);
  assert.equal(detectHeadsetProfile(uaQuest3), HEADSET_PROFILES.quest3);
  assert.equal(detectHeadsetProfile(uaQuest3S), HEADSET_PROFILES.quest3);
  assert.equal(detectHeadsetProfile(uaQuest1), HEADSET_PROFILES.quest1);
  assert.equal(detectHeadsetProfile(uaDesktop), HEADSET_PROFILES.quest3);

  // Manual override takes priority over User-Agent
  const forcedQ2 = detectHeadsetProfile(uaQuest3, { override: 'quest2' });
  assert.equal(forcedQ2, HEADSET_PROFILES.quest2);
  assert.equal(Object.isFrozen(forcedQ2), true);
  assert.equal(detectHeadsetProfile(uaDesktop, { override: 'quest2' }), HEADSET_PROFILES.quest2);
  assert.equal(detectHeadsetProfile(uaQuest2, { override: 'quest1' }), HEADSET_PROFILES.quest1);

  // 'auto' and invalid overrides fall back cleanly to UA detection
  assert.equal(detectHeadsetProfile(uaQuest2, { override: 'auto' }), HEADSET_PROFILES.quest2);
  assert.equal(detectHeadsetProfile(uaQuest2, { override: 'unknown_headset' }), HEADSET_PROFILES.quest2);
});
