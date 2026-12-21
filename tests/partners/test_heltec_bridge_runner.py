# SPDX-License-Identifier: Apache-2.0
"""Heltec runtime bridge runner tests (fake sealed bridge, no hardware)."""
import unittest


class FakeBridge:
    """Minimal HeltecLoraBridge stand-in: connected, two RX packets on first poll."""

    def __init__(self, psk, bind_ip, port=9876, require_sealed=True):
        self.psk = psk
        self.bind_ip = bind_ip
        self.port = port
        self.started = False
        self.stopped = False
        self._polls = 0
        self.last_error = ''

    def start(self):
        self.started = True
        return self

    def stop(self):
        self.stopped = True

    def connected(self):
        return self.started and not self.stopped

    def info(self):
        return {'board': 'heltec_wifi_lora_32_v4_r8', 'chip': 'esp32s3', 'led': False,
                'vbat_mv': 3700, 'fw': 'ob-heltec-0.1', 'transport': 'wifi'}

    def lora_status(self):
        return {'freq_hz': 868000000, 'sf': 9, 'bw_khz': 125, 'cr': 5, 'sx_power_dbm': 10,
                'sx1262_ok': True, 'fem_chip': 'KCT8103L', 'sync_mode': 'private',
                'preamble_len': 8, 'tx_count': 0, 'rx_count': 0}

    def lora_poll(self):
        self._polls += 1
        if self._polls == 1:
            return [
                {'rssi': -70, 'snr_x4': 24, 'payload_b64': 'aGVsbG8='},
                {'rssi': -72, 'snr_x4': 20, 'payload_b64': 'd29ybGQ='},
            ]
        return []

    def call(self, method, params=None, timeout=None):
        if method == 'lora.diag':
            return {'sync_mode': 'private'}
        raise AssertionError(f'unexpected call {method!r}')


class FlakyBridge(FakeBridge):
    """info() fails on the first call, then works (ingest must retry)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._info_calls = 0

    def info(self):
        self._info_calls += 1
        if self._info_calls == 1:
            raise RuntimeError('transient link drop')
        return super().info()


class RunnerTests(unittest.TestCase):
    def test_requires_psk(self):
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        with self.assertRaises(ValueError):
            HeltecBridgeRunner('', '127.0.0.1', port=19876, bridge_factory=FakeBridge)

    def test_runner_ingests_facts_and_rx_packets_then_stops(self):
        from src.fabric.registry import Registry
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        reg = Registry()
        made = {}

        def factory(psk, bind_ip, port=9876, require_sealed=True):
            bridge = FakeBridge(psk, bind_ip, port=port, require_sealed=require_sealed)
            made['bridge'] = bridge
            return bridge

        runner = HeltecBridgeRunner('test-psk', '127.0.0.1', port=19876,
                                    registry=reg, salt=b'\x01' * 32,
                                    serial='HELTEC-V4R8', poll_interval_s=0.01,
                                    bridge_factory=factory)
        runner.start()
        try:
            self.assertTrue(runner.wait_for_packets(2, timeout_s=5.0))
            health = runner.health()
            self.assertTrue(health['connected'])
            self.assertEqual(health['packets_ingested'], 2)
            self.assertEqual(health['ingest_status'], 'OK')
        finally:
            runner.stop()
        self.assertTrue(made['bridge'].stopped)
        snap = reg.snapshot()
        self.assertEqual(len(snap['devices']), 1)
        self.assertEqual(snap['devices'][0]['label'], 'Heltec WiFi LoRa 32 V4R8')

    def test_ingest_retries_after_transient_failure(self):
        from src.fabric.registry import Registry
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        runner = HeltecBridgeRunner('test-psk', '127.0.0.1', port=19877,
                                    registry=Registry(), salt=b'\x02' * 32,
                                    serial='HELTEC-V4R8', poll_interval_s=0.01,
                                    bridge_factory=lambda p, h, port=9876, require_sealed=True: FlakyBridge(p, h, port=port))
        runner.start()
        try:
            self.assertTrue(runner.wait_for_packets(2, timeout_s=5.0))
            self.assertEqual(runner.health()['ingest_status'], 'OK')
        finally:
            runner.stop()

    def test_whitespace_psk_refused(self):
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        with self.assertRaises(ValueError):
            HeltecBridgeRunner('   ', '127.0.0.1', port=19878, bridge_factory=FakeBridge)


class OracleFixRunnerTests(unittest.TestCase):
    """Regression tests for the 2026-12-21 independent oracle findings."""

    def test_psk_is_stripped_and_port_validated(self):
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        for bad_port in (0, -1, 99999, True):
            with self.assertRaises(ValueError):
                HeltecBridgeRunner('test-psk', '127.0.0.1', port=bad_port, bridge_factory=FakeBridge)
        runner = HeltecBridgeRunner(' ok-psk ', '127.0.0.1', port=19882, bridge_factory=FakeBridge)
        self.assertEqual(runner.psk, 'ok-psk')

    def test_health_survives_exploding_connected_and_redacts_psk(self):
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        class ExplodingConnectedBridge:
            def connected(self):
                raise RuntimeError('link down psk=PSK-SECRET-XYZ-12345')

        runner = HeltecBridgeRunner('PSK-SECRET-XYZ-12345', '127.0.0.1', port=19879,
                                    bridge_factory=FakeBridge)
        runner.bridge = ExplodingConnectedBridge()
        health = runner.health()
        self.assertFalse(health['connected'])
        self.assertNotIn('PSK-SECRET-XYZ-12345', health['last_error'])
        self.assertIn('<redacted>', health['last_error'])

    def test_stop_unblocks_poll_blocked_worker(self):
        import threading
        import time

        from src.fabric.registry import Registry
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        entered = threading.Event()
        release = threading.Event()

        class BlockingBridge(FakeBridge):
            def lora_poll(self):
                entered.set()
                release.wait(timeout=30)
                return []

            def stop(self):
                super().stop()
                release.set()

        runner = HeltecBridgeRunner('test-psk', '127.0.0.1', port=19880,
                                    registry=Registry(), salt=b'\x03' * 32,
                                    poll_interval_s=0.01,
                                    bridge_factory=lambda p, h, port=9876, require_sealed=True:
                                    BlockingBridge(p, h, port=port))
        runner.start()
        try:
            self.assertTrue(entered.wait(timeout=5.0))
            started = time.monotonic()
            runner.stop()
            self.assertLess(time.monotonic() - started, 5.0)
        finally:
            runner.stop()

    def test_malformed_packets_are_not_counted(self):
        import threading

        from src.fabric.registry import Registry
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        class GarbageBridge(FakeBridge):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.poll_cond = threading.Condition()
                self.polls = 0

            def lora_poll(self):
                with self.poll_cond:
                    self.polls += 1
                    self.poll_cond.notify_all()
                return [None, 'str', {}, {'rssi': 'bad'}, {'rssi': float('nan')}, []]

        made = {}

        def factory(psk, bind_ip, port=9876, require_sealed=True):
            bridge = GarbageBridge(psk, bind_ip, port=port)
            made['bridge'] = bridge
            return bridge

        runner = HeltecBridgeRunner('test-psk', '127.0.0.1', port=19881,
                                    registry=Registry(), salt=b'\x04' * 32,
                                    poll_interval_s=0.01, bridge_factory=factory)
        runner.start()
        try:
            bridge = made['bridge']
            with bridge.poll_cond:
                # Two full polls processed by the (sequential) worker loop:
                # no sleeps, synchronized on observable bridge state.
                self.assertTrue(bridge.poll_cond.wait_for(lambda: bridge.polls >= 2, timeout=5.0))
        finally:
            runner.stop()  # join: worker exit is the happens-before barrier
        self.assertEqual(runner.health()['packets_ingested'], 0)
        # Rejected packets stay observable (framing drift must not be silent):
        # >= 2 polls x 6 garbage packets each.
        self.assertGreaterEqual(runner.health()['packets_dropped'], 12)

    def test_stop_wakes_packet_waiters(self):
        import threading

        from src.runtime.heltec_bridge import HeltecBridgeRunner

        runner = HeltecBridgeRunner('test-psk', '127.0.0.1', port=19883, bridge_factory=FakeBridge)
        outcome = {}

        def waiter():
            outcome['result'] = runner.wait_for_packets(999, timeout_s=30.0)

        thread = threading.Thread(target=waiter, daemon=True)
        thread.start()
        runner.stop()
        thread.join(timeout=5.0)
        self.assertFalse(thread.is_alive())
        self.assertFalse(outcome['result'])

    def test_double_stop_and_restart_are_clean(self):
        from src.fabric.registry import Registry
        from src.runtime.heltec_bridge import HeltecBridgeRunner

        creations = []

        def factory(psk, bind_ip, port=9876, require_sealed=True):
            bridge = FakeBridge(psk, bind_ip, port=port)
            creations.append(bridge)
            return bridge

        runner = HeltecBridgeRunner('test-psk', '127.0.0.1', port=19884,
                                    registry=Registry(), salt=b'\x05' * 32,
                                    poll_interval_s=0.01, bridge_factory=factory)
        runner.start()
        self.assertTrue(runner.wait_for_packets(2, timeout_s=5.0))
        runner.stop()
        runner.stop()  # second stop: no-op, must not raise
        runner.start()  # restart builds a fresh bridge via the factory
        try:
            self.assertEqual(len(creations), 2)
            self.assertTrue(runner.health()['worker_alive'])
        finally:
            runner.stop()
        self.assertFalse(runner.health()['worker_alive'])


if __name__ == '__main__':
    unittest.main()
