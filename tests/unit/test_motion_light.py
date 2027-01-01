from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
os.environ.setdefault("OPENBRIDGE_REPO", str(REPO_ROOT))

from scripts_w6 import motion_light  # noqa: E402


def _clock(sleep):
    """`time` for motion_light alone: patching `time.sleep` itself also catches threads left by other tests."""
    clock = MagicMock(wraps=time)
    clock.sleep = sleep
    return clock


class _FakeTimer:
    """Deterministic stand-in for threading.Timer that captures delay and args."""

    def __init__(self, interval: float, function, args=None, kwargs=None) -> None:
        self.interval = interval
        self.function = function
        self.args = tuple(args or ())
        self.kwargs = dict(kwargs or {})
        self.daemon = False
        self.started = False
        self.cancelled = False

    def start(self) -> None:
        self.started = True

    def cancel(self) -> None:
        self.cancelled = True

    def fire(self) -> None:
        if not self.cancelled:
            self.function(*self.args, **self.kwargs)


class _FakeSocket:
    """In-memory fake socket for MQTT/Tuya TCP tests."""

    def __init__(self, recv_chunks: list[bytes | Exception] | None = None) -> None:
        self._chunks = list(recv_chunks or [])
        self.sent: list[bytes] = []
        self.closed = False
        self.timeout: float | None = None

    def settimeout(self, t: float | None) -> None:
        self.timeout = t

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)

    def recv(self, n: int) -> bytes:
        if not self._chunks:
            return b""
        item = self._chunks[0]
        if isinstance(item, Exception):
            self._chunks.pop(0)
            raise item
        if len(item) <= n:
            return self._chunks.pop(0)
        self._chunks[0] = item[n:]
        return item[:n]

    def close(self) -> None:
        self.closed = True


def _sample_link(secret: str = "a1b2c3d4e5f60718") -> dict:
    return {
        "device_id": motion_light.TARGET_DEVICE_ID,
        "label": motion_light.TARGET_LABEL,
        "ip": "192.168.1.50",
        "local_key": secret,
        "version": "3.1",
    }


class TestMotionLightHardening(unittest.TestCase):
    def test_format_exc_safe_includes_errno_winerror_scrubs_secret_and_truncates(self) -> None:
        secret = "a1b2c3d4e5f60718"
        secret_upper = secret.upper()
        long_tail = "x" * 220
        exc = ConnectionResetError(10054, f"Reset key={secret} dup={secret_upper} {long_tail}")
        exc.winerror = 10054

        formatted = motion_light._format_exc_safe(exc, secret=secret)

        self.assertTrue(formatted.startswith("ConnectionResetError errno=10054 winerror=10054: "))
        self.assertNotIn(secret, formatted)
        self.assertNotIn(secret_upper, formatted)
        self.assertIn("***", formatted)
        _, msg_part = formatted.split(": ", 1)
        self.assertEqual(len(msg_part), 160)

    def test_format_exc_safe_scrubs_hex_encoded_secret(self) -> None:
        secret = "MySecretLocalKey"
        secret_hex = secret.encode("utf-8").hex()
        exc = RuntimeError(f"auth failed raw={secret} hex={secret_hex}")

        formatted = motion_light._format_exc_safe(exc, secret=secret)

        self.assertNotIn(secret, formatted)
        self.assertNotIn(secret_hex, formatted)
        self.assertEqual(formatted.count("***"), 2)

    def test_turn_off_retries_with_exponential_backoff_and_gives_up(self) -> None:
        timers: list[_FakeTimer] = []
        logs: list[str] = []

        def make_timer(interval, fn, args=None, kwargs=None):
            t = _FakeTimer(interval, fn, args=args, kwargs=kwargs)
            timers.append(t)
            return t

        with patch.object(motion_light.threading, "Timer", side_effect=make_timer), \
             patch.object(motion_light, "_log", side_effect=logs.append):
            ctrl = motion_light.MotionLightController(off_delay_s=10.0, max_off_retries=5)
            with patch.object(ctrl, "_run_tuya", return_value=(False, True)):
                ctrl._gen = 1
                ctrl._is_on = True
                ctrl._maybe_on = True

                # Initial expiration + 5 retries -> 6th failure gives up
                ctrl._on_timer_fire(1)
                for _ in range(5):
                    timers[-1].fire()

        self.assertEqual([t.interval for t in timers], [5.0, 10.0, 20.0, 40.0, 60.0])
        retry_logs = [m for m in logs if m.startswith("TURN_OFF_RETRY ")]
        self.assertEqual(len(retry_logs), 5)
        self.assertIn("retry=1/5 delay=5s", retry_logs[0])
        self.assertIn("retry=2/5 delay=10s", retry_logs[1])
        self.assertIn("retry=3/5 delay=20s", retry_logs[2])
        self.assertIn("retry=4/5 delay=40s", retry_logs[3])
        self.assertIn("retry=5/5 delay=60s", retry_logs[4])
        self.assertTrue(any("TURN_OFF_GAVE_UP" in m for m in logs))
        self.assertFalse(ctrl._maybe_on)
        self.assertIsNone(ctrl._timer)

    def test_new_motion_supersedes_pending_turn_off_retry_and_resets_counter(self) -> None:
        timers: list[_FakeTimer] = []

        def make_timer(interval, fn, args=None, kwargs=None):
            t = _FakeTimer(interval, fn, args=args, kwargs=kwargs)
            timers.append(t)
            return t

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_sched = Path(tmpdir) / "missing_motion_schedule.json"
            with patch.object(motion_light, "schedule_path", return_value=missing_sched), \
                 patch.object(
                     motion_light,
                     "load_schedule",
                     return_value={"enabled": True, "off_delay_s": 10.0, "quiet_windows": [], "quiet_days": []},
                 ), \
                 patch.object(motion_light, "is_allowed", return_value=(True, "ok")), \
                 patch.object(motion_light.threading, "Timer", side_effect=make_timer), \
                 patch.object(motion_light, "_log"):
                ctrl = motion_light.MotionLightController(off_delay_s=10.0, max_off_retries=5)
                with patch.object(ctrl, "_run_tuya", return_value=(False, True)):
                    ctrl._gen = 1
                    ctrl._is_on = True
                    ctrl._on_timer_fire(1)

                    self.assertEqual(ctrl._off_retries, 1)
                    retry_timer = timers[-1]
                    self.assertEqual(retry_timer.interval, 5.0)
                    self.assertFalse(retry_timer.cancelled)

                    # New motion supersedes retry and resets retry counter
                    ctrl.on_motion()

                    self.assertEqual(ctrl._gen, 2)
                    self.assertEqual(ctrl._off_retries, 0)
                    self.assertTrue(retry_timer.cancelled)
                    self.assertEqual(timers[-1].interval, 10.0)
                    self.assertEqual(timers[-1].args, (2,))

                # Stale timer callback for gen=1 must be ignored
                calls: list[str] = []
                with patch.object(ctrl, "_run_tuya", side_effect=lambda cmd: (calls.append(cmd) or (True, False))):
                    ctrl._on_timer_fire(1)
                self.assertEqual(calls, [])

    def test_new_motion_retries_turn_on_when_only_maybe_on(self) -> None:
        timers: list[_FakeTimer] = []
        calls: list[str] = []

        class _ImmediateThread:
            def __init__(self, target, args=(), daemon=True):
                self.target = target
                self.args = args

            def start(self):
                self.target(*self.args)

        def make_timer(interval, fn, args=None, kwargs=None):
            t = _FakeTimer(interval, fn, args=args, kwargs=kwargs)
            timers.append(t)
            return t

        with tempfile.TemporaryDirectory() as tmpdir:
            missing_sched = Path(tmpdir) / "missing_motion_schedule.json"
            with patch.object(motion_light, "schedule_path", return_value=missing_sched), \
                 patch.object(
                     motion_light,
                     "load_schedule",
                     return_value={"enabled": True, "off_delay_s": 10.0, "quiet_windows": [], "quiet_days": []},
                 ), \
                 patch.object(motion_light, "is_allowed", return_value=(True, "ok")), \
                 patch.object(motion_light.threading, "Timer", side_effect=make_timer), \
                 patch.object(motion_light.threading, "Thread", _ImmediateThread), \
                 patch.object(motion_light, "_log"):
                ctrl = motion_light.MotionLightController(off_delay_s=10.0)
                ctrl._is_on = False
                ctrl._maybe_on = True
                with patch.object(ctrl, "_run_tuya", side_effect=lambda cmd: (calls.append(cmd) or (True, False))):
                    ctrl.on_motion()

        self.assertEqual(calls, ["turn_on"])
        self.assertTrue(ctrl._is_on)
        self.assertFalse(ctrl._maybe_on)

    def test_ambiguous_turn_on_oserror_sets_maybe_on_and_executes_safety_turn_off(self) -> None:
        timers: list[_FakeTimer] = []
        logs: list[str] = []
        sleeps: list[float] = []
        commands: list[str] = []
        secret = "deadbeef01234567"

        def make_timer(interval, fn, args=None, kwargs=None):
            t = _FakeTimer(interval, fn, args=args, kwargs=kwargs)
            timers.append(t)
            return t

        def fake_command(_dev, cmd_name):
            commands.append(cmd_name)
            if cmd_name == "turn_on":
                err = OSError(10054, f"connection lost local_key={secret}")
                err.winerror = 10054
                raise err
            return {"verified": True}

        with patch.object(motion_light.threading, "Timer", side_effect=make_timer), \
             patch.object(motion_light, "_log", side_effect=logs.append), \
             patch.object(motion_light, "time", _clock(sleeps.append)), \
             patch.object(motion_light, "owner_links", return_value=[_sample_link(secret)]), \
             patch.object(motion_light, "build_tuya_device", return_value=object()), \
             patch.object(motion_light, "tuya_error_guide", return_value=None), \
             patch.object(motion_light, "command", side_effect=fake_command):
            ctrl = motion_light.MotionLightController(off_delay_s=10.0)
            ctrl._gen = 1
            ctrl._turning_on = True
            ctrl._turn_on_worker(1)

            self.assertEqual(commands, ["turn_on", "turn_on"])
            self.assertEqual(sleeps, [0.8])
            self.assertFalse(ctrl._is_on)
            self.assertTrue(ctrl._maybe_on)
            self.assertEqual(len(timers), 1)
            self.assertEqual(timers[0].interval, 10.0)
            self.assertTrue(all(secret not in m for m in logs))
            self.assertTrue(any("TUYA_ERR turn_on" in m and "errno=10054" in m and "***" in m for m in logs))

            # Safety timer fires and turns off the potentially-on relay
            timers[0].fire()

        self.assertEqual(commands, ["turn_on", "turn_on", "turn_off"])
        self.assertFalse(ctrl._is_on)
        self.assertFalse(ctrl._maybe_on)

    def test_non_ambiguous_config_error_returns_false_false_no_retry_no_turn_off(self) -> None:
        timers: list[_FakeTimer] = []
        sleeps: list[float] = []
        cmd_mock = MagicMock()

        def make_timer(interval, fn, args=None, kwargs=None):
            t = _FakeTimer(interval, fn, args=args, kwargs=kwargs)
            timers.append(t)
            return t

        with patch.object(motion_light.threading, "Timer", side_effect=make_timer), \
             patch.object(motion_light, "time", _clock(sleeps.append)), \
             patch.object(motion_light, "owner_links", return_value=[]), \
             patch.object(motion_light, "command", cmd_mock), \
             patch.object(motion_light, "tuya_error_guide", return_value=None), \
             patch.object(motion_light, "_log"):
            ctrl = motion_light.MotionLightController(off_delay_s=10.0)
            self.assertEqual(ctrl._run_tuya("turn_on"), (False, False))
            self.assertEqual(sleeps, [])
            cmd_mock.assert_not_called()

            ctrl._gen = 1
            ctrl._turning_on = True
            ctrl._schedule_off(1)
            ctrl._turn_on_worker(1)

            self.assertFalse(ctrl._is_on)
            self.assertFalse(ctrl._maybe_on)
            self.assertTrue(timers[0].cancelled)
            ctrl._on_timer_fire(1)
            cmd_mock.assert_not_called()

    def test_corrupt_schedule_falls_back_cleanly_and_logs_once_per_signature(self) -> None:
        logs: list[str] = []

        with tempfile.TemporaryDirectory() as tmpdir:
            sched_file = Path(tmpdir) / "motion_schedule.json"
            sched_file.write_text("{corrupt json", encoding="utf-8")

            with patch.object(motion_light, "schedule_path", return_value=sched_file), \
                 patch.object(
                     motion_light,
                     "load_schedule",
                     side_effect=lambda p: json.loads(Path(p).read_text(encoding="utf-8")),
                 ), \
                 patch.object(motion_light, "_log", side_effect=logs.append):
                ctrl = motion_light.MotionLightController(off_delay_s=12.0)

                # First read: corrupt -> safe default + single SCHEDULE_ERR
                s1 = ctrl._current_schedule()
                self.assertEqual(
                    s1,
                    {"enabled": True, "off_delay_s": 12.0, "quiet_windows": [], "quiet_days": []},
                )
                self.assertEqual(sum(1 for m in logs if m.startswith("SCHEDULE_ERR ")), 1)

                # Same (exists, mtime_ns) -> no duplicate SCHEDULE_ERR
                s2 = ctrl._current_schedule()
                self.assertEqual(s2, s1)
                self.assertEqual(sum(1 for m in logs if m.startswith("SCHEDULE_ERR ")), 1)

                # Write valid schedule with bumped mtime -> loads cleanly
                sched_file.write_text(
                    json.dumps({"enabled": True, "off_delay_s": 25, "quiet_windows": [], "quiet_days": ["sun"]}),
                    encoding="utf-8",
                )
                st = sched_file.stat()
                os.utime(sched_file, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
                s3 = ctrl._current_schedule()
                self.assertEqual(s3["quiet_days"], ["sun"])
                self.assertEqual(ctrl.off_delay_s, 25.0)

                # Corrupt off_delay_s with new mtime -> falls back to previous valid schedule, logs once
                sched_file.write_text(
                    json.dumps({"enabled": True, "off_delay_s": "not-a-float"}),
                    encoding="utf-8",
                )
                st2 = sched_file.stat()
                os.utime(sched_file, ns=(st2.st_atime_ns, st2.st_mtime_ns + 2_000_000))
                s4 = ctrl._current_schedule()
                self.assertEqual(s4, s3)
                self.assertEqual(ctrl.off_delay_s, 25.0)
                self.assertEqual(sum(1 for m in logs if m.startswith("SCHEDULE_ERR ")), 2)

                # Same corrupt signature -> no duplicate SCHEDULE_ERR
                ctrl._current_schedule()
                self.assertEqual(sum(1 for m in logs if m.startswith("SCHEDULE_ERR ")), 2)

    def test_run_health_check_pass_and_fail(self) -> None:
        secret = "0011223344556677"
        link = _sample_link(secret)
        cmd_mock = MagicMock()

        def pass_connect(addr, timeout=None):
            host, port = addr
            if port == motion_light.MQTT_PORT:
                return _FakeSocket([b"\x20\x02\x00\x00"])
            if host == link["ip"] and port == 6668:
                return _FakeSocket()
            raise AssertionError(f"Unexpected address: {addr}")

        def fail_tuya_connect(addr, timeout=None):
            _, port = addr
            if port == motion_light.MQTT_PORT:
                return _FakeSocket([b"\x20\x02\x00\x00"])
            raise OSError(111, f"refused secret={secret}")

        with tempfile.TemporaryDirectory() as tmpdir:
            sched_file = Path(tmpdir) / "motion_schedule.json"
            with patch.object(motion_light, "owner_links", return_value=[link]), \
                 patch.object(motion_light, "schedule_path", return_value=sched_file), \
                 patch.object(
                     motion_light,
                     "load_schedule",
                     return_value={"enabled": True, "off_delay_s": 10, "quiet_windows": [], "quiet_days": []},
                 ), \
                 patch.object(motion_light, "command", cmd_mock):
                buf = io.StringIO()
                with patch.object(motion_light.socket, "create_connection", side_effect=pass_connect), \
                     contextlib.redirect_stdout(buf):
                    rc = motion_light.run_health_check()
                out = buf.getvalue()
                payload = json.loads(out)
                self.assertEqual(rc, 0)
                self.assertTrue(payload["ok"])
                self.assertTrue(all(check["ok"] for check in payload["checks"].values()))
                self.assertNotIn(secret, out)
                cmd_mock.assert_not_called()

                buf_fail = io.StringIO()
                with patch.object(motion_light.socket, "create_connection", side_effect=fail_tuya_connect), \
                     contextlib.redirect_stdout(buf_fail):
                    rc_fail = motion_light.run_health_check()
                out_fail = buf_fail.getvalue()
                payload_fail = json.loads(out_fail)
                self.assertEqual(rc_fail, 1)
                self.assertFalse(payload_fail["ok"])
                self.assertFalse(payload_fail["checks"]["tuya_tcp"]["ok"])
                self.assertNotIn(secret, out_fail)
                self.assertIn("***", out_fail)
                cmd_mock.assert_not_called()

    def test_shutdown_cancels_active_timer_and_stop_event_exits_mqtt_loop(self) -> None:
        timers: list[_FakeTimer] = []

        def make_timer(interval, fn, args=None, kwargs=None):
            t = _FakeTimer(interval, fn, args=args, kwargs=kwargs)
            timers.append(t)
            return t

        with patch.object(motion_light.threading, "Timer", side_effect=make_timer):
            ctrl = motion_light.MotionLightController(off_delay_s=10.0)
            ctrl._schedule_off(1)
            self.assertIsNotNone(ctrl._timer)
            active_timer = timers[-1]
            ctrl.shutdown()
            self.assertTrue(active_timer.cancelled)
            self.assertIsNone(ctrl._timer)

        stop_event = threading.Event()
        shutdown_called = threading.Event()
        orig_shutdown = ctrl.shutdown

        def spy_shutdown() -> None:
            orig_shutdown()
            shutdown_called.set()

        class _TimeoutThenStopSocket(_FakeSocket):
            def recv(self, n: int) -> bytes:
                if self._chunks:
                    return super().recv(n)
                stop_event.set()
                raise socket.timeout("poll")

        fake_sock = _TimeoutThenStopSocket([b"\x20\x02\x00\x00"])
        with patch.object(ctrl, "shutdown", side_effect=spy_shutdown), \
             patch.object(motion_light, "_log"), \
             patch.object(motion_light.socket, "create_connection", return_value=fake_sock):
            motion_light._run_mqtt_loop(ctrl, stop_event=stop_event)

        self.assertTrue(fake_sock.closed)
        self.assertTrue(shutdown_called.is_set())

        # Verify stop_event interrupts retry wait cleanly
        stop_event2 = threading.Event()
        with patch.object(motion_light, "_log"), \
             patch.object(
                 motion_light.socket,
                 "create_connection",
                 side_effect=OSError(111, "broker down"),
             ):
            t = threading.Thread(target=motion_light._run_mqtt_loop, args=(ctrl, stop_event2), daemon=True)
            t.start()
            time.sleep(0.05)
            stop_event2.set()
            t.join(timeout=1.5)
            self.assertFalse(t.is_alive())

    def test_test_cycle_unpacks_run_tuya_tuple(self) -> None:
        with patch.object(motion_light, "time", _clock(MagicMock())), \
             patch.object(motion_light, "_log"):
            ctrl = motion_light.MotionLightController(off_delay_s=2.0)
            with patch.object(ctrl, "_run_tuya", return_value=(True, False)):
                self.assertEqual(ctrl.test_cycle(), 0)
            with patch.object(ctrl, "_run_tuya", side_effect=lambda cmd: (cmd == "turn_on", cmd == "turn_off")):
                self.assertEqual(ctrl.test_cycle(), 1)


class TestMotionLightNeverStaysOn(unittest.TestCase):
    """The light the automation switched on must be switched off again, whatever happens."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name) / "motion_light_state.json"
        self.calls: list[str] = []
        for p in (
            patch.object(motion_light, "schedule_path", return_value=Path(tmp.name) / "missing.json"),
            patch.object(motion_light, "is_allowed", return_value=(True, "ok")),
            patch.object(motion_light, "_log"),
            patch.object(motion_light, "_emit_event"),
        ):
            p.start()
            self.addCleanup(p.stop)

    def _ctrl(self, run=None, **kwargs):
        ctrl = motion_light.MotionLightController(off_delay_s=60.0, state_path=self.state, **kwargs)
        ctrl._run_tuya = run or (lambda cmd: (self.calls.append(cmd) or (True, False)))
        self.addCleanup(lambda: ctrl._timer and ctrl._timer.cancel())
        return ctrl

    def _wait(self, predicate, what: str) -> None:
        deadline = time.monotonic() + 5
        while not predicate():
            self.assertLess(time.monotonic(), deadline, what)
            time.sleep(0.005)

    def test_shutdown_turns_off_a_light_it_turned_on(self) -> None:
        ctrl = self._ctrl()
        ctrl.on_motion()
        self._wait(lambda: ctrl._is_on, "light never on")
        self.assertTrue(self.state.exists())
        ctrl.shutdown()
        ctrl.shutdown()   # main() and the MQTT loop both call it
        self.assertEqual(self.calls, ["turn_on", "turn_off"])
        self.assertFalse(self.state.exists())

    def test_shutdown_leaves_alone_a_light_it_did_not_turn_on(self) -> None:
        self._ctrl().shutdown()
        self.assertEqual(self.calls, [])

    def test_shutdown_refuses_a_turn_on_still_waiting_for_the_socket(self) -> None:
        sent: list[str] = []
        with patch.object(motion_light, "owner_links", return_value=[_sample_link()]), \
             patch.object(motion_light, "build_tuya_device", return_value=object()), \
             patch.object(motion_light, "command", side_effect=lambda _d, c: sent.append(c) or {"verified": True}):
            ctrl = motion_light.MotionLightController(off_delay_s=60.0, state_path=self.state)
            ctrl._tuya_lock.acquire()
            ctrl.on_motion()
            stopper = threading.Thread(target=ctrl.shutdown)
            stopper.start()
            self._wait(lambda: ctrl._stopped, "shutdown did not start")
            ctrl._tuya_lock.release()
            stopper.join(5)
            self._wait(lambda: not ctrl._turning_on, "turn_on worker stuck")
        self.assertEqual(sent, ["turn_off"])

    def test_start_after_power_cut_turns_the_light_off(self) -> None:
        for answer in (True, None):   # still on, or socket not answering yet
            self.state.write_text('{"pending_off": true}', encoding="utf-8")
            with self.subTest(answer=answer), patch.object(motion_light, "_read_is_on", return_value=answer):
                self.calls.clear()
                ctrl = self._ctrl()
                ctrl.recover_pending()
                self.assertIsNotNone(ctrl._timer)
                ctrl._timer.cancel()
                ctrl._on_timer_fire(ctrl._gen)
                self.assertEqual(self.calls, ["turn_off"])
                self.assertFalse(self.state.exists())

    def test_start_does_not_touch_a_light_that_is_off_or_owner_controlled(self) -> None:
        with patch.object(motion_light, "_read_is_on", return_value=True) as read:
            ctrl = self._ctrl()
            ctrl.recover_pending()   # no record: somebody else switched it on
            read.assert_not_called()
            self.assertIsNone(ctrl._timer)
        self.state.write_text('{"pending_off": true}', encoding="utf-8")
        with patch.object(motion_light, "_read_is_on", return_value=False):
            ctrl = self._ctrl()
            ctrl.recover_pending()
        self.assertIsNone(ctrl._timer)
        self.assertFalse(self.state.exists())

    def test_motion_during_the_off_send_turns_the_light_back_on(self) -> None:
        off_started, release = threading.Event(), threading.Event()
        wire = threading.Lock()

        def run(cmd: str) -> tuple[bool, bool]:
            with wire:
                self.calls.append(cmd)
                if cmd == "turn_off":
                    off_started.set()
                    release.wait(5)
                return (True, False)

        ctrl = self._ctrl(run)
        ctrl._gen, ctrl._is_on = 1, True
        off = threading.Thread(target=ctrl._on_timer_fire, args=(1,))
        off.start()
        self.assertTrue(off_started.wait(5))
        ctrl.on_motion()
        release.set()
        off.join(5)
        self._wait(lambda: not ctrl._turning_on, "turn_on worker stuck")
        self.assertEqual(self.calls, ["turn_off", "turn_on"])
        self.assertTrue(ctrl._is_on)
        self.assertIsNotNone(ctrl._timer)
        self.assertTrue(self.state.exists())

    def test_late_off_result_never_hides_a_light_that_is_on_again(self) -> None:
        ctrl = self._ctrl()

        def run(cmd: str) -> tuple[bool, bool]:
            ctrl._run_tuya = lambda _c: (True, False)
            ctrl.on_motion()                       # motion while OFF is on the wire
            self._wait(lambda: not ctrl._turning_on, "turn_on worker stuck")
            return (True, False)                   # OFF result processed after the new ON

        ctrl._run_tuya = run
        ctrl._gen, ctrl._is_on = 1, True
        ctrl._on_timer_fire(1)
        self.assertTrue(ctrl._is_on)

    def test_abandoned_off_retries_do_not_block_the_next_motion(self) -> None:
        ctrl = self._ctrl(lambda cmd: (self.calls.append(cmd) or (cmd == "turn_on", cmd != "turn_on")), max_off_retries=0)
        ctrl._gen, ctrl._is_on = 1, True
        ctrl._mark_pending()
        ctrl._on_timer_fire(1)
        self.assertFalse(ctrl._is_on)
        self.assertTrue(self.state.exists())       # still owed: kept for the recheck and for a restart
        ctrl.on_motion()
        self._wait(lambda: ctrl._is_on, "motion was treated as a repeat")
        self.assertEqual(self.calls, ["turn_off", "turn_on"])

    def test_abandoned_off_is_rechecked_later_without_new_motion(self) -> None:
        ctrl = self._ctrl(lambda cmd: (False, True), max_off_retries=0)
        ctrl._gen, ctrl._is_on = 1, True
        ctrl._mark_pending()
        ctrl._on_timer_fire(1)
        self.assertFalse(ctrl.recheck_due(time.monotonic()))
        self.assertTrue(ctrl.recheck_due(time.monotonic() + motion_light.OFF_RECHECK_S + 1))
        with patch.object(motion_light, "_read_is_on", return_value=True):
            ctrl.recover_pending()
        self.assertIsNotNone(ctrl._timer)

    def test_read_is_on_reads_the_switch_and_never_guesses(self) -> None:
        dev = MagicMock()
        with patch.object(motion_light, "owner_links", return_value=[_sample_link()]), \
             patch.object(motion_light, "build_tuya_device", return_value=dev):
            for dps, expected in (({"1": True}, True), ({"1": False}, False), ({"9": 0}, None)):
                dev.dps.return_value = dps
                self.assertIs(motion_light._read_is_on(), expected)
            dev.dps.side_effect = OSError("down")
            self.assertIsNone(motion_light._read_is_on())

    def test_relocate_links_called_rate_limited_and_retries_on_new_ip(self) -> None:
        old_link = _sample_link()
        new_link = dict(old_link, ip="192.168.1.77")
        current = {"link": old_link}
        seen_ips: list[str] = []

        def fake_build(link):
            seen_ips.append(link["ip"])
            return link["ip"]

        def fake_cmd(ip, _cmd):
            if ip == "192.168.1.50":
                raise OSError("Tuya device did not answer: Network Error: Device Unreachable")
            return {"verified": True}

        def fake_relocate(timeout=8.0):
            current["link"] = new_link
            return ["Lumière Couloir"]

        with patch.object(motion_light, "owner_links", side_effect=lambda: [current["link"]]), \
             patch.object(motion_light, "build_tuya_device", side_effect=fake_build), \
             patch.object(motion_light, "command", side_effect=fake_cmd), \
             patch.object(motion_light, "relocate_links", side_effect=fake_relocate) as reloc:
            ctrl = self._ctrl()
            ctrl._run_tuya = motion_light.MotionLightController._run_tuya.__get__(ctrl, motion_light.MotionLightController)
            ok, amb = ctrl._run_tuya("turn_on")
            self.assertEqual((ok, amb), (True, False))
            self.assertEqual(seen_ips, ["192.168.1.50", "192.168.1.77"])
            self.assertEqual(reloc.call_count, 1)
            # Second unreachable error inside cooldown must not re-scan LAN.
            current["link"] = old_link
            with patch.object(motion_light, "time", _clock(MagicMock())):
                ok2, amb2 = ctrl._run_tuya("turn_on")
            self.assertEqual((ok2, amb2), (False, True))
            self.assertEqual(reloc.call_count, 1)

    def test_recheck_unreachable_defers_without_retry_storm(self) -> None:
        self.state.write_text('{"pending_off": true}', encoding="utf-8")
        with patch.object(motion_light, "_read_is_on", return_value=None), \
             patch.object(motion_light, "relocate_links", return_value=[]) as reloc:
            ctrl = self._ctrl()
            ctrl.recover_pending(from_recheck=True)
            self.assertIsNone(ctrl._timer)
            self.assertTrue(self.state.exists())
            self.assertFalse(ctrl.recheck_due(time.monotonic()))
            self.assertTrue(ctrl.recheck_due(time.monotonic() + motion_light.OFF_RECHECK_S + 1))
            self.assertEqual(reloc.call_count, 1)

    def test_motion_burst_during_turn_on_still_gets_full_off_delay(self) -> None:
        on_gate = threading.Event()
        on_entered = threading.Event()

        def run(cmd: str) -> tuple[bool, bool]:
            self.calls.append(cmd)
            if cmd == "turn_on":
                on_entered.set()
                on_gate.wait(5)
            return (True, False)

        ctrl = self._ctrl(run)
        created_timers: list[_FakeTimer] = []

        def fake_timer(interval, fn, args=()):
            t = _FakeTimer(interval, fn, args)
            created_timers.append(t)
            return t

        with patch.object(motion_light.threading, "Timer", side_effect=fake_timer):
            ctrl.on_motion()
            self.assertTrue(on_entered.wait(5))
            ctrl.on_motion()  # burst repeat increments _gen while turn_on is in flight
            ctrl.on_motion()
            count_before_release = len(created_timers)
            on_gate.set()
            self._wait(lambda: not ctrl._turning_on, "turn_on worker stuck")
        self.assertGreater(len(created_timers), count_before_release)
        self.assertEqual(created_timers[-1].args, (ctrl._gen,))
        self.assertTrue(all(t.cancelled for t in created_timers[:-1]))
        self.assertFalse(created_timers[-1].cancelled)


if __name__ == "__main__":
    unittest.main()
