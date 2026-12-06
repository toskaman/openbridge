from __future__ import annotations

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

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

        status_query, _, _ = self._request("GET", f"/crowpanel/hub?token={self.TOKEN}")
        self.assertEqual(status_query, 200)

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


if __name__ == "__main__":
    unittest.main()
