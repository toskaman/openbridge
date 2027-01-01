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
- A light switched on here is always owed an OFF: it is sent on a clean stop,
  retried while the socket does not answer, and recorded on disk so that a
  restart after a power cut or a killed process still switches it off.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import signal
import socket
import struct
import sys
import threading
import time

REPO_ROOT = Path(os.environ.get("OPENBRIDGE_REPO", r"C:\OpenBridge"))
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.adapters.tuya_local import build_tuya_device, command, owner_links, relocate_links  # noqa: E402
from src.fabric.guidance import tuya_error_guide  # noqa: E402
from src.runtime.motion_schedule import is_allowed, load_schedule, schedule_path  # noqa: E402
from src.runtime.paths import data_dir  # noqa: E402

try:
    from scripts_w6.device_monitor import append_event, classify_os_error
except Exception:
    try:
        from device_monitor import append_event, classify_os_error
    except Exception:
        append_event = lambda *args, **kwargs: None  # type: ignore[assignment]  # noqa: E731
        classify_os_error = lambda exc: type(exc).__name__.lower()  # type: ignore[assignment]  # noqa: E731

MQTT_HOST = os.environ.get("MOTION_MQTT_HOST", "127.0.0.1")
MQTT_PORT = int(os.environ.get("MOTION_MQTT_PORT", "1883"))
MQTT_TOPIC = os.environ.get("MOTION_MQTT_TOPIC", "zigbee2mqtt/snzb03p_motion")
TARGET_LABEL = os.environ.get("MOTION_TARGET_LABEL", "Lumière Couloir")
TARGET_DEVICE_ID = os.environ.get("MOTION_TARGET_DEVICE_ID", "55745024bcddc2008103")
OFF_DELAY_S = float(os.environ.get("MOTION_OFF_DELAY_S", "10"))
CLIENT_ID = os.environ.get("MOTION_MQTT_CLIENT_ID", "openbridge-motion-light")
KEEPALIVE_S = 30
PING_INTERVAL_S = 15.0
OFF_RECHECK_S = 300.0  # after the quick OFF retries are used up, try again at this pace
RELOCATE_COOLDOWN_S = 60.0  # rate-limit UDP LAN scans when following a DHCP IP change


def _log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] {msg}", flush=True)


def _classify_err(exc: BaseException) -> str:
    try:
        return str(classify_os_error(exc))
    except Exception:
        return type(exc).__name__.lower()


def _emit_event(
    event: str,
    category: str,
    device: str,
    device_id: str,
    target: str = "",
    reason: str = "",
    *,
    prev_state: str | None = None,
    downtime_s: float | None = None,
    details: dict | None = None,
) -> dict | None:
    try:
        return append_event(
            event,
            category=category,
            device=device,
            device_id=device_id,
            target=target,
            reason=reason,
            prev_state=prev_state,
            downtime_s=downtime_s,
            details=details,
        )
    except Exception:
        return None


def _format_exc_safe(exc: BaseException, secret: str | None = None) -> str:
    parts = [type(exc).__name__]
    if isinstance(exc, OSError):
        if exc.errno is not None:
            parts.append(f"errno={exc.errno}")
        winerror = getattr(exc, "winerror", None)
        if winerror is not None:
            parts.append(f"winerror={winerror}")
    msg = str(exc)
    if secret:
        tokens = [secret]
        stripped = secret.strip()
        if stripped and stripped != secret:
            tokens.append(stripped)
        secret_hex = stripped.encode("utf-8", errors="ignore").hex()
        if len(secret_hex) >= 16:
            tokens.append(secret_hex)
        for tok in tokens:
            msg = re.sub(re.escape(tok), "***", msg, flags=re.IGNORECASE)
        if len(stripped) >= 16:
            lowered = stripped.casefold()
            msg = re.sub(
                r"[0-9A-Za-z+/=_-]{16,}",
                lambda m: "***" if lowered in m.group(0).casefold() else m.group(0),
                msg,
            )
    msg = re.sub(r"\s+", " ", msg).strip()
    if len(msg) > 160:
        msg = msg[:160]
    header = " ".join(parts)
    return f"{header}: {msg}" if msg else header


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


def _is_network_error(exc: BaseException) -> bool:
    if isinstance(exc, (OSError, TimeoutError, ConnectionError)):
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in ("unreachable", "timed out", "timeout", "refused", "reset", "did not answer", "network error"))


def _read_is_on() -> bool | None:
    """Read the socket: True/False when it answers, None when its state is unknown."""
    try:
        value = build_tuya_device(_find_target_link()).dps().get("1")
    except Exception as exc:
        _log(f"STATE_READ_ERR kind={_classify_err(exc)}")
        return None
    return value if isinstance(value, bool) else None


class MotionLightController:
    def __init__(
        self,
        off_delay_s: float = OFF_DELAY_S,
        max_off_retries: int = 5,
        state_path: Path | None = None,
    ) -> None:
        self.off_delay_s = max(1.0, float(off_delay_s))
        self.max_off_retries = max(0, int(max_off_retries))
        self._state_lock = threading.Lock()
        self._tuya_lock = threading.Lock()
        self._is_on = False
        self._maybe_on = False
        self._turning_on = False
        self._off_retries = 0
        self._off_gen: int | None = None  # generation whose OFF is on the wire
        self._stopped = False
        # An OFF is owed. Mirrored on disk (state_path) to survive a power cut.
        self._state_path = state_path
        self._pending = state_path is not None and state_path.exists()
        self._pending_gen: int | None = None
        self._recheck_at: float | None = None
        self._gen = 0
        self._timer: threading.Timer | None = None
        self._sched_sig: tuple[bool, int] | None = None
        self._sched_err_sig: tuple[bool, int] | None = None
        self._sched: dict | None = None
        self._tuya_down_since: float | None = None
        self._last_relocate_at: float | None = None
        self._last_tuya_label: str = TARGET_LABEL
        self._last_tuya_device_id: str = TARGET_DEVICE_ID
        self._last_tuya_target: str = ""

    def _mark_pending(self) -> None:
        """Record, before the light is switched on, that it must be switched off."""
        if self._pending:
            return
        self._pending = True
        self._pending_gen = self._gen
        if self._state_path is not None:
            try:
                self._state_path.parent.mkdir(parents=True, exist_ok=True)
                self._state_path.write_text('{"pending_off": true}', encoding="utf-8")
            except OSError as exc:
                _log(f"STATE_WRITE_ERR err={_format_exc_safe(exc)}")

    def _clear_pending(self) -> None:
        self._pending = False
        self._pending_gen = None
        self._recheck_at = None
        if self._state_path is not None:
            try:
                self._state_path.unlink(missing_ok=True)
            except OSError as exc:
                _log(f"STATE_WRITE_ERR err={_format_exc_safe(exc)}")

    def recheck_due(self, now: float) -> bool:
        with self._state_lock:
            return self._recheck_at is not None and now >= self._recheck_at

    def _maybe_relocate_tuya(self) -> bool:
        """Follow a DHCP IP change for linked Tuya sockets (rate-limited, caller holds _tuya_lock)."""
        now = time.monotonic()
        if self._last_relocate_at is not None and (now - self._last_relocate_at) < RELOCATE_COOLDOWN_S:
            return False
        self._last_relocate_at = now
        try:
            moved = relocate_links(timeout=4.0)
        except Exception as exc:
            _log(f"TUYA_RELOCATE_ERR err={_format_exc_safe(exc)}")
            return False
        if moved:
            _log(f"TUYA_RELOCATED moved={moved!r}")
            return True
        return False

    def recover_pending(self, *, from_recheck: bool = False) -> None:
        """Finish an OFF owed by a previous run, or by OFF retries that all failed.

        A light with no such record was not switched on here and is left alone.
        When ``from_recheck`` is True and the socket is still unreachable, defer calmly
        to the next recheck instead of triggering another 5-retry error storm.
        """
        with self._state_lock:
            self._recheck_at = None
            if not self._pending or self._stopped:
                return
        with self._tuya_lock:
            is_on = _read_is_on()
            if is_on is None and self._maybe_relocate_tuya():
                is_on = _read_is_on()
        with self._state_lock:
            if self._stopped or self._is_on or self._turning_on or self._timer is not None:
                return  # a new motion took over and has its own OFF countdown
            if is_on is False:
                self._clear_pending()
                _log("RECOVER light already off")
                return
            if is_on is None and from_recheck:
                self._recheck_at = time.monotonic() + OFF_RECHECK_S
                _log(f"RECOVER light unreachable -> recheck in {OFF_RECHECK_S:.0f}s")
                return
            self._maybe_on = True
            self._off_retries = 0
            self._gen += 1
            self._schedule_off(self._gen)
        _log(f"RECOVER light on={is_on} from an unfinished cycle -> OFF in {self.off_delay_s:.0f}s")

    def _current_schedule(self) -> dict:
        p = schedule_path()
        try:
            st = p.stat()
            sig = (True, int(st.st_mtime_ns))
        except OSError:
            sig = (False, 0)
        if sig != self._sched_sig or self._sched is None:
            try:
                loaded = load_schedule(p)
                if not isinstance(loaded, dict):
                    raise ValueError("Schedule payload must be a JSON object")
                new_delay = self.off_delay_s
                if sig[0]:
                    new_delay = max(1.0, float(loaded.get("off_delay_s", self.off_delay_s)))
            except Exception as exc:
                if sig != self._sched_err_sig:
                    self._sched_err_sig = sig
                    _log(f"SCHEDULE_ERR path={p} err={_format_exc_safe(exc)}")
                self._sched_sig = sig
                if self._sched is None:
                    self._sched = {
                        "enabled": True,
                        "off_delay_s": self.off_delay_s,
                        "quiet_windows": [],
                        "quiet_days": [],
                    }
                return self._sched
            self._sched_sig = sig
            self._sched_err_sig = None
            self._sched = loaded
            if sig[0]:
                self.off_delay_s = new_delay
                _log(f"SCHEDULE_LOADED path={p} enabled={self._sched.get('enabled')} off_delay={self.off_delay_s:.0f}s quiet_windows={len(self._sched.get('quiet_windows') or [])} quiet_days={self._sched.get('quiet_days')}")
        return self._sched

    def _run_tuya(self, cmd_name: str) -> tuple[bool, bool]:
        with self._tuya_lock:
            if self._stopped and cmd_name != "turn_off":
                return (False, False)  # stopping: nothing may be switched on any more
            link: dict | None = None
            try:
                link = _find_target_link()
                if not isinstance(link, dict):
                    raise RuntimeError("Target Tuya socket link missing")
                secret = link.get("local_key")
                label = str(link.get("label") or TARGET_LABEL)
                device_id = str(link.get("device_id") or TARGET_DEVICE_ID)
                ip = str(link.get("ip") or "")
                target = f"{ip}:6668" if ip else ""
                self._last_tuya_label = label
                self._last_tuya_device_id = device_id
                self._last_tuya_target = target
                dev = build_tuya_device(link)
            except Exception as exc:
                secret = link.get("local_key") if isinstance(link, dict) else None
                label = str(link.get("label") or TARGET_LABEL) if isinstance(link, dict) else TARGET_LABEL
                device_id = str(link.get("device_id") or TARGET_DEVICE_ID) if isinstance(link, dict) else TARGET_DEVICE_ID
                ip = str(link.get("ip") or "") if isinstance(link, dict) else ""
                target = f"{ip}:6668" if ip else ""
                safe_msg = _format_exc_safe(exc, secret)
                guide = tuya_error_guide(str(exc))
                hint = f" [{guide['code']}: {guide['title']}]" if guide else ""
                _log(f"TUYA_ERR {cmd_name} attempt=1 err={safe_msg}{hint}")
                if self._tuya_down_since is None:
                    self._tuya_down_since = time.monotonic()
                _emit_event(
                    "TUYA_ERROR",
                    "tuya",
                    label,
                    device_id,
                    target=target,
                    reason=_classify_err(exc),
                    details={"cmd": cmd_name, "attempt": 1, "error": safe_msg},
                )
                return (False, False)

            for attempt in (1, 2):
                try:
                    if attempt == 2:
                        dev = build_tuya_device(link)
                    res = command(dev, cmd_name)
                    verified = res.get("verified") if isinstance(res, dict) else None
                    _log(f"TUYA {cmd_name} label={link.get('label')!r} verified={verified}")
                    if verified is not False:
                        if self._tuya_down_since is not None:
                            downtime_s = round(max(0.0, time.monotonic() - self._tuya_down_since), 2)
                            self._tuya_down_since = None
                            _emit_event(
                                "ONLINE",
                                "tuya",
                                label,
                                device_id,
                                target=target,
                                reason="tuya_command_recovered",
                                prev_state="OFFLINE",
                                downtime_s=downtime_s,
                                details={"cmd": cmd_name, "attempt": attempt},
                            )
                        return (True, False)
                    if self._tuya_down_since is None:
                        self._tuya_down_since = time.monotonic()
                    _emit_event(
                        "TUYA_ERROR",
                        "tuya",
                        label,
                        device_id,
                        target=target,
                        reason="unverified",
                        details={"cmd": cmd_name, "attempt": attempt, "error": "verified=False"},
                    )
                    return (False, True)
                except Exception as exc:
                    safe_msg = _format_exc_safe(exc, secret)
                    guide = tuya_error_guide(str(exc))
                    hint = f" [{guide['code']}: {guide['title']}]" if guide else ""
                    _log(f"TUYA_ERR {cmd_name} attempt={attempt} err={safe_msg}{hint}")
                    if self._tuya_down_since is None:
                        self._tuya_down_since = time.monotonic()
                    _emit_event(
                        "TUYA_ERROR",
                        "tuya",
                        label,
                        device_id,
                        target=target,
                        reason=_classify_err(exc),
                        details={"cmd": cmd_name, "attempt": attempt, "error": safe_msg},
                    )
                    if attempt == 1:
                        if _is_network_error(exc) and self._maybe_relocate_tuya():
                            try:
                                reloaded = _find_target_link()
                                if isinstance(reloaded, dict):
                                    link = reloaded
                                    secret = link.get("local_key")
                                    label = str(link.get("label") or TARGET_LABEL)
                                    device_id = str(link.get("device_id") or TARGET_DEVICE_ID)
                                    ip = str(link.get("ip") or "")
                                    target = f"{ip}:6668" if ip else ""
                                    self._last_tuya_label = label
                                    self._last_tuya_device_id = device_id
                                    self._last_tuya_target = target
                            except Exception:
                                pass
                        else:
                            time.sleep(0.8)
            return (False, True)

    def _schedule_off(self, gen: int, delay_s: float | None = None) -> None:
        if self._stopped:
            return
        if self._timer is not None:
            self._timer.cancel()
        delay = self.off_delay_s if delay_s is None else max(0.0, float(delay_s))
        t = threading.Timer(delay, self._on_timer_fire, args=(gen,))
        t.daemon = True
        self._timer = t
        t.start()

    def _on_timer_fire(self, gen: int) -> None:
        with self._state_lock:
            if gen != self._gen:
                return
            self._timer = None
            if not (self._is_on or self._maybe_on):
                return
            self._off_gen = gen
        _log(f"TIMER_EXPIRED ({self.off_delay_s:.0f}s) -> turning OFF")
        ok, _ = self._run_tuya("turn_off")
        retry_info: tuple[int, float] | None = None
        gave_up = False
        with self._state_lock:
            if self._off_gen == gen:
                self._off_gen = None
            if gen != self._gen:
                pass  # superseded: the newer motion (or shutdown) owns the light now
            elif ok:
                self._is_on = False
                self._maybe_on = False
                self._off_retries = 0
                self._clear_pending()
            else:
                self._off_retries += 1
                if self._off_retries <= self.max_off_retries:
                    delay = min(60.0, 5.0 * (2 ** (self._off_retries - 1)))
                    retry_info = (self._off_retries, delay)
                    self._schedule_off(gen, delay_s=delay)
                else:
                    # State unknown: the next motion must send a real ON, and the
                    # MQTT loop comes back to the OFF that is still owed.
                    self._is_on = False
                    self._maybe_on = False
                    self._recheck_at = time.monotonic() + OFF_RECHECK_S
                    gave_up = True
        if retry_info is not None:
            retry_num, delay = retry_info
            _log(f"TURN_OFF_RETRY retry={retry_num}/{self.max_off_retries} delay={delay:.0f}s")
            _emit_event(
                "DEGRADED",
                "tuya",
                self._last_tuya_label,
                self._last_tuya_device_id,
                target=self._last_tuya_target,
                reason="turn_off_retry",
                details={
                    "retry": retry_num,
                    "max_retries": self.max_off_retries,
                    "delay_s": delay,
                },
            )
        elif gave_up:
            _log(f"TURN_OFF_GAVE_UP retries={self.max_off_retries}")
            _emit_event(
                "OFFLINE",
                "tuya",
                self._last_tuya_label,
                self._last_tuya_device_id,
                target=self._last_tuya_target,
                reason="turn_off_gave_up",
                details={
                    "retry": self.max_off_retries,
                    "max_retries": self.max_off_retries,
                    "delay_s": 0.0,
                },
            )

    def on_motion(self) -> None:
        sched = self._current_schedule()
        allowed, reason = is_allowed(sched)
        if not allowed:
            _log(f"MOTION_SUPPRESSED reason={reason}")
            return
        with self._state_lock:
            if self._stopped:
                return
            self._gen += 1
            gen = self._gen
            self._off_retries = 0
            self._recheck_at = None
            if self._off_gen is not None:
                # An OFF is on the wire: the light is going off, so this is not a repeat.
                self._is_on = False
                self._maybe_on = True
            already_on = self._is_on or self._turning_on
            if not already_on:
                self._turning_on = True
                self._mark_pending()
            self._schedule_off(gen)
        if already_on:
            _log(f"MOTION_REPEAT gen={gen} -> timer reset to {self.off_delay_s:.0f}s")
            return
        _log(f"MOTION_DETECTED gen={gen} -> turning ON, off in {self.off_delay_s:.0f}s")
        threading.Thread(target=self._turn_on_worker, args=(gen,), daemon=True).start()

    def _turn_on_worker(self, gen: int) -> None:
        ok, ambiguous = self._run_tuya("turn_on")
        with self._state_lock:
            self._turning_on = False
            if ok:
                self._is_on = True
                self._maybe_on = False
                self._off_retries = 0
                if not self._stopped and self._off_gen is None and self._gen >= gen:
                    # Guarantee full OFF_DELAY_S after confirmed ON even if a motion burst
                    # incremented self._gen while turn_on was in flight.
                    self._schedule_off(self._gen)
            elif ambiguous:
                self._maybe_on = True
                if gen == self._gen:
                    self._schedule_off(gen)
            else:
                if gen == self._gen and not self._is_on and not self._maybe_on and self._timer is not None:
                    self._timer.cancel()
                    self._timer = None
                    if self._pending_gen == gen:
                        self._clear_pending()  # nothing was sent, nothing to undo

    def shutdown(self) -> None:
        """Stop the automation and switch off the light if it switched it on."""
        with self._state_lock:
            self._stopped = True
            self._gen += 1  # callbacks still in flight no longer own the light
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            owed = self._pending or self._is_on or self._maybe_on or self._turning_on
        if not owed:
            return
        _log("SHUTDOWN -> turning OFF")
        ok, _ = self._run_tuya("turn_off")
        with self._state_lock:
            self._is_on = False
            self._maybe_on = False
            if ok:
                self._clear_pending()
            else:
                self._pending = False  # do not block a second shutdown() call; the disk record stays
                _log("SHUTDOWN_OFF_FAILED: the next start will retry")

    def test_cycle(self) -> int:
        _log(f"TEST_CYCLE start: ON -> wait {self.off_delay_s:.0f}s -> OFF")
        with self._state_lock:
            self._mark_pending()
        ok_on, _ = self._run_tuya("turn_on")
        time.sleep(self.off_delay_s)
        ok_off, _ = self._run_tuya("turn_off")
        if ok_off:
            with self._state_lock:
                self._clear_pending()
        _log(f"TEST_CYCLE done: on={ok_on} off={ok_off}")
        return 0 if (ok_on and ok_off) else 1


def run_health_check() -> int:
    checks: dict[str, dict] = {}

    sock = None
    try:
        sock = socket.create_connection((MQTT_HOST, MQTT_PORT), timeout=3)
        sock.settimeout(3)
        sock.sendall(_mqtt_connect_packet())
        first, payload = _read_packet(sock)
        if first != 0x20 or len(payload) < 2 or payload[1] != 0:
            raise ConnectionError(f"MQTT CONNACK rejected: first=0x{first:02x} payload={payload!r}")
        checks["mqtt"] = {"ok": True, "host": MQTT_HOST, "port": MQTT_PORT}
    except Exception as exc:
        checks["mqtt"] = {"ok": False, "host": MQTT_HOST, "port": MQTT_PORT, "err": _format_exc_safe(exc)}
    finally:
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    link: dict | None = None
    try:
        found = _find_target_link()
        if not isinstance(found, dict):
            raise RuntimeError("Target Tuya socket link missing")
        link = found
        checks["tuya_link"] = {
            "ok": True,
            "label": link.get("label"),
            "device_id": link.get("device_id"),
            "ip": link.get("ip"),
        }
    except Exception as exc:
        checks["tuya_link"] = {"ok": False, "err": _format_exc_safe(exc)}

    tuya_sock = None
    if link is not None and link.get("ip"):
        secret = link.get("local_key")
        try:
            tuya_sock = socket.create_connection((link["ip"], 6668), timeout=3)
            checks["tuya_tcp"] = {"ok": True, "ip": link["ip"], "port": 6668}
        except Exception as exc:
            checks["tuya_tcp"] = {
                "ok": False,
                "ip": link["ip"],
                "port": 6668,
                "err": _format_exc_safe(exc, secret),
            }
        finally:
            if tuya_sock is not None:
                try:
                    tuya_sock.close()
                except OSError:
                    pass
    else:
        checks["tuya_tcp"] = {"ok": False, "port": 6668, "err": "missing target link/ip"}

    p = schedule_path()
    try:
        sched = load_schedule(p)
        if not isinstance(sched, dict):
            raise ValueError("Schedule payload must be a JSON object")
        float(sched.get("off_delay_s", OFF_DELAY_S))
        checks["schedule"] = {"ok": True, "path": str(p), "enabled": sched.get("enabled")}
    except Exception as exc:
        checks["schedule"] = {"ok": False, "path": str(p), "err": _format_exc_safe(exc)}

    all_ok = all(item["ok"] for item in checks.values())
    print(json.dumps({"ok": all_ok, "checks": checks}, ensure_ascii=False), flush=True)
    return 0 if all_ok else 1


def _run_mqtt_loop(
    ctrl: MotionLightController,
    stop_event: threading.Event | None = None,
) -> None:
    stop = stop_event if stop_event is not None else threading.Event()
    read_timeout = min(PING_INTERVAL_S, 2.0)
    mqtt_down_since: float | None = None
    mqtt_was_connected = False
    try:
        while not stop.is_set():
            sock = None
            mqtt_target = f"{MQTT_HOST}:{MQTT_PORT}"
            try:
                sock = socket.create_connection((MQTT_HOST, MQTT_PORT), timeout=10)
                sock.settimeout(read_timeout)
                sock.sendall(_mqtt_connect_packet())
                first, payload = _read_packet(sock)
                if first != 0x20 or len(payload) < 2 or payload[1] != 0:
                    raise ConnectionError(f"MQTT CONNACK rejected: first=0x{first:02x} payload={payload!r}")
                sock.sendall(_mqtt_subscribe_packet(MQTT_TOPIC))
                _log(f"CONNECTED mqtt://{MQTT_HOST}:{MQTT_PORT} topic={MQTT_TOPIC} target={TARGET_LABEL!r} off_delay={ctrl.off_delay_s:.0f}s")
                mqtt_was_connected = True
                if mqtt_down_since is not None:
                    downtime_s = round(max(0.0, time.monotonic() - mqtt_down_since), 2)
                    mqtt_down_since = None
                    _emit_event(
                        "ONLINE",
                        "mqtt",
                        "mosquitto",
                        mqtt_target,
                        target=mqtt_target,
                        reason="mqtt_reconnected",
                        prev_state="OFFLINE",
                        downtime_s=downtime_s,
                    )
                last_ping = time.monotonic()
                last_pingresp = last_ping
                while not stop.is_set():
                    now = time.monotonic()
                    if ctrl.recheck_due(now):
                        threading.Thread(target=ctrl.recover_pending, kwargs={"from_recheck": True}, daemon=True).start()
                    if now - last_pingresp > 3 * PING_INTERVAL_S:
                        raise ConnectionError(f"MQTT PINGRESP timeout ({now - last_pingresp:.1f}s)")
                    if now - last_ping >= PING_INTERVAL_S:
                        sock.sendall(b"\xc0\x00")
                        last_ping = now
                    try:
                        pkt_first, pkt_payload = _read_packet(sock)
                    except socket.timeout:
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
                if stop.is_set():
                    break
                safe_msg = _format_exc_safe(exc)
                _log(f"MQTT_DISCONNECTED err={safe_msg}; retry in 3s")
                if mqtt_down_since is None:
                    mqtt_down_since = time.monotonic()
                    _emit_event(
                        "OFFLINE",
                        "mqtt",
                        "mosquitto",
                        mqtt_target,
                        target=mqtt_target,
                        reason=_classify_err(exc),
                        prev_state="ONLINE" if mqtt_was_connected else None,
                        details={"error": safe_msg},
                    )
                if stop.wait(3.0):
                    break
            finally:
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
    finally:
        ctrl.shutdown()


def main() -> int:
    if "--check" in sys.argv:
        return run_health_check()
    ctrl = MotionLightController(off_delay_s=OFF_DELAY_S, state_path=data_dir() / "motion_light_state.json")
    if "--test-cycle" in sys.argv:
        try:
            return ctrl.test_cycle()
        finally:
            ctrl.shutdown()
    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        _log(f"SHUTDOWN_SIGNAL signum={signum}")
        stop_event.set()

    for sig_name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _handle_signal)
            except (OSError, ValueError):
                pass
    threading.Thread(target=ctrl.recover_pending, daemon=True).start()
    try:
        _run_mqtt_loop(ctrl, stop_event=stop_event)
    except KeyboardInterrupt:
        stop_event.set()
    finally:
        ctrl.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
