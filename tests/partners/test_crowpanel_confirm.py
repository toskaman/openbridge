"""CrowPanel physical approval and device dashboard, against the emulator (no hardware)."""
import threading
import time
import unittest
from unittest import mock

from src.adapters.crowpanel import CrowPanel, PanelLoop, approve_workflow_step
from src.adapters.crowpanel_emulator import PanelEmulator
from src.adapters.windows_bridge import BridgeUnavailable

TEST_PSK = 'crowpanel-test-preshared-key-0123456789'


def _wait_until(predicate, timeout=3.0, step=0.01):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(step)
    return predicate()


class _Base(unittest.TestCase):
    def setUp(self):
        self.panel = CrowPanel(TEST_PSK, '127.0.0.1', port=0).start()
        port = self.panel._listener.getsockname()[1]
        self.emu = PanelEmulator('127.0.0.1', port, TEST_PSK).start()
        self.assertTrue(_wait_until(self.panel.connected))

    def tearDown(self):
        self.emu.close()
        self.panel.close()

    def _ask_async(self, cid='op-1', timeout_s=30):
        out = {}

        def run():
            try:
                out['decision'] = self.panel.confirm(cid, 'Run backup?', 'NAS backup job', timeout_s=timeout_s,
                                                     poll_s=0.02)
            except BridgeUnavailable as exc:
                out['error'] = str(exc)
        t = threading.Thread(target=run, daemon=True)
        t.start()
        self.assertTrue(_wait_until(lambda: self.emu.pending_confirm is not None))
        return t, out


class TestConfirm(_Base):
    def test_info_lists_features(self):
        info = self.panel.info()
        self.assertIn('confirm', info['features'])
        self.assertEqual(info['max_devices'], 12)

    def test_approve_by_tap(self):
        t, out = self._ask_async()
        self.assertEqual(self.emu.pending_confirm['title'], 'Run backup?')
        self.emu.press('approve')
        t.join(3)
        self.assertEqual(out, {'decision': 'approve'})
        self.assertIsNone(self.emu.pending_confirm)

    def test_reject_by_tap(self):
        t, out = self._ask_async()
        self.emu.press('reject')
        t.join(3)
        self.assertEqual(out, {'decision': 'reject'})

    def test_on_screen_timeout(self):
        t0 = time.monotonic()
        decision = self.panel.confirm('op-2', 'Reboot?', '', timeout_s=5, poll_s=0.05)
        self.assertEqual(decision, 'timeout')
        self.assertLess(time.monotonic() - t0, 9)

    def test_busy_panel_refuses_second_request(self):
        t, _ = self._ask_async('op-a')
        with self.assertRaises(BridgeUnavailable):
            self.panel.confirm('op-b', 'Other', '', timeout_s=5)
        self.emu.press('reject')
        t.join(3)

    def test_taps_during_confirm_are_kept_for_poll(self):
        t, out = self._ask_async()
        self.emu.tap('lamp')
        self.emu.tap_device('nas')
        time.sleep(0.1)
        self.emu.press('approve')
        t.join(3)
        self.assertEqual(out['decision'], 'approve')
        events = self.panel.poll()
        self.assertEqual([(e['id'], e.get('device', False)) for e in events], [('lamp', False), ('nas', True)])

    def test_approve_is_false_when_link_is_lost(self):
        t, out = self._ask_async()
        self.emu.close()
        t.join(10)
        self.assertNotEqual(out.get('decision'), 'approve')
        self.assertFalse(self.panel.approve('op-3', 'x', 'y', timeout_s=5))

    def test_stale_decision_is_not_reused(self):
        t, out = self._ask_async('op-x')
        self.emu.press('approve')
        t.join(3)
        # Same id asked again: the earlier approval must not answer the new question.
        decision = self.panel.confirm('op-x', 'Again?', '', timeout_s=5, poll_s=0.05)
        self.assertEqual(decision, 'timeout')

    def test_invalid_params_refused_before_send(self):
        with mock.patch.object(self.panel, '_send') as send:
            for bad in [dict(confirm_id='Bad Id', title='t', text=''),
                        dict(confirm_id='ok', title='t' * 41, text=''),
                        dict(confirm_id='ok', title='t', text='x' * 161),
                        dict(confirm_id='ok', title='t', text='', timeout_s=4),
                        dict(confirm_id='ok', title='t', text='', timeout_s=301)]:
                with self.assertRaises(BridgeUnavailable):
                    self.panel.confirm(**bad)
            send.assert_not_called()

    def test_workflow_step_reject_and_approve(self):
        calls = []
        with mock.patch('src.runtime.workflows.approve', side_effect=lambda *a, **k: calls.append((a, k))):
            out = {}
            t = threading.Thread(target=lambda: out.setdefault(
                'd', approve_workflow_step(self.panel, 'wf1', 'step_2', None, None, 'Approve step?', 'Restart NAS',
                                           timeout_s=30)), daemon=True)
            t.start()
            self.assertTrue(_wait_until(lambda: self.emu.pending_confirm is not None))
            self.assertEqual(self.emu.pending_confirm['id'], 'wf-step_2')
            self.emu.press('reject')
            t.join(3)
        self.assertEqual(out['d'], 'reject')
        self.assertEqual(len(calls), 1)
        args, kwargs = calls[0]
        self.assertEqual(args[:3], ('wf1', 'step_2', False))
        self.assertEqual(kwargs, {'actor': 'crowpanel'})

    def test_workflow_step_untouched_when_panel_unreachable(self):
        with mock.patch('src.runtime.workflows.approve') as wf_approve:
            self.emu.close()
            self.assertTrue(_wait_until(lambda: not self.panel.connected(), timeout=5))
            with self.assertRaises(BridgeUnavailable):
                approve_workflow_step(self.panel, 'wf1', 's', None, None, 't', 'x', timeout_s=5)
            wf_approve.assert_not_called()


class TestDevices(_Base):
    def test_set_devices_and_view(self):
        devs = [{'id': 'nas', 'name': 'NAS', 'kind': 'storage', 'state': 'online', 'detail': '42 ms'},
                {'id': 'tv', 'name': 'Salon TV', 'state': 'offline'}]
        self.assertEqual(self.panel.set_devices(devs, title='Home'), {'ok': True, 'devices': 2})
        self.assertEqual(self.emu.devices[1], {'id': 'tv', 'name': 'Salon TV', 'kind': '', 'state': 'offline',
                                               'detail': ''})
        self.assertEqual(self.panel.set_view('devices'), {'ok': True, 'view': 'devices'})
        self.assertEqual(self.emu.view, 'devices')
        self.assertEqual(self.panel.set_devices([]), {'ok': True, 'devices': 0})

    def test_invalid_devices_refused_before_send(self):
        with mock.patch.object(self.panel, '_send') as send:
            for bad in [[{'id': 'a', 'name': 'A', 'state': 'bogus'}],
                        [{'id': 'a', 'name': '', 'state': 'online'}],
                        [{'id': 'a', 'name': 'A'}, {'id': 'a', 'name': 'B'}],
                        [{'id': str(i), 'name': 'x'} for i in range(25)],
                        [{'id': 'a', 'name': 'A', 'detail': 'd' * 49}]]:
                with self.assertRaises(BridgeUnavailable):
                    self.panel.set_devices(bad)
            with self.assertRaises(BridgeUnavailable):
                self.panel.set_view('grid')
            send.assert_not_called()

    def test_panel_loop_ignores_device_taps(self):
        hits = []
        loop = PanelLoop(self.panel, 'T', [{'id': 'nas', 'label': 'NAS', 'get_state': lambda: 'on',
                                           'on_tap': lambda: hits.append(1)}])
        loop.push()
        self.emu.tap_device('nas')
        self.assertEqual(loop.step(), [])
        self.emu.tap('nas')
        self.assertEqual(loop.step(), ['nas'])
        self.assertEqual(hits, [1])


if __name__ == '__main__':
    unittest.main()


class TestSealedPanel(unittest.TestCase):
    """The CrowPanel adapter rides the WindowsBridge v5 sealed channel when the panel offers it."""

    def _pair(self, sealed_v5, require_sealed=False):
        panel = CrowPanel(TEST_PSK, '127.0.0.1', port=0, require_sealed=require_sealed).start()
        emu = PanelEmulator('127.0.0.1', panel._listener.getsockname()[1], TEST_PSK, sealed_v5=sealed_v5).start()
        self.addCleanup(panel.close)
        self.addCleanup(emu.close)
        return panel, emu

    def test_sealed_channel_carries_nested_params(self):
        panel, emu = self._pair(True)
        self.assertTrue(_wait_until(panel.connected))
        self.assertEqual(panel.channel, 'sealed')
        self.assertEqual(emu.channel, 'sealed')
        panel.set_tiles('T', [{'id': 'lamp', 'label': 'Lamp', 'state': 'off'}])
        self.assertEqual(panel.set_state('lamp', 'on'), {'ok': True})   # tile id must not clobber the request id
        self.assertEqual(emu.tiles['lamp']['state'], 'on')
        t = threading.Thread(target=lambda: (time.sleep(0.2), emu.press('approve')), daemon=True)
        t.start()
        self.assertEqual(panel.confirm('s-1', 'Sealed?', '', timeout_s=10, poll_s=0.02), 'approve')

    def test_plain_panel_still_works_and_require_sealed_refuses_it(self):
        panel, emu = self._pair(False)
        self.assertTrue(_wait_until(panel.connected))
        self.assertEqual(panel.channel, 'plain')
        self.assertTrue(panel.info()['touch'])
        strict, emu2 = self._pair(False, require_sealed=True)
        time.sleep(0.5)
        self.assertFalse(strict.connected())
