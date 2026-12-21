"""PanelDriver: pushes fabric devices as tiles to a connected CrowPanel and
executes allowlisted tap actions. Fake bridge/server (SIMULATED)."""
import threading
import time
import unittest
from types import SimpleNamespace

from src.adapters.windows_bridge import BridgeUnavailable
from src.runtime.panel_driver import PanelDriver


def _wait_until(pred, timeout=4.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return pred()


LIGHT = {'key': 'dev-light1', 'name': 'Lampe salon', 'category': 'light',
         'status': 'on', 'capabilities': []}
TV = {'key': 'dev-tv1', 'name': 'TV salon', 'category': 'tv',
      'status': 'off', 'capabilities': []}


class FakeBridge:
    def __init__(self):
        self.hello = None
        self.calls = []
        self.poll_events = []
        self.fail_first_tiles = False
        self._tiles_failed = False
        self._lock = threading.Lock()

    def connected(self):
        return self.hello is not None

    def _send(self, method, params=None, timeout=10.0, expected_conn=None):
        params = params or {}
        with self._lock:
            self.calls.append((method, params))
            if method == 'panel.set_tiles' and self.fail_first_tiles and not self._tiles_failed:
                self._tiles_failed = True
                raise BridgeUnavailable('panel.set_tiles: no answer (simulated first-pailure)')
            if method == 'panel.poll':
                events, self.poll_events = self.poll_events, []
                return {'events': events}
        return {'ok': True}

    def sent(self, method):
        with self._lock:
            return [p for m, p in self.calls if m == method]


class FakeTapExecutor:
    def __init__(self):
        self.calls = []

    def execute(self, primitive_id, device_key, params, consent=False):
        self.calls.append((primitive_id, device_key, dict(params or {}), consent))
        return {'state': 'EXECUTED', 'after': 'off'}


def _server(devices):
    return SimpleNamespace(fabric_snapshot={'devices': list(devices)},
                           fabric_registry=None, runtime_executor=None)


class TestPanelDriver(unittest.TestCase):
    def _start(self, bridge, server, tap=None):
        driver = PanelDriver(server, bridge, tick_s=0.05, tap_executor=tap)
        driver.start()
        self.addCleanup(driver.stop)
        return driver

    def test_no_panel_no_tiles(self):
        bridge = FakeBridge()
        self._start(bridge, _server([LIGHT]))
        time.sleep(0.4)
        self.assertEqual(bridge.sent('panel.set_tiles'), [])

    def test_panel_pushes_tiles_and_tap_toggles_off(self):
        bridge = FakeBridge()
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        tap = FakeTapExecutor()
        driver = self._start(bridge, _server([LIGHT, TV]), tap=tap)
        self.assertTrue(_wait_until(lambda: bridge.sent('panel.set_tiles')), 4.0)
        tiles = bridge.sent('panel.set_tiles')[-1].get('tiles') or []
        by_id = {t['id']: t for t in tiles}
        self.assertIn('dev-light1', by_id)
        self.assertEqual(by_id['dev-light1']['label'], 'Lampe salon')
        self.assertEqual(by_id['dev-light1']['state'], 'ALLUMÉ')
        self.assertIn('dev-tv1', by_id)
        dev_rows = bridge.sent('panel.set_devices')[-1].get('devices') or []
        rows_by_id = {d['id']: d for d in dev_rows}
        self.assertEqual(rows_by_id['dev-light1']['state'], 'online')
        self.assertEqual(rows_by_id['dev-light1']['kind'], 'light')
        self.assertEqual(rows_by_id['dev-tv1']['state'], 'offline')
        # Tap on the lit lamp: current state 'on' -> choose the OFF action.
        bridge.poll_events = [{'id': 'dev-light1'}]
        self.assertTrue(_wait_until(lambda: len(tap.calls) == 1, 4.0))
        primitive, key, params, consent = tap.calls[0]
        self.assertEqual((primitive, key, consent), ('esphome_light_setting', 'dev-light1', True))
        self.assertEqual(params.get('value'), 'off')
        loop_thread = driver._loop_thread
        driver.stop()
        self.assertIsNotNone(loop_thread)
        loop_thread.join(timeout=3.0)
        self.assertFalse(loop_thread.is_alive())

    def test_device_set_change_rebuilds_tiles(self):
        bridge = FakeBridge()
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        server = _server([LIGHT])
        self._start(bridge, server, tap=FakeTapExecutor())
        self.assertTrue(_wait_until(lambda: len(bridge.sent('panel.set_tiles')) == 1, 4.0))
        server.fabric_snapshot = {'devices': [LIGHT, TV]}
        self.assertTrue(_wait_until(lambda: len(bridge.sent('panel.set_tiles')) >= 2, 6.0))
        tiles = bridge.sent('panel.set_tiles')[-1].get('tiles') or []
        self.assertEqual({t['id'] for t in tiles}, {'dev-light1', 'dev-tv1'})

    def test_loop_death_backoff_restarts(self):
        bridge = FakeBridge()
        bridge.hello = {'agent_id': 'CROWPANEL-43'}
        bridge.fail_first_tiles = True
        self._start(bridge, _server([LIGHT]), tap=FakeTapExecutor())
        # First push fails inside PanelLoop.run (loop dies); supervisor backoff then restarts.
        self.assertTrue(_wait_until(lambda: len(bridge.sent('panel.set_tiles')) >= 2, 6.0))


if __name__ == '__main__':
    unittest.main()
