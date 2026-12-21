"""Consent inventory (audit 6 Dec 2026, @SEC-TRUST): every way to change a device goes through owner consent.

Three tripwires, so a new path that skips consent cannot land unnoticed:
1. the primitives that run without consent are an explicit, read-only list;
2. every primitive that needs consent is refused, and its runner never called, without it;
3. the code sites that pass consent=True on the owner's behalf are counted per file; a new
   one fails this test until someone checks that an owner consent precedes it.
"""
import re
import unittest
from pathlib import Path
from unittest import mock

from src.runtime import crowpanel_bridge
from src.runtime.primitives import PRIMITIVES, Executor

ROOT = Path(__file__).resolve().parents[2]

# Read-only or activity-stopping primitives: no device state changes, so no consent.
NO_CONSENT = {'airgradient_one_read', 'bounded_discovery', 'capture_montage', 'device_capabilities',
              'diagnostic_probe', 'diagnostic_report', 'read_facts', 'shelly_ht_g3_read', 'watch_stop'}

# Files that call with consent=True, and how many times. Each site was reviewed: the owner consented upstream
# (an armed link or route, a confirmed preview, a consented skill, an owner-typed CLI command) or the call is
# read-only. Change a count only after reviewing the new site.
CONSENT_SITES = {
    'src/cli.py': 6,                       # owner-typed commands; writes pass require_consent() first
    'src/core/agent.py': 1,                # execute() refuses unless consent is True first
    'src/fabric/hardware_intel.py': 1,     # local micro-benchmark default, no device action
    'src/forge/service.py': 1,             # publish after the owner-approved request
    'src/forge/transplant.py': 1,          # publish of a verified, owner-approved manifest
    'src/glasses/hub.py': 2,               # owner pressed the bound glasses control
    'src/runtime/api_v2.py': 2,            # micro-benchmark; consented route replay
    'src/runtime/auto_probe.py': 1,        # capability_probe: read-only
    'src/runtime/command.py': 1,           # runs the preview the owner confirmed
    'src/runtime/crowpanel_bridge.py': 5,  # owner touched the panel (ALLOWED_CROWPANEL_PRIMITIVES only)
    'src/runtime/dashboards.py': 5,        # owner edits their own dashboard layout
    'src/runtime/device_links.py': 1,      # link armed by the owner with consent
    'src/runtime/device_names.py': 1,      # owner-confirmed preview
    'src/runtime/panel_driver.py': 2,        # owner tap on the physical panel; post-tap read-only read_facts
    'src/runtime/remote_controls.py': 2,   # owner pressed a remote control; capability_probe read-only
    'src/runtime/routing.py': 1,           # route armed by the owner with consent
    'src/runtime/skill_library.py': 1,     # skill run the owner consented to
    'src/runtime/voice_layout.py': 1,      # owner-confirmed layout change
    'src/substrate/kernel.py': 1,          # consented compiled plan
}

# The panel acts with implied consent (a touch on the owner's own panel): keep it to home controls.
CROWPANEL_ALLOWED = {'esphome_light_setting', 'esphome_light_command', 'esphome_light_undo', 'ha_set', 'ha_command',
                     'ha_undo', 'media_set', 'media_command', 'media_undo', 'home_set', 'home_command', 'home_undo',
                     'tv_wake', 'tv_sleep', 'wake_on_lan', 'fan_speed', 'read_facts', 'tuya_command'}


def _value(schema):
    if 'enum' in schema:
        return schema['enum'][0]
    t = schema.get('type')
    if t == 'string':
        return 'a' * max(1, schema.get('minLength', 1))
    if t in ('integer', 'number'):
        return schema.get('minimum', 1)
    if t == 'boolean':
        return True
    if t == 'array':
        return [_value(schema.get('items', {})) for _ in range(schema.get('minItems', 0))]
    if t == 'object':
        return _params(schema)
    return 'a'


def _params(schema):
    props = schema.get('properties', {})
    return {k: _value(props.get(k, {})) for k in schema.get('required', [])}


class ConsentInventoryTests(unittest.TestCase):
    def test_primitives_without_consent_are_the_reviewed_read_only_list(self):
        found = {p.primitive_id for p in PRIMITIVES.values() if not p.requires_consent}
        self.assertEqual(found, NO_CONSENT, 'a primitive changed consent requirement: review it')
        for pid in found:
            self.assertEqual(PRIMITIVES[pid].reversibility, 'NONE', pid)

    def test_runners_match_declared_primitives(self):
        self.assertEqual(set(Executor.RUNNERS), set(PRIMITIVES))

    def test_every_consent_primitive_is_refused_without_consent_and_never_runs(self):
        ex = Executor.__new__(Executor)       # the consent check comes before any context is used
        ex._guard = __import__('threading').Lock()
        ex.receipts, ex._receipt_order, ex._acknowledged = {}, [], set()
        ex._admitted, ex.MAX_RECEIPTS, ex.emit = 0, 1000, lambda *a, **k: None
        ex._persist = lambda: True
        ex._needs_recovery = lambda tx: False
        ex._state_error = None
        called = []
        spies = {pid: (lambda self, *a, _pid=pid, **k: called.append(_pid)) for pid in Executor.RUNNERS}
        with mock.patch.dict(Executor.RUNNERS, spies):
            for p in PRIMITIVES.values():
                if not p.requires_consent:
                    continue
                with self.subTest(primitive=p.primitive_id):
                    r = ex.execute(p.primitive_id, 'dev-key', _params(p.input_schema), consent=False)
                    self.assertEqual(r['state'], 'BLOCKED')
                    self.assertTrue(any(e.startswith('CONSENT_REQUIRED') for e in r['errors']), r['errors'])
                    r = ex.execute(p.primitive_id, 'dev-key', _params(p.input_schema), consent='yes')
                    self.assertTrue(any(e.startswith('CONSENT_REQUIRED') for e in r['errors']), r['errors'])
        self.assertEqual(called, [])

    def test_automatic_consent_sites_are_reviewed(self):
        pattern = re.compile(r'\bconsent\s*=\s*True\b')
        found = {}
        for path in sorted((ROOT / 'src').rglob('*.py')):
            n = len(pattern.findall(path.read_text(encoding='utf-8')))
            if n:
                found[path.relative_to(ROOT).as_posix()] = n
        self.assertEqual(found, CONSENT_SITES,
                         'consent=True call sites changed: check that an owner consent precedes each new one, '
                         'then update CONSENT_SITES')

    def test_crowpanel_implied_consent_stays_on_home_controls(self):
        self.assertEqual(set(crowpanel_bridge.ALLOWED_CROWPANEL_PRIMITIVES), CROWPANEL_ALLOWED)
        for pid in ('pc_job', 'pc_place_file', 'pc_wallpaper', 'file_push', 'file_pull', 'screen_capture'):
            self.assertNotIn(pid, crowpanel_bridge.ALLOWED_CROWPANEL_PRIMITIVES)


if __name__ == '__main__':
    unittest.main()
