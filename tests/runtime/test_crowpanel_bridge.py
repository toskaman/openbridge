from __future__ import annotations

import json
import os
import ssl
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any, Self
from unittest.mock import patch

from src.adapters.esphome_light import EsphomeLight
from src.adapters.esphome_light_emulator import EsphomeLightEmulator
from src.fabric import discovery
from src.fabric.session import SessionJournal
from src.runtime import crowpanel_bridge
from src.runtime.primitives import Executor


class _MockCrowPanelHandler(BaseHTTPRequestHandler):
    received: list[dict[str, Any]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            payload = {"raw": raw}
        self.__class__.received.append({"path": self.path, "payload": payload})
        body = json.dumps({"ok": True}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        return


class _MockH2ESPHomeHandler(BaseHTTPRequestHandler):
    events: list[tuple[str, str]] = []
    online: bool = False
    firmware: str = ""
    online_delay: float = 0.0
    firmware_delay: float = 0.0
    press_at: float = 0.0

    @classmethod
    def _publish_if_ready(cls) -> None:
        if not cls.press_at:
            return
        elapsed = time.monotonic() - cls.press_at
        if elapsed >= cls.online_delay:
            cls.online = True
        if elapsed >= cls.firmware_delay:
            cls.firmware = "h2-zigbee-ncp-1.4.2"

    def _reply(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        self.__class__.events.append(("POST", self.path))
        if self.path == "/button/Probe%20ESP32-H2/press":
            self.__class__.press_at = time.monotonic()
            self.__class__.online = self.__class__.online_delay <= 0
            self.__class__.firmware = "h2-zigbee-ncp-1.4.2" if self.__class__.firmware_delay <= 0 else ""
            self._reply(200, {"ok": True})
            return
        self._reply(404, {"error": "not_found"})

    def do_GET(self) -> None:
        self.__class__.events.append(("GET", self.path))
        self.__class__._publish_if_ready()
        if self.path == "/binary_sensor/ESP32-H2%20Online":
            self._reply(
                200,
                {
                    "id": "binary_sensor-esp32-h2_online",
                    "value": self.__class__.online,
                    "state": "ON" if self.__class__.online else "OFF",
                },
            )
            return
        if self.path == "/text_sensor/ESP32-H2%20Firmware":
            self._reply(
                200,
                {
                    "id": "text_sensor-esp32-h2_firmware",
                    "value": self.__class__.firmware,
                    "state": self.__class__.firmware,
                },
            )
            return
        self._reply(404, {"error": "not_found"})

    def log_message(self, format: str, *args: Any) -> None:
        return


class TestCrowPanelBridge(unittest.TestCase):
    TOKEN = "test-crowpanel-token-42"

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.emulator = EsphomeLightEmulator()
        self.light = EsphomeLight(self.emulator)

        snap, reg = discovery.run(
            {
                "esphome_light": self.light,
                "esphome_serial": "crow-test-1",
                "esphome_emulated": True,
            },
            b"test-salt",
            providers=("esphome_light",),
        )

        self.ctx = SimpleNamespace(
            fabric_registry=reg,
            fabric_salt=b"test-salt",
            android=None,
            relays=None,
            agent=None,
            session_journal=SessionJournal(os.path.join(self.tmpdir.name, "s.json")),
            fabric_lock=threading.Lock(),
            fabric_adapters=lambda providers=None: {"esphome_light": self.light},
            fabric_snapshot=snap,
        )
        self.ctx.runtime_executor = Executor(self.ctx)

        self.bridge = crowpanel_bridge.CrowPanelBridge(
            self.ctx,
            host="127.0.0.1",
            port=0,
            token=self.TOKEN,
        )
        self.bridge.start()
        self.base_url = f"http://127.0.0.1:{self.bridge.port}"

    def tearDown(self) -> None:
        self.bridge.stop()
        self.tmpdir.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        *,
        headers: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> tuple[int, bytes, dict[str, Any]]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req_headers = dict(headers or {})
        if data is not None:
            req_headers.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers=req_headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read()
                parsed = json.loads(raw.decode("utf-8")) if raw else {}
                return resp.status, raw, parsed
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else {}
            except json.JSONDecodeError:
                parsed = {}
            return exc.code, raw, parsed

    def _find_lamp_device(self, hub_payload: dict[str, Any]) -> dict[str, Any]:
        devices = hub_payload.get("devices") or []
        for dev in devices:
            actions = dev.get("actions") or []
            prim_ids = {a.get("primitive_id") for a in actions if isinstance(a, dict)}
            if "esphome_light_setting" in prim_ids:
                return dev
        self.fail(f"No ESPHome lamp device found in hub payload: {hub_payload}")

    def _read_emulated_brightness(self) -> int:
        if hasattr(self.emulator, "brightness"):
            return int(getattr(self.emulator, "brightness"))
        if hasattr(self.emulator, "state") and isinstance(self.emulator.state, dict):
            return int(self.emulator.state.get("brightness", -1))
        if hasattr(self.light, "get_state"):
            st = self.light.get_state()
            if isinstance(st, dict) and "brightness" in st:
                return int(st["brightness"])
        self.fail("Unable to read brightness from EsphomeLightEmulator")

    def test_auth_token_enforcement(self) -> None:
        status_missing, _, _ = self._request("GET", "/crowpanel/hub")
        self.assertEqual(status_missing, 401)

        status_wrong, _, _ = self._request(
            "GET",
            "/crowpanel/hub",
            headers={"X-OpenBridge-Token": "wrong-token"},
        )
        self.assertEqual(status_wrong, 401)

        status_header, _, _ = self._request(
            "GET",
            "/crowpanel/hub",
            headers={"X-OpenBridge-Token": self.TOKEN},
        )
        self.assertEqual(status_header, 200)

        # Header only: a token in the URL would land in proxy logs and browser history.
        status_query, _, _ = self._request("GET", f"/crowpanel/hub?token={self.TOKEN}")
        self.assertEqual(status_query, 401)

    def test_hub_and_health_expose_poll_counters_and_rate_limit_logs(self):
        import contextlib
        import io

        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(self._request("GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": "bad"})[0], 401)
            self.assertEqual(self._request("GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": "bad"})[0], 401)
            st1, raw1, hub1 = self._request("GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN})
            st2, _, hub2 = self._request("GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN})
            st_h, _, health_lite = self._request("GET", "/crowpanel/health", headers={"X-OpenBridge-Token": self.TOKEN})

        self.assertEqual(st1, 200)
        self.assertEqual(st2, 200)
        self.assertEqual(st_h, 200)
        self.assertLessEqual(len(raw1), crowpanel_bridge.MAX_HUB_BYTES)
        self.assertEqual(hub1["token_rejects"], 2)
        self.assertEqual(hub2["poll_ok"], 2)
        self.assertEqual(hub2["last_ip"], "127.0.0.1")
        self.assertIsNotNone(hub2["last_seen"])
        self.assertEqual(hub2["poll_timeouts"], 0)
        self.assertTrue(health_lite["ok"])
        self.assertEqual(health_lite["poll_ok"], 3)
        self.assertEqual(health_lite["token_rejects"], 2)

        out = buf.getvalue()
        self.assertEqual(out.count("outcome=401_token"), 1, out)
        self.assertEqual(out.count("outcome=ok"), 1, out)

    def test_client_ip_lock_refuses_other_addresses(self) -> None:
        self.bridge.crowpanel_ip = "192.168.1.50"
        self.bridge.client_ip_locked = True
        status, _, payload = self._request("GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN})
        self.assertEqual(status, 403)
        self.assertEqual(payload.get("error"), "client_not_allowed")

    def test_slow_headers_are_cut_and_not_executed(self) -> None:
        import socket
        import time

        self.bridge._httpd.header_deadline_s = 0.5
        self.bridge._httpd.__dict__.pop("_http_guard", None)
        sock = socket.create_connection(("127.0.0.1", self.bridge.port), timeout=5)
        try:
            sock.sendall(b"POST /crowpanel/scan HTTP/1.1\r\nHost: x\r\nX-OpenBridge-Token: " + self.TOKEN.encode())
            t0 = time.monotonic()
            sock.settimeout(5)
            try:
                data = sock.recv(4096)      # the deadline ends the connection: EOF (or a reset on Windows), no answer
            except ConnectionError:
                data = b""
            self.assertEqual(data, b"")
            self.assertLess(time.monotonic() - t0, 3.0)
        finally:
            sock.close()
        self.assertEqual(self.bridge._httpd.headers_expired, 1)
        # A normal request still works afterwards.
        status, _, _ = self._request("GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN})
        self.assertEqual(status, 200)

    def test_health_single_object_no_panel_and_push_no_panel(self) -> None:
        from src.runtime import api_v2

        health = self.bridge.health()
        self.assertEqual(health["state"], "NO_PANEL")
        self.assertEqual(health["reason"], "NO_PANEL")
        self.assertIsNone(health["crowpanel_ip"])
        self.assertIsNone(health["last_scan"]["at"])

        status, _, hub = self._request(
            "GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN}
        )
        self.assertEqual(status, 200)
        self.assertEqual(hub["health"], health)

        self.ctx.crowpanel_bridge = self.bridge
        st, api = api_v2.get(self.ctx, "/api/v2/crowpanel/status", {})
        self.assertEqual(st, 200)
        self.assertEqual(api["health"], health)
        self.assertIsNone(api["crowpanel_ip"])

        with patch.object(crowpanel_bridge, "push_message_to_crowpanel") as push:
            code, _, payload = self._request(
                "POST",
                "/crowpanel/push_message",
                headers={"X-OpenBridge-Token": self.TOKEN},
                body={"message": "hello"},
            )
        self.assertEqual(code, 409)
        self.assertEqual(payload.get("error"), "NO_PANEL")
        self.assertEqual(payload["health"]["reason"], "NO_PANEL")
        push.assert_not_called()
        self.assertEqual(
            crowpanel_bridge.push_message_to_crowpanel("", "hello").get("error"),
            "NO_PANEL",
        )

    def test_hub_ok_matches_health_in_no_panel_ready_and_no_listener(self) -> None:
        status, _, hub = self._request(
            "GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN}
        )
        self.assertEqual(status, 200)
        self.assertEqual(hub["health"]["state"], "NO_PANEL")
        self.assertFalse(hub["ok"])
        self.assertEqual(hub["ok"], hub["health"]["ok"])

        # _authenticate() calls note_client_ip() before hub_summary(); exercise that path.
        self.bridge.note_client_ip("192.168.1.50")
        status, _, hub = self._request(
            "GET", "/crowpanel/hub", headers={"X-OpenBridge-Token": self.TOKEN}
        )
        self.assertEqual(status, 200)
        self.assertEqual(hub["health"]["state"], "READY")
        self.assertTrue(hub["ok"])
        self.assertEqual(hub["ok"], hub["health"]["ok"])

        # A configured panel address without a listener must not claim success either.
        self.bridge.stop()
        hub = self.bridge.hub_summary()
        self.assertEqual(hub["health"]["state"], "NO_LISTENER")
        self.assertFalse(hub["ok"])
        self.assertEqual(hub["ok"], hub["health"]["ok"])

    def test_health_records_last_scan(self) -> None:
        self.bridge.crowpanel_ip = "192.168.1.50"
        with patch.object(self.bridge, "_get_executor", side_effect=RuntimeError("no executor")), \
                patch.object(self.bridge, "_get_devices", return_value=[]), \
                patch.object(self.ctx, "fabric_adapters", side_effect=RuntimeError("no adapters")):
            self.bridge.handle_scan()
        health = self.bridge.health()
        self.assertEqual(health["state"], "READY")
        self.assertIsNotNone(health["last_scan"]["at"])
        self.assertFalse(health["last_scan"]["ok"])
        self.assertTrue(health["last_scan"]["message"].startswith("Scan err"))

    def test_hub_payload_size_devices_and_packs(self) -> None:
        status, raw, payload = self._request(
            "GET",
            "/crowpanel/hub",
            headers={"X-OpenBridge-Token": self.TOKEN},
        )
        self.assertEqual(status, 200)
        self.assertLessEqual(len(raw), 3584, f"Hub payload too large: {len(raw)} bytes")

        devices = payload.get("devices") or []
        device_count = payload.get("device_count", len(devices))
        self.assertGreaterEqual(device_count, 1)

        lamp = self._find_lamp_device(payload)
        action_ids = {a.get("primitive_id") for a in lamp.get("actions", [])}
        self.assertIn("esphome_light_setting", action_ids)
        self.assertIn("read_facts", action_ids)

        packs = payload.get("packs") or []
        self.assertTrue(len(packs) > 0, "Expected at least one skill pack in hub payload")

    def test_execute_esphome_light_setting_and_undo(self) -> None:
        _, _, hub = self._request(
            "GET",
            "/crowpanel/hub",
            headers={"X-OpenBridge-Token": self.TOKEN},
        )
        lamp = self._find_lamp_device(hub)
        device_key = lamp.get("key") or lamp.get("id")
        self.assertTrue(device_key)

        status_set, _, res_set = self._request(
            "POST",
            "/crowpanel/execute",
            headers={"X-OpenBridge-Token": self.TOKEN},
            body={
                "device_key": device_key,
                "primitive_id": "esphome_light_setting",
                "params": {"setting": "brightness", "value": "75"},
            },
        )
        self.assertEqual(status_set, 200)
        self.assertTrue(res_set.get("ok"), f"Expected ok=True, got: {res_set}")
        self.assertEqual(res_set.get("state"), "VERIFIED")

        status_undo, _, res_undo = self._request(
            "POST",
            "/crowpanel/execute",
            headers={"X-OpenBridge-Token": self.TOKEN},
            body={
                "device_key": device_key,
                "primitive_id": "esphome_light_undo",
                "params": {"setting": "brightness"},
            },
        )
        self.assertEqual(status_undo, 200)
        self.assertTrue(res_undo.get("ok"), f"Expected undo ok=True, got: {res_undo}")
        self.assertEqual(res_undo.get("state"), "REVERTED")
        self.assertEqual(self._read_emulated_brightness(), 50)

    def test_execute_pack_cinema_no_attribute_error(self) -> None:
        status, _, payload = self._request(
            "POST",
            "/crowpanel/execute",
            headers={"X-OpenBridge-Token": self.TOKEN},
            body={"pack_id": "cinema"},
        )
        self.assertIn(status, (200, 400, 422))
        self.assertNotIn("AttributeError", json.dumps(payload))

    def test_push_message_to_crowpanel_lan_guard_and_loopback(self) -> None:
        for forbidden_host in ("example.com", "169.254.169.254"):
            try:
                res = crowpanel_bridge.push_message_to_crowpanel(
                    ip=forbidden_host,
                    message="Blocked test",
                )
            except ValueError:
                continue
            self.assertIsInstance(res, dict)
            self.assertFalse(res.get("ok"), f"Expected non-LAN host {forbidden_host} to be rejected")

        _MockCrowPanelHandler.received.clear()
        mock_srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockCrowPanelHandler)
        mock_port = mock_srv.server_address[1]
        mock_thread = threading.Thread(target=mock_srv.serve_forever, daemon=True)
        mock_thread.start()
        try:
            res = crowpanel_bridge.push_message_to_crowpanel(
                ip=f"127.0.0.1:{mock_port}",
                message="Hello CrowPanel",
                allow_loopback=True,
            )
            self.assertTrue(res.get("ok") if isinstance(res, dict) else bool(res))
            self.assertEqual(len(_MockCrowPanelHandler.received), 1)
            self.assertTrue(
                _MockCrowPanelHandler.received[0]["path"].startswith("/text/OpenBridge%20Message/set"),
                f"Unexpected path: {_MockCrowPanelHandler.received[0]['path']}",
            )
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_thread.join(timeout=2)

    def test_push_message_to_crowpanel_refuses_redirects(self) -> None:
        hits = {"evil": 0}

        class EvilHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                hits["evil"] += 1
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args: Any) -> None:
                return

        class RedirectHandler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                if length:
                    self.rfile.read(length)
                self.send_response(302)
                self.send_header("Location", f"http://127.0.0.1:{evil_port}/evil")
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *args: Any) -> None:
                return

        evil_srv = ThreadingHTTPServer(("127.0.0.1", 0), EvilHandler)
        evil_port = evil_srv.server_address[1]
        panel_srv = ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler)
        panel_port = panel_srv.server_address[1]
        threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (evil_srv, panel_srv)]
        for thread in threads:
            thread.start()
        try:
            res = crowpanel_bridge.push_message_to_crowpanel(
                ip=f"127.0.0.1:{panel_port}", message="bounce", allow_loopback=True)
            self.assertFalse(res.get("ok"))
            self.assertEqual(res.get("status"), 302)
            self.assertEqual(hits["evil"], 0)
        finally:
            for srv in (evil_srv, panel_srv):
                srv.shutdown()
                srv.server_close()
            for thread in threads:
                thread.join(timeout=2)

    def test_h2_read_and_probe_reject_non_lan_targets(self) -> None:
        for forbidden_host in ("", "example.com", "169.254.169.254", "127.0.0.1"):
            with self.subTest(host=forbidden_host):
                for call in (crowpanel_bridge.read_crowpanel_h2, crowpanel_bridge.probe_crowpanel_h2):
                    res = call(forbidden_host)
                    self.assertFalse(res.get("ok"))
                    self.assertEqual(res.get("error"), "invalid_lan_target")

    def _run_h2_probe(self, handler: type[_MockH2ESPHomeHandler], settle_s: float | None) -> tuple[dict[str, Any], float, type[_MockH2ESPHomeHandler]]:
        handler.events = []
        handler.online = False
        handler.firmware = ""
        handler.press_at = 0.0
        mock_srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        mock_port = mock_srv.server_address[1]
        mock_thread = threading.Thread(target=mock_srv.serve_forever, daemon=True)
        mock_thread.start()
        try:
            started = time.monotonic()
            extra = {} if settle_s is None else {"settle_s": settle_s}
            probed = crowpanel_bridge.probe_crowpanel_h2(
                f"127.0.0.1:{mock_port}", allow_loopback=True, **extra
            )
            return probed, time.monotonic() - started, handler
        finally:
            mock_srv.shutdown()
            mock_srv.server_close()
            mock_thread.join(timeout=2)

    def test_probe_polls_until_delayed_h2_publish(self) -> None:
        class _DelayedH2Handler(_MockH2ESPHomeHandler):
            online_delay = 0.2
            firmware_delay = 0.2

        probed, elapsed, handler = self._run_h2_probe(_DelayedH2Handler, 1.0)
        self.assertTrue(probed.get("ok"), probed)
        self.assertTrue(probed.get("online"), probed)
        self.assertEqual(probed.get("firmware"), "h2-zigbee-ncp-1.4.2")
        self.assertGreaterEqual(elapsed, 0.2)
        self.assertLess(elapsed, 0.9, "probe must return when the delayed sensors publish, not after a fixed wait")
        reads = sum(1 for event in handler.events if event[0] == "GET")
        self.assertGreaterEqual(reads, 4)
        # One online GET per poll plus one read pair: the firmware is not fetched on every attempt.
        self.assertLessEqual(reads, 6, handler.events)

    def test_probe_stops_when_online_arrives_before_firmware(self) -> None:
        class _FirmwareLateH2Handler(_MockH2ESPHomeHandler):
            online_delay = 0.0
            firmware_delay = 5.0

        probed, elapsed, handler = self._run_h2_probe(_FirmwareLateH2Handler, 1.0)
        self.assertTrue(probed.get("ok"), probed)
        self.assertTrue(probed.get("probed"))
        self.assertTrue(probed.get("online"), probed)
        self.assertEqual(probed.get("firmware"), "")
        self.assertLess(elapsed, 0.3, "online is the readiness signal: do not burn the settle window")
        self.assertLessEqual(sum(1 for event in handler.events if event[0] == "GET"), 3, handler.events)

    def test_probe_stops_at_settle_limit_when_sensors_do_not_publish(self) -> None:
        class _NoPublishH2Handler(_MockH2ESPHomeHandler):
            online_delay = 5.0
            firmware_delay = 5.0

        probed, elapsed, handler = self._run_h2_probe(_NoPublishH2Handler, 0.2)
        self.assertTrue(probed.get("ok"), probed)
        self.assertTrue(probed.get("probed"), probed)
        self.assertFalse(probed.get("online"), probed)
        self.assertEqual(probed.get("firmware"), "")
        self.assertGreaterEqual(elapsed, 0.1)
        self.assertLess(elapsed, 0.8, "settle_s must bound the poll")
        # A regression that loops until the sensor answers must not pass: the read count is bounded too.
        reads = sum(1 for event in handler.events if event[0] == "GET")
        self.assertLessEqual(reads, 6, handler.events)

    def test_probe_zero_settle_reads_the_pair_once(self) -> None:
        class _OfflineH2Handler(_MockH2ESPHomeHandler):
            online_delay = 5.0
            firmware_delay = 5.0

        # None keeps the default: the CHANGELOG promises 0 means exactly one read pair.
        for settle_s in (None, 0.0, -1.0):
            with self.subTest(settle_s=settle_s):
                probed, elapsed, handler = self._run_h2_probe(_OfflineH2Handler, settle_s)
                self.assertTrue(probed.get("ok"), probed)
                self.assertTrue(probed.get("probed"), probed)
                self.assertFalse(probed.get("online"))
                self.assertEqual(
                    handler.events,
                    [
                        ("POST", "/button/Probe%20ESP32-H2/press"),
                        ("GET", "/binary_sensor/ESP32-H2%20Online"),
                        ("GET", "/text_sensor/ESP32-H2%20Firmware"),
                    ],
                )
                self.assertLess(elapsed, 2.0)

    def test_probe_waits_at_most_five_seconds(self) -> None:
        now = [0.0]

        def fake_monotonic() -> float:
            return now[0]

        def fake_sleep(seconds: float) -> None:
            now[0] += seconds

        requests: list[str] = []

        class _OkResponse:
            status = 200

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

            def read(self, limit: int = -1) -> bytes:
                return b"{}"

        class _FakeOpener:
            def open(self, req: Any, timeout: float | None = None) -> _OkResponse:
                requests.append(str(getattr(req, "full_url", req)))
                return _OkResponse()

        offline = {"ok": True, "ip": "192.168.1.50", "online": False, "firmware": "", "online_state": "OFF"}
        with patch.object(crowpanel_bridge.time, "monotonic", fake_monotonic), \
                patch.object(crowpanel_bridge.time, "sleep", fake_sleep), \
                patch.object(crowpanel_bridge, "_lan_opener", return_value=_FakeOpener()), \
                patch.object(crowpanel_bridge, "read_crowpanel_h2", return_value=dict(offline)):
            probed = crowpanel_bridge.probe_crowpanel_h2("192.168.1.50", settle_s=60.0)

        self.assertTrue(probed.get("probed"), probed)
        self.assertFalse(probed.get("online"), probed)
        self.assertLessEqual(now[0], 5.05, "a settle_s above the cap must not wait longer than 5 seconds")
        self.assertGreaterEqual(now[0], 4.9)
        # 5 s at a 0.25 s pause: at most 21 requests (button press + 20 online reads), plus slack.
        self.assertLessEqual(len(requests), 24, requests)

    def test_h2_http_endpoints_and_hub_budget(self) -> None:
        st_unauth_get, _, _ = self._request("GET", "/crowpanel/h2")
        self.assertEqual(st_unauth_get, 401)
        st_unauth_post, _, _ = self._request("POST", "/crowpanel/h2/probe")
        self.assertEqual(st_unauth_post, 401)

        self.bridge.crowpanel_ip = None
        st_no_ip, _, p_no_ip = self._request(
            "GET",
            "/crowpanel/h2",
            headers={"X-OpenBridge-Token": self.TOKEN},
        )
        self.assertEqual(st_no_ip, 400)
        self.assertEqual(p_no_ip.get("error"), "invalid_lan_target")

        self.bridge.crowpanel_ip = "192.168.1.50"
        with patch.object(
            crowpanel_bridge,
            "read_crowpanel_h2",
            return_value={
                "ok": True,
                "ip": "192.168.1.50",
                "online": True,
                "firmware": "h2-zigbee-1.4",
                "online_state": "ON",
            },
        ) as mock_read:
            st_get, _, payload_get = self._request(
                "GET",
                "/crowpanel/h2",
                headers={"X-OpenBridge-Token": self.TOKEN},
            )
            self.assertEqual(st_get, 200)
            self.assertTrue(payload_get.get("ok"))
            self.assertTrue(payload_get.get("online"))
            self.assertEqual(payload_get.get("firmware"), "h2-zigbee-1.4")
            mock_read.assert_called_once_with("192.168.1.50", allow_loopback=False)

        with patch.object(
            crowpanel_bridge,
            "probe_crowpanel_h2",
            return_value={
                "ok": True,
                "ip": "192.168.1.60",
                "probed": True,
                "online": True,
                "firmware": "h2-thread-2.0",
                "online_state": "ON",
            },
        ) as mock_probe:
            st_post, _, payload_post = self._request(
                "POST",
                "/crowpanel/h2/probe",
                headers={"X-OpenBridge-Token": self.TOKEN},
                body={"ip": "192.168.1.60"},
            )
            self.assertEqual(st_post, 200)
            self.assertTrue(payload_post.get("probed"))
            self.assertEqual(payload_post.get("firmware"), "h2-thread-2.0")
            mock_probe.assert_called_once_with("192.168.1.60", allow_loopback=False, settle_s=1.0)

        with patch.object(
            crowpanel_bridge,
            "probe_crowpanel_h2",
            return_value={"ok": False, "ip": "192.168.1.50", "error": "http_500"},
        ):
            st_err, _, payload_err = self._request(
                "POST",
                "/crowpanel/h2/probe",
                headers={"X-OpenBridge-Token": self.TOKEN},
            )
            self.assertEqual(st_err, 502)
            self.assertFalse(payload_err.get("ok"))

        st_hub, raw_hub, _ = self._request(
            "GET",
            "/crowpanel/hub",
            headers={"X-OpenBridge-Token": self.TOKEN},
        )
        self.assertEqual(st_hub, 200)
        self.assertLessEqual(len(raw_hub), crowpanel_bridge.MAX_HUB_BYTES)

    def test_ask_ui_controls_vacuum_tv_pc_phone_ha_lights_and_oracle(self) -> None:
        from src.adapters import home_assistant as HA
        from src.fabric.contracts import Capability, Identifier
        from src.fabric.home_assistant_ingest import ingest_home_assistant
        from tests.fabric.test_home_assistant import FakeHA, TOKEN, initial_states

        FakeHA.states = initial_states()
        ha_srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeHA.Handler)
        ha_thread = threading.Thread(target=ha_srv.serve_forever, daemon=True)
        ha_thread.start()
        try:
            ha_url = f"http://127.0.0.1:{ha_srv.server_port}"
            ha = HA.HomeAssistant(ha_url, TOKEN, poll_s=0.01, verify_s=0.2)
            HA._sleep = lambda _s: None
            self.ctx.fabric_adapters = lambda providers=None: {
                "esphome_light": self.light,
                "home_assistant": ha,
            }
            reg = self.ctx.fabric_registry
            reg.upsert([Identifier("host", "pc", True)], category="pc", label="OpenBridge PC")
            reg.upsert([Identifier("android", "phone-1", True)], category="phone", label="Mon Telephone")
            tv_key = reg.upsert([Identifier("android", "tv-1", True)], category="tv", label="Salon TV")
            reg.capability(tv_key, Capability("tv_wake", "write", "REAL_HARDWARE_VERIFIED", "ADB", "tv"))
            ingest_home_assistant(reg, ha, b"test-salt")
            self.ctx.fabric_snapshot = reg.snapshot()

            # 1. Voice/written French UI request across 5 device families
            st, _, ask_ui = self._request(
                "POST",
                "/crowpanel/ask",
                headers={"X-OpenBridge-Token": self.TOKEN},
                body={
                    "text": "met moi tout les boutons pour controler l'aspirateur, la TV, le PC, mon telephone, des lumieres",
                    "push_to_screen": False,
                },
            )
            self.assertEqual(st, 200, ask_ui)
            self.assertTrue(ask_ui.get("ok"))
            self.assertEqual(ask_ui.get("mode"), "ui_controls")
            self.assertEqual(ask_ui.get("pinned_families"), ["vacuum", "tv", "pc", "phone", "light"])

            devs = ask_ui["hub"]["devices"][:6]
            cats = {d["category"] for d in devs}
            self.assertTrue({"robot", "pc", "phone"} <= cats or "vacuum" in cats, devs)
            self.assertTrue("tv" in cats or "media_player" in cats, devs)
            self.assertTrue("light" in cats or "lamp" in cats, devs)

            # Check smart HA light & vacuum buttons were generated
            ha_light = next(d for d in devs if d["category"] == "light")
            self.assertIn("50%", [a["label"] for a in ha_light["actions"]])
            ha_vac = next(d for d in devs if d["category"] in ("robot", "vacuum"))
            self.assertIn("Start", [a["label"] for a in ha_vac["actions"]])

            # 2. Execute HA light 50% & HA vacuum Start through /crowpanel/execute
            st_l, _, ex_l = self._request(
                "POST",
                "/crowpanel/execute",
                headers={"X-OpenBridge-Token": self.TOKEN},
                body={
                    "device_key": ha_light["key"],
                    "primitive_id": "ha_set",
                    "params": {"action": "set_brightness", "value": 50},
                },
            )
            self.assertEqual(st_l, 200, ex_l)
            self.assertEqual(ex_l.get("state"), "VERIFIED")

            st_v, _, ex_v = self._request(
                "POST",
                "/crowpanel/execute",
                headers={"X-OpenBridge-Token": self.TOKEN},
                body={
                    "device_key": ha_vac["key"],
                    "primitive_id": "ha_command",
                    "params": {"action": "start"},
                },
            )
            self.assertEqual(st_v, 200, ex_v)
            self.assertTrue(ex_v.get("ok"), ex_v)

            # 3. Oracle French math question
            st_o, _, ask_or = self._request(
                "POST",
                "/crowpanel/ask",
                headers={"X-OpenBridge-Token": self.TOKEN},
                body={"text": "combien font 7 fois 8 ?", "push_to_screen": False},
            )
            self.assertEqual(st_o, 200, ask_or)
            self.assertEqual(ask_or.get("mode"), "oracle")
            self.assertIn("56", ask_or.get("reply", ""))
        finally:
            ha_srv.shutdown()
            ha_srv.server_close()
            ha_thread.join(timeout=2)

    def test_api_v2_crowpanel_routes_and_server_body_limit(self) -> None:
        from src.runtime import api_v2
        from src import server as ob_server

        # 1. Without bridge attached: status returns enabled=False, POST endpoints return 503
        no_bridge = SimpleNamespace(crowpanel_bridge=None)
        st_off, p_off = api_v2.get(no_bridge, "/api/v2/crowpanel/status", {})
        self.assertEqual(st_off, 200)
        self.assertFalse(p_off["enabled"])

        st_503, p_503 = api_v2.post(no_bridge, "/api/v2/crowpanel/ask", {"text": "test"})
        self.assertEqual(st_503, 503)
        self.assertIn("error", p_503)
        st_ex_503, _ = api_v2.post(no_bridge, "/api/v2/crowpanel/execute", {})
        self.assertEqual(st_ex_503, 503)

        # 2. With bridge attached: status hides token, ask & execute delegate cleanly
        self.ctx.crowpanel_bridge = self.bridge
        st_on, p_on = api_v2.get(self.ctx, "/api/v2/crowpanel/status", {})
        self.assertEqual(st_on, 200)
        self.assertTrue(p_on["enabled"])
        self.assertNotIn(self.TOKEN, json.dumps(p_on))
        self.assertNotIn("token", p_on)

        st_ask, p_ask = api_v2.post(
            self.ctx,
            "/api/v2/crowpanel/ask",
            {"text": "combien font 6 fois 7 ?", "push_to_screen": False},
        )
        self.assertEqual(st_ask, 200, p_ask)
        self.assertEqual(p_ask.get("mode"), "oracle")
        self.assertIn("42", p_ask.get("reply", ""))

        st_bad_b64, p_bad_b64 = api_v2.post(
            self.ctx,
            "/api/v2/crowpanel/ask",
            {"audio_b64": "!!!not-base64!!!"},
        )
        self.assertEqual(st_bad_b64, 400)
        self.assertEqual(p_bad_b64.get("error"), "invalid audio_b64")

        light_dev = next(d for d in p_on["hub"]["devices"] if d["category"] in ("lamp", "light"))
        st_ex, p_ex = api_v2.post(
            self.ctx,
            "/api/v2/crowpanel/execute",
            {
                "device_key": light_dev["key"],
                "primitive_id": "esphome_light_setting",
                "params": {"setting": "brightness", "value": "50"},
            },
        )
        self.assertEqual(st_ex, 200, p_ex)
        self.assertTrue(p_ex.get("ok"), p_ex)

        # 3. Real OpenBridge HTTP server accepts >8192B JSON payloads on /api/v2/crowpanel/ask
        srv = ob_server.create_server(0)
        srv.crowpanel_bridge = self.bridge
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{srv.server_port}"
            req = urllib.request.Request(
                f"{origin}/api/v2/crowpanel/ask",
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Origin": origin,
                    "Host": f"127.0.0.1:{srv.server_port}",
                    "X-CSRF-Token": srv.csrf_token,
                },
                data=json.dumps({
                    "text": "combien font 3 fois 9 ? " + (" " * 10000),
                    "push_to_screen": False,
                }).encode("utf-8"),
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
            self.assertIn("27", body.get("reply", ""))
        finally:
            srv.shutdown()
            srv.server_close()
            thread.join(timeout=2)


class TestCrowPanelBridgeHardening(unittest.TestCase):
    def test_missing_token_logs_loud_actionable_warning_once(self):
        import contextlib
        import io

        excluded = {"OPENBRIDGE_CROWPANEL_TOKEN", "OB_CROWPANEL_TOKEN", "OB_CROWPANEL_TLS", "OPENBRIDGE_CROWPANEL_TLS"}
        env = {k: v for k, v in os.environ.items() if k not in excluded}
        buf = io.StringIO()
        with patch.dict(os.environ, env, clear=True), \
                patch("src.runtime.crowpanel_bridge._read_vault_token", return_value=None), \
                contextlib.redirect_stdout(buf):
            bridge = crowpanel_bridge.CrowPanelBridge(SimpleNamespace(), host="127.0.0.1", port=0)
            bridge.start()
            bridge.start()
        out = buf.getvalue()
        self.assertFalse(bridge.listening)
        self.assertEqual(out.count("No LAN listener: no token configured"), 1, out)
        self.assertNotIn("ERROR", out)          # most owners have no Elecrow CrowPanel: this is not an error for them
        self.assertIn("OPENBRIDGE_CROWPANEL_TOKEN", out)
        self.assertIn("crowpanel-bridge-token", out)

    def test_missing_token_is_an_error_once_a_panel_is_set_up(self):
        import contextlib
        import io

        env = {k: v for k, v in os.environ.items() if "CROWPANEL" not in k}
        env["OPENBRIDGE_CROWPANEL_IP"] = "192.168.1.77"
        buf = io.StringIO()
        with patch.dict(os.environ, env, clear=True), \
                patch("src.runtime.crowpanel_bridge._read_vault_token", return_value=None), \
                contextlib.redirect_stdout(buf):
            crowpanel_bridge.CrowPanelBridge(SimpleNamespace(), host="127.0.0.1", port=0).start()
        self.assertIn("ERROR: No LAN listener: no token configured", buf.getvalue())

    def test_listener_bind_retry_succeeds_without_sockets(self):
        import contextlib
        import io
        from unittest.mock import MagicMock

        fake_httpd = MagicMock()
        fake_httpd.server_port = 18799
        fake_httpd.serve_forever.return_value = None
        calls = {"n": 0}

        def flaky_server(*_args, **_kwargs):
            calls["n"] += 1
            if calls["n"] < 3:
                raise OSError("Address already in use")
            return fake_httpd

        buf = io.StringIO()
        bridge = crowpanel_bridge.CrowPanelBridge(SimpleNamespace(), host="127.0.0.1", port=18799, token="t" * 20)
        with patch.object(crowpanel_bridge, "_CrowPanelHTTPServer", side_effect=flaky_server), \
                patch.object(crowpanel_bridge.time, "sleep") as mock_sleep, \
                contextlib.redirect_stdout(buf):
            bridge.start(bind_retries=4, bind_retry_delay_s=0.1)
        try:
            self.assertTrue(bridge.listening)
            self.assertEqual(calls["n"], 3)
            self.assertEqual(mock_sleep.call_count, 2)
            self.assertEqual(buf.getvalue().count("ERROR: bind 127.0.0.1:18799 failed"), 2)
        finally:
            bridge.stop()

    def test_listener_bind_retry_exhaustion_logs_and_raises_without_sockets(self):
        import contextlib
        import io

        buf = io.StringIO()
        bridge = crowpanel_bridge.CrowPanelBridge(SimpleNamespace(), host="127.0.0.1", port=18799, token="t" * 20)
        with patch.object(crowpanel_bridge, "_CrowPanelHTTPServer", side_effect=OSError("Address in use")) as mock_srv, \
                patch.object(crowpanel_bridge.time, "sleep") as mock_sleep, \
                contextlib.redirect_stdout(buf):
            with self.assertRaises(OSError):
                bridge.start(bind_retries=3, bind_retry_delay_s=0.1)
        self.assertFalse(bridge.listening)
        self.assertEqual(mock_srv.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)
        self.assertIn("Address in use", bridge._last_bind_error or "")
        self.assertEqual(buf.getvalue().count("ERROR: bind 127.0.0.1:18799 failed"), 3)

    def test_no_configured_token_opens_no_lan_port(self):
        from types import SimpleNamespace as NS
        excluded = {"OPENBRIDGE_CROWPANEL_TOKEN", "OB_CROWPANEL_TOKEN", "OB_CROWPANEL_TLS", "OPENBRIDGE_CROWPANEL_TLS"}
        env = {k: v for k, v in os.environ.items() if k not in excluded}
        with patch.dict(os.environ, env, clear=True), \
                patch("src.runtime.crowpanel_bridge._read_vault_token", return_value=None):
            bridge = crowpanel_bridge.start_crowpanel_bridge(NS(), host="127.0.0.1", port=0)
        try:
            self.assertEqual(bridge.token_source, "none")
            self.assertFalse(bridge.listening)
            from src.runtime import api_v2
            st, payload = api_v2.get(NS(crowpanel_bridge=bridge), "/api/v2/crowpanel/status", {})
            self.assertEqual(st, 200)
            self.assertTrue(payload["enabled"])
            self.assertFalse(payload["lan_listener"])
            self.assertIsNone(payload["port"])
        finally:
            bridge.stop()

    def test_env_token_opens_the_lan_port(self):
        from types import SimpleNamespace as NS
        with patch.dict(os.environ, {"OPENBRIDGE_CROWPANEL_TOKEN": "panel-token-0123456789"}), \
                patch("src.runtime.crowpanel_bridge._read_vault_token", return_value=None):
            bridge = crowpanel_bridge.start_crowpanel_bridge(NS(), host="127.0.0.1", port=0)
        try:
            self.assertEqual(bridge.token_source, "environment")
            self.assertTrue(bridge.listening)
        finally:
            bridge.stop()

    def test_second_bridge_cannot_bind_the_same_port(self):
        from types import SimpleNamespace as NS

        first = crowpanel_bridge.CrowPanelBridge(
            NS(), host="127.0.0.1", port=0, token="first-token-0123456789"
        ).start()
        try:
            second = crowpanel_bridge.CrowPanelBridge(
                NS(), host="127.0.0.1", port=first.port, token="second-token-012345"
            )
            with self.assertRaises(OSError):
                second.start()
        finally:
            first.stop()

    def test_second_process_cannot_bind_the_same_port(self):
        import subprocess
        import sys

        first = crowpanel_bridge.CrowPanelBridge(
            SimpleNamespace(), host="127.0.0.1", port=0, token="first-token-0123456789"
        ).start()
        script = (
            "import sys\n"
            "from types import SimpleNamespace\n"
            "from src.runtime.crowpanel_bridge import CrowPanelBridge\n"
            "b = CrowPanelBridge(SimpleNamespace(), host='127.0.0.1', "
            "port=int(sys.argv[1]), token='second-token-0123456789')\n"
            "try:\n"
            "    b.start()\n"
            "except OSError:\n"
            "    sys.exit(0)\n"
            "b.stop()\n"
            "sys.exit(2)\n"
        )
        try:
            result = subprocess.run(
                [sys.executable, "-c", script, str(first.port)],
                cwd=os.getcwd(), capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
        finally:
            first.stop()

    def test_configured_ip_locks_clients(self):
        from types import SimpleNamespace as NS
        with patch.dict(os.environ, {"OPENBRIDGE_CROWPANEL_IP": "192.168.1.50"}):
            bridge = crowpanel_bridge.CrowPanelBridge(NS(), host="127.0.0.1", port=0, token="t" * 20)
        self.assertTrue(bridge.client_ip_locked)
        with patch.dict(os.environ, {"OPENBRIDGE_CROWPANEL_IP": ""}):
            bridge2 = crowpanel_bridge.CrowPanelBridge(NS(), host="127.0.0.1", port=0, token="t" * 20)
        self.assertFalse(bridge2.client_ip_locked)

    def test_read_vault_token_queries_credential_vault_first(self):
        import sys
        import types
        from unittest.mock import MagicMock, patch
        from src.runtime.crowpanel_bridge import _read_vault_token

        fake_vault_inst = MagicMock()
        fake_vault_inst.get.return_value = "  vault-secret-token  "
        fake_vault_cls = MagicMock(return_value=fake_vault_inst)
        fake_mod = types.ModuleType("src.fabric.credential_vault")
        fake_mod.Vault = fake_vault_cls

        fallback_vault = MagicMock()
        fallback_vault.get.return_value = "fallback-token"
        dummy_srv = types.SimpleNamespace(vault=fallback_vault)

        with patch.dict(sys.modules, {"src.fabric.credential_vault": fake_mod}):
            tok = _read_vault_token(dummy_srv, "crowpanel-bridge-token")

        self.assertEqual(tok, "vault-secret-token")
        fake_vault_inst.get.assert_called_once_with("crowpanel-bridge-token")
        fallback_vault.get.assert_not_called()

    def test_handle_execute_blocks_pc_job(self):
        import threading
        import types
        from unittest.mock import MagicMock, patch
        from src.runtime.crowpanel_bridge import CrowPanelBridge

        dummy_srv = types.SimpleNamespace(fabric_lock=threading.RLock(), fabric_snapshot=[])
        bridge = CrowPanelBridge(dummy_srv)
        mock_ex = MagicMock()

        with patch.object(bridge, "_get_executor", return_value=mock_ex):
            res = bridge.handle_execute(
                {"device_key": "pc", "primitive_id": "pc_job", "params": {"cmd": "calc"}}
            )

        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("state"), "BLOCKED")
        self.assertIn("pc_job", str(res.get("error", "")))
        mock_ex.execute.assert_not_called()

    def test_handle_ask_lang_en_replies(self):
        import threading
        import types
        from unittest.mock import patch
        from src.runtime.crowpanel_bridge import CrowPanelBridge

        dummy_srv = types.SimpleNamespace(
            fabric_lock=threading.RLock(),
            fabric_snapshot=[
                {"key": "vac1", "name": "Roborock", "category": "vacuum"},
                {"key": "light1", "name": "Desk Lamp", "category": "light"},
            ],
        )
        bridge = CrowPanelBridge(dummy_srv)

        res_ui = bridge.handle_ask(
            {"text": "show buttons for vacuum and lights", "lang": "en", "push_to_screen": False}
        )
        self.assertTrue(res_ui.get("ok"))
        self.assertEqual(res_ui.get("mode"), "ui_controls")
        self.assertIn("Vacuum", res_ui.get("reply", ""))
        self.assertIn("Lights", res_ui.get("reply", ""))

        with patch("src.ai.oracle.oracle_answer", return_value={"answer": ""}):
            res_oracle = bridge.handle_ask(
                {"text": "What is the status?", "lang": "en", "push_to_screen": False}
            )
        self.assertEqual(res_oracle.get("reply"), "No answer available")

        with (
            patch("src.ai.oracle.classify", return_value="GENERAL"),
            patch(
                "src.ai.voice_intent.compile_intent",
                return_value={"outcome": "proposal", "primitive_id": "bounded_discovery"},
            ),
            patch.object(bridge, "handle_scan", return_value={"device_count": 3, "devices": []}),
        ):
            res_scan = bridge.handle_ask({"text": "scan network", "lang": "en", "push_to_screen": False})
        self.assertEqual(res_scan.get("reply"), "Scan OK: 3 devices")

        with (
            patch("src.ai.oracle.classify", return_value="GENERAL"),
            patch("src.ai.voice_intent.compile_intent", return_value={"outcome": "unsupported"}),
        ):
            res_unknown = bridge.handle_ask(
                {"text": "unrecognized order", "lang": "en", "push_to_screen": False}
            )
        self.assertEqual(res_unknown.get("reply"), "Command not understood")

    def test_local_server_close_stops_crowpanel_bridge(self):
        from unittest.mock import MagicMock
        import src.server as ob_server

        srv = ob_server.create_server(0)
        fake_bridge = MagicMock()
        srv.crowpanel_bridge = fake_bridge
        srv.server_close()

        fake_bridge.stop.assert_called_once()
        self.assertIsNone(srv.crowpanel_bridge)

        srv2 = ob_server.create_server(0)
        failing_bridge = MagicMock()
        failing_bridge.stop.side_effect = RuntimeError("stop failure")
        srv2.crowpanel_bridge = failing_bridge
        srv2.server_close()

        failing_bridge.stop.assert_called_once()
        self.assertIsNone(srv2.crowpanel_bridge)

    def test_bearer_and_ob_env_token_auth(self):
        def _get_status(port: int, headers: dict[str, str] | None = None) -> tuple[int, str]:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/crowpanel/hub",
                headers=headers or {},
                method="GET",
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    return resp.status, str(resp.headers.get("WWW-Authenticate") or "")
            except urllib.error.HTTPError as exc:
                return exc.code, str(exc.headers.get("WWW-Authenticate") or "")

        tok = "bearer-shared-secret-99"
        bridge = crowpanel_bridge.CrowPanelBridge(
            SimpleNamespace(),
            host="127.0.0.1",
            port=0,
            auth_token=tok,
        ).start()
        try:
            self.assertEqual(bridge.auth_token, tok)
            st_none, www_auth = _get_status(bridge.port)
            self.assertEqual(st_none, 401)
            self.assertIn("Bearer", www_auth)

            st_wrong, _ = _get_status(bridge.port, {"Authorization": "Bearer wrong-token"})
            self.assertEqual(st_wrong, 401)

            st_scheme, _ = _get_status(bridge.port, {"Authorization": f"Basic {tok}"})
            self.assertEqual(st_scheme, 401)

            st_bearer, _ = _get_status(bridge.port, {"Authorization": f"Bearer {tok}"})
            self.assertEqual(st_bearer, 200)

            st_hdr, _ = _get_status(bridge.port, {"X-OpenBridge-Token": tok})
            self.assertEqual(st_hdr, 200)
        finally:
            bridge.stop()

        env_tok = "ob-env-token-0123456789"
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("OPENBRIDGE_CROWPANEL_TOKEN", "OB_CROWPANEL_TOKEN", "OB_CROWPANEL_TLS")
        }
        clean_env["OB_CROWPANEL_TOKEN"] = env_tok
        with patch.dict(os.environ, clean_env, clear=True), \
                patch("src.runtime.crowpanel_bridge._read_vault_token", return_value=None):
            env_bridge = crowpanel_bridge.start_crowpanel_bridge(
                SimpleNamespace(), host="127.0.0.1", port=0
            )
        try:
            self.assertEqual(env_bridge.token_source, "environment")
            self.assertTrue(env_bridge.listening)
            self.assertEqual(_get_status(env_bridge.port)[0], 401)
            self.assertEqual(_get_status(env_bridge.port, {"Authorization": f"Bearer {env_tok}"})[0], 200)
        finally:
            env_bridge.stop()

    def test_tls_server_ssl_context_and_cert_config(self):
        # 1. Explicit ssl_context wraps the listening socket as SSLSocket and reports https/tls=True.
        server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        bridge = crowpanel_bridge.CrowPanelBridge(
            SimpleNamespace(),
            host="127.0.0.1",
            port=0,
            auth_token="tls-test-token-1234",
            ssl_context=server_ctx,
        ).start()
        try:
            self.assertTrue(bridge.listening)
            self.assertTrue(bridge.tls_enabled)
            self.assertEqual(bridge.scheme, "https")
            self.assertTrue(bridge.base_url.startswith("https://127.0.0.1:"))
            self.assertTrue(bridge.health()["tls"])
            self.assertIsInstance(bridge._httpd.socket, ssl.SSLSocket)
        finally:
            bridge.stop()

        # 2. Fail-closed when TLS is requested without ssl_context or tls_cert.
        with self.assertRaises(ValueError):
            crowpanel_bridge.CrowPanelBridge(
                SimpleNamespace(),
                host="127.0.0.1",
                port=0,
                auth_token="tls-test-token-1234",
                https=True,
            )

        with patch.dict(os.environ, {"OB_CROWPANEL_TLS": "1"}, clear=False):
            with patch.dict(os.environ, {"OB_CROWPANEL_TLS_CERT": "", "OPENBRIDGE_CROWPANEL_TLS_CERT": ""}):
                with self.assertRaises(ValueError):
                    crowpanel_bridge.CrowPanelBridge(
                        SimpleNamespace(),
                        host="127.0.0.1",
                        port=0,
                        auth_token="tls-test-token-1234",
                    )

        # 3. tls_cert + tls_key (explicit or via OB_CROWPANEL_TLS_CERT/KEY) configures TLS >= 1.2.
        loaded_chains: list[tuple[str, str | None]] = []

        def fake_load_cert_chain(self_ctx: ssl.SSLContext, certfile: str, keyfile: str | None = None) -> None:
            loaded_chains.append((certfile, keyfile))

        with patch.object(ssl.SSLContext, "load_cert_chain", fake_load_cert_chain):
            cert_bridge = crowpanel_bridge.CrowPanelBridge(
                SimpleNamespace(),
                host="127.0.0.1",
                port=0,
                auth_token="tls-test-token-1234",
                tls_cert="/tmp/crowpanel.crt",
                tls_key="/tmp/crowpanel.key",
            )
            self.assertTrue(cert_bridge.tls_enabled)
            self.assertEqual(cert_bridge.ssl_context.minimum_version, ssl.TLSVersion.TLSv1_2)
            self.assertEqual(loaded_chains[-1], ("/tmp/crowpanel.crt", "/tmp/crowpanel.key"))

            with patch.dict(
                os.environ,
                {
                    "OB_CROWPANEL_TLS": "1",
                    "OB_CROWPANEL_TLS_CERT": "/tmp/env.crt",
                    "OB_CROWPANEL_TLS_KEY": "/tmp/env.key",
                },
            ):
                env_tls_bridge = crowpanel_bridge.CrowPanelBridge(
                    SimpleNamespace(),
                    host="127.0.0.1",
                    port=0,
                    auth_token="tls-test-token-1234",
                )
            self.assertTrue(env_tls_bridge.tls_enabled)
            self.assertEqual(loaded_chains[-1], ("/tmp/env.crt", "/tmp/env.key"))

    def test_client_https_ssl_context_and_ob_env_tls(self):
        calls: list[dict[str, Any]] = []

        class _FakeResp:
            status = 200

            def __init__(self, body: bytes = b'{"value": true, "state": "ON"}') -> None:
                self._body = body

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

            def read(self, limit: int = -1) -> bytes:
                return self._body

        def fake_urlopen(req: urllib.request.Request, timeout: float | None = None, **kwargs: Any) -> _FakeResp:
            calls.append({
                "url": req.full_url,
                "headers": dict(req.header_items()),
                "kwargs": dict(kwargs),
            })
            return _FakeResp()

        client_ctx = ssl.create_default_context()
        with patch.object(crowpanel_bridge.urllib.request, "urlopen", fake_urlopen):
            res_push = crowpanel_bridge.push_message_to_crowpanel(
                "192.168.1.50",
                "TLS hello",
                https=True,
                ssl_context=client_ctx,
                auth_token="client-tok-77",
            )
            self.assertTrue(res_push.get("ok"), res_push)
            self.assertTrue(calls[-1]["url"].startswith("https://192.168.1.50/text/OpenBridge%20Message/set"))
            self.assertIs(calls[-1]["kwargs"].get("context"), client_ctx)
            self.assertEqual(calls[-1]["headers"].get("Authorization"), "Bearer client-tok-77")
            self.assertEqual(calls[-1]["headers"].get("X-openbridge-token"), "client-tok-77")

            res_h2 = crowpanel_bridge.read_crowpanel_h2("https://192.168.1.50:8443")
            self.assertTrue(res_h2.get("ok"), res_h2)
            self.assertEqual(res_h2.get("ip"), "192.168.1.50:8443")
            self.assertTrue(calls[-1]["url"].startswith("https://192.168.1.50:8443/text_sensor/"))
            self.assertIsInstance(calls[-1]["kwargs"].get("context"), ssl.SSLContext)
            self.assertGreaterEqual(calls[-1]["kwargs"]["context"].minimum_version, ssl.TLSVersion.TLSv1_2)

            with patch.dict(os.environ, {"OB_CROWPANEL_TLS": "1"}):
                res_env = crowpanel_bridge.trigger_crowpanel_sync("192.168.1.50")
            self.assertTrue(res_env.get("ok"), res_env)
            self.assertEqual(calls[-1]["url"], "https://192.168.1.50/button/Sync%20OpenBridge%20Hub/press")
            self.assertIsInstance(calls[-1]["kwargs"].get("context"), ssl.SSLContext)

            # Default HTTP keeps http:// and omits `context` kwarg for backwards compatibility.
            with patch.dict(os.environ, {"OB_CROWPANEL_TLS": "", "OPENBRIDGE_CROWPANEL_TLS": ""}):
                res_http = crowpanel_bridge.trigger_crowpanel_sync("192.168.1.50")
            self.assertTrue(res_http.get("ok"), res_http)
            self.assertTrue(calls[-1]["url"].startswith("http://192.168.1.50/"))
            self.assertNotIn("context", calls[-1]["kwargs"])

        # Non-LAN HTTPS targets remain blocked.
        for bad in ("https://example.com", "https://169.254.169.254"):
            res_bad = crowpanel_bridge.read_crowpanel_h2(bad)
            self.assertFalse(res_bad.get("ok"))
            self.assertEqual(res_bad.get("error"), "invalid_lan_target")


if __name__ == "__main__":
    unittest.main()
