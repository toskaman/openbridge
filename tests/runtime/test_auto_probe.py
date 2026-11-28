"""After discovery, Android devices are measured once (read-only) so features such as an exact volume slider are ready.
SIMULATED_VERIFIED: routing world with fake runners."""
import unittest

from src.runtime import auto_probe as AP
from src.runtime import custom_ui as UI
from src.runtime.api_v2 import executor, router
from src.runtime.primitives import Executor
from tests.runtime.test_routing import Clock, world


class AutoProbe(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.server, self.keys = world(self.clock)
        router(self.server).clock = self.clock
        self.probed = []

        def probe(self_, key, params):
            self.probed.append(key)
            self_.__dict__.setdefault('probes', {})[key] = {'ranges': {'media_volume': [0, 15]}}
            return 'VERIFIED', None, None, True, {}
        executor(self.server).RUNNERS = dict(Executor.RUNNERS, device_capabilities=probe)

    def test_each_android_device_is_measured_once(self):
        self.assertEqual(set(AP.pending(self.server)), {self.keys['tv'], self.keys['phone']})
        out = AP.run(self.server)
        self.assertEqual(set(out.values()), {'VERIFIED'})
        self.assertEqual(sorted(self.probed), sorted([self.keys['tv'], self.keys['phone']]))
        self.assertEqual(AP.pending(self.server), [])                 # measured: nothing left
        AP.run(self.server)
        self.assertEqual(len(self.probed), 2)

    def test_generate_waits_for_a_probe_still_running(self):
        import threading
        gate = threading.Event()
        def slow(self_, key, params):
            gate.wait(2)
            self_.__dict__.setdefault('probes', {})[key] = {'ranges': {'media_volume': [0, 15]}}
            return 'VERIFIED', None, None, True, {}
        executor(self.server).RUNNERS = dict(Executor.RUNNERS, device_capabilities=slow)
        t = AP.start(self.server)
        self.assertTrue(t.is_alive())
        threading.Timer(0.2, gate.set).start()
        AP.settle(self.server, timeout=5)
        self.assertFalse(t.is_alive())
        self.assertIn(self.keys['tv'], executor(self.server).probes)

    def test_a_failed_probe_is_not_retried_in_a_loop(self):
        executor(self.server).RUNNERS = dict(Executor.RUNNERS, device_capabilities=lambda *a: ('FAILED', 'x', None, False, {}))
        AP.run(self.server)
        self.assertEqual(AP.pending(self.server), [])                 # tried once this run; Discover again retries
        self.assertNotIn(self.keys['tv'], getattr(executor(self.server), 'probes', {}) or {})

    def test_measured_range_shapes_the_generated_volume_slider(self):
        AP.run(self.server)
        slider = UI._measured(self.server, self.keys['tv'], {'param': 'value', 'min': 0, 'max': 100, 'step': 5})
        self.assertEqual((slider['min'], slider['max'], slider['step']), (0, 15, 1))
        unknown = UI._measured(self.server, 'dev-unknown', {'param': 'value', 'min': 0, 'max': 100, 'step': 5})
        self.assertEqual(unknown['max'], 100)                         # never guessed: the recipe stays as written


if __name__ == '__main__':
    unittest.main()
