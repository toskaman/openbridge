"""Hardware-free unit tests for CrowPanel adapter, PanelLoop, and PanelEmulator."""
import base64
import threading
import time
import unittest
from unittest import mock

from src.adapters.crowpanel import PANEL_METHODS, WM_MAX_PAYLOAD_BYTES, CrowPanel, PanelLoop
from src.adapters.crowpanel_emulator import EMULATOR_MODEL, PANEL_EVT_CAP, PanelEmulator
from src.adapters.windows_bridge import BridgeUnavailable

TEST_PSK = 'crowpanel-test-preshared-key-0123456789'


def _wait_until(predicate, timeout=3.0, step=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


class TestCrowPanel(unittest.TestCase):
    def setUp(self):
        self._panels = []
        self._emus = []

    def tearDown(self):
        for emu in self._emus:
            emu.close()
        for panel in self._panels:
            panel.close()

    def _start_pair(self, master_psk=TEST_PSK, emu_psk=TEST_PSK, wait_connect=True):
        panel = CrowPanel(master_psk, '127.0.0.1', port=0).start()
        self._panels.append(panel)
        port = panel._listener.getsockname()[1]
        emu = PanelEmulator('127.0.0.1', port, emu_psk).start()
        self._emus.append(emu)
        if wait_connect:
            self.assertTrue(_wait_until(panel.connected), 'panel did not connect to emulator')
        return panel, emu

    def test_handshake_and_info(self):
        panel, _ = self._start_pair()
        info = panel.info()
        self.assertEqual(info['model'], EMULATOR_MODEL)
        self.assertIn('emulator', info['model'])
        self.assertEqual(info['width'], 800)
        self.assertEqual(info['height'], 480)
        self.assertTrue(info['touch'])
        self.assertEqual(info['max_tiles'], 8)
        self.assertTrue(info['emulator'])

    def test_set_tiles_set_state_and_status(self):
        panel, emu = self._start_pair()
        tiles = [
            {'id': 'desk_lamp', 'label': 'Desk Lamp', 'state': 'off'},
            {'id': 'fan-1', 'label': 'Fan', 'state': 'low'},
        ]
        res = panel.set_tiles('Workshop', tiles)
        self.assertEqual(res, {'ok': True, 'tiles': 2})
        self.assertEqual(emu.title, 'Workshop')
        self.assertEqual(emu.tiles, {
            'desk_lamp': {'id': 'desk_lamp', 'label': 'Desk Lamp', 'state': 'off'},
            'fan-1': {'id': 'fan-1', 'label': 'Fan', 'state': 'low'},
        })

        self.assertEqual(panel.set_state('desk_lamp', 'on'), {'ok': True})
        self.assertEqual(emu.tiles['desk_lamp']['state'], 'on')

        self.assertEqual(panel.status('All systems nominal'), {'ok': True})
        self.assertEqual(emu.status_text, 'All systems nominal')

    def test_tap_poll_returns_once(self):
        panel, emu = self._start_pair()
        emu.tap('desk_lamp')

        first = panel.poll()
        self.assertFalse(panel.last_dropped)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]['id'], 'desk_lamp')
        self.assertEqual(first[0]['seq'], 1)
        self.assertIsInstance(first[0]['ms'], int)

        second = panel.poll()
        self.assertEqual(second, [])
        self.assertFalse(panel.last_dropped)

    def test_panel_loop_tap_updates_state(self):
        panel, emu = self._start_pair()
        lamp_on = {'value': False}
        taps = []

        def toggle_lamp():
            taps.append('lamp')
            lamp_on['value'] = not lamp_on['value']
            return None

        def trigger_scene():
            taps.append('scene')
            return 'active'

        loop = PanelLoop(panel, 'Home', [
            {
                'id': 'lamp',
                'label': 'Lamp',
                'get_state': lambda: 'on' if lamp_on['value'] else 'off',
                'on_tap': toggle_lamp,
            },
            {
                'id': 'scene',
                'label': 'Scene',
                'get_state': lambda: 'idle',
                'on_tap': trigger_scene,
            },
        ])
        loop.push()
        self.assertEqual(emu.tiles['lamp']['state'], 'off')
        self.assertEqual(emu.tiles['scene']['state'], 'idle')

        emu.tap('lamp')
        emu.tap('scene')
        handled = loop.step()
        self.assertEqual(handled, ['lamp', 'scene'])
        self.assertEqual(taps, ['lamp', 'scene'])
        self.assertEqual(emu.tiles['lamp']['state'], 'on')
        self.assertEqual(emu.tiles['scene']['state'], 'active')

    def test_panel_loop_exception_keeps_loop_alive_and_shows_error(self):
        panel, emu = self._start_pair()
        fail_calls = []
        ok_calls = []

        def broken_tap():
            fail_calls.append(1)
            raise RuntimeError('relay offline')

        def ok_tap():
            ok_calls.append(1)
            return 'done'

        loop = PanelLoop(panel, 'Home', [
            {
                'id': 'relay',
                'label': 'Relay',
                'get_state': lambda: 'ready',
                'on_tap': broken_tap,
            },
            {
                'id': 'ping',
                'label': 'Ping',
                'get_state': lambda: 'idle',
                'on_tap': ok_tap,
            },
        ])
        loop.push()

        emu.tap('relay')
        emu.tap('ping')
        handled = loop.step()
        self.assertEqual(handled, ['relay', 'ping'])
        self.assertEqual(len(fail_calls), 1)
        self.assertEqual(len(ok_calls), 1)
        self.assertEqual(emu.tiles['relay']['state'], 'error')
        self.assertIn('relay offline', emu.status_text)
        self.assertEqual(emu.tiles['ping']['state'], 'done')

    def test_panel_loop_ignores_unknown_tile_ids(self):
        panel, emu = self._start_pair()
        called = []
        loop = PanelLoop(panel, 'Home', [
            {
                'id': 'known',
                'label': 'Known',
                'get_state': lambda: 'ok',
                'on_tap': lambda: called.append(1) or 'tapped',
            },
        ])
        loop.push()

        emu.tap('unknown_tile')
        emu.tap('known')
        handled = loop.step()
        self.assertEqual(handled, ['known'])
        self.assertEqual(len(called), 1)
        self.assertEqual(emu.tiles['known']['state'], 'tapped')

    def test_panel_loop_run_refreshes_and_ends_on_lost_link(self):
        panel, emu = self._start_pair()
        counter = {'n': 0}

        def get_state():
            counter['n'] += 1
            return f'v{counter["n"]}'

        loop = PanelLoop(panel, 'Live', [
            {
                'id': 'stat',
                'label': 'Stat',
                'get_state': get_state,
                'on_tap': lambda: 'clicked',
            },
        ], refresh_s=0.05)

        stop = threading.Event()
        worker = threading.Thread(target=loop.run, args=(stop, 0.02), daemon=True)
        worker.start()

        self.assertTrue(_wait_until(lambda: counter['n'] >= 2, timeout=2.0))
        emu.close()
        worker.join(timeout=2.0)
        self.assertFalse(worker.is_alive())
        self.assertIsNotNone(loop.last_error)

    def test_validation_errors_before_sending(self):
        panel, _ = self._start_pair()
        with mock.patch.object(panel, '_send', wraps=panel._send) as spy_send:
            with self.assertRaises(BridgeUnavailable):
                panel.set_tiles('T', [])
            nine_tiles = [{'id': f't{i}', 'label': f'Tile {i}'} for i in range(9)]
            with self.assertRaises(BridgeUnavailable):
                panel.set_tiles('T', nine_tiles)

            for bad_id in ('', 'Upper', 'has space', 'bad!', 'a' * 25, 'abc\n'):
                with self.assertRaises(BridgeUnavailable):
                    panel.set_tiles('T', [{'id': bad_id, 'label': 'Ok'}])
                with self.assertRaises(BridgeUnavailable):
                    panel.set_state(bad_id, 'ok')

            with self.assertRaises(BridgeUnavailable):
                panel.set_tiles('T', [
                    {'id': 'dup', 'label': 'One'},
                    {'id': 'dup', 'label': 'Two'},
                ])

            with self.assertRaises(BridgeUnavailable):
                panel.set_tiles('T', [{'id': 't1', 'label': ''}])
            with self.assertRaises(BridgeUnavailable):
                panel.set_tiles('T', [{'id': 't1', 'label': 'L' * 25}])

            with self.assertRaises(BridgeUnavailable):
                panel.set_tiles('T', [{'id': 't1', 'label': 'Ok', 'state': 's' * 17}])
            with self.assertRaises(BridgeUnavailable):
                panel.set_state('t1', 's' * 17)

            with self.assertRaises(BridgeUnavailable):
                panel.status('x' * 65)

            self.assertEqual(spy_send.call_count, 0)

    def test_disallowed_methods_refused_before_sending(self):
        panel, _ = self._start_pair()
        self.assertNotIn('exec.run', PANEL_METHODS)
        self.assertNotIn('proc.list', PANEL_METHODS)
        self.assertNotIn('reg.read', PANEL_METHODS)

        with mock.patch.object(panel, '_send', wraps=panel._send) as spy_send:
            with self.assertRaises(BridgeUnavailable):
                panel.call('exec.run', {'command': 'whoami', 'shell': 'cmd'})
            with self.assertRaises(BridgeUnavailable):
                panel.call('proc.list')
            with self.assertRaises(BridgeUnavailable):
                panel.call('reg.read', {'hive': 'HKLM', 'subkey': 'X', 'value_name': 'Y'})
            with self.assertRaises(BridgeUnavailable) as ctx:
                panel.run_job('echo hi', 'cmd', 5)
            self.assertIn('not available on a panel', str(ctx.exception))
            self.assertEqual(spy_send.call_count, 0)

    def test_wrong_psk_rejects_connection(self):
        wrong_psk = 'wrong-preshared-key-that-fails-hmac-999'
        panel, emu = self._start_pair(master_psk=TEST_PSK, emu_psk=wrong_psk, wait_connect=False)
        self.assertTrue(_wait_until(lambda: panel.last_error is not None and not emu._thread.is_alive(), timeout=3.0))
        self.assertFalse(panel.connected())
        with self.assertRaises(BridgeUnavailable):
            panel.info()

    def test_ring_buffer_overflow_keeps_32_newest(self):
        panel, emu = self._start_pair()
        total = PANEL_EVT_CAP + 8
        for i in range(total):
            emu.tap(f'tile_{i}')

        events = panel.poll()
        self.assertTrue(panel.last_dropped)
        self.assertEqual(len(events), PANEL_EVT_CAP)
        self.assertEqual([e['id'] for e in events], [f'tile_{i}' for i in range(8, total)])
        self.assertEqual([e['seq'] for e in events], list(range(9, total + 1)))

        self.assertEqual(panel.poll(), [])
        self.assertFalse(panel.last_dropped)

    def test_panel_set_wifi_config_and_validation(self):
        panel, emu = self._start_pair()
        res = panel.set_wifi('HomeNet', 'super-secret-pass', host='192.168.1.23', port=9876)
        self.assertEqual(res['ok'], True)
        self.assertEqual(res['ssid'], 'HomeNet')
        self.assertEqual(res['host'], '192.168.1.23')
        self.assertEqual(res['port'], 9876)
        self.assertNotIn('password', res)

        res2 = panel.set_wifi('HomeNet', host='192.168.1.24')
        self.assertEqual(res2['host'], '192.168.1.24')
        self.assertEqual(emu._wifi['password'], 'super-secret-pass')

        info = panel.info()
        self.assertIn('wifi', info['features'])
        self.assertEqual(info['wifi_ssid'], 'HomeNet')
        self.assertEqual(info['wifi_host'], '192.168.1.24')
        self.assertNotIn('password', info)

        with mock.patch.object(panel, '_send', wraps=panel._send) as spy_send:
            for bad_ssid in ('', 's' * 33, 'bad\nssid'):
                with self.assertRaises(BridgeUnavailable):
                    panel.set_wifi(bad_ssid, host='192.168.1.23')
            for bad_port in (0, 65536, True, '9876'):
                with self.assertRaises(BridgeUnavailable):
                    panel.set_wifi('HomeNet', host='192.168.1.23', port=bad_port)
            for bad_host in ('', 'bad host', 'h' * 65):
                with self.assertRaises(BridgeUnavailable):
                    panel.set_wifi('HomeNet', host=bad_host)
            self.assertEqual(spy_send.call_count, 0)

    def test_wm_probe_and_passthrough_validation_and_dispatch(self):
        self.assertIn('wm.probe', PANEL_METHODS)
        self.assertIn('wm.passthrough', PANEL_METHODS)

        panel, _ = self._start_pair()
        with mock.patch.object(
            panel,
            '_send',
            return_value={'ok': True, 'online': True, 'firmware': 'h2-zigbee-1.1'},
        ) as spy_send:
            res = panel.wm_probe(baud=460800, timeout_ms=1500)
            self.assertTrue(res['online'])
            self.assertEqual(res['firmware'], 'h2-zigbee-1.1')
            spy_send.assert_called_once_with('wm.probe', {'baud': 460800, 'timeout_ms': 1500}, 6.5)

        with mock.patch.object(panel, '_send', return_value={'ok': True, 'rx_b64': 'T0s='}) as spy_send:
            res_bytes = panel.wm_passthrough(b'\x7e\x01\x02', baud=115200, timeout_ms=500, max_rx=128)
            self.assertTrue(res_bytes['ok'])
            spy_send.assert_called_once_with(
                'wm.passthrough',
                {
                    'tx_b64': base64.b64encode(b'\x7e\x01\x02').decode('ascii'),
                    'baud': 115200,
                    'timeout_ms': 500,
                    'max_rx': 128,
                },
                5.5,
            )

        with mock.patch.object(panel, '_send', return_value={'ok': True, 'rx_b64': 'T0s='}) as spy_send:
            res_str = panel.wm_passthrough('AT\r\n', baud=460800, timeout_ms=1000)
            self.assertTrue(res_str['ok'])
            spy_send.assert_called_once_with(
                'wm.passthrough',
                {
                    'tx_b64': base64.b64encode(b'AT\r\n').decode('ascii'),
                    'baud': 460800,
                    'timeout_ms': 1000,
                },
                6.0,
            )

        with mock.patch.object(panel, '_send', wraps=panel._send) as spy_send:
            for bad_baud in (0, 9600, 57600, 921600, True, '115200'):
                with self.assertRaises(BridgeUnavailable):
                    panel.wm_probe(baud=bad_baud)
                with self.assertRaises(BridgeUnavailable):
                    panel.wm_passthrough(b'AT', baud=bad_baud)

            for bad_timeout in (0, 99, 5001, -5, False, '1000'):
                with self.assertRaises(BridgeUnavailable):
                    panel.wm_probe(timeout_ms=bad_timeout)
                with self.assertRaises(BridgeUnavailable):
                    panel.wm_passthrough(b'AT', timeout_ms=bad_timeout)

            for bad_payload in (b'', '', b'x' * (WM_MAX_PAYLOAD_BYTES + 1), 123, None):
                with self.assertRaises(BridgeUnavailable):
                    panel.wm_passthrough(bad_payload)

            with self.assertRaises(BridgeUnavailable):
                panel.call('wm.probe', {'baud': 115200, 'unknown': 1})
            with self.assertRaises(BridgeUnavailable):
                panel.call('wm.passthrough', {})
            with self.assertRaises(BridgeUnavailable):
                panel.call('wm.passthrough', {'tx_b64': '!!!not-base64!!!'})
            with self.assertRaises(BridgeUnavailable):
                panel.call(
                    'wm.passthrough',
                    {'tx_b64': base64.b64encode(b'a' * (WM_MAX_PAYLOAD_BYTES + 1)).decode('ascii')},
                )
            with self.assertRaises(BridgeUnavailable):
                panel.wm_passthrough(b'AT', max_rx=0)
            with self.assertRaises(BridgeUnavailable):
                panel.wm_passthrough(b'AT', max_rx=2048)

            self.assertEqual(spy_send.call_count, 0)

    def test_wm_defaults_match_h2_uart(self):
        panel, _ = self._start_pair()
        with mock.patch.object(panel, '_send', return_value={'ok': True}) as spy_send:
            panel.wm_probe()
            spy_send.assert_called_once_with('wm.probe', {'baud': 460800, 'timeout_ms': 1000}, 6.0)

        with mock.patch.object(panel, '_send', return_value={'ok': True}) as spy_send:
            panel.wm_passthrough(b'AT')
            spy_send.assert_called_once_with(
                'wm.passthrough',
                {
                    'tx_b64': base64.b64encode(b'AT').decode('ascii'),
                    'baud': 460800,
                    'timeout_ms': 1000,
                },
                6.0,
            )

    def test_audio_blocked_when_wm_active_or_audio_absent(self):
        panel, _ = self._start_pair()

        for blocked_info in (
            {'features': ['tiles', 'wifi', 'wm']},
            {'features': ['tiles', 'wifi', 'audio', 'wm']},
            {'features': ['tiles', 'wifi', 'audio'], 'wm': True},
            {'features': ['tiles', 'wifi']},
            {},
        ):
            with mock.patch.object(panel, 'info', return_value=blocked_info), \
                    mock.patch.object(panel, '_send', wraps=panel._send) as spy_send:
                with self.assertRaises(BridgeUnavailable):
                    panel.tone(freq=1000, ms=200, volume=50)
                with self.assertRaises(BridgeUnavailable):
                    panel.mic_level(ms=300)
                with self.assertRaises(BridgeUnavailable):
                    panel.record(ms=200)
                self.assertEqual(spy_send.call_count, 0)

        pcm = b'\x01\x02\x03\x04'
        with mock.patch.object(panel, 'info', return_value={'features': ['tiles', 'wifi', 'audio']}), \
                mock.patch.object(
                    panel,
                    '_send',
                    side_effect=[
                        {'ok': True},
                        {'ok': True, 'rms': 42},
                        {'ok': True, 'bytes': len(pcm)},
                        {'offset': 0, 'b64': base64.b64encode(pcm).decode('ascii')},
                    ],
                ) as spy_send:
            self.assertEqual(panel.tone(freq=880, ms=200, volume=40), {'ok': True})
            self.assertEqual(panel.mic_level(ms=300), {'ok': True, 'rms': 42})
            self.assertEqual(panel.record(ms=200), pcm)
            self.assertEqual(spy_send.call_count, 4)


if __name__ == '__main__':
    unittest.main()
