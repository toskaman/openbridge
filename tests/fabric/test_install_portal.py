"""LAN install page: detection, recommendation, HTTP guards and onboarding glue (SIMULATED_VERIFIED: loopback only,
fixture files, synthetic User-Agents; nothing is installed and no LAN interface is opened)."""
import json
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from src.fabric import install_portal as IP
from src.fabric import onboarding
from src.fabric.contracts import Identifier
from src.fabric.registry import Registry
from src.runtime import api_v2

UA = {
    'win_edge': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0',
    'win_firefox': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0',
    'win32': 'Mozilla/5.0 (Windows NT 10.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/109.0 Safari/537.36',
    'xp_ie8': 'Mozilla/4.0 (compatible; MSIE 8.0; Windows NT 5.1; Trident/4.0)',
    'win7_64': 'Mozilla/5.0 (Windows NT 6.1; Win64; x64; rv:115.0) Gecko/20100101 Firefox/115.0',
    'pixel': 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'reduced': 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36',
    'tab': 'Mozilla/5.0 (Linux; Android 13; SM-X710 Build/TP1A.220624.014) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
    'tv': 'Mozilla/5.0 (Linux; Android 12; BRAVIA 4K VH2 Build/STT1.211025.001) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/108.0 Safari/537.36',
    'iphone': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1',
    'mac': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15',
    'linux': 'Mozilla/5.0 (X11; Ubuntu; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0',
    'rpi': 'Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36',
    'armv7': 'Mozilla/5.0 (X11; Linux armv7l) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
    'cros': 'Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36',
}


class Timer:
    def __init__(self, *a):
        self.daemon = False

    def start(self):
        pass

    def cancel(self):
        pass


def loopback(fn):
    """Run the portal on 127.0.0.1 (as the APK portal tests do): no LAN interface, no shutdown timer."""
    def wrap(self):
        with patch.object(IP, 'ThreadingHTTPServer', lambda address, handler: ThreadingHTTPServer(('127.0.0.1', 0), handler)), \
             patch.object(IP.threading, 'Timer', Timer):
            fn(self)
    return wrap


def fixtures(d):
    (Path(d) / 'agent_x64.exe').write_bytes(b'MZ' + b'x' * 4000)
    (Path(d) / 'agent-win-x86-legacy.exe').write_bytes(b'MZlegacy')
    (Path(d) / 'agent-linux-arm64').write_bytes(b'\x7fELFarm')
    apk = Path(d) / 'companion.apk'
    apk.write_bytes(b'PK\x03\x04fixture')
    return apk


class Detect(unittest.TestCase):
    def test_platforms(self):
        cases = {
            'win_edge': ('windows', 'x64', 'reported', 'computer'), 'win_firefox': ('windows', 'x64', 'reported', 'computer'),
            'win32': ('windows', 'x86', 'reported', 'computer'), 'xp_ie8': ('windows', 'x86', 'reported', 'computer'),
            'win7_64': ('windows', 'x86', 'reported', 'computer'), 'pixel': ('android', None, None, 'phone'),
            'reduced': ('android', None, None, 'phone'), 'tab': ('android', None, None, 'tablet'), 'tv': ('android', None, None, 'tv'),
            'iphone': ('ios', 'arm64', 'reported', 'phone'), 'mac': ('macos', None, None, 'computer'),
            'linux': ('linux', 'x64', 'reported', 'computer'), 'rpi': ('linux', 'arm64', 'reported', 'computer'),
            'armv7': ('linux', None, 'reported', 'computer'), 'cros': ('chromeos', None, None, 'computer'),
        }
        for k, want in cases.items():
            with self.subTest(k):
                d = IP.detect(UA[k])
                self.assertEqual((d['os'], d['arch'], d['arch_confidence'], d['device']), want)

    def test_details_people_read(self):
        self.assertEqual(IP.describe(IP.detect(UA['win7_64'])), 'Windows 7 · 64-bit · Firefox')
        self.assertEqual(IP.describe(IP.detect(UA['pixel'])), 'Android 14 · Pixel 8 · phone · Chrome')
        self.assertIsNone(IP.detect(UA['reduced'])['model'])          # "K" is Chrome's reduced User-Agent, not a model
        self.assertEqual(IP.detect(UA['tab'])['model'], 'SM-X710')
        self.assertEqual(IP.describe(IP.detect(UA['xp_ie8'])), 'Windows XP · 32-bit · Internet Explorer')

    def test_hints_reveal_arm_and_ipad(self):
        d = IP.detect(UA['win_firefox'], {'gpu': 'ANGLE (Qualcomm, Adreno (TM) 741 Direct3D11)'})
        self.assertEqual((d['arch'], d['arch_confidence']), ('arm64', 'inferred'))
        d = IP.detect(UA['mac'], {'touch': 5})
        self.assertEqual((d['os'], d['device']), ('ios', 'tablet'))
        self.assertEqual(IP.detect(UA['mac'], {'gpu': 'Apple M2'})['arch'], 'arm64')
        # Windows 11 only from Client Hints that name Windows; garbage hints are ignored
        self.assertEqual(IP.detect(UA['win_edge'], {'platform_version': '15.0.0', 'uad_platform': 'Windows'})['os_version'], '11')
        self.assertEqual(IP.detect(UA['win_edge'], {'platform_version': '6.1', 'uad_platform': 'Linux'})['os_version'], '10 / 11')
        self.assertEqual(IP.detect(UA['win_edge'], {'gpu': 12, 'touch': 'x', 'platform': None})['arch'], 'x64')

    def test_unknown_and_assumed(self):
        d = IP.detect('curl/8.5.0')
        self.assertIsNone(d['os'])
        d = IP.detect('Mozilla/5.0 (Windows NT 10.0) Gecko/20100101 Firefox/133.0')
        self.assertEqual(d['arch'], 'x86')
        d = IP.detect('Mozilla/5.0 (X11; Linux) Firefox/133.0')
        self.assertEqual((d['arch'], d['arch_confidence']), ('x64', 'assumed'))

    def test_language(self):
        self.assertEqual(IP.lang_of('fr-FR,fr;q=0.9,en;q=0.8'), 'fr')
        self.assertEqual(IP.lang_of('en-GB,fr;q=0.5'), 'en')
        self.assertEqual(IP.lang_of('de-DE,fr;q=0.7'), 'fr')
        self.assertEqual(IP.lang_of(None), 'en')


class Recommend(unittest.TestCase):
    def test_matrix_entries(self):
        with tempfile.TemporaryDirectory() as d:
            apk = fixtures(d)
            r = IP.recommend(IP.detect(UA['win_edge']), apk, d)
            self.assertEqual((r['entry']['id'], r['entry']['status']), ('windows-x64', 'READY'))
            self.assertEqual(IP.recommend(IP.detect(UA['xp_ie8']), apk, d)['entry']['id'], 'windows-x86-legacy')
            self.assertEqual(IP.recommend(IP.detect(UA['pixel']), apk, d)['entry']['id'], 'android-apk')
            arm = IP.recommend(IP.detect(UA['rpi']), apk, d)['entry']
            self.assertEqual((arm['id'], arm['status']), ('linux-arm64', 'NEEDS_STEP'))   # staged, no hardware proof yet
            self.assertIn('Experimental', arm['reason'])
            missing = IP.recommend(IP.detect(UA['linux']), apk, d)['entry']
            self.assertNotIn('sha256', missing)                                           # not staged: no download offered
            for k in ('iphone', 'mac', 'cros', 'armv7'):
                with self.subTest(k):
                    r = IP.recommend(IP.detect(UA[k]), apk, d)
                    self.assertIsNone(r['entry'])
                    self.assertTrue(r['message'])
            self.assertNotIn('path', IP.public(IP.recommend(IP.detect(UA['win_edge']), apk, d)['entry']))


class Http(unittest.TestCase):
    def open(self, p, path, ua=UA['win_edge'], data=None, headers=None):
        h = {'User-Agent': ua}
        h.update(headers or {})
        return build_opener(ProxyHandler({})).open(Request(f'http://127.0.0.1:{p.port}{path}', data=data, headers=h))

    def code(self, *a, **kw):
        try:
            r = self.open(*a, **kw)
            r.close()
            return r.status
        except HTTPError as e:
            e.close()
            return e.code

    @loopback
    def test_page_recommends_and_never_serves_a_key(self):
        with tempfile.TemporaryDirectory() as d:
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d).start()
            try:
                r = self.open(p, '/', headers={'Accept-Language': 'fr-FR,fr;q=0.9'})
                page = r.read().decode()
                csp = r.headers['Content-Security-Policy']
                self.assertIn("default-src 'none'", csp)
                self.assertIn('nonce-', csp)
                self.assertEqual(r.headers['X-Frame-Options'], 'DENY')
                self.assertIn('Télécharger agent_x64.exe', page)
                self.assertIn('--host 192.168.1.20 --port 9876 --token &lt;clé de l’agent&gt;', page)
                self.assertNotIn('windows-bridge-psk', page)
                v = p.visit_list()[0]
                self.assertEqual((v['os'], v['arch'], v['recommended']), ('windows', 'x64', 'windows-x64'))
            finally:
                p.stop()

    @loopback
    def test_user_agent_is_escaped(self):
        with tempfile.TemporaryDirectory() as d:
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d).start()
            try:
                evil = 'Mozilla/5.0 (Linux; Android 14; <img src=x onerror=alert(1)>) Mobile Chrome/1'
                page = self.open(p, '/', ua=evil).read().decode()
                self.assertNotIn('<img src=x', page)
                self.assertIn('&lt;img src=x', page)
            finally:
                p.stop()

    @loopback
    def test_detect_refines_with_hints(self):
        with tempfile.TemporaryDirectory() as d:
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d).start()
            try:
                body = json.dumps({'gpu': 'ANGLE (Qualcomm, Adreno (TM) 741)'}).encode()
                j = json.load(self.open(p, '/detect', data=body, headers={'Content-Type': 'application/json'}))
                self.assertEqual(j['detected']['arch'], 'arm64')
                self.assertEqual(j['recommended']['id'], 'windows-arm64')
                self.assertNotIn('path', j['recommended'])
                self.assertIn('html', j)
                self.assertEqual(self.code(p, '/detect', data=b'x' * (IP.MAX_BODY + 1)), 413)
                self.assertEqual(self.code(p, '/detect', data=b'{not json'), 400)
                self.assertEqual(self.code(p, '/detect', data=b'[1,2]'), 400)
            finally:
                p.stop()

    @loopback
    def test_download_is_the_staged_file_with_its_digest(self):
        with tempfile.TemporaryDirectory() as d:
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d).start()
            try:
                r = self.open(p, '/download/windows-x64')
                self.assertEqual(r.read(), (Path(d) / 'agent_x64.exe').read_bytes())
                self.assertIn('agent_x64.exe', r.headers['Content-Disposition'])
                self.assertTrue(r.headers['Repr-Digest'].startswith('sha-256=:'))
                self.assertEqual(r.headers['X-Content-Type-Options'], 'nosniff')
                self.assertEqual([x['id'] for x in p.visit_list()[0]['downloads']], ['windows-x64'])
                for bad in ('/download/linux-x64', '/download/../agent_x64.exe', '/download/WINDOWS-X64', '/agent_x64.exe', '/etc/passwd'):
                    with self.subTest(bad):
                        self.assertEqual(self.code(p, bad), 404)
                (Path(d) / 'agent_x64.exe').write_bytes(b'MZ swapped after the page was shown')
                self.assertEqual(self.code(p, '/download/windows-x64'), 409)
            finally:
                p.stop()

    @loopback
    def test_guards(self):
        with tempfile.TemporaryDirectory() as d:
            clock = [0.0]
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d, minutes=1, clock=lambda: clock[0]).start()
            try:
                self.assertEqual(self.code(p, '/', headers={'Host': 'evil.example'}), 421)       # DNS rebinding
                self.assertFalse(p._allowed(SimpleNamespace(client_address=('8.8.8.8', 1))))
                self.assertFalse(p._allowed(SimpleNamespace(client_address=('fe80::1', 1))))
                self.assertTrue(p._allowed(SimpleNamespace(client_address=('192.168.1.42', 1))))
                with patch.object(IP, 'REQ_PER_MIN', 3):
                    codes = [self.code(p, '/robots.txt') for _ in range(4)]
                self.assertEqual(codes[-1], 429)
                clock[0] = 120.0                                   # rate window reset, page past its time
                self.assertEqual(self.code(p, '/'), 410)
                self.assertFalse(p.running())
            finally:
                p.stop()

    def test_refuses_public_or_loopback_bind(self):
        with tempfile.TemporaryDirectory() as d:
            for bad in ('8.8.8.8', '127.0.0.1', 'fe80::1', 'nope'):
                with self.subTest(bad), self.assertRaises(ValueError):
                    IP.InstallPortal(bad, fixtures(d), d)
            self.assertEqual(IP.InstallPortal('192.168.1.2', fixtures(d), d, minutes=999).minutes, IP.MAX_MINUTES)


class Onboarding(unittest.TestCase):
    def registry(self):
        reg = Registry()
        reg.upsert([Identifier('mac_global', 'opaque-laptop-1', True)], category='computer', label='LAPTOP-7Q2',
                   weak=[('ip', '192.168.1.42')])
        return reg

    def test_computer_offers_the_install_page_first(self):
        reg = self.registry()
        idle = {'running': False, 'url': None, 'visits': []}
        c = onboarding.candidates(reg.snapshot(), reg, install=idle)[0]
        self.assertEqual((c['methods'][0]['id'], c['methods'][0]['status']), ('install_page', 'NEEDS_STEP'))
        on = {'running': True, 'url': 'http://192.168.1.10:8790/', 'visits': []}
        c = onboarding.candidates(reg.snapshot(), reg, install=on)[0]
        self.assertEqual((c['methods'][0]['status'], c['methods'][0]['url'], c['state']), ('READY', 'http://192.168.1.10:8790/', 'READY'))
        self.assertEqual(c['methods'][1]['id'], 'agent_lan')            # the guided OS/CPU pick stays available

    def test_visit_matches_by_ip_or_is_listed_on_its_own(self):
        reg = self.registry()
        visits = [{'ip': '192.168.1.42', 'summary': 'Windows 10 / 11 · 64-bit (x64) · Edge', 'os': 'windows', 'arch': 'x64',
                   'device': 'computer', 'recommended': 'windows-x64', 'downloads': [{'id': 'windows-x64', 'at': 1}], 'last_seen': 2},
                  {'ip': '192.168.1.77', 'summary': 'Android 14 · Pixel 8 · phone · Chrome', 'os': 'android', 'arch': None,
                   'device': 'phone', 'model': 'Pixel 8', 'recommended': 'android-apk', 'downloads': [], 'last_seen': 3},
                  {'ip': '192.168.1.80', 'summary': 'iPhone · Safari', 'os': 'ios', 'device': 'phone', 'downloads': [], 'last_seen': 4}]
        out = onboarding.candidates(reg.snapshot(), reg, install={'running': True, 'url': 'http://192.168.1.10:8790/', 'visits': visits})
        laptop = next(c for c in out if c['label'] == 'LAPTOP-7Q2')
        self.assertEqual(laptop['platform'], 'windows')
        self.assertEqual(laptop['browser_report']['recommended'], 'windows-x64')
        self.assertIn('Downloaded windows-x64', laptop['methods'][0]['steps'][0])
        self.assertNotIn('_ip_match', laptop)
        pixel = next(c for c in out if c.get('visit_ip') == '192.168.1.77')
        self.assertEqual((pixel['kind'], pixel['platform'], pixel['device_key']), ('phone', 'android', None))
        iphone = next(c for c in out if c.get('visit_ip') == '192.168.1.80')
        self.assertEqual(iphone['methods'][0]['status'], 'UNAVAILABLE')
        self.assertEqual(len([c for c in out if c.get('visit_ip') == '192.168.1.42']), 0)   # matched, not listed twice

    def test_visitors_listed_before_any_discovery(self):
        v = [{'ip': '192.168.1.42', 'summary': 'Linux · ARM64 · Chrome', 'os': 'linux', 'device': 'computer', 'downloads': []}]
        out = onboarding.candidates(None, None, install={'running': True, 'url': 'http://x/', 'visits': v})
        self.assertEqual([c['visit_ip'] for c in out], ['192.168.1.42'])


class Api(unittest.TestCase):
    def srv(self, d):
        reg = Registry()
        return SimpleNamespace(fabric_snapshot=reg.snapshot(), fabric_registry=reg, companion_apk=fixtures(d), agent_dir=d,
                               runtime_executor=SimpleNamespace(), apk_portal=None, install_portal=None, windows_bridge=None)

    @loopback
    def test_start_state_stop(self):
        with tempfile.TemporaryDirectory() as d:
            s = self.srv(d)
            self.assertEqual(api_v2.install_portal(s, {'bogus': 1})[0], 400)
            self.assertEqual(api_v2.install_portal(s, {'minutes': 0})[0], 400)
            self.assertEqual(api_v2.install_portal(s, {'minutes': True})[0], 400)
            with patch('src.fabric.mdns.lan_interface_ip', lambda scope: None):
                self.assertEqual(api_v2.install_portal(s, {})[0], 409)
            with patch('src.fabric.mdns.lan_interface_ip', lambda scope: '192.168.1.20'):
                code, state = api_v2.install_portal(s, {'minutes': 15})
            try:
                self.assertEqual(code, 200)
                self.assertTrue(state['running'])
                self.assertIn('<svg', state['qr_svg'])
                self.assertFalse(state['agent_listening'])                  # no --windows-bridge on this server
                code, body = api_v2.get(s, '/api/v2/onboarding', '')
                self.assertTrue(body['install_portal']['running'])
                code, body = api_v2.get(s, '/api/v2/onboarding/install-portal', '')
                self.assertEqual(code, 200)
                self.assertTrue(any(b['id'] == 'windows-x64' and b['staged'] for b in body['builds']))
                self.assertEqual(api_v2.install_portal(s, {'approve': 'nope'})[0], 409)
                self.assertEqual(api_v2.install_portal(s, {'approve': 5})[0], 400)
            finally:
                code, state = api_v2.install_portal(s, {'stop': True})
            self.assertEqual((code, state['running']), (200, False))


class Enrollment(unittest.TestCase):
    KEY = 'agent-key-for-tests-0123456789'

    def call(self, p, path, ua=UA['win_edge'], data=None):
        h = {'User-Agent': ua}
        try:
            r = build_opener(ProxyHandler({})).open(Request(f'http://127.0.0.1:{p.port}{path}', data=data, headers=h))
            body = r.read()
            r.close()
            return r.status, body, r.headers
        except HTTPError as e:
            body = e.read()
            e.close()
            return e.code, body, e.headers

    @loopback
    def test_approve_then_one_time_connection_file(self):
        with tempfile.TemporaryDirectory() as d:
            clock = [0.0]
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d, psk_provider=lambda: self.KEY, clock=lambda: clock[0]).start()
            try:
                code, page, _ = self.call(p, '/')
                self.assertIn(b'id="enroll"', page)
                self.assertNotIn(self.KEY.encode(), page)
                code, body, _ = self.call(p, '/enroll', data=b'{}')
                req = json.loads(body)
                self.assertEqual((code, req['status'], len(req['code'])), (200, 'pending', 4))
                self.assertEqual(json.loads(self.call(p, '/enroll/' + req['id'])[1])['status'], 'pending')
                pending = p.state()['enrollments'][0]
                self.assertEqual((pending['code'], pending['build']), (req['code'], 'windows-x64'))
                self.assertNotIn('token', pending)                          # the one-time token never reaches the UI
                self.assertNotIn(self.KEY, json.dumps(p.state()))
                self.assertEqual(p.decide(req['id'], True), 'approved')
                self.assertIsNone(p.decide(req['id'], True))                # decided once
                st = json.loads(self.call(p, '/enroll/' + req['id'])[1])
                self.assertEqual(st['status'], 'approved')
                code, body, headers = self.call(p, st['provision_url'])
                self.assertEqual(code, 200)
                self.assertIn('agent.provision', headers['Content-Disposition'])
                text = body.decode()
                self.assertIn('host=192.168.1.20\nport=9876\ntoken=' + self.KEY, text)
                self.assertEqual(self.call(p, st['provision_url'])[0], 410)   # single use
                self.assertEqual(p.state()['enrollments'][0]['status'], 'delivered')
                self.assertEqual(p.visit_list()[0]['enroll'], 'delivered')
                self.assertEqual(self.call(p, '/provision/' + 'x' * 32)[0], 404)
                self.assertEqual(self.call(p, '/provision/../../etc')[0], 404)
            finally:
                p.stop()

    @loopback
    def test_refuse_expire_and_other_address(self):
        with tempfile.TemporaryDirectory() as d:
            clock = [0.0]
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d, psk_provider=lambda: self.KEY, clock=lambda: clock[0]).start()
            try:
                self.call(p, '/')
                a = json.loads(self.call(p, '/enroll', data=b'{}')[1])
                self.assertEqual(p.decide(a['id'], False), 'refused')
                self.assertEqual(json.loads(self.call(p, '/enroll/' + a['id'])[1])['status'], 'refused')
                b = json.loads(self.call(p, '/enroll', data=b'{}')[1])
                clock[0] = IP.ENROLL_SECONDS + 1
                self.assertEqual(json.loads(self.call(p, '/enroll/' + b['id'])[1])['status'], 'expired')
                self.assertIsNone(p.decide(b['id'], True))
                c = json.loads(self.call(p, '/enroll', data=b'{}')[1])
                p.enrollments[c['id']]['ip'] = '192.168.1.99'          # another device cannot read this request
                self.assertEqual(self.call(p, '/enroll/' + c['id'])[0], 404)
                self.assertEqual(p.decide(c['id'], True), 'approved')
                tok = p.enrollments[c['id']]['token']
                self.assertEqual(self.call(p, '/provision/' + tok)[0], 404)  # nor fetch its connection file
                for _ in range(IP.MAX_PENDING_PER_ADDR):
                    self.call(p, '/enroll', data=b'{}')
                self.assertEqual(self.call(p, '/enroll', data=b'{}')[0], 429)
            finally:
                p.stop()

    @loopback
    def test_linux_gets_a_one_line_command(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'agent-linux-x64').write_bytes(b'ELF')
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d, psk_provider=lambda: self.KEY).start()
            try:
                self.call(p, '/', ua=UA['linux'])
                r = json.loads(self.call(p, '/enroll', ua=UA['linux'], data=b'{}')[1])
                p.decide(r['id'], True)
                st = json.loads(self.call(p, '/enroll/' + r['id'], ua=UA['linux'])[1])
                self.assertIn('/download/linux-x64', st['command'])
                self.assertIn(st['provision_url'], st['command'])
                self.assertTrue(st['command'].endswith('./agent-linux-x64'))
            finally:
                p.stop()

    @loopback
    def test_without_a_key_or_listener_the_page_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            for kw in ({'psk_provider': None}, {'psk_provider': lambda: 'short'}, {'psk_provider': lambda: self.KEY, 'agent_listening': False}):
                p = IP.InstallPortal('192.168.1.20', fixtures(d), d, **kw).start()
                try:
                    page = self.call(p, '/')[1]
                    self.assertNotIn(b'id="enroll"', page)
                    code, body, _ = self.call(p, '/enroll', data=b'{}')
                    self.assertEqual((code, json.loads(body)['error']), (409, 'agent_off'))
                finally:
                    p.stop()

    @loopback
    def test_phones_do_not_enroll_an_agent(self):
        with tempfile.TemporaryDirectory() as d:
            p = IP.InstallPortal('192.168.1.20', fixtures(d), d, psk_provider=lambda: self.KEY).start()
            try:
                self.call(p, '/', ua=UA['pixel'])
                self.assertEqual(json.loads(self.call(p, '/enroll', ua=UA['pixel'], data=b'{}')[1])['error'], 'no_agent')
            finally:
                p.stop()


class Terminal(unittest.TestCase):
    def test_qr_text(self):
        from src import cli
        q = cli.qr_text('http://192.168.1.10:8790/')
        self.assertGreater(len(q.splitlines()), 10)
        self.assertEqual(len(set(len(r) for r in q.splitlines())), 1)


if __name__ == '__main__':
    unittest.main()
