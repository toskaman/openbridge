"""§6 explorer API: explore/layouts/render/followup over a fake live graph."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from src.fabric.registry import Registry
from src.runtime import api_v2


def snap(grants=('read', 'control')):
    return {'devices': [{'key': 'dev-tv', 'category': 'tv', 'label': 'TV',
                         'capabilities': [{'name': 'inspect', 'status': 'REAL_HARDWARE_VERIFIED',
                                           'level': 'read'}]}],
            'links': [{'child': 'dev-tv', 'grants': list(grants), 'transport': 'WIFI', 'source': 'adb'}]}


def srv(snapshot, probes=None, tmp='.'):
    reg = Registry()
    for d in (snapshot or {}).get('devices', []):
        reg.devices[d['key']] = {'key': d['key'], 'category': d['category'], 'label': d['label']}
    return SimpleNamespace(fabric_snapshot=snapshot, fabric_registry=reg,
                           runtime_executor=SimpleNamespace(probes=dict(probes or {})),
                           session_journal=SimpleNamespace(path=str(Path(tmp) / 'sess.sqlite')))


PROBE = {'category': 'tv', 'actions': {'key': ['mute'], 'set:screen_brightness': True,
        'audio_state': True, 'screen_state': True, 'list_apps': True, 'text': True,
        'tap': True, 'swipe': True, 'long_press': True, 'launch_app': True,
        'open_url': True}, 'ranges': {}}


class Explore(unittest.TestCase):
    def test_lists_statuses_unprobed(self):
        code, body = api_v2.get(srv(snap()), '/api/v2/capabilities/explore', '')
        self.assertEqual(code, 200)
        caps = body['devices'][0]['capabilities']
        by_action = {}
        for c in caps:
            by_action.setdefault((c['primitive_id'], c['action']), c['status'])
        self.assertEqual(by_action[('device_capabilities', 'probe')], 'READY')
        self.assertEqual(by_action[('device_action', 'key')], 'DISCOVERABLE')
        self.assertTrue(any(c['args'].get('key') == 'channel_up' for c in caps))

    def test_filters_device(self):
        code, body = api_v2.get(srv(snap()), '/api/v2/capabilities/explore', 'device=dev-tv')
        self.assertEqual((code, len(body['devices'])), (200, 1))
        code, body = api_v2.get(srv(snap()), '/api/v2/capabilities/explore', 'device=nope')
        self.assertEqual((code, body['devices']), (200, []))

    def test_probed_key_ready(self):
        code, body = api_v2.get(srv(snap(), {'dev-tv': PROBE}), '/api/v2/capabilities/explore', '')
        mute = next(c for c in body['devices'][0]['capabilities'] if c['args'].get('key') == 'mute')
        self.assertEqual(mute['status'], 'READY')
        self.assertTrue(mute['effect'])
        probe = next(c for c in body['devices'][0]['capabilities']
                     if c['primitive_id'] == 'device_capabilities')
        self.assertFalse(probe['effect'])

    def test_no_graph_409(self):
        code, body = api_v2.get(srv(None), '/api/v2/capabilities/explore', '')
        self.assertEqual(code, 409)


class Layouts(unittest.TestCase):
    def test_save_list_render(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(snap(), {'dev-tv': PROBE}, d)
            code, saved = api_v2.post(s, '/api/v2/capabilities/layouts', {'draft': True, 'name': 'TV'})
            self.assertEqual(code, 200)
            self.assertTrue(saved['layout_id'].startswith('lay-'))
            self.assertEqual(saved['version'], 1)
            code, listed = api_v2.get(s, '/api/v2/capabilities/layouts', '')
            self.assertEqual([l['layout_id'] for l in listed['layouts']], [saved['layout_id']])
            code, rendered = api_v2.get(s, '/api/v2/capabilities/render', 'layout=' + saved['layout_id'])
            self.assertEqual(code, 200)
            mute = next(w for w in rendered['widgets'] if w.get('args', {}).get('key') == 'mute')
            self.assertEqual((mute['status'], mute['enabled']), ('READY', True))

    def test_save_rejects_bad_widgets(self):
        with tempfile.TemporaryDirectory() as d:
            code, body = api_v2.post(srv(snap(), tmp=d), '/api/v2/capabilities/layouts',
                                     {'name': 'x', 'widgets': [{'kind': 'button'}]})
            self.assertEqual(code, 400)

    def test_render_after_revoke_disables(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(snap(), {'dev-tv': PROBE}, d)
            _, saved = api_v2.post(s, '/api/v2/capabilities/layouts', {'draft': True, 'name': 'TV'})
            s.fabric_snapshot['links'][0]['grants'] = ['read']
            _, rendered = api_v2.get(s, '/api/v2/capabilities/render', 'layout=' + saved['layout_id'])
            mute = next(w for w in rendered['widgets'] if w.get('args', {}).get('key') == 'mute')
            self.assertEqual((mute['status'], mute['enabled']), ('REQUIRES_PERMISSION', False))

    def test_unknown_layout_404(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(snap(), tmp=d)
            code, _ = api_v2.get(s, '/api/v2/capabilities/render', 'layout=lay-deadbeef')
            self.assertEqual(code, 404)
            code, _ = api_v2.post(s, '/api/v2/capabilities/followup',
                                  {'layout_id': 'lay-deadbeef', 'op': 'clear', 'expected_version': 1})
            self.assertEqual(code, 404)

    def test_followup_text_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(snap(), {'dev-tv': PROBE}, d)
            _, saved = api_v2.post(s, '/api/v2/capabilities/layouts', {'draft': True, 'name': 'TV'})
            code, out = api_v2.post(s, '/api/v2/capabilities/followup',
                                    {'layout_id': saved['layout_id'],
                                     'text': 'remove everything except support', 'expected_version': 1})
            self.assertEqual(code, 200)
            self.assertEqual(out['version'], 2)
            labels = [w['label'] for w in out['widgets']]
            self.assertIn('Measure support', labels)
            self.assertNotIn('Mute', labels)
            code, _ = api_v2.post(s, '/api/v2/capabilities/followup',
                                  {'layout_id': saved['layout_id'], 'op': 'clear', 'expected_version': 1})
            self.assertEqual(code, 409)


def _close_v2_stores(s):
    eng = getattr(s, 'automation_engine', None)
    if eng is not None:
        eng.close()
    ts = getattr(s, 'timeseries_store', None)
    if ts is not None:
        ts.close()
    td = getattr(s, '_v2_runtime_tempdir', None)
    if td is not None:
        td.cleanup()


class AutomationsApi(unittest.TestCase):
    def test_routes_registered(self):
        for route in ('/api/v2/automations', '/api/v2/blueprints', '/api/v2/history', '/api/v2/energy'):
            self.assertIn(route, api_v2.GET_ROUTES)
        for route in ('/api/v2/automations', '/api/v2/automations/trigger', '/api/v2/history/record'):
            self.assertIn(route, api_v2.POST_ROUTES)

    def test_blueprints_instantiate_trigger_dry_run_and_undo(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            try:
                code, bps = api_v2.get(s, '/api/v2/blueprints', '')
                self.assertEqual(code, 200)
                bp_ids = {b['blueprint_id'] for b in bps['blueprints']}
                self.assertTrue({'motion_light', 'energy_peak_shed', 'away_eco_mode'}.issubset(bp_ids))

                code, created = api_v2.post(s, '/api/v2/automations', {
                    'blueprint_id': 'motion_light',
                    'automation_id': 'hall-motion',
                    'inputs': {'motion_entity': 'sensor.hall', 'light_entity': 'light.hall'},
                })
                self.assertEqual(code, 200)
                self.assertEqual(created['automation']['automation_id'], 'hall-motion')
                self.assertEqual(created['automation']['blueprint_id'], 'motion_light')

                code, dry = api_v2.post(s, '/api/v2/automations/trigger', {
                    'automation_id': 'hall-motion',
                    'dry_run': True,
                })
                self.assertEqual(code, 200)
                self.assertEqual(dry['trace']['status'], 'dry_run')

                code, live = api_v2.post(s, '/api/v2/automations/trigger', {
                    'automation_id': 'hall-motion',
                    'dry_run': False,
                })
                self.assertEqual(code, 200)
                self.assertEqual(live['trace']['status'], 'completed')
                run_id = live['trace']['run_id']

                code, undone = api_v2.post(s, '/api/v2/automations/trigger', {
                    'undo': True,
                    'run_id': run_id,
                })
                self.assertEqual(code, 200)
                self.assertEqual(undone['trace']['status'], 'rolled_back')
                self.assertTrue(len(undone['trace']['rollback_steps']) >= 1)

                code, listed = api_v2.get(s, '/api/v2/automations', 'limit=10')
                self.assertEqual(code, 200)
                self.assertEqual([a['automation_id'] for a in listed['automations']], ['hall-motion'])
                self.assertTrue(any(t['run_id'] == run_id and t['status'] == 'rolled_back' for t in listed['traces']))
            finally:
                _close_v2_stores(s)

    def test_create_toggle_delete_and_lazy_tempdir(self):
        s = srv(None)
        env = {k: v for k, v in os.environ.items() if k != 'OPENBRIDGE_DATA_DIR'}
        try:
            with mock.patch.dict(os.environ, env, clear=True):
                code, created = api_v2.post(s, '/api/v2/automations', {
                    'automation_id': 'evening-light',
                    'name': 'Evening Light',
                    'triggers': [{'type': 'state_change', 'entity_id': 'sensor.sun', 'to_state': 'below'}],
                    'actions': [{'action': 'light.turn_on', 'target': 'light.living'}],
                })
                self.assertEqual(code, 200)
                self.assertTrue(created['automation']['enabled'])
                self.assertTrue(hasattr(s, '_v2_runtime_tempdir'))

                code, disabled = api_v2.post(s, '/api/v2/automations', {
                    'automation_id': 'evening-light',
                    'enabled': False,
                })
                self.assertEqual(code, 200)
                self.assertFalse(disabled['automation']['enabled'])

                code, enabled = api_v2.post(s, '/api/v2/automations', {
                    'automation_id': 'evening-light',
                    'op': 'enable',
                })
                self.assertEqual(code, 200)
                self.assertTrue(enabled['automation']['enabled'])

                code, deleted = api_v2.post(s, '/api/v2/automations', {
                    'automation_id': 'evening-light',
                    'op': 'delete',
                })
                self.assertEqual(code, 200)
                self.assertTrue(deleted['deleted'])

                code, _ = api_v2.post(s, '/api/v2/automations', {'automation_id': 'evening-light', 'op': 'delete'})
                self.assertEqual(code, 404)
                code, _ = api_v2.post(s, '/api/v2/automations/trigger', {'automation_id': 'missing'})
                self.assertEqual(code, 404)
                code, _ = api_v2.post(s, '/api/v2/automations/trigger', {'undo': True, 'run_id': 'run-missing'})
                self.assertEqual(code, 404)
        finally:
            _close_v2_stores(s)


class HistoryAndEnergyApi(unittest.TestCase):
    def test_record_and_query_history(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            try:
                code, r1 = api_v2.post(s, '/api/v2/history/record', {
                    'entity_id': 'sensor.living',
                    'metric': 'temperature',
                    'value': 20.0,
                    'unit': 'C',
                    'ts': 1700000000.0,
                })
                self.assertEqual((code, r1['recorded']), (200, 'metric'))
                code, r2 = api_v2.post(s, '/api/v2/history/record', {
                    'entity_id': 'sensor.living',
                    'metric': 'temperature',
                    'value': 22.5,
                    'unit': 'C',
                    'ts': 1700000600.0,
                })
                self.assertEqual((code, r2['recorded']), (200, 'metric'))

                code, out = api_v2.get(
                    s,
                    '/api/v2/history',
                    'entity_id=sensor.living&metric=temperature&start_ts=1699999000&end_ts=1700003600&bucket=hour',
                )
                self.assertEqual(code, 200)
                self.assertEqual(len(out['series']), 1)
                row = out['series'][0]
                self.assertEqual((row['min'], row['max'], row['count'], row['delta'], row['unit']),
                                 (20.0, 22.5, 2, 2.5, 'C'))

                code, _ = api_v2.get(s, '/api/v2/history', '')
                self.assertEqual(code, 400)
                code, _ = api_v2.get(
                    s, '/api/v2/history',
                    'entity_id=sensor.living&metric=temperature&start_ts=1&end_ts=2&bucket=year',
                )
                self.assertEqual(code, 400)
            finally:
                _close_v2_stores(s)

    def test_record_and_query_energy(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            try:
                for payload in (
                    {'source_id': 'solar.roof', 'kind': 'solar', 'kwh': 10.0, 'tariff_per_kwh': 0.0, 'ts': 1700000000.0},
                    {'source_id': 'grid.main', 'kind': 'grid_import', 'kwh': 4.0, 'tariff_per_kwh': 0.25, 'ts': 1700000100.0},
                    {'source_id': 'grid.main', 'kind': 'grid_export', 'kwh': 3.0, 'tariff_per_kwh': 0.10, 'ts': 1700000200.0},
                ):
                    code, rec = api_v2.post(s, '/api/v2/history/record', payload)
                    self.assertEqual((code, rec['recorded']), (200, 'energy'))

                code, summary = api_v2.get(
                    s, '/api/v2/energy', 'start_ts=1699999000&end_ts=1700003600&bucket=day'
                )
                self.assertEqual(code, 200)
                self.assertEqual(summary['totals_kwh']['solar'], 10.0)
                self.assertEqual(summary['solar_self_consumed_kwh'], 7.0)
                self.assertEqual(summary['self_consumption_pct'], 70.0)
                self.assertEqual(summary['net_grid_kwh'], 1.0)
                self.assertEqual(summary['estimated_net_cost'], 0.7)
                self.assertEqual(len(summary['buckets']), 1)
                self.assertIn('solar.roof', summary['by_source'])

                code, _ = api_v2.post(s, '/api/v2/history/record', {
                    'source_id': 'grid.main', 'kind': 'invalid_kind', 'kwh': 1.0,
                })
                self.assertEqual(code, 400)
            finally:
                _close_v2_stores(s)


class AuditFleetAndRbacApi(unittest.TestCase):
    def test_routes_registered(self):
        for route in ('/api/v2/audit', '/api/v2/fleet'):
            self.assertIn(route, api_v2.GET_ROUTES)
        for route in ('/api/v2/fleet/enroll', '/api/v2/fleet/heartbeat', '/api/v2/fleet/ota'):
            self.assertIn(route, api_v2.POST_ROUTES)

    def test_audit_entries_verify_and_siem_exports(self):
        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            try:
                log = api_v2.audit_log(s)
                log.record('alice', 'admin', 'fleet:enroll', 'node-1', 'allow', {'site': 'paris'})
                log.record('bob', 'viewer', 'ota:deploy', 'node-1', 'deny', {'reason': 'role_permission_denied'})

                code, out = api_v2.get(s, '/api/v2/audit', '')
                self.assertEqual(code, 200)
                self.assertEqual(out['format'], 'json')
                self.assertEqual(len(out['entries']), 2)
                self.assertTrue(out['chain']['valid'])
                self.assertEqual(out['chain']['entries_checked'], 2)

                code, filtered = api_v2.get(s, '/api/v2/audit', 'actor=bob&limit=1')
                self.assertEqual(code, 200)
                self.assertEqual([e['actor'] for e in filtered['entries']], ['bob'])

                code, syslog_out = api_v2.get(s, '/api/v2/audit', 'format=syslog')
                self.assertEqual(code, 200)
                self.assertEqual(syslog_out['format'], 'syslog')
                self.assertEqual(len(syslog_out['messages']), 2)
                self.assertTrue(syslog_out['messages'][0].startswith('<'))
                self.assertIn('audit@32473', syslog_out['messages'][0])
                self.assertTrue(syslog_out['chain']['valid'])

                code, otlp_out = api_v2.get(s, '/api/v2/audit', 'format=otlp')
                self.assertEqual(code, 200)
                self.assertEqual(otlp_out['format'], 'otlp')
                records = otlp_out['resourceLogs'][0]['scopeLogs'][0]['logRecords']
                self.assertEqual(len(records), 2)
                self.assertTrue(otlp_out['chain']['valid'])

                code, _ = api_v2.get(s, '/api/v2/audit', 'format=xml')
                self.assertEqual(code, 400)
            finally:
                _close_v2_stores(s)

    def test_fleet_enroll_heartbeat_and_ota_lifecycle(self):
        import base64
        from src.runtime.fleet import sign_ota_bundle

        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            try:
                code, tok_res = api_v2.post(s, '/api/v2/fleet/enroll', {
                    'site_id': 'site-paris',
                    'allowed_tags': ['edge'],
                })
                self.assertEqual(code, 200)
                raw_token = tok_res['token']

                code, enrolled = api_v2.post(s, '/api/v2/fleet/enroll', {
                    'token': raw_token,
                    'node_id': 'node-1',
                    'hostname': 'edge-paris-01',
                    'version': '1.0.0',
                    'tags': ['edge'],
                })
                self.assertEqual(code, 200)
                self.assertEqual(enrolled['node']['site_id'], 'site-paris')

                # Single-use enrollment token cannot be reused
                code, _ = api_v2.post(s, '/api/v2/fleet/enroll', {
                    'token': raw_token,
                    'node_id': 'node-2',
                    'hostname': 'edge-paris-02',
                    'version': '1.0.0',
                })
                self.assertEqual(code, 400)

                code, hb = api_v2.post(s, '/api/v2/fleet/heartbeat', {
                    'node_id': 'node-1',
                    'health_ok': True,
                    'metrics': {'cpu_pct': 14.2},
                })
                self.assertEqual(code, 200)
                self.assertEqual(hb['node']['health_metrics']['cpu_pct'], 14.2)

                code, _ = api_v2.post(s, '/api/v2/fleet/heartbeat', {'node_id': 'missing-node'})
                self.assertEqual(code, 404)

                code, listed = api_v2.get(s, '/api/v2/fleet', '')
                self.assertEqual(code, 200)
                self.assertEqual([n['node_id'] for n in listed['nodes']], ['node-1'])
                self.assertEqual(listed['health']['status'], 'healthy')
                self.assertEqual(listed['health']['counts']['online'], 1)

                payload = b'firmware-v2-image'
                bundle = sign_ota_bundle(
                    bundle_id='bnd-2',
                    version='2.0.0',
                    payload_bytes=payload,
                    signing_key='hmac-test-secret',
                    algorithm='hmac-sha256',
                )
                request = {
                    'op': 'create',
                    'node_id': 'node-1',
                    'bundle': bundle.to_dict(),
                    'payload_b64': base64.b64encode(payload).decode('ascii'),
                }
                # The caller may not choose the key or weaken the check, whether or not the server has a key
                for server_key in (None, 'hmac-test-secret'):
                    s.ota_verify_key, s.ota_allow_hmac_fallback = server_key, server_key is not None
                    for extra in ({'verify_key': 'hmac-test-secret', 'allow_hmac_fallback': True},
                                  {'verify_key': 'hmac-test-secret'}, {'allow_hmac_fallback': True}):
                        code, refused = api_v2.post(s, '/api/v2/fleet/ota', {**request, **extra})
                        self.assertEqual((code, refused['code']), (400, 'OTA_VERIFICATION_FAILED'))
                s.ota_verify_key, s.ota_allow_hmac_fallback = None, False
                with mock.patch.dict(os.environ, {'OB_OTA_VERIFY_KEY_FILE': ''}):
                    code, refused = api_v2.post(s, '/api/v2/fleet/ota', request)
                self.assertEqual((code, refused['code']), (503, 'OTA_KEY_NOT_CONFIGURED'))
                s.ota_verify_key = 'hmac-test-secret'          # HMAC stays refused unless the server allows it
                code, refused = api_v2.post(s, '/api/v2/fleet/ota', request)
                self.assertEqual((code, refused['code']), (400, 'OTA_VERIFICATION_FAILED'))
                s.ota_allow_hmac_fallback = True
                code, created = api_v2.post(s, '/api/v2/fleet/ota', request)
                self.assertEqual(code, 200)
                dep_id = created['deployment']['deployment_id']
                self.assertEqual(created['deployment']['state'], 'pending')

                code, staged = api_v2.post(s, '/api/v2/fleet/ota', {'op': 'stage', 'deployment_id': dep_id})
                self.assertEqual((code, staged['deployment']['state']), (200, 'staged'))

                code, activated = api_v2.post(s, '/api/v2/fleet/ota', {'op': 'activate', 'deployment_id': dep_id})
                self.assertEqual((code, activated['deployment']['state'], activated['node']['active_version']),
                                 (200, 'active', '2.0.0'))

                code, rolled = api_v2.post(s, '/api/v2/fleet/ota', {
                    'op': 'health',
                    'deployment_id': dep_id,
                    'healthy': False,
                    'reason': 'boot_watchdog_timeout',
                })
                self.assertEqual((code, rolled['deployment']['state'], rolled['node']['active_version']),
                                 (200, 'rolled_back', '1.0.0'))

                code, audit_out = api_v2.get(s, '/api/v2/audit', '')
                self.assertEqual(code, 200)
                self.assertTrue(audit_out['chain']['valid'])
                self.assertGreaterEqual(audit_out['chain']['entries_checked'], 6)
            finally:
                _close_v2_stores(s)

    def test_fleet_ota_uses_the_public_key_file_of_the_server(self):
        import base64
        try:
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric import ed25519
        except ImportError:
            self.skipTest('cryptography is not installed')
        from src.runtime.fleet import sign_ota_bundle

        owner, attacker = ed25519.Ed25519PrivateKey.generate(), ed25519.Ed25519PrivateKey.generate()
        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            pem = os.path.join(d, 'ota.pem')
            with open(pem, 'wb') as f:
                f.write(owner.public_key().public_bytes(serialization.Encoding.PEM,
                                                        serialization.PublicFormat.SubjectPublicKeyInfo))
            bad = os.path.join(d, 'bad.pem')
            with open(bad, 'wb') as f:
                f.write(b'not a key')
            try:
                _, tok = api_v2.post(s, '/api/v2/fleet/enroll', {'site_id': 's1'})
                code, _ = api_v2.post(s, '/api/v2/fleet/enroll', {
                    'token': tok['token'], 'node_id': 'n1', 'hostname': 'n1', 'version': '1.0.0'})
                self.assertEqual(code, 200)
                for signer, path, expected in ((owner, pem, 200), (attacker, pem, 400), (owner, bad, 400),
                                               (owner, os.path.join(d, 'missing.pem'), 503)):
                    bundle = sign_ota_bundle(bundle_id='b', version='2.0.0', payload_bytes=b'fw',
                                             signing_key=signer, algorithm='ed25519')
                    with mock.patch.dict(os.environ, {'OB_OTA_VERIFY_KEY_FILE': path}):
                        code, body = api_v2.post(s, '/api/v2/fleet/ota', {
                            'node_id': 'n1', 'bundle': bundle.to_dict(), 'payload_b64': base64.b64encode(b'fw').decode()})
                    self.assertEqual(code, expected, body)
            finally:
                _close_v2_stores(s)

    def test_rbac_loopback_compat_and_401_403_when_enabled(self):
        import time
        from src.runtime.rbac import OidcJwtVerifier, RbacPolicy, create_hs256_jwt

        with tempfile.TemporaryDirectory() as d:
            s = srv(None, tmp=d)
            s.state_dir = d
            try:
                # Default: RBAC disabled -> loopback mono-owner behavior unchanged
                clean_env = {k: v for k, v in os.environ.items() if k != 'OB_RBAC_ENABLED'}
                with mock.patch.dict(os.environ, clean_env, clear=True):
                    self.assertIsNone(api_v2.check_rbac(s, None, 'fleet:manage'))
                    code, _ = api_v2.get(s, '/api/v2/audit', '')
                    self.assertEqual(code, 200)
                    code, _ = api_v2.get(s, '/api/v2/fleet', '')
                    self.assertEqual(code, 200)

                # Enable via server.rbac_policy.enabled = True
                s.rbac_policy = RbacPolicy(enabled=True)
                s.oidc_verifier = OidcJwtVerifier(hs256_secret='jwt-secret')

                # Missing credentials -> 401
                code, body = api_v2.get(s, '/api/v2/audit', '')
                self.assertEqual((code, body['code']), (401, 'UNAUTHORIZED'))
                code, _ = api_v2.post(s, '/api/v2/fleet/enroll', {'site_id': 's1'})
                self.assertEqual(code, 401)

                # Invalid bearer token -> 401
                code, _ = api_v2.get(s, '/api/v2/fleet', '', headers={'Authorization': 'Bearer ob_tok_invalid'})
                self.assertEqual(code, 401)

                # Viewer API token: allowed on audit/fleet read, 403 on fleet:manage / ota:deploy
                viewer_tok, _ = api_v2.api_token_store(s).issue_token(subject='viewer-1', roles=['viewer'])
                viewer_hdrs = {'Authorization': f'Bearer {viewer_tok}'}

                code, _ = api_v2.get(s, '/api/v2/audit', '', headers=viewer_hdrs)
                self.assertEqual(code, 200)
                code, _ = api_v2.get(s, '/api/v2/fleet', '', headers=viewer_hdrs)
                self.assertEqual(code, 200)

                code, denied = api_v2.post(s, '/api/v2/fleet/enroll', {'site_id': 's1'}, headers=viewer_hdrs)
                self.assertEqual((code, denied['code']), (403, 'FORBIDDEN'))
                code, denied_ota = api_v2.post(s, '/api/v2/fleet/ota', {'op': 'stage', 'deployment_id': 'ota_x'}, headers=viewer_hdrs)
                self.assertEqual((code, denied_ota['code']), (403, 'FORBIDDEN'))

                # Admin JWT: allowed on fleet:manage
                admin_jwt = create_hs256_jwt(
                    {'sub': 'admin-1', 'roles': ['admin'], 'exp': time.time() + 300},
                    'jwt-secret',
                )
                code, tok_out = api_v2.post(
                    s, '/api/v2/fleet/enroll', {'site_id': 's1'},
                    headers={'Authorization': f'Bearer {admin_jwt}'},
                )
                self.assertEqual(code, 200)
                self.assertIn('token', tok_out)

                # Env toggle OB_RBAC_ENABLED=1 enforces 401 on a fresh server
                s2 = srv(None, tmp=d)
                s2.state_dir = d
                with mock.patch.dict(os.environ, {'OB_RBAC_ENABLED': '1'}):
                    code, _ = api_v2.get(s2, '/api/v2/fleet', '')
                    self.assertEqual(code, 401)
            finally:
                _close_v2_stores(s)
