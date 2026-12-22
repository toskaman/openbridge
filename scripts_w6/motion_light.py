"""Local Zigbee2MQTT motion sensor -> OpenBridge Tuya socket automation.

Subscribes to `zigbee2mqtt/snzb03p_motion` on the local MQTT broker
(`127.0.0.1:1883`) using pure stdlib MQTT 3.1.1 and controls the target
Tuya socket through OpenBridge's `src.adapters.tuya_local` adapter.

Behavior:
- Ignores retained MQTT snapshots on connect/reconnect.
- On live `occupancy: true`: turns target light ON and starts a fresh
  OFF countdown (default: 10 seconds).
- Repeated `occupancy: true` events reset the countdown without spamming
  the Tuya v3.1 single-TCP-6668 socket.
- After `OFF_DELAY_S` with no new motion event: turns target light OFF.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import struct
import sys
import threading
import time

REPO_ROOT = Path(os.environ.get("OPENBRIDGE_REPO", r"C:\OpenBridge"))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.adapters.tuya_local import build_tuya_device, command, owner_links  # noqa: E402
from src.fabric.guidance import tuya_error_guide  # noqa: E402
from src.runtime.motion_schedule import is_allowed, load_schedule, schedule_path  # noqa: E402

MQTT_HOST = os.environ.get("MOTION_MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.environ.get("MOTION_MQTT_PORT", "1883"))
MQTT_TOPIC = os.environ.get("MOTION_MQTT_TOPIC", "zigbee2mqtt/snzb03p_motion")
TARGET_LABEL = os.environ.get("MOTION_TARGET_LABEL", "Lumière Couloir")
TARGET_DEVICE_ID = os.environ.get("MOTION_TARGET_DEVICE_ID", "55745024bcddc2008103")
OFF_DELAY_S = float(os.environ.get("MOTION_OFF_DELAY_S", "10"))
CLIENT_ID = os.environ.get("MOTION_MQTT_CLIENT_ID", "openbridge-motion-light")
KEEPALIVE_S = 30
PING_INTERVAL_S = 15.0


def _log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def _encode_rem_len(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n % 128
        n //= 128
        if n > 0:
            byte |= 0x80
        out.append(byte)
        if n == 0:
            break
    return bytes(out)


def _encode_str(s: str) -> bytes:
    b = s.encode("utf-8")
    return struct.pack("!H", len(b)) + b


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    buf = bytearray()
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            raise EOFError("MQTT socket closed")
        buf.extend(chunk)
    return bytes(buf)


def _read_packet(sock: socket.socket) -> tuple[int, bytes]:
    first = _recv_exact(sock, 1)[0]
    mult = 1
    rem_len = 0
    for _ in range(4):
        b = _recv_exact(sock, 1)[0]
        rem_len += (b & 0x7F) * mult
        if (b & 0x80) == 0:
            break
        mult *= 128
    else:
        raise ValueError("Invalid MQTT remaining length")
    payload = _recv_exact(sock, rem_len) if rem_len else b""
    return first, payload


def _mqtt_connect_packet() -> bytes:
    var = _encode_str("MQTT") + bytes([4, 0x02]) + struct.pack("!H", KEEPALIVE_S)
    body = var + _encode_str(CLIENT_ID)
    return bytes([0x10]) + _encode_rem_len(len(body)) + body


def _mqtt_subscribe_packet(topic: str, packet_id: int = 1) -> bytes:
    body = struct.pack("!H", packet_id) + _encode_str(topic) + bytes([0])
    return bytes([0x82]) + _encode_rem_len(len(body)) + body


def _parse_publish(first: int, payload: bytes) -> tuple[str, bool, bytes]:
    retained = bool(first & 0x01)
    qos = (first >> 1) & 0x03
    if len(payload) < 2:
        raise ValueError("Truncated PUBLISH topic")
    tlen = struct.unpack("!H", payload[:2])[0]
    idx = 2 + tlen
    if idx > len(payload):
        raise ValueError("Invalid PUBLISH topic length")
    topic = payload[2:idx].decode("utf-8", errors="replace")
    if qos > 0:
        if idx + 2 > len(payload):
            raise ValueError("Truncated PUBLISH packet id")
        idx += 2
    return topic, retained, payload[idx:]


def _find_target_link() -> dict:
    links = owner_links() or []
    for link in links:
        if link.get("device_id") == TARGET_DEVICE_ID:
            return link
    norm = TARGET_LABEL.casefold()
    for link in links:
        if str(link.get("label") or "").casefold() == norm:
            return link
    raise RuntimeError(f"Target Tuya socket not found in tuya.json ({TARGET_LABEL!r})")


class MotionLightController:
    def __init__(self, off_delay_s: float = OFF_DELAY_S) -> None:
        self.off_delay_s = max(1.0, float(off_delay_s))
        self._state_lock = threading.Lock()
        self._tuya_lock = threading.Lock()
        self._is_on = False
        self._turning_on = False
        self._gen = 0
        self._timer: threading.Timer | None = None
        self._sched_sig: tuple[bool, int] | None = None
        self._sched: dict | None = None

    def _current_schedule(self) -> dict:
        p = schedule_path()
        try:
            st = p.stat()
            sig = (True, int(st.st_mtime_ns))
        except OSError:
            sig = (False, 0)
        if sig != self._sched_sig or self._sched is None:
            self._sched_sig = sig
            self._sched = load_schedule(p)
            if sig[0]:
                self.off_delay_s = max(1.0, float(self._sched.get("off_delay_s", self.off_delay_s)))
                _log(f"SCHEDULE_LOADED path={p} enabled={self._sched.get('enabled')} off_delay={self.off_delay_s:.0f}s quiet_windows={len(self._sched.get('quiet_windows') or [])} quiet_days={self._sched.get('quiet_days')}")
        return self._sched

    def _run_tuya(self, cmd_name: str) -> bool:
        with self._tuya_lock:
            for attempt in (1, 2):
                try:
                    link = _find_target_link()
                    dev = build_tuya_device(link)
                    res = command(dev, cmd_name)
                    verified = res.get("verified")
                    _log(f"TUYA {cmd_name} label={link.get('label')!r} verified={verified}")
                    return bool(verified is not False)
                except Exception as exc:
                    guide = tuya_error_guide(str(exc))
                    hint = f" [{guide['code']}: {guide['title']}]" if guide else ""
                    _log(f"TUYA_ERR {cmd_name} attempt={attempt} err={type(exc).__name__}{hint}")
                    if attempt == 1:
                        time.sleep(0.8)
            return False

    def _schedule_off(self, gen: int) -> None:
        if self._timer is not None:
            self._timer.cancel()
        t = threading.Timer(self.off_delay_s, self._on_timer_fire, args=(gen,))
        t.daemon = True
        self._timer = t
        t.start()

    def _on_timer_fire(self, gen: int) -> None:
        with self._state_lock:
            if gen != self._gen:
                return
            self._timer = None
            should_off = self._is_on
        if not should_off:
            return
        _log(f"TIMER_EXPIRED ({self.off_delay_s:.0f}s) -> turning OFF")
        ok = self._run_tuya("turn_off")
        if ok:
            with self._state_lock:
                self._is_on = False

    def on_motion(self) -> None:
        sched = self._current_schedule()
        allowed, reason = is_allowed(sched)
        if not allowed:
            _log(f"MOTION_SUPPRESSED reason={reason}")
            return
        with self._state_lock:
            self._gen += 1
            gen = self._gen
            already_on = self._is_on or self._turning_on
            if not already_on:
                self._turning_on = True
            self._schedule_off(gen)
        if already_on:
            _log(f"MOTION_REPEAT gen={gen} -> timer reset to {self.off_delay_s:.0f}s")
            return
        _log(f"MOTION_DETECTED gen={gen} -> turning ON, off in {self.off_delay_s:.0f}s")
        threading.Thread(target=self._turn_on_worker, args=(gen,), daemon=True).start()

    def _turn_on_worker(self, gen: int) -> None:
        ok = self._run_tuya("turn_on")
        with self._state_lock:
            self._turning_on = False
            if ok:
                self._is_on = True
                if gen == self._gen:
                    # Guarantee full OFF_DELAY_S after confirmed ON
                    self._schedule_off(gen)

    def test_cycle(self) -> int:
        _log(f"TEST_CYCLE start: ON -> wait {self.off_delay_s:.0f}s -> OFF")
        ok_on = self._run_tuya("turn_on")
        time.sleep(self.off_delay_s)
        ok_off = self._run_tuya("turn_off")
        _log(f"TEST_CYCLE done: on={ok_on} off={ok_off}")
        return 0 if (ok_on and ok_off) else 1


def _run_mqtt_loop(ctrl: MotionLightController) -> None:
    while True:
        sock = None
        try:
            sock = socket.create_connection((MQTT_HOST, MQTT_PORT), timeout=10)
            sock.settimeout(PING_INTERVAL_S)
            sock.sendall(_mqtt_connect_packet())
            first, payload = _read_packet(sock)
            if first != 0x20 or len(payload) < 2 or payload[1] != 0:
                raise ConnectionError(f"MQTT CONNACK rejected: first=0x{first:02x} payload={payload!r}")
            sock.sendall(_mqtt_subscribe_packet(MQTT_TOPIC))
            _log(f"CONNECTED mqtt://{MQTT_HOST}:{MQTT_PORT} topic={MQTT_TOPIC} target={TARGET_LABEL!r} off_delay={ctrl.off_delay_s:.0f}s")
            last_ping = time.monotonic()
            last_pingresp = last_ping
            while True:
                now = time.monotonic()
                if now - last_pingresp > 3 * PING_INTERVAL_S:
                    raise ConnectionError(f"MQTT PINGRESP timeout ({now - last_pingresp:.1f}s)")
                if now - last_ping >= PING_INTERVAL_S:
                    sock.sendall(b"\xc0\x00")
                    last_ping = now
                try:
                    pkt_first, pkt_payload = _read_packet(sock)
                except socket.timeout:
                    now = time.monotonic()
                    if now - last_pingresp > 3 * PING_INTERVAL_S:
                        raise ConnectionError(f"MQTT PINGRESP timeout ({now - last_pingresp:.1f}s)")
                    sock.sendall(b"\xc0\x00")
                    last_ping = now
                    continue
                ptype = pkt_first & 0xF0
                if ptype == 0xD0:  # PINGRESP
                    last_pingresp = time.monotonic()
                    continue
                if ptype == 0x90:  # SUBACK
                    continue
                if ptype == 0x30:  # PUBLISH
                    topic, retained, raw = _parse_publish(pkt_first, pkt_payload)
                    if topic != MQTT_TOPIC or retained:
                        continue
                    try:
                        data = json.loads(raw.decode("utf-8", errors="replace"))
                    except Exception:
                        continue
                    if isinstance(data, dict) and data.get("occupancy") is True:
                        ctrl.on_motion()
        except Exception as exc:
            _log(f"MQTT_DISCONNECTED err={type(exc).__name__}: {exc}; retry in 3s")
            time.sleep(3.0)
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass


def main() -> int:
    ctrl = MotionLightController(off_delay_s=OFF_DELAY_S)
    if "--test-cycle" in sys.argv:
        return ctrl.test_cycle()
    _run_mqtt_loop(ctrl)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
