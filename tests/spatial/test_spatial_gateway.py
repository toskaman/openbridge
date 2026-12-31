"""Exhaustive test suite for OpenBridge Spatial MR/AR backend layer."""
from __future__ import annotations

import base64
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import socket
import ssl
import struct
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from src.spatial.anchors import CATEGORY_ARCHETYPES, SpatialAnchor, SpatialAnchorStore
from src.spatial.demo_director import (
    ACT_ORDER,
    MIN_INTERVAL_S,
    SLIDER_BURST,
    DemoAct,
    DemoDirector,
    SliderBurstGuard,
    SpatialRbacPolicy,
    SpatialRole,
    is_slider_command,
)
from src.spatial.gateway import (
    MAX_BODY_BYTES,
    SpatialGateway,
    ensure_self_signed_cert,
    execute_body_for_upstream,
    normalize_execute_body,
    validate_bind_ip,
    with_observed_facts,
    ws_accept_key,
    ws_read_frame,
)


class _FakeWindowsBridge:
    def __init__(self) -> None:
        self.hello = {"agent_id": "studio-pc2", "arch": "amd64", "version": "4.2", "channel": "sealed"}
        self.channel = "sealed"
        self.peer_ip = "192.168.1.77"
        self.last_error = None

    def connected(self) -> bool:
        return True


class FakeLocalServer:
    """Minimal loopback HTTP server mimicking OpenBridge LocalServer /api/v2/* routes."""

    def __init__(self) -> None:
        self.csrf_token = "loopback-csrf-secret"
        self.received_posts: list[tuple[str, dict[str, Any], dict[str, str]]] = []
        self.graph: dict[str, Any] = {
            "schema_version": 1,
            "devices": [
                {
                    "key": "dev-pc1",
                    "category": "computer",
                    "label": "OpenBridge PC #1",
                    "identifier_kinds": ["windows_machine_guid", "mdns"],
                    "facts": {
                        "ip": {"value": "192.168.1.42", "verified": True},
                        "hostname": {"value": "WORKSTATION-01", "verified": True},
                    },
                    "capabilities": [{"name": "inspect", "status": "REAL_HARDWARE_VERIFIED", "level": "read"}],
                    "last_seen": "2026-12-18T00:00:00+00:00",
                    "possibly_same_as": [],
                },
                {
                    "key": "dev-tv1",
                    "category": "tv",
                    "label": "Living Room TV",
                    "identifier_kinds": ["ssdp", "mdns"],
                    "facts": {"ip": {"value": "192.168.1.55", "verified": True}},
                    "capabilities": [{"name": "media_control", "status": "REAL_HARDWARE_VERIFIED", "level": "write"}],
                    "last_seen": "2026-12-18T00:00:00+00:00",
                    "possibly_same_as": [],
                },
                {
                    "key": "dev-pc2",
                    "category": "computer",
                    "label": "Studio PC #2",
                    "identifier_kinds": ["windows_machine_guid"],
                    "facts": {"ip": {"value": "192.168.1.77", "verified": True}},
                    "capabilities": [{"name": "windows_diagnostics", "status": "REAL_HARDWARE_VERIFIED", "level": "read"}],
                    "last_seen": "2026-12-18T00:00:00+00:00",
                    "possibly_same_as": [],
                },
            ],
            "links": [],
            "possible_duplicates": [],
        }
        self.hardware_facts: dict[str, Any] = {
            "devices": [
                {
                    "key": "dev-pc1",
                    "category": "computer",
                    "label": "OpenBridge PC #1",
                    "metrics": {
                        "cpu_percent": 31.5,
                        "ram_percent": 52.0,
                        "ip_address": "192.168.1.42",
                        "top_processes": ["chrome.exe", "python.exe", "blender.exe"],
                        "active_window": "SecretProject - VS Code",
                    },
                }
            ]
        }
        self.capabilities: dict[str, Any] = {
            "capabilities": [
                {"capability_id": "dev-tv1:media_control", "device_key": "dev-tv1", "controllable": True, "reversible": True}
            ]
        }
        self.audio_status: dict[str, Any] = {"streaming": False, "device": "default", "sample_rate": 16000}
        self.crowpanel_status: dict[str, Any] = {
            "connected": True,
            "peer_ip": "192.168.1.88",
            "tiles": [{"id": "lights", "label": "Lights", "state": "on"}],
        }
        self.relays: dict[str, Any] = {
            "relays": [
                {"device_key": "dev-pc2", "label": "Companion PC #2", "paired": True, "fresh_s": 4, "peer_ip": "192.168.1.77"}
            ]
        }
        self.windows_bridge = _FakeWindowsBridge()

        parent = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, *_: Any) -> None:
                return

            def _reply(self, code: int, data: Any) -> None:
                raw = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                path = self.path.split("?", 1)[0]
                routes = {
                    "/api/v2/graph": parent.graph,
                    "/api/v2/capabilities": parent.capabilities,
                    "/api/v2/hardware/facts": parent.hardware_facts,
                    "/api/v2/audio/status": parent.audio_status,
                    "/api/v2/crowpanel/status": parent.crowpanel_status,
                    "/api/v2/relays": parent.relays,
                    "/api/v2/remote_controls": {"controls": [{"id": "tv_vol"}]},
                    "/api/v2/onboarding/install-portal": {"secret": "should_never_relay"},
                }
                if path in routes:
                    self._reply(200, routes[path])
                else:
                    self._reply(404, {"error": "not found"})

            def do_POST(self) -> None:
                path = self.path.split("?", 1)[0]
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                parent.received_posts.append((path, body, dict(self.headers)))
                self._reply(200, {"ok": True, "echo_path": path, "echo_body": body})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.port = int(self._httpd.server_address[1])
        self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread.join(timeout=2.0)


def _http_req(
    port: int,
    method: str,
    path: str,
    *,
    body: Any = None,
    headers: dict[str, str] | None = None,
    raw_body: bytes | None = None,
) -> tuple[int, Any, dict[str, str]]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5.0)
    hdrs = dict(headers or {})
    data: bytes | None = raw_body
    if body is not None and raw_body is None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    if data is not None:
        hdrs.setdefault("Content-Length", str(len(data)))
    try:
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            parsed = raw.decode("utf-8", errors="replace")
        return resp.status, parsed, resp_headers
    finally:
        conn.close()


def _ws_mask_frame(payload: bytes, opcode: int = 0x1) -> bytes:
    mask = b"\x12\x34\x56\x78"
    masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
    length = len(payload)
    first = 0x80 | (opcode & 0x0F)
    if length < 126:
        hdr = struct.pack("!BB", first, 0x80 | length)
    else:
        hdr = struct.pack("!BBH", first, 0x80 | 126, length)
    return hdr + mask + masked


@pytest.fixture
def upstream():
    srv = FakeLocalServer()
    yield srv
    srv.close()


@pytest.fixture
def gateway(upstream: FakeLocalServer, tmp_path: Path):
    webxr = tmp_path / "webxr"
    webxr.mkdir()
    (webxr / "index.html").write_text("<html><body>OpenBridge WebXR</body></html>", encoding="utf-8")
    (webxr / "app.js").write_text("console.log('xr');", encoding="utf-8")

    gw = SpatialGateway(
        bind_ip="127.0.0.1",
        port=0,
        upstream_port=upstream.port,
        pin="654321",
        anchors_path=tmp_path / "anchors.json",
        webxr_dir=webxr,
        local_server=upstream,
        stream_interval_s=0.05,
    ).start()
    yield gw
    gw.stop()


# ---------------- 1. Fail-closed bind validation ----------------

@pytest.mark.parametrize(
    "bad_ip",
    ["0.0.0.0", "::", "", "   ", "*", "0:0:0:0:0:0:0:0", "8.8.8.8", "224.0.0.1", "not-an-ip", None],
)
def test_fail_closed_bind_ip_rejected(bad_ip: Any) -> None:
    with pytest.raises(ValueError):
        validate_bind_ip(bad_ip)
    with pytest.raises(ValueError):
        SpatialGateway(bind_ip=bad_ip)


@pytest.mark.parametrize("good_ip", ["127.0.0.1", "192.168.1.42", "10.0.0.15", "172.16.5.20", "::1"])
def test_valid_lan_or_loopback_bind_ip_accepted(good_ip: str) -> None:
    assert validate_bind_ip(good_ip) == good_ip


# ---------------- 2. Pairing PIN / HMAC, TTL & 401 enforcement ----------------

def test_unauthenticated_rejected_and_pin_hmac_pairing(gateway: SpatialGateway) -> None:
    status, data, _ = _http_req(gateway.port, "GET", "/spatial/v1/health")
    assert status == 200
    assert data["ok"] is True
    assert "654321" not in json.dumps(data)

    for route in ("/spatial/v1/snapshot", "/spatial/v1/anchors", "/spatial/v1/director", "/api/v2/graph"):
        st, body, _ = _http_req(gateway.port, "GET", route)
        assert st == 401, f"{route} should return 401"
        assert body["code"] == "unauthorized"

    st, _, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "000000"})
    assert st == 401

    st, pair_data, _ = _http_req(
        gateway.port,
        "POST",
        "/spatial/v1/pair",
        body={"pin": "654321", "device_name": "Meta Quest 3", "role": "OWNER"},
    )
    assert st == 200
    token = pair_data["token"]
    assert pair_data["role"] == "OWNER"
    assert pair_data["ttl_s"] > 0

    st, snap, _ = _http_req(gateway.port, "GET", "/spatial/v1/snapshot", headers={"Authorization": f"Bearer {token}"})
    assert st == 200
    assert snap["windows_bridge"]["connected"] is True
    assert snap["multi_pc"]["remote_count"] >= 2

    nonce = "quest3-nonce-abc123"
    proof = hmac.new(b"654321", nonce.encode("utf-8"), hashlib.sha256).hexdigest()
    st, hmac_pair, _ = _http_req(
        gateway.port,
        "POST",
        "/spatial/v1/pair",
        body={"hmac": proof, "nonce": nonce, "role": "VIEWER", "device_name": "Quest 3S Viewer"},
    )
    assert st == 200
    assert hmac_pair["role"] == "VIEWER"

    st, unpair_res, _ = _http_req(gateway.port, "POST", "/spatial/v1/unpair", headers={"Authorization": f"Bearer {token}"})
    assert st == 200 and unpair_res["revoked"] is True
    st, _, _ = _http_req(gateway.port, "GET", "/spatial/v1/snapshot", headers={"Authorization": f"Bearer {token}"})
    assert st == 401


def test_session_token_ttl_expiration(upstream: FakeLocalServer, tmp_path: Path) -> None:
    now = [1000.0]
    gw = SpatialGateway(
        bind_ip="127.0.0.1",
        port=0,
        upstream_port=upstream.port,
        pin="246810",
        session_ttl_s=120.0,
        anchors_path=tmp_path / "ttl_anchors.json",
        clock=lambda: now[0],
    ).start()
    try:
        st, pair, _ = _http_req(gw.port, "POST", "/spatial/v1/pair", body={"pin": "246810", "ttl_s": 60.0})
        assert st == 200
        hdr = {"Authorization": f"Bearer {pair['token']}"}
        assert _http_req(gw.port, "GET", "/spatial/v1/director", headers=hdr)[0] == 200
        now[0] += 61.0
        assert _http_req(gw.port, "GET", "/spatial/v1/director", headers=hdr)[0] == 401
    finally:
        gw.stop()


# ---------------- 3. RBAC VIEWER vs DEMO_OPERATOR vs OWNER ----------------

def test_rbac_viewer_demo_operator_owner_enforcement(gateway: SpatialGateway, upstream: FakeLocalServer) -> None:
    def pair_as(role: str) -> dict[str, str]:
        st, d, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": role})
        assert st == 200
        return {"Authorization": f"Bearer {d['token']}"}

    viewer_hdr = pair_as("VIEWER")
    demo_hdr = pair_as("DEMO_OPERATOR")
    owner_hdr = pair_as("OWNER")

    assert _http_req(gateway.port, "GET", "/api/v2/graph", headers=viewer_hdr)[0] == 200
    assert _http_req(gateway.port, "POST", "/api/v2/execute", headers=viewer_hdr, body={"primitive": "light", "consent": True})[0] == 403
    assert _http_req(gateway.port, "POST", "/api/v2/crowpanel/ask", headers=viewer_hdr, body={"prompt": "hi"})[0] == 403
    assert _http_req(gateway.port, "POST", "/api/v2/audio/stream/start", headers=viewer_hdr, body={})[0] == 403
    assert _http_req(gateway.port, "POST", "/spatial/v1/director/act", headers=viewer_hdr, body={"action": "next"})[0] == 403

    for allowed_prim in ("esphome", "light", "switch", "media_set", "media_undo", "volume", "crowpanel"):
        st, res, _ = _http_req(
            gateway.port,
            "POST",
            "/api/v2/execute",
            headers=demo_hdr,
            body={"primitive": allowed_prim, "consent": True, "device_key": f"dev-{allowed_prim}"},
        )
        assert st == 200, f"DEMO_OPERATOR should allow {allowed_prim}, got {st}: {res}"

    for blocked_prim in ("pc_job", "pc_run", "ota", "restart", "reboot", "exec.run"):
        st, res, _ = _http_req(
            gateway.port,
            "POST",
            "/api/v2/execute",
            headers=demo_hdr,
            body={"primitive": blocked_prim, "consent": True},
        )
        assert st == 403, f"DEMO_OPERATOR must block {blocked_prim}"
        assert res["code"] == "primitive_blocked_for_demo_operator"

    st_no_consent, res_no_consent, _ = _http_req(
        gateway.port,
        "POST",
        "/api/v2/execute",
        headers=owner_hdr,
        body={"primitive": "pc_job", "args": {"command": "echo hi"}},
    )
    assert st_no_consent == 403
    assert res_no_consent["code"] == "consent_required"

    st_owner_ok, res_owner_ok, _ = _http_req(
        gateway.port,
        "POST",
        "/api/v2/execute",
        headers=owner_hdr,
        body={"primitive": "pc_job", "consent": True, "args": {"command": "echo hi"}},
    )
    assert st_owner_ok == 200
    assert res_owner_ok["ok"] is True
    assert upstream.received_posts[-1][2].get("X-CSRF-Token") == "loopback-csrf-secret"


# ---------------- 4. Relay allowlist & payload cap ----------------

def test_relay_allowlist_and_body_cap(gateway: SpatialGateway) -> None:
    st, d, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": "OWNER"})
    hdr = {"Authorization": f"Bearer {d['token']}"}

    st, data, _ = _http_req(gateway.port, "GET", "/api/v2/remote_controls", headers=hdr)
    assert st == 200 and data["controls"] == [{"id": "tv_vol"}]

    st, body, _ = _http_req(gateway.port, "GET", "/api/v2/onboarding/install-portal", headers=hdr)
    assert st == 403 and body["code"] == "route_not_allowed"

    oversized = b'{"primitive":"light","consent":true,"pad":"' + (b"x" * (MAX_BODY_BYTES + 100)) + b'"}'
    st, body, _ = _http_req(
        gateway.port,
        "POST",
        "/api/v2/execute",
        headers={**hdr, "Content-Type": "application/json"},
        raw_body=oversized,
    )
    assert st == 413 and body["code"] == "payload_too_large"


# ---------------- 5. SpatialAnchorStore persistence, rotation fallback & conflict guard ----------------

def test_anchor_store_persistence_key_rotation_and_conflict_guard(tmp_path: Path) -> None:
    store_file = tmp_path / "spatial_anchors.json"
    store = SpatialAnchorStore(store_file)

    a1 = store.upsert(
        {
            "anchor_id": "anc-tv",
            "ovr_uuid": "11111111-2222-3333-4444-555555555555",
            "device_key": "dev-tv-old",
            "label": "Living Room TV",
            "category": "tv",
            "identifier_kinds": ["ssdp", "mdns"],
            "model_archetype": "display",
            "position": [1.2, 1.4, -2.5],
            "rotation": [0.0, 0.0, 0.0, 1.0],
            "local_bounds": [1.2, 0.7, 0.1],
            "room_id": "living-room",
        }
    )
    assert a1.anchor_id == "anc-tv"
    assert store_file.exists()

    reloaded = SpatialAnchorStore(store_file)
    loaded_anchor = reloaded.get("anc-tv")
    assert loaded_anchor is not None
    assert loaded_anchor.ovr_uuid == "11111111-2222-3333-4444-555555555555"

    rotated_graph = {
        "devices": [
            {
                "key": "dev-tv-rotated",
                "label": "Living Room TV",
                "category": "tv",
                "identifier_kinds": ["mdns", "cast"],
                "possibly_same_as": [],
                "last_seen": "2026-12-18T00:01:00+00:00",
            }
        ],
        "possible_duplicates": [],
    }
    resolved = reloaded.resolve_anchors(rotated_graph)
    assert len(resolved) == 1
    assert resolved[0]["resolved"] is True
    assert resolved[0]["resolution_status"] == "fallback_label_kind"
    assert resolved[0]["resolved_device_key"] == "dev-tv-rotated"
    assert resolved[0]["rotated"] is True

    conflicting_graph = {
        "devices": [
            {
                "key": "dev-tv-a",
                "label": "Living Room TV",
                "category": "tv",
                "identifier_kinds": ["mdns"],
                "possibly_same_as": ["dev-tv-b"],
                "last_seen": "2026-12-18T00:01:00+00:00",
            },
            {
                "key": "dev-tv-b",
                "label": "Living Room TV (2)",
                "category": "tv",
                "identifier_kinds": ["arp"],
                "possibly_same_as": ["dev-tv-a"],
                "last_seen": "2026-12-18T00:01:00+00:00",
            },
        ],
        "possible_duplicates": [["dev-tv-a", "dev-tv-b"]],
    }
    res_conflict = reloaded.resolve_anchors(conflicting_graph)
    assert res_conflict[0]["resolved"] is False
    assert res_conflict[0]["resolution_status"] == "conflict"
    assert res_conflict[0]["resolved_device_key"] is None
    assert "dev-tv-a" in res_conflict[0]["conflict_keys"]
    assert "dev-tv-b" in res_conflict[0]["conflict_keys"]


# ---------------- 6. DemoDirector 5-act state machine & privacy_mode ----------------

def test_demo_director_five_acts_and_privacy_redaction(gateway: SpatialGateway) -> None:
    director = DemoDirector()
    assert director.current_act is DemoAct.ACT_1_SPATIAL_WAKE
    seen = [director.current_act]
    for _ in range(4):
        director.next_act()
        seen.append(director.current_act)
    assert tuple(seen) == ACT_ORDER
    assert director.current_act is DemoAct.ACT_5_HONEST_REFUSAL

    st, d, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": "DEMO_OPERATOR"})
    hdr = {"Authorization": f"Bearer {d['token']}"}

    st, st_body, _ = _http_req(gateway.port, "POST", "/spatial/v1/director/act", headers=hdr, body={"act": "ACT_2_GAZE_MULTI_PC"})
    assert st == 200 and st_body["act"] == "ACT_2_GAZE_MULTI_PC"

    st, snap_raw, _ = _http_req(gateway.port, "GET", "/spatial/v1/snapshot", headers=hdr)
    assert st == 200
    assert snap_raw["privacy_redacted"] is False
    assert "192.168.1.42" in json.dumps(snap_raw)
    assert "blender.exe" in json.dumps(snap_raw)

    st, priv_state, _ = _http_req(gateway.port, "POST", "/spatial/v1/director/privacy", headers=hdr, body={"privacy_mode": True})
    assert st == 200 and priv_state["privacy_mode"] is True

    st, snap_priv, _ = _http_req(gateway.port, "GET", "/spatial/v1/snapshot", headers=hdr)
    assert st == 200
    assert snap_priv["privacy_redacted"] is True
    dumped = json.dumps(snap_priv)
    assert "192.168.1.42" not in dumped
    assert "192.168.1.77" not in dumped
    assert "192.168.1.88" not in dumped
    assert "blender.exe" not in dumped
    assert "SecretProject" not in dumped
    assert "[REDACTED" in dumped


# ---------------- 7. Anti-burst guard (MIN_INTERVAL_S=0.5, SLIDER_BURST=8) ----------------

def test_slider_anti_burst_guard_unit_and_http(upstream: FakeLocalServer, tmp_path: Path) -> None:
    now = [100.0]
    guard = SliderBurstGuard(min_interval_s=MIN_INTERVAL_S, burst=SLIDER_BURST, clock=lambda: now[0])
    assert is_slider_command("/api/v2/execute", {"primitive": "media_set", "args": {"setting": "volume", "value": 40}}) is True
    assert is_slider_command("/api/v2/execute", {"primitive": "pc_job", "args": {"command": "dir"}}) is False

    for i in range(SLIDER_BURST):
        ok, retry = guard.check_and_consume("sess1:dev-tv1")
        assert ok is True and retry == 0.0, f"tick {i} should succeed"

    ok, retry = guard.check_and_consume("sess1:dev-tv1")
    assert ok is False and retry > 0.0

    now[0] += 0.2
    ok, _ = guard.check_and_consume("sess1:dev-tv1")
    assert ok is False

    now[0] += 0.31
    ok, retry = guard.check_and_consume("sess1:dev-tv1")
    assert ok is True and retry == 0.0

    http_now = [200.0]
    gw = SpatialGateway(
        bind_ip="127.0.0.1",
        port=0,
        upstream_port=upstream.port,
        pin="112233",
        anchors_path=tmp_path / "a.json",
        burst_guard=SliderBurstGuard(min_interval_s=MIN_INTERVAL_S, burst=SLIDER_BURST, clock=lambda: http_now[0]),
    ).start()
    try:
        _, pair, _ = _http_req(gw.port, "POST", "/spatial/v1/pair", body={"pin": "112233", "role": "DEMO_OPERATOR"})
        hdr = {"Authorization": f"Bearer {pair['token']}"}
        payload = {"primitive": "media_set", "device_key": "dev-tv1", "args": {"setting": "volume", "value": 50}, "consent": True}
        for _ in range(SLIDER_BURST):
            st, _, _ = _http_req(gw.port, "POST", "/api/v2/execute", headers=hdr, body=payload)
            assert st == 200
        st, err_body, _ = _http_req(gw.port, "POST", "/api/v2/execute", headers=hdr, body=payload)
        assert st == 429 and err_body["code"] == "slider_rate_limited"
    finally:
        gw.stop()


# ---------------- 8. WebSocket RFC 6455 & SSE /spatial/v1/stream ----------------

def test_sse_stream_delivers_full_and_delta_events(gateway: SpatialGateway) -> None:
    _, pair, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": "DEMO_OPERATOR"})
    token = pair["token"]

    received: list[dict[str, Any]] = []

    def reader() -> None:
        conn = http.client.HTTPConnection("127.0.0.1", gateway.port, timeout=5.0)
        try:
            conn.request("GET", f"/spatial/v1/stream?token={token}&max_events=2")
            resp = conn.getresponse()
            assert resp.status == 200
            raw = resp.read().decode("utf-8")
            for block in raw.strip().split("\n\n"):
                for line in block.splitlines():
                    if line.startswith("data: "):
                        received.append(json.loads(line[6:]))
        finally:
            conn.close()

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    time.sleep(0.12)
    st, _, _ = _http_req(
        gateway.port,
        "POST",
        "/spatial/v1/director/act",
        headers={"Authorization": f"Bearer {token}"},
        body={"act": "ACT_3_HAND_TANGIBLE"},
    )
    assert st == 200
    t.join(timeout=4.0)

    assert len(received) == 2
    assert received[0]["type"] == "full"
    assert received[1]["type"] == "delta"
    assert received[1]["changed"]["director"]["act"] == "ACT_3_HAND_TANGIBLE"


def test_websocket_rfc6455_handshake_frames_and_deltas(gateway: SpatialGateway) -> None:
    _, pair, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": "DEMO_OPERATOR"})
    token = pair["token"]

    ws_key = base64.b64encode(b"0123456789abcdef").decode("ascii")
    sock = socket.create_connection(("127.0.0.1", gateway.port), timeout=5.0)
    try:
        req = (
            f"GET /spatial/v1/ws?token={token} HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{gateway.port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        sock.sendall(req)

        header_buf = b""
        while b"\r\n\r\n" not in header_buf:
            chunk = sock.recv(4096)
            assert chunk, "Unexpected EOF during WS handshake"
            header_buf += chunk
        header_part, leftover = header_buf.split(b"\r\n\r\n", 1)
        header_text = header_part.decode("ascii")
        assert "101 Switching Protocols" in header_text
        assert f"Sec-WebSocket-Accept: {ws_accept_key(ws_key)}" in header_text

        class _BufSock:
            def __init__(self, s: socket.socket, pre: bytes) -> None:
                self._s = s
                self._buf = bytearray(pre)

            def recv(self, n: int) -> bytes:
                if self._buf:
                    out = bytes(self._buf[:n])
                    del self._buf[:n]
                    return out
                return self._s.recv(n)

        bs = _BufSock(sock, leftover)

        op, payload = ws_read_frame(bs)  # type: ignore[arg-type]
        assert op == 0x1
        init_msg = json.loads(payload.decode("utf-8"))
        assert init_msg["type"] == "full"
        assert "anchors" in init_msg["data"]

        sock.sendall(_ws_mask_frame(json.dumps({"type": "ping"}).encode("utf-8"), opcode=0x1))
        op, payload = ws_read_frame(bs)  # type: ignore[arg-type]
        assert op == 0x1
        assert json.loads(payload.decode("utf-8"))["type"] == "pong"

        st, _, _ = _http_req(
            gateway.port,
            "POST",
            "/spatial/v1/director/act",
            headers={"Authorization": f"Bearer {token}"},
            body={"act": "ACT_4_DIGITAL_TWIN_CROWPANEL"},
        )
        assert st == 200
        op, payload = ws_read_frame(bs)  # type: ignore[arg-type]
        assert op == 0x1
        delta_msg = json.loads(payload.decode("utf-8"))
        assert delta_msg["type"] == "delta"
        assert delta_msg["changed"]["director"]["act"] == "ACT_4_DIGITAL_TWIN_CROWPANEL"

        sock.sendall(_ws_mask_frame(b"", opcode=0x8))
    finally:
        sock.close()


# ---------------- 9. Static WebXR server & anti path-traversal ----------------

def test_webxr_static_serving_and_traversal_protection(gateway: SpatialGateway) -> None:
    st, html, hdrs = _http_req(gateway.port, "GET", "/xr/")
    assert st == 200
    assert "OpenBridge WebXR" in html
    assert "text/html" in hdrs["content-type"]

    st, js, hdrs = _http_req(gateway.port, "GET", "/xr/app.js")
    assert st == 200
    assert "console.log" in js

    for traversal in ("/xr/../anchors.json", "/xr/%2e%2e/anchors.json", "/xr/..\\anchors.json"):
        st, body, _ = _http_req(gateway.port, "GET", traversal)
        assert st == 403, f"Traversal {traversal} must be blocked with 403, got {st}"
        assert body["code"] == "path_traversal_blocked"


# ---------------- 10. TLS / HTTPS + WSS, partial anchor updates & secret redaction ----------------

def _https_req(
    port: int,
    method: str,
    path: str,
    *,
    body: Any = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, Any, dict[str, str]]:
    ctx = ssl._create_unverified_context()
    conn = http.client.HTTPSConnection("127.0.0.1", port, timeout=5.0, context=ctx)
    hdrs = dict(headers or {})
    data: bytes | None = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
        hdrs.setdefault("Content-Length", str(len(data)))
    try:
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            parsed = raw.decode("utf-8", errors="replace")
        return resp.status, parsed, resp_headers
    finally:
        conn.close()


def test_ensure_self_signed_cert_reuses_and_regenerates_on_ip_change(tmp_path: Path) -> None:
    tls_dir = tmp_path / "tls"
    cert1, key1, fp1 = ensure_self_signed_cert("127.0.0.1", tls_dir)
    assert cert1.is_file() and key1.is_file()
    assert len(fp1) == 64

    cert2, key2, fp2 = ensure_self_signed_cert("127.0.0.1", tls_dir)
    assert cert2 == cert1 and key2 == key1 and fp2 == fp1

    cert3, key3, fp3 = ensure_self_signed_cert("192.168.50.10", tls_dir)
    assert cert3 == cert1 and key3 == key1
    assert len(fp3) == 64
    assert fp3 != fp1


def test_https_endpoints_cors_and_wss_stream(upstream: FakeLocalServer, tmp_path: Path) -> None:
    gw = SpatialGateway(
        bind_ip="127.0.0.1",
        port=0,
        upstream_port=upstream.port,
        pin="789012",
        anchors_path=tmp_path / "anchors_tls.json",
        local_server=upstream,
        stream_interval_s=0.05,
        tls=True,
        tls_dir=tmp_path / "spatial_tls",
    ).start()
    try:
        assert gw.tls is True
        assert gw.scheme == "https"
        assert gw.ws_scheme == "wss"
        assert gw.url.startswith("https://127.0.0.1:")
        assert gw.cert_sha256 is not None and len(gw.cert_sha256) == 64

        st, health, hdrs = _https_req(
            gw.port,
            "GET",
            "/spatial/v1/health",
            headers={"Origin": "https://127.0.0.1:18766"},
        )
        assert st == 200
        assert health["ok"] is True
        assert health["tls"] is True
        assert health["scheme"] == "https"
        assert health["ws_scheme"] == "wss"
        assert health["cert_sha256"] == gw.cert_sha256
        assert "789012" not in json.dumps(health)
        assert hdrs.get("cross-origin-opener-policy") == "same-origin-allow-popups"
        assert hdrs.get("access-control-allow-origin") == "https://127.0.0.1:18766"

        st_opt, _, opt_hdrs = _https_req(
            gw.port,
            "OPTIONS",
            "/spatial/v1/pair",
            headers={"Origin": "https://evil.example"},
        )
        assert st_opt == 204
        assert "access-control-allow-origin" not in opt_hdrs

        st, pair, _ = _https_req(
            gw.port,
            "POST",
            "/spatial/v1/pair",
            body={"pin": "789012", "device_name": "Meta Quest 3 TLS", "role": "DEMO_OPERATOR"},
        )
        assert st == 200
        token = pair["token"]

        st, snap, _ = _https_req(
            gw.port,
            "GET",
            "/spatial/v1/snapshot",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert st == 200
        assert snap["windows_bridge"]["connected"] is True

        # WSS handshake + full + ping/pong + delta over ssl.SSLSocket
        ws_key = base64.b64encode(b"fedcba9876543210").decode("ascii")
        client_ctx = ssl._create_unverified_context()
        raw_sock = socket.create_connection(("127.0.0.1", gw.port), timeout=5.0)
        tls_sock = client_ctx.wrap_socket(raw_sock, server_hostname="127.0.0.1")
        try:
            peer_der = tls_sock.getpeercert(binary_form=True)
            assert peer_der is not None
            assert hashlib.sha256(peer_der).hexdigest() == gw.cert_sha256

            req = (
                f"GET /spatial/v1/ws?token={token} HTTP/1.1\r\n"
                f"Host: 127.0.0.1:{gw.port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {ws_key}\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n"
            ).encode("ascii")
            tls_sock.sendall(req)

            header_buf = b""
            while b"\r\n\r\n" not in header_buf:
                chunk = tls_sock.recv(4096)
                assert chunk, "Unexpected EOF during WSS handshake"
                header_buf += chunk
            header_part, leftover = header_buf.split(b"\r\n\r\n", 1)
            header_text = header_part.decode("ascii")
            assert "101 Switching Protocols" in header_text
            assert f"Sec-WebSocket-Accept: {ws_accept_key(ws_key)}" in header_text

            class _TlsBufSock:
                def __init__(self, s: ssl.SSLSocket, pre: bytes) -> None:
                    self._s = s
                    self._buf = bytearray(pre)

                def recv(self, n: int) -> bytes:
                    if self._buf:
                        out = bytes(self._buf[:n])
                        del self._buf[:n]
                        return out
                    return self._s.recv(n)

            bs = _TlsBufSock(tls_sock, leftover)

            op, payload = ws_read_frame(bs)  # type: ignore[arg-type]
            assert op == 0x1
            init_msg = json.loads(payload.decode("utf-8"))
            assert init_msg["type"] == "full"

            tls_sock.sendall(_ws_mask_frame(json.dumps({"type": "ping"}).encode("utf-8"), opcode=0x1))
            op, payload = ws_read_frame(bs)  # type: ignore[arg-type]
            assert op == 0x1
            assert json.loads(payload.decode("utf-8"))["type"] == "pong"

            st, _, _ = _https_req(
                gw.port,
                "POST",
                "/spatial/v1/director/act",
                headers={"Authorization": f"Bearer {token}"},
                body={"act": "ACT_5_HONEST_REFUSAL"},
            )
            assert st == 200
            op, payload = ws_read_frame(bs)  # type: ignore[arg-type]
            assert op == 0x1
            delta_msg = json.loads(payload.decode("utf-8"))
            assert delta_msg["type"] == "delta"
            assert delta_msg["changed"]["director"]["act"] == "ACT_5_HONEST_REFUSAL"

            tls_sock.sendall(_ws_mask_frame(b"", opcode=0x8))
        finally:
            tls_sock.close()
    finally:
        gw.stop()


def test_anchor_partial_update_and_delete(gateway: SpatialGateway) -> None:
    _, viewer_pair, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": "VIEWER"})
    _, demo_pair, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": "DEMO_OPERATOR"})
    viewer_hdr = {"Authorization": f"Bearer {viewer_pair['token']}"}
    demo_hdr = {"Authorization": f"Bearer {demo_pair['token']}"}

    st, created, _ = _http_req(
        gateway.port,
        "POST",
        "/spatial/v1/anchors",
        headers=demo_hdr,
        body={
            "anchor_id": "anc-desk",
            "ovr_uuid": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
            "device_key": "dev-pc1",
            "label": "OpenBridge PC #1",
            "category": "computer",
            "identifier_kinds": ["mdns"],
            "position": [0.5, 1.0, -1.5],
            "local_bounds": [0.8, 0.5, 0.4],
            "room_id": "studio",
        },
    )
    assert st == 200 and created["anchor"]["ovr_uuid"] == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

    # Partial update via POST preserves label, device_key, ovr_uuid, and local_bounds
    st, patched, _ = _http_req(
        gateway.port,
        "POST",
        "/spatial/v1/anchors",
        headers=demo_hdr,
        body={"anchor_id": "anc-desk", "position": [1.0, 1.1, -1.2]},
    )
    assert st == 200
    assert patched["anchor"]["position"] == [1.0, 1.1, -1.2]
    assert patched["anchor"]["local_bounds"] == [0.8, 0.5, 0.4]
    assert patched["anchor"]["ovr_uuid"] == "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    assert patched["anchor"]["device_key"] == "dev-pc1"

    # Partial update via PATCH updates local_bounds and ovr_uuid independently
    st, patched2, _ = _http_req(
        gateway.port,
        "PATCH",
        "/spatial/v1/anchors/anc-desk",
        headers=demo_hdr,
        body={"local_bounds": [1.2, 0.6, 0.5], "ovr_uuid": "11111111-2222-3333-4444-555555555555"},
    )
    assert st == 200
    assert patched2["anchor"]["local_bounds"] == [1.2, 0.6, 0.5]
    assert patched2["anchor"]["ovr_uuid"] == "11111111-2222-3333-4444-555555555555"
    assert patched2["anchor"]["label"] == "OpenBridge PC #1"

    # DELETE enforced by RBAC and removes anchor cleanly
    assert _http_req(gateway.port, "DELETE", "/spatial/v1/anchors/anc-desk", headers=viewer_hdr)[0] == 403
    st, del_res, _ = _http_req(gateway.port, "DELETE", "/spatial/v1/anchors/anc-desk", headers=demo_hdr)
    assert st == 200 and del_res["deleted"] == "anc-desk"
    assert _http_req(gateway.port, "DELETE", "/spatial/v1/anchors/anc-desk", headers=demo_hdr)[0] == 404


def test_privacy_redaction_ipv6_mac_and_secrets() -> None:
    director = DemoDirector(privacy_mode=True)
    snap = {
        "generated_at": "2026-12-18T00:00:00+00:00",
        "device_key": "dev-pc1",
        "auth_token": "obsp1.supersecret.token",
        "secret": "top-secret-value",
        "wifi_password": "correct-horse-battery",
        "api_key": "sk-1234567890",
        "windows_bridge_psk": "shared-psk-999",
        "pairing_pin": "654321",
        "notes": (
            "v6=fe80::1%eth0, global=2001:db8::42, mapped=::ffff:192.168.1.42, "
            "mac=aa:bb:cc:dd:ee:ff, hdr=Bearer abcdef1234567890"
        ),
    }
    redacted = director.redact_snapshot(snap)
    assert redacted["privacy_redacted"] is True
    assert redacted["generated_at"] == "2026-12-18T00:00:00+00:00"
    assert redacted["device_key"] == "dev-pc1"
    for secret_key in ("auth_token", "secret", "wifi_password", "api_key", "windows_bridge_psk", "pairing_pin"):
        assert redacted[secret_key] == "[REDACTED]", f"{secret_key} should be redacted"
    notes = redacted["notes"]
    assert "fe80::1" not in notes
    assert "2001:db8::42" not in notes
    assert "192.168.1.42" not in notes
    assert "aa:bb:cc:dd:ee:ff" not in notes
    assert "abcdef1234567890" not in notes
    assert "[REDACTED_MAC]" in notes
    assert "[REDACTED_IP]" in notes
    assert "Bearer [REDACTED]" in notes


# ---------------- 11. /api/v2/execute dialects & archetype coverage ----------------

def _pair_header(gateway: SpatialGateway, role: str) -> dict[str, str]:
    st, d, _ = _http_req(gateway.port, "POST", "/spatial/v1/pair", body={"pin": "654321", "role": role})
    assert st == 200
    return {"Authorization": f"Bearer {d['token']}"}


@pytest.mark.parametrize(
    "body",
    [
        {"primitive": "media_set", "args": {"setting": "volume", "value": 35}, "slider": True},
        {"primitive_id": "media_set", "params": {"setting": "volume", "value": 35}},
        {"primitive": "media_set", "primitive_id": "media_set", "params": {"setting": "volume", "value": 35}},
    ],
)
def test_execute_relays_only_the_runtime_v2_contract(
    gateway: SpatialGateway, upstream: FakeLocalServer, body: dict[str, Any]
) -> None:
    hdr = _pair_header(gateway, "DEMO_OPERATOR")
    st, _, _ = _http_req(
        gateway.port,
        "POST",
        "/api/v2/execute",
        headers=hdr,
        body={**body, "device_key": "dev-tv1", "consent": True, "idempotency_key": "mr-1"},
    )
    assert st == 200
    assert upstream.received_posts[-1][1] == {
        "primitive_id": "media_set",
        "device_key": "dev-tv1",
        "params": {"setting": "volume", "value": 35},
        "consent": True,
        "idempotency_key": "mr-1",
    }


def test_execute_alias_cannot_bypass_rbac(gateway: SpatialGateway, upstream: FakeLocalServer) -> None:
    hdr = _pair_header(gateway, "DEMO_OPERATOR")
    before = len(upstream.received_posts)

    st, res, _ = _http_req(
        gateway.port, "POST", "/api/v2/execute", headers=hdr, body={"primitive_id": "pc_run", "consent": True}
    )
    assert st == 403 and res["code"] == "primitive_blocked_for_demo_operator"

    st, res, _ = _http_req(
        gateway.port,
        "POST",
        "/api/v2/execute",
        headers=hdr,
        body={"action": "light", "primitive_id": "pc_run", "consent": True},
    )
    assert st == 403 and res["code"] == "primitive_blocked_for_demo_operator"

    for conflicting in (
        {"primitive": "light", "primitive_id": "pc_run"},
        {"primitive": "media_set", "args": {"value": 1}, "params": {"value": 99}},
    ):
        st, res, _ = _http_req(
            gateway.port, "POST", "/api/v2/execute", headers=hdr, body={**conflicting, "consent": True}
        )
        assert st == 400 and res["code"] == "ambiguous_execute_body"

    assert len(upstream.received_posts) == before


def test_execute_unknown_fields_reach_upstream_for_refusal() -> None:
    normalized, err = normalize_execute_body({"primitive": "light", "consent": True, "shell": "x", "slider": True})
    assert err is None and normalized is not None
    assert execute_body_for_upstream(normalized) == {"primitive_id": "light", "consent": True, "shell": "x"}


def test_demo_operator_changes_and_undoes_an_emulated_light_through_the_real_runtime(tmp_path: Path) -> None:
    """Gateway, RBAC, relay, `/api/v2/execute` handler and executor are the real ones; only the light is emulated."""
    from src.adapters.esphome_light import EsphomeLight
    from src.adapters.esphome_light_emulator import EsphomeLightEmulator
    from src.fabric.esphome_light_ingest import ingest_esphome_light
    from src.fabric.registry import Registry
    from src.runtime import api_v2
    from src.runtime.primitives import Executor

    emulator = EsphomeLightEmulator()
    light = EsphomeLight(emulator)
    registry = Registry()
    ingest_esphome_light(registry, light, b"salt", "serial-1", emulated=True)
    ctx = SimpleNamespace(
        fabric_registry=registry, fabric_salt=b"salt", android=None, relays=None, agent=None,
        fabric_lock=threading.Lock(), fabric_adapters=lambda providers=None: {"esphome_light": light},
        fabric_snapshot=registry.snapshot(),
    )
    ctx.runtime_executor = Executor(ctx)
    key = ctx.fabric_snapshot["devices"][0]["key"]

    class _Runtime(BaseHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:
            return

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            code, data = api_v2.post(ctx, self.path, body)
            raw = json.dumps(data).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Runtime)
    threading.Thread(target=httpd.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    gw = SpatialGateway(
        bind_ip="127.0.0.1", port=0, upstream_port=httpd.server_address[1], pin="654321",
        anchors_path=tmp_path / "anchors.json",
    ).start()
    try:
        hdr = _pair_header(gw, "DEMO_OPERATOR")
        change = {"primitive": "esphome_light_setting", "device_key": key, "args": {"setting": "brightness", "value": "80"}}
        st, res, _ = _http_req(gw.port, "POST", "/api/v2/execute", headers=hdr, body=change)
        assert st == 403 and res["code"] == "consent_required"
        assert emulator.state["brightness"] == 50

        st, res, _ = _http_req(gw.port, "POST", "/api/v2/execute", headers=hdr, body={**change, "consent": True, "slider": True})
        assert (st, res["state"], emulator.state["brightness"]) == (200, "VERIFIED", 80)

        undo = {"primitive": "esphome_light_undo", "device_key": key, "args": {"setting": "brightness"}, "consent": True}
        st, res, _ = _http_req(gw.port, "POST", "/api/v2/execute", headers=hdr, body=undo)
        assert (st, res["state"], emulator.state["brightness"]) == (200, "REVERTED", 50)
    finally:
        gw.stop()
        httpd.shutdown()
        httpd.server_close()


def test_archetypes_cover_every_schema_category() -> None:
    schema_path = Path(__file__).resolve().parents[2] / "docs" / "schemas" / "openbridge-device.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))

    categories = schema["properties"]["match"]["properties"]["category"]["items"]["enum"]
    assert "tv" in categories
    missing = set(categories) - set(CATEGORY_ARCHETYPES)
    assert not missing, f"categories without archetype: {sorted(missing)}"


def test_snapshot_resolves_anchors_against_the_real_runtime_graph_shape(
    gateway: SpatialGateway, upstream: FakeLocalServer
) -> None:
    """The Runtime names these fields `device_key` and `strong_identifier_kinds`."""
    upstream.graph = {
        "devices": [
            {"device_key": "dev-a", "category": "tv", "label": "TV", "strong_identifier_kinds": ["cast_id"], "possibly_same_as": []},
            {"device_key": "dev-b", "category": "lamp", "label": "Lampe", "strong_identifier_kinds": ["mac"], "possibly_same_as": []},
        ],
        "links": [],
    }
    for anchor in (
        {"anchor_id": "exact", "device_key": "dev-a", "label": "TV"},
        {"anchor_id": "rotated", "device_key": "dev-old", "label": "Lampe", "identifier_kinds": ["mac"]},
    ):
        gateway.anchor_store.upsert(anchor)

    snapshot = gateway.build_snapshot()
    assert [d["key"] for d in snapshot["graph"]["devices"]] == ["dev-a", "dev-b"]
    assert snapshot["graph"]["devices"][0]["identifier_kinds"] == ["cast_id"]
    resolved = {a["anchor_id"]: a for a in snapshot["anchors"]}
    assert resolved["exact"]["resolution_status"] == "exact"
    assert resolved["rotated"]["resolved_device_key"] == "dev-b"


def test_partial_anchor_update_keeps_identity(tmp_path: Path) -> None:
    path = tmp_path / "anchors.json"
    store = SpatialAnchorStore(path)
    store.upsert(
        {"anchor_id": "anc-1", "device_key": "dev-tv1", "label": "Living Room TV", "category": "tv", "room_id": "salon"}
    )
    store.upsert({"anchor_id": "anc-1", "position": [1, 2, 3], "local_bounds": [1.2, 0.7, 0.1]})

    reloaded = SpatialAnchorStore(path).get("anc-1")
    assert reloaded is not None
    assert (reloaded.device_key, reloaded.label, reloaded.room_id) == ("dev-tv1", "Living Room TV", "salon")
    assert reloaded.position == [1.0, 2.0, 3.0] and reloaded.local_bounds == [1.2, 0.7, 0.1]


def test_graph_devices_carry_only_allowlisted_observed_facts():
    graph = {"devices": [{"key": "vac"}, {"key": "other"}], "links": []}
    seen = {"sources": ["X"], "verified": True, "observed_at": "2026-12-30T10:00:00+00:00"}
    fabric = {"devices": [{"key": "vac", "facts": {
        "battery_percent": {"value": 78, **seen},
        "muted": {"value": False, **seen},
        "state": {"value": "cleaning", **seen},
        "status": {"value": "see http://192.168.1.4", **seen},
        "volume": {"value": float("nan"), **seen},
        "ip": {"value": "192.168.1.4", **seen},
        "hostname": {"value": "my-pc", **seen},
    }}]}
    devices = {d["key"]: d for d in with_observed_facts(graph, fabric)["devices"]}
    facts = devices["vac"]["facts"]
    assert set(facts) == {"battery_percent", "muted", "state"}
    assert facts["battery_percent"] == {"value": 78, "observed_at": seen["observed_at"], "verified": True}
    assert "facts" not in devices["other"], "a device without a measurement gets none"
    assert with_observed_facts(graph, None)["devices"] == graph["devices"]


def test_airgradient_reading_reaches_the_headset_and_expires(gateway, upstream, monkeypatch):
    """EMULATED reading: checks names, freshness and expiry, not a real monitor."""
    key = upstream.graph["devices"][0]["key"]
    reads = []

    def read(registry):
        reads.append(registry)
        return {key: {"rco2": 1474, "pm02": 313.83, "atmp": float("nan"), "wifi": -39, "firmware": "3.3.9"}}

    monkeypatch.setattr("src.spatial.gateway.read_airgradient_live", read)
    upstream.fabric_registry = object()
    gateway._live_air()
    deadline = time.monotonic() + 5
    while not gateway._live_air() and time.monotonic() < deadline:
        time.sleep(0.01)
    row = next(d for d in gateway.build_snapshot()["graph"]["devices"] if d.get("key") == key)
    assert {k: v["value"] for k, v in row["facts"].items() if k in ("co2_ppm", "pm25", "temperature_c")} == {"co2_ppm": 1474, "pm25": 313.83}
    assert row["last_seen"] == row["facts"]["co2_ppm"]["observed_at"]
    assert not {"wifi", "firmware", "rco2"} & set(row["facts"]), "only measurements the card knows are sent"
    assert len(reads) == 1, "the monitor is not read at every snapshot"

    measures, seen, at = gateway._air_live[key]
    gateway._air_live[key] = (measures, seen, at - 61.0)
    assert gateway._live_air() == {}, "an old reading is not shown as current"


def test_airgradient_live_read_skips_silent_and_non_lan_monitors(monkeypatch):
    from src.adapters import airgradient_one
    from src.fabric.discovery import read_airgradient_live

    asked = []

    def facts(self):
        asked.append(self.transport.base)
        if "192.168.1.9" in self.transport.base:
            raise OSError("no answer")
        return [{"name": "rco2", "value": 600, "unit": "ppm"}]

    monkeypatch.setattr(airgradient_one.AirgradientOne, "facts", facts)
    end = "_airgradient._tcp"
    registry = type("R", (), {"devices": {
        "good": {"endpoints": {end: ("192.168.1.8", 80)}},
        "silent": {"endpoints": {end: ("192.168.1.9", 80)}},
        "loopback": {"endpoints": {end: ("127.0.0.1", 80)}},
        "public": {"endpoints": {end: ("8.8.8.8", 80)}},
        "other": {"endpoints": {"_http._tcp": ("192.168.1.7", 80)}},
    }})()
    assert read_airgradient_live(registry) == {"good": {"rco2": 600}}
    assert asked == ["http://192.168.1.8:80", "http://192.168.1.9:80"]


def test_clear_names_and_presence_keep_every_device_and_every_duplicate(gateway, upstream, monkeypatch):
    from src.spatial.gateway import with_clear_names

    graph = {"devices": [{"key": "a", "label": "espressif", "category": "computer", "possibly_same_as": ["b"]},
                         {"key": "b", "label": "Android emulator (offline)", "category": "android"}, {"key": "c", "label": "?"}]}
    fabric = {"devices": [{"key": "a", "label": "espressif", "category": "computer"},
                          {"key": "b", "label": "Android emulator (offline)", "category": "android", "handles": {"EMULATOR": "x"}}]}
    rows = with_clear_names(graph, fabric)["devices"]
    assert [r["key"] for r in rows] == ["a", "b", "c"], "nothing is merged or removed"
    assert (rows[0]["label"], rows[0]["category"], rows[0]["possibly_same_as"]) == ("ESP board", "iot", ["b"])
    assert rows[1]["virtual"] is True and "virtual" not in rows[0]
    assert rows[2] == graph["devices"][2]

    key = upstream.graph["devices"][0]["key"]
    monkeypatch.setattr("src.spatial.gateway.read_present_devices", lambda server: {key})
    monkeypatch.setattr("src.spatial.gateway.read_airgradient_live", lambda registry: {})
    upstream.fabric_registry = object()
    deadline = time.monotonic() + 5
    while not gateway._live_presence() and time.monotonic() < deadline:
        time.sleep(0.01)
    seen = gateway._live_presence()[key]
    assert next(d for d in gateway.build_snapshot()["graph"]["devices"] if d.get("key") == key)["last_seen"] == seen


def test_present_devices_need_a_strong_identifier_or_name_and_address(monkeypatch):
    from src.fabric import discovery
    from src.fabric.contracts import Identifier
    from src.fabric.registry import Registry

    mac = Identifier("mac_global", "m1", True)
    known, light = Registry(), Registry()
    pc = known.upsert([mac], label="PC")
    hidden = known.upsert([], label="Galaxy-A50", weak=[("ip", "192.168.1.5"), ("name", "galaxy-a50")])
    moved = known.upsert([], label="Redmi", weak=[("ip", "192.168.1.6"), ("name", "redmi")])
    headset = known.upsert([Identifier("android_serial", "s", True)], label="Quest 3")
    known.devices[headset]["handles"] = {"WIFI": "h1"}
    silent = known.upsert([Identifier("mac_global", "m9", True)], label="Old PC")
    light.upsert([mac], label="PC")
    light.upsert([], label="Galaxy-A50", weak=[("ip", "192.168.1.5"), ("name", "galaxy-a50")])
    light.upsert([], label="Other", weak=[("ip", "192.168.1.6"), ("name", "other")])
    monkeypatch.setattr(discovery, "run", lambda *a, **k: ({}, light))

    class Android:
        def discover(self):
            return {"devices": [{"id": "h1", "state": "device"}, {"id": "h2", "state": "offline"}]}

    server = type("S", (), {"fabric_registry": known, "fabric_lock": threading.Lock(), "fabric_salt": b"s",
                            "fabric_adapters": staticmethod(lambda p: {}), "android": Android()})()
    assert discovery.read_present_devices(server) == {pc, hidden, headset}
    assert moved in known.devices and silent in known.devices
    assert not server.fabric_lock.locked()


def test_questions_about_the_home_never_leave_the_gateway(gateway, upstream):
    """The general assistant may search the web; the headset's own example questions are answered from the snapshot."""
    hdr = _pair_header(gateway, "DEMO_OPERATOR")
    before = len(upstream.received_posts)
    st, res, _ = _http_req(gateway.port, "POST", "/api/v2/crowpanel/ask", headers=hdr, body={"text": "What is the state of the devices?", "lang": "en"})
    assert (st, res["ok"], res["mode"]) == (200, True, "home") and "offline" in res["reply"]
    assert len(upstream.received_posts) == before

    assert _http_req(gateway.port, "POST", "/api/v2/crowpanel/ask", headers=hdr, body={"text": "Turn off the lamp", "lang": "en"})[0] == 200
    assert upstream.received_posts[-1][0] == "/api/v2/crowpanel/ask"
    viewer = _pair_header(gateway, "VIEWER")
    assert _http_req(gateway.port, "POST", "/api/v2/crowpanel/ask", headers=viewer, body={"text": "Which devices are offline?"})[0] == 403


def test_a_slow_endpoint_is_asked_once_and_its_late_answer_is_used(gateway, monkeypatch):
    """Seen on a real runtime: abandoned hardware reads piled up to its connection limit and the headset list went empty."""
    release, asked = threading.Event(), []
    real = gateway.fetch_upstream_json

    def fetch(path, *, timeout_s=None):
        if path != "/api/v2/hardware/facts":
            return real(path, timeout_s=timeout_s)
        asked.append(path)
        release.wait(10)
        return {"devices": [{"key": "late"}]}, None

    monkeypatch.setattr(gateway, "fetch_upstream_json", fetch)
    try:
        for _ in range(3):
            snap = gateway.build_snapshot()
            assert snap["graph"]["devices"], "a slow endpoint must not empty the list"
            assert snap["upstream_errors"] == {"hardware_facts": "http_502"}
        assert len(asked) == 1
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while gateway._slow_ep_jobs and time.monotonic() < deadline:
        time.sleep(0.01)
    snap = gateway.build_snapshot()
    assert snap["hardware_facts"] == {"devices": [{"key": "late"}]} and not snap["upstream_errors"]
    assert len(asked) == 1
