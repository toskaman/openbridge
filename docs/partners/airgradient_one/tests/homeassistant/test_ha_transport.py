"""Audit tests: Home Assistant URL rules, config store, token sources, HTTP transport and read endpoints.

SIMULATED. Every HTTP exchange runs against a loopback ThreadingHTTPServer on 127.0.0.1
(ha_fake.FakeHA) or the repository's static-route helper (tests/partners/httpfake.py).
No Home Assistant instance and no physical device is involved.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ha_fake import FakeHA, TOKEN, default_states  # noqa: E402

from src.adapters import home_assistant as HA  # noqa: E402
from tests.partners import httpfake  # noqa: E402


def ha(url, token=TOKEN, **kw):
    kw.setdefault('windows', {})
    kw.setdefault('poll_s', 0.01)
    kw.setdefault('verify_s', 0.1)
    return HA.HomeAssistant(url, token, **kw)


class UrlRules(unittest.TestCase):
    def test_accepted(self):
        cases = {
            'http://homeassistant.local:8123/': 'http://homeassistant.local:8123',
            'http://192.168.1.10:8123': 'http://192.168.1.10:8123',
            'http://10.0.0.2:8123/': 'http://10.0.0.2:8123',
            'http://127.0.0.1:8123': 'http://127.0.0.1:8123',
            'http://[::1]:8123': 'http://[::1]:8123',
            'http://100.101.102.103:8123': 'http://100.101.102.103:8123',
            'http://homeassistant.tail1234.ts.net:8123': 'http://homeassistant.tail1234.ts.net:8123',
            'https://ha.example.com': 'https://ha.example.com',
            '  http://192.168.1.10:8123  ': 'http://192.168.1.10:8123',
        }
        for raw, want in cases.items():
            with self.subTest(url=raw):
                self.assertEqual(HA.validate_url(raw), want)

    def test_refused(self):
        cases = ['http://ha.example.com', 'http://8.8.8.8', 'http://100.128.0.1:8123',
                 'ftp://192.168.1.10', 'http://user:pw@192.168.1.10:8123',
                 'http://192.168.1.10:8123/?x=1', 'http://192.168.1.10:8123/#frag',
                 'http://', 'http:///x', '',
                 None, 7, 'http://' + 'a' * 200]
        for raw in cases:
            with self.subTest(url=raw), self.assertRaises(HA.HABlocked):
                HA.validate_url(raw)

    def test_bare_lan_hostname_is_refused(self):
        # netguard.local_host(..., bare_names=False): 'homeassistant' is in LOCAL_NAMES, 'hass' is not.
        self.assertEqual(HA.validate_url('http://homeassistant:8123'), 'http://homeassistant:8123')
        with self.assertRaises(HA.HABlocked):
            HA.validate_url('http://hass:8123')

    def test_path_prefix_is_silently_dropped(self):
        # A Home Assistant served under a reverse-proxy path cannot be addressed: any path is discarded
        # without an error, so every later call lands on the wrong URL (AUDIT finding H-02).
        self.assertEqual(HA.validate_url('https://ha.example.com/instance-a'), 'https://ha.example.com')
        self.assertEqual(HA.validate_url('http://192.168.1.10:8123/dashboard'), 'http://192.168.1.10:8123')
        self.assertEqual(HA.validate_url('https://ha.example.com/instance-a/'), 'https://ha.example.com')


class ConfigStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_config_path_follows_localappdata(self):
        with mock.patch.dict(os.environ, {'LOCALAPPDATA': str(self.dir)}):
            self.assertEqual(HA.config_path(), self.dir / 'OpenBridge' / 'home_assistant.json')

    def test_load_returns_none_for_every_broken_shape(self):
        p = self.dir / 'ha.json'
        self.assertIsNone(HA.load_config(p))                       # missing file
        p.write_text('not json', encoding='utf-8')
        self.assertIsNone(HA.load_config(p))                       # ValueError
        p.write_text(json.dumps({'url': 'http://ha.example.com'}), encoding='utf-8')
        self.assertIsNone(HA.load_config(p))                       # HABlocked on the URL
        p.write_text(json.dumps(['not', 'a', 'dict']), encoding='utf-8')
        with self.assertRaises(AttributeError):                    # list has no .get: documents the unguarded path
            HA.load_config(p)

    def test_token_env_is_sanitised_on_load(self):
        p = self.dir / 'ha.json'
        p.write_text(json.dumps({'url': 'http://192.168.1.10:8123', 'token_env': 'bad name!'}), encoding='utf-8')
        self.assertEqual(HA.load_config(p)['token_env'], HA.DEFAULT_TOKEN_ENV)
        p.write_text(json.dumps({'url': 'http://192.168.1.10:8123'}), encoding='utf-8')
        self.assertEqual(HA.load_config(p)['token_env'], HA.DEFAULT_TOKEN_ENV)

    def test_save_roundtrip_and_refusal(self):
        p = self.dir / 'nested' / 'ha.json'
        self.assertEqual(HA.save_config('http://192.168.1.10:8123/', 'MY_HA_TOKEN', path=p),
                         {'url': 'http://192.168.1.10:8123', 'token_env': 'MY_HA_TOKEN'})
        self.assertEqual(HA.load_config(p), {'url': 'http://192.168.1.10:8123', 'token_env': 'MY_HA_TOKEN'})
        self.assertNotIn('MY_TOKEN_VALUE', p.read_text(encoding='utf-8'))
        with self.assertRaises(HA.HABlocked):
            HA.save_config('http://192.168.1.10:8123', 'lower-case', path=p)
        with self.assertRaises(HA.HABlocked):
            HA.save_config('http://ha.example.com', 'OK_ENV', path=p)

    def test_token_resolution_order(self):
        cfg = {'url': 'http://192.168.1.10:8123', 'token_env': 'AUDIT_HA_TOKEN'}
        vault = mock.Mock()
        vault.get.return_value = 'from-vault'
        self.assertEqual(HA.resolve_token(cfg, vault), 'from-vault')

        vault.get.side_effect = RuntimeError('vault locked')
        with mock.patch.dict(os.environ, {'AUDIT_HA_TOKEN': 'from-env'}):
            self.assertEqual(HA.resolve_token(cfg, vault), 'from-env')

        vault.get.side_effect = None
        vault.get.return_value = None
        with mock.patch.dict(os.environ, {'AUDIT_HA_TOKEN': 'from-env'}):
            self.assertEqual(HA.resolve_token(cfg, vault), 'from-env')

        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(HA.resolve_token(cfg, vault))

    def test_default_vault_is_constructed_when_none_is_given(self):
        with mock.patch('src.fabric.credential_vault.Vault') as Vault:
            Vault.return_value.get.return_value = 'vault-token'
            self.assertEqual(HA.resolve_token({'url': 'http://192.168.1.10:8123'}), 'vault-token')
            Vault.assert_called_once_with()

    def test_from_config(self):
        with self.assertRaises(HA.HABlocked):
            HA.HomeAssistant('http://192.168.1.10:8123', None)
        with mock.patch.object(HA, 'load_config', return_value=None), self.assertRaises(HA.HABlocked):
            HA.HomeAssistant.from_config(config=None, vault=mock.Mock(get=lambda n: 't'))
        vault = mock.Mock(get=lambda n: 'token-from-vault')
        with mock.patch.dict(os.environ, {'AUDIT_HA_TOKEN': 'env-token'}):
            bridge = HA.HomeAssistant.from_config(
                {'url': 'http://192.168.1.10:8123', 'token_env': 'AUDIT_HA_TOKEN'}, vault=vault)
        self.assertEqual(bridge.url, 'http://192.168.1.10:8123')
        self.assertEqual(bridge._token, 'token-from-vault')


class TransportErrors(unittest.TestCase):
    """_http error paths against static loopback routes (tests/partners/httpfake.py)."""

    def setUp(self):
        HA._sleep = lambda s: None

    def tearDown(self):
        import time
        HA._sleep = time.sleep

    def serve(self, routes):
        return httpfake.serve(httpfake.json_handler(routes))

    def test_401_and_403_are_both_a_token_refusal(self):
        for code in (401, 403):
            srv = self.serve({('GET', '/api/'): (code, {'message': 'nope'})})
            try:
                with self.assertRaises(HA.HABlocked) as ctx:
                    ha('http://127.0.0.1:%d' % srv.server_address[1]).ping()
                self.assertIn('refused the token', str(ctx.exception))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_404_and_other_codes_are_errors(self):
        for code, want in ((404, 'not found'), (500, 'answered HTTP 500'), (418, 'answered HTTP 418')):
            srv = self.serve({('GET', '/api/'): (code, {'message': 'x'})})
            try:
                with self.assertRaises(HA.HAError) as ctx:
                    ha('http://127.0.0.1:%d' % srv.server_address[1]).ping()
                self.assertIn(want, str(ctx.exception))
            finally:
                srv.shutdown()
                srv.server_close()

    def test_unreachable_port(self):
        srv = self.serve({('GET', '/api/'): (200, {'message': 'x'})})
        url = 'http://127.0.0.1:%d' % srv.server_address[1]
        srv.shutdown()
        srv.server_close()
        with self.assertRaises(HA.HAError) as ctx:
            ha(url).ping()
        self.assertIn('unreachable', str(ctx.exception))

    def test_redirect_is_refused(self):
        srv = self.serve({('GET', '/api/'): (302, {})})
        try:
            with self.assertRaises(HA.HAError):
                ha('http://127.0.0.1:%d' % srv.server_address[1]).ping()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_non_json_and_empty_bodies(self):
        srv = self.serve({('GET', '/api/'): (200, None)})
        try:
            url = 'http://127.0.0.1:%d' % srv.server_address[1]
            with self.assertRaises(HA.HAError) as ctx:
                ha(url).ping()          # null body -> None -> ping refuses it
            self.assertIn('does not look like', str(ctx.exception))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_oversized_response_and_broken_stream(self):
        fake = FakeHA().start()
        try:
            fake.mode = 'huge'
            with self.assertRaises(HA.HAError) as ctx:
                ha(fake.url).ping()
            self.assertIn('too large', str(ctx.exception))
            fake.mode = 'bad-json'
            with self.assertRaises(HA.HAError) as ctx:
                ha(fake.url).ping()
            self.assertIn('not JSON', str(ctx.exception))
            fake.mode = 'truncated'
            with self.assertRaises(HA.HAError) as ctx:          # a short body still fails closed
                ha(fake.url).ping()
            self.assertIn('not JSON', str(ctx.exception))
            fake.mode = 'badstatus'
            with self.assertRaises(HA.HAError) as ctx:
                ha(fake.url).ping()
            self.assertIn('broken response', str(ctx.exception))
            fake.mode = 'empty'
            self.assertIsNone(ha(fake.url)._get('/api/'))
        finally:
            fake.stop()


class ReadEndpoints(unittest.TestCase):
    def setUp(self):
        HA._sleep = lambda s: None
        self.fake = FakeHA().start()

    def tearDown(self):
        import time
        HA._sleep = time.sleep
        self.fake.stop()

    def test_ping_and_config(self):
        bridge = ha(self.fake.url)
        self.assertEqual(bridge.ping(), {'ok': True, 'message': 'API running.'})
        cfg = bridge.config()
        self.assertEqual(cfg['version'], '2026.12.1')
        self.assertIn('mqtt', cfg['components'])
        self.assertNotIn(7, cfg['components'])                       # non-string components dropped
        self.assertFalse(any(len(c) > 64 for c in cfg['components']))

    def test_ping_rejects_a_foreign_api(self):
        srv = httpfake.serve(httpfake.json_handler({('GET', '/api/'): (200, {'hello': 1})}))
        try:
            with self.assertRaises(HA.HAError):
                ha('http://127.0.0.1:%d' % srv.server_address[1]).ping()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_config_rejects_a_non_dict(self):
        srv = httpfake.serve(httpfake.json_handler({('GET', '/api/config'): (200, ['x'])}))
        try:
            with self.assertRaises(HA.HAError):
                ha('http://127.0.0.1:%d' % srv.server_address[1]).config()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_states_filters_domains_and_caps(self):
        self.fake.states['__junk__'] = {'entity_id': 'Bad ID', 'state': 'on'}
        self.fake.states['__junk2__'] = {'entity_id': 'sensor.' + 'x' * 120, 'state': '1'}
        self.fake.states['__junk3__'] = 'not a dict at all'
        ids = [s['entity_id'] for s in ha(self.fake.url).states()]
        self.assertIn('light.ceiling', ids)
        self.assertNotIn('camera.door', ids)                         # private domain
        self.assertNotIn('scene.movie', ids)                         # not in CATEGORY
        self.assertNotIn('script.goodnight', ids)
        self.assertNotIn('input_boolean.guest', ids)
        self.assertNotIn('Bad ID', ids)

    def test_states_caps_at_max_entities(self):
        rows = [{'entity_id': 'switch.s%03d' % i, 'state': 'off', 'attributes': {}} for i in range(HA.MAX_ENTITIES + 25)]
        self.fake.states = {r['entity_id']: r for r in rows}
        got = ha(self.fake.url).states()
        self.assertEqual(len(got), HA.MAX_ENTITIES)                  # 325 candidates silently truncated to 300

    def test_states_rejects_a_non_list(self):
        srv = httpfake.serve(httpfake.json_handler({('GET', '/api/states'): (200, {'entity_id': 'x'})}))
        try:
            with self.assertRaises(HA.HAError):
                ha('http://127.0.0.1:%d' % srv.server_address[1]).states()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_state_validates_the_entity_id_and_the_answer(self):
        bridge = ha(self.fake.url)
        for bad in ('', 'Light.Ceiling', 'light/ceiling', 'light.' + 'x' * 97, 'no-dot', None):
            with self.subTest(bad=bad), self.assertRaises(HA.HABlocked):
                bridge.state(bad)
        self.assertEqual(bridge.state('light.ceiling')['state'], 'on')
        srv = httpfake.serve(httpfake.json_handler({
            ('GET', '/api/states/light.ceiling'): (200, {'entity_id': 'light.other', 'state': 'on'})}))
        try:
            with self.assertRaises(HA.HAError):
                ha('http://127.0.0.1:%d' % srv.server_address[1]).state('light.ceiling')
        finally:
            srv.shutdown()
            srv.server_close()

    def test_device_info(self):
        bridge = ha(self.fake.url)
        self.fake.device_rows = [['light.ceiling', 'AirGradient', 'I-9PSL', '3.7.0'],
                                 ['light.unknown', 'X', 'Y', 'Z'],
                                 ['light.desk', 'AirGradient'], 7, 'junk']
        got = bridge.device_info(['light.ceiling', 'light.desk', 'nope'])
        self.assertEqual(got, {'light.ceiling': {'manufacturer': 'AirGradient', 'model': 'I-9PSL',
                                                 'firmware': '3.7.0'}})
        self.assertEqual(bridge.device_info([]), {})
        self.assertEqual(bridge.device_info(['bad id', '']), {})
        self.fake.mode = '500'                                        # template API refused -> empty, no raise
        self.assertEqual(bridge.device_info(['light.ceiling']), {})

    def test_facts_are_the_exposed_attributes(self):
        facts = ha(self.fake.url).facts('sensor.outside')
        names = [f['name'] for f in facts]
        self.assertEqual(facts[0], {'name': 'state', 'value': '21.5', 'unit': ''})
        self.assertIn('unit_of_measurement', names)
        self.assertIn('device_class', names)
        self.assertNotIn('state_class', names)                        # not in the fact allowlist


if __name__ == '__main__':
    unittest.main()
