"""Cross-platform unit tests for ``scripts_w6.z2m_supervisor``."""

from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from typing import Any
import unittest
from unittest import mock

# Ensure repo root is importable regardless of test runner invocation directory.
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts_w6 import z2m_supervisor as sup


# ---------------------------------------------------------------------------
# Helpers for faking subprocess.Popen
# ---------------------------------------------------------------------------


class FakePopen:
    """Lightweight subprocess.Popen stand-in for deterministic unit tests."""

    def __init__(
        self,
        cmd: list[str],
        *,
        lines: list[str] | None = None,
        returncode: int = 0,
        block_event: threading.Event | None = None,
        pid: int = 42424,
        **kwargs: Any,
    ) -> None:
        self.cmd = cmd
        self.kwargs = kwargs
        self.pid = pid
        self._target_rc = returncode
        self._block_event = block_event
        self.returncode: int | None = None if block_event is not None else returncode
        self.terminated = False
        self.killed = False
        self.signals_sent: list[int] = []
        self.stdout = io.StringIO("".join(f"{ln}\n" for ln in (lines or [])))

    def poll(self) -> int | None:
        if self._block_event is not None and not self._block_event.is_set():
            return None
        if self.returncode is None:
            self.returncode = self._target_rc
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        if self._block_event is not None:
            self._block_event.wait(timeout=timeout)
        if self.returncode is None:
            self.returncode = self._target_rc
        return self.returncode

    def send_signal(self, sig: int) -> None:
        self.signals_sent.append(sig)
        self.terminated = True
        self.returncode = 0
        if self._block_event is not None:
            self._block_event.set()

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = 0
        if self._block_event is not None:
            self._block_event.set()

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9
        if self._block_event is not None:
            self._block_event.set()


# ---------------------------------------------------------------------------
# 1. parse_z2m_serial_port
# ---------------------------------------------------------------------------


class TestParseZ2mSerialPort(unittest.TestCase):
    def test_standard_unquoted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg = tmp_path / "configuration.yaml"
            cfg.write_text("mqtt:\n  server: mqtt://localhost\nserial:\n  port: COM3\n", encoding="utf-8")
            self.assertEqual(sup.parse_z2m_serial_port(cfg), "COM3")

    def test_single_and_double_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg_single = tmp_path / "single.yaml"
            cfg_single.write_text("serial:\n  port: 'COM4'\n", encoding="utf-8")
            self.assertEqual(sup.parse_z2m_serial_port(cfg_single), "COM4")

            cfg_double = tmp_path / "double.yaml"
            cfg_double.write_text('serial:\n  port: "/dev/ttyUSB0"\n', encoding="utf-8")
            self.assertEqual(sup.parse_z2m_serial_port(cfg_double), "/dev/ttyUSB0")

    def test_inline_comment(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg = tmp_path / "comment.yaml"
            cfg.write_text(
                "serial: # coordinator section\n"
                "  adapter: ezsp\n"
                "  port: COM7 # Sonoff Dongle-E\n",
                encoding="utf-8",
            )
            self.assertEqual(sup.parse_z2m_serial_port(cfg), "COM7")

            cfg_quoted = tmp_path / "quoted_comment.yaml"
            cfg_quoted.write_text(
                'serial:\n  port: "COM8" # inline comment\n',
                encoding="utf-8",
            )
            self.assertEqual(sup.parse_z2m_serial_port(cfg_quoted), "COM8")

    def test_crlf_and_tabs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg = tmp_path / "crlf.yaml"
            cfg.write_bytes(b"serial:\r\n\tport: COM9\r\nfrontend:\r\n\tport: 8080\r\n")
            self.assertEqual(sup.parse_z2m_serial_port(cfg), "COM9")

    def test_missing_file_and_no_serial_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            self.assertIsNone(sup.parse_z2m_serial_port(tmp_path / "does_not_exist.yaml"))

            cfg_no_serial = tmp_path / "no_serial.yaml"
            cfg_no_serial.write_text("frontend:\n  port: 8080\n", encoding="utf-8")
            self.assertIsNone(sup.parse_z2m_serial_port(cfg_no_serial))

    def test_empty_port_and_block_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg = tmp_path / "empty_port.yaml"
            cfg.write_text("serial:\n  adapter: ember\nfrontend:\n  port: 8080\n", encoding="utf-8")
            self.assertIsNone(sup.parse_z2m_serial_port(cfg))


# ---------------------------------------------------------------------------
# 2. SingleInstanceLock & is_lock_held
# ---------------------------------------------------------------------------


class TestSingleInstanceLock(unittest.TestCase):
    def test_acquire_block_release_and_is_lock_held(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            lock_path = tmp_path / "locks" / "z2m.lock"
            self.assertIs(sup.is_lock_held(lock_path), False)

            with sup.SingleInstanceLock(lock_path) as lock1:
                self.assertIs(lock1.acquired, True)
                self.assertIs(bool(lock1), True)
                self.assertIs(sup.is_lock_held(lock_path), True)

                lock2 = sup.SingleInstanceLock(lock_path)
                self.assertIs(lock2.acquire(), False)
                self.assertIs(lock2.acquired, False)
                lock2.release()

            # After release, mandatory Windows byte-0 lock is lifted so PID is readable
            # and the lock can be cleanly re-acquired.
            self.assertIs(sup.is_lock_held(lock_path), False)
            self.assertIn(str(os.getpid()), lock_path.read_text(encoding="ascii"))
            with sup.SingleInstanceLock(lock_path) as lock3:
                self.assertIs(lock3.acquired, True)
                self.assertIs(sup.is_lock_held(lock_path), True)


# ---------------------------------------------------------------------------
# 3. BackoffState
# ---------------------------------------------------------------------------


class TestBackoffState(unittest.TestCase):
    def test_exponential_growth_and_cap(self) -> None:
        backoff = sup.BackoffState(base_s=2.0, max_s=60.0, healthy_uptime_s=120.0)
        delays = [backoff.record_exit(uptime_s=5.0) for _ in range(7)]
        self.assertEqual(delays, [2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0])
        self.assertEqual(backoff.failures, 7)

    def test_healthy_uptime_resets_failures(self) -> None:
        backoff = sup.BackoffState(base_s=2.0, max_s=60.0, healthy_uptime_s=120.0)
        backoff.record_exit(uptime_s=1.0)
        backoff.record_exit(uptime_s=1.0)
        backoff.record_exit(uptime_s=1.0)
        self.assertEqual(backoff.failures, 3)

        delay = backoff.record_exit(uptime_s=125.0)
        self.assertEqual(backoff.failures, 0)
        self.assertEqual(delay, 2.0)

        # Subsequent failure starts back at base_s.
        self.assertEqual(backoff.record_exit(uptime_s=3.0), 2.0)
        self.assertEqual(backoff.failures, 1)

    def test_min_delay_respected(self) -> None:
        backoff = sup.BackoffState(base_s=2.0, max_s=60.0, healthy_uptime_s=120.0)
        self.assertEqual(backoff.record_exit(uptime_s=5.0, min_delay_s=5.0), 5.0)
        self.assertEqual(backoff.record_exit(uptime_s=150.0, min_delay_s=7.0), 7.0)


# ---------------------------------------------------------------------------
# 4. RotatingLogWriter
# ---------------------------------------------------------------------------


class TestRotatingLogWriter(unittest.TestCase):
    def test_rollover_and_backup_limit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            log_path = tmp_path / "logs" / "z2m.log"
            with sup.RotatingLogWriter(log_path, max_bytes=40, backups=2) as writer:
                for i in range(6):
                    writer.write_line(f"line-{i:02d}-" + ("x" * 40))

            self.assertTrue(log_path.exists())
            self.assertTrue(Path(f"{log_path}.1").exists())
            self.assertTrue(Path(f"{log_path}.2").exists())
            self.assertFalse(Path(f"{log_path}.3").exists())

    def test_permission_error_defers_rotation_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            log_path = tmp_path / "z2m.log"
            real_replace = os.replace
            fail_state = {"fail": True}

            def flaky_replace(src: Any, dst: Any) -> None:
                if fail_state["fail"]:
                    raise PermissionError("file locked by reader")
                real_replace(src, dst)

            err_buf = io.StringIO()
            with mock.patch.object(os, "replace", side_effect=flaky_replace):
                with contextlib.redirect_stderr(err_buf):
                    with sup.RotatingLogWriter(log_path, max_bytes=30, backups=2) as writer:
                        writer.write_line("a" * 35)
                        writer.write_line("b" * 35)
                        err_output = err_buf.getvalue()
                        self.assertEqual(err_output.count("ROTATION_DEFERRED"), 1)

                        # Once lock clears, next write completes deferred rotation.
                        fail_state["fail"] = False
                        writer.write_line("c" * 10)

            self.assertTrue(Path(f"{log_path}.1").exists())
            rotated_text = Path(f"{log_path}.1").read_text(encoding="utf-8")
            self.assertIn("a" * 35, rotated_text)
            self.assertIn("b" * 35, rotated_text)


# ---------------------------------------------------------------------------
# 5. wait_for_serial_port
# ---------------------------------------------------------------------------


class TestWaitForSerialPort(unittest.TestCase):
    def test_missing_to_busy_to_ready(self) -> None:
        stop_event = threading.Event()
        probes = iter(["MISSING", "MISSING", "BUSY", "READY"])
        logs: list[str] = []
        sleeps: list[float] = []

        ok = sup.wait_for_serial_port(
            "COM3",
            stop_event,
            logs.append,
            list_ports_fn=lambda: ["COM1"],
            detect_cp210x_fn=lambda: [],
            probe_fn=lambda _p: next(probes),
            sleep_fn=sleeps.append,
            monotonic_fn=lambda: 100.0,
        )

        self.assertIs(ok, True)
        self.assertEqual(sleeps, [2.0, 5.0, 10.0])
        # Only logs on state change (MISSING once, BUSY once, READY once).
        self.assertTrue(any(msg.startswith("SERIAL_MISSING port=COM3") for msg in logs))
        self.assertTrue(any(msg == "SERIAL_BUSY port=COM3" for msg in logs))
        self.assertTrue(any(msg == "SERIAL_READY port=COM3" for msg in logs))
        self.assertEqual(sum(1 for msg in logs if msg.startswith("SERIAL_MISSING")), 1)

    def test_com_port_mismatch_logged_without_mutating_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg_file = tmp_path / "configuration.yaml"
            original_text = "serial:\n  port: COM3\n"
            cfg_file.write_text(original_text, encoding="utf-8")

            stop_event = threading.Event()
            probes = iter(["MISSING", "READY"])
            logs: list[str] = []

            ok = sup.wait_for_serial_port(
                "COM3",
                stop_event,
                logs.append,
                list_ports_fn=lambda: ["COM4"],
                detect_cp210x_fn=lambda: ["COM4"],
                probe_fn=lambda _p: next(probes),
                sleep_fn=lambda _d: None,
                monotonic_fn=lambda: 10.0,
            )

            self.assertIs(ok, True)
            self.assertIn("COM_PORT_MISMATCH expected=COM3 detected=COM4", logs)
            self.assertEqual(cfg_file.read_text(encoding="utf-8"), original_text)

    def test_stop_event_aborts_cleanly(self) -> None:
        stop_event = threading.Event()
        logs: list[str] = []

        def stop_on_sleep(_delay: float) -> None:
            stop_event.set()

        ok = sup.wait_for_serial_port(
            "COM3",
            stop_event,
            logs.append,
            list_ports_fn=lambda: [],
            detect_cp210x_fn=lambda: [],
            probe_fn=lambda _p: "MISSING",
            sleep_fn=stop_on_sleep,
            monotonic_fn=lambda: 10.0,
        )

        self.assertIs(ok, False)


# ---------------------------------------------------------------------------
# 6. classify_failure
# ---------------------------------------------------------------------------


class TestClassifyFailure(unittest.TestCase):
    def test_classifications(self) -> None:
        cases: list[tuple[int, list[str], tuple[str, float]]] = [
            (1, ["fatal: ASH_NCP_FATAL_ERROR occurred"], ("ASH_NCP_FATAL_ERROR", 5.0)),
            (1, ["ember: RESET_WATCHDOG detected"], ("ASH_NCP_FATAL_ERROR", 5.0)),
            (1, ["Adapter disconnected, stopping"], ("ASH_NCP_FATAL_ERROR", 5.0)),
            (1, ["Error: Error while opening serialport 'COM3': Permission denied"], ("SERIAL_ERROR", 0.0)),
            (1, ["ENOENT: no such file or directory, open '/dev/ttyUSB0'"], ("SERIAL_ERROR", 0.0)),
            (0, ["Zigbee2MQTT:info shutdown complete"], ("CLEAN_EXIT", 0.0)),
            (42, ["Unexpected crash in worker"], ("EXIT_42", 0.0)),
        ]
        for exit_code, lines, expected in cases:
            with self.subTest(exit_code=exit_code, lines=lines):
                self.assertEqual(sup.classify_failure(exit_code, lines), expected)


# ---------------------------------------------------------------------------
# 7. run_check
# ---------------------------------------------------------------------------


class TestRunCheck(unittest.TestCase):
    def test_ready_z2m(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            fake_node = tmp_path / "node.exe"
            fake_node.write_text("", encoding="utf-8")
            cfg_file = tmp_path / "configuration.yaml"
            cfg_file.write_text("serial:\n  port: COM3\n", encoding="utf-8")

            cfg = sup.SupervisorConfig(
                mode="z2m",
                node_exe=str(fake_node),
                config_path=cfg_file,
                lock_file=tmp_path / "z2m.lock",
            )
            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                rc = sup.run_check(
                    cfg,
                    list_ports_fn=lambda: ["COM3"],
                    detect_cp210x_fn=lambda: ["COM3"],
                    probe_fn=lambda _p: "READY",
                )
            self.assertEqual(rc, 0)
            payload = json.loads(out_buf.getvalue().strip())
            self.assertIs(payload["ready"], True)
            self.assertEqual(payload["port_status"], "READY")
            self.assertIs(payload["lock_held"], False)

    def test_missing_port_returns_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            fake_node = tmp_path / "node.exe"
            fake_node.write_text("", encoding="utf-8")
            cfg_file = tmp_path / "configuration.yaml"
            cfg_file.write_text("serial:\n  port: COM3\n", encoding="utf-8")

            cfg = sup.SupervisorConfig(
                mode="z2m",
                node_exe=str(fake_node),
                config_path=cfg_file,
                lock_file=tmp_path / "z2m.lock",
            )
            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                rc = sup.run_check(
                    cfg,
                    list_ports_fn=lambda: [],
                    detect_cp210x_fn=lambda: [],
                    probe_fn=lambda _p: "MISSING",
                )
            self.assertEqual(rc, 1)
            payload = json.loads(out_buf.getvalue().strip())
            self.assertIs(payload["ready"], False)
            self.assertEqual(payload["port_status"], "MISSING")

    def test_missing_exe_returns_1(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg_file = tmp_path / "configuration.yaml"
            cfg_file.write_text("serial:\n  port: COM3\n", encoding="utf-8")

            cfg = sup.SupervisorConfig(
                mode="z2m",
                node_exe=str(tmp_path / "missing_node.exe"),
                config_path=cfg_file,
                lock_file=tmp_path / "z2m.lock",
            )
            out_buf = io.StringIO()
            with contextlib.redirect_stdout(out_buf):
                rc = sup.run_check(
                    cfg,
                    list_ports_fn=lambda: ["COM3"],
                    detect_cp210x_fn=lambda: ["COM3"],
                    probe_fn=lambda _p: "READY",
                )
            self.assertEqual(rc, 1)
            payload = json.loads(out_buf.getvalue().strip())
            self.assertIs(payload["exe_ok"], False)
            self.assertIs(payload["ready"], False)


# ---------------------------------------------------------------------------
# 8. run_supervisor & CLI
# ---------------------------------------------------------------------------


class TestRunSupervisor(unittest.TestCase):
    def test_once_returns_child_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            cfg_file = tmp_path / "data" / "configuration.yaml"
            cfg_file.parent.mkdir(parents=True)
            cfg_file.write_text("serial:\n  port: COM3\n", encoding="utf-8")

            log_file = tmp_path / "z2m.log"
            lock_file = tmp_path / "z2m.lock"
            captured_env: dict[str, str] = {}

            def fake_popen(cmd: list[str], **kwargs: Any) -> FakePopen:
                captured_env.update(kwargs.get("env", {}))
                return FakePopen(cmd, lines=["boot ok", "exiting with 7"], returncode=7, **kwargs)

            cfg = sup.SupervisorConfig(
                mode="z2m",
                z2m_dir=tmp_path,
                config_path=cfg_file,
                log_file=log_file,
                lock_file=lock_file,
                once=True,
            )
            rc = sup.run_supervisor(
                cfg,
                stop_event=threading.Event(),
                popen_fn=fake_popen,
                probe_fn=lambda _p: "READY",
            )

            self.assertEqual(rc, 7)
            self.assertEqual(captured_env["ZIGBEE2MQTT_DATA"], str(cfg_file.parent))
            log_text = log_file.read_text(encoding="utf-8")
            self.assertIn("exiting with 7", log_text)
            self.assertIn("ONCE_EXIT", log_text)

    def test_already_locked_returns_0_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            lock_file = tmp_path / "z2m.lock"
            cfg = sup.SupervisorConfig(
                mode="exec",
                name="motion",
                log_file=tmp_path / "motion.log",
                lock_file=lock_file,
                exec_cmd=("python", "motion_light.py"),
            )

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                with sup.SingleInstanceLock(lock_file) as held:
                    self.assertIs(held.acquired, True)
                    rc = sup.run_supervisor(cfg, stop_event=threading.Event())

            self.assertEqual(rc, 0)
            self.assertIn("ALREADY_RUNNING", err_buf.getvalue())

    def test_stop_event_terminates_running_child_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            stop_event = threading.Event()
            block_event = threading.Event()
            spawned: list[FakePopen] = []

            def fake_popen(cmd: list[str], **kwargs: Any) -> FakePopen:
                proc = FakePopen(cmd, lines=["running"], returncode=0, block_event=block_event, **kwargs)
                spawned.append(proc)
                # Trigger graceful supervisor stop shortly after spawn.
                threading.Timer(0.15, stop_event.set).start()
                return proc

            cfg = sup.SupervisorConfig(
                mode="exec",
                name="motion",
                log_file=tmp_path / "motion.log",
                lock_file=tmp_path / "motion.lock",
                exec_cmd=("python", "motion_light.py"),
            )
            rc = sup.run_supervisor(cfg, stop_event=stop_event, popen_fn=fake_popen)

            self.assertEqual(rc, 0)
            self.assertEqual(len(spawned), 1)
            self.assertIs(spawned[0].terminated, True)
            log_text = (tmp_path / "motion.log").read_text(encoding="utf-8")
            self.assertIn("SUPERVISOR_STOP", log_text)

    def test_restart_backoff_and_ash_cooldown_logged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_path = Path(tmp_dir)
            stop_event = threading.Event()
            attempts = {"count": 0}
            sleeps: list[float] = []

            def fake_popen(cmd: list[str], **kwargs: Any) -> FakePopen:
                attempts["count"] += 1
                return FakePopen(
                    cmd,
                    lines=["ASH_NCP_FATAL_ERROR"],
                    returncode=1,
                    **kwargs,
                )

            def fake_sleep(delay: float) -> None:
                sleeps.append(delay)
                if len(sleeps) >= 2:
                    stop_event.set()

            cfg = sup.SupervisorConfig(
                mode="exec",
                name="z2m-test",
                log_file=tmp_path / "z2m.log",
                lock_file=tmp_path / "z2m.lock",
                base_backoff_s=2.0,
                ash_cooldown_s=5.0,
                exec_cmd=("node", "index.js"),
            )

            rc = sup.run_supervisor(
                cfg,
                stop_event=stop_event,
                popen_fn=fake_popen,
                sleep_fn=fake_sleep,
                monotonic_fn=lambda: 10.0,
            )
            self.assertEqual(rc, 0)
            self.assertEqual(attempts["count"], 2)
            self.assertEqual(sleeps, [5.0, 5.0])
            log_text = (tmp_path / "z2m.log").read_text(encoding="utf-8")
            self.assertIn("RESTART_SCHEDULED reason=ASH_NCP_FATAL_ERROR", log_text)

    def test_arg_parser_exec_mode_strips_double_dash(self) -> None:
        parser = sup.build_arg_parser()
        args = parser.parse_args(
            ["--mode", "exec", "--name", "motion", "--once", "--", "python", "motion_light.py", "--debug"]
        )
        self.assertEqual(args.mode, "exec")
        self.assertEqual(args.name, "motion")
        self.assertIs(args.once, True)
        self.assertEqual(args.exec_cmd, ["--", "python", "motion_light.py", "--debug"])


if __name__ == "__main__":
    unittest.main()
