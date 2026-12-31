"""Current measurements for the XR cards, read while a headset is watching.

Discovery reads a device once, at start-up. A person who looks at a device wants what it says now, so each source is
read again in the background at its own pace: the robot and the plugs, the TVs, the Freebox and this PC. Everything
is read-only and local, and a value the source did not report is absent.

The Shelly H&T Gen3 (Sawatell) needs more: it sleeps and answers only for a few seconds per report. It is asked every
second from the moment the gateway starts, and its last reading is kept, on disk too, with the time it was taken.
"""
from __future__ import annotations

import csv
import ctypes
import json
import math
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

from ..fabric.contracts import opaque

Facts = dict[str, dict[str, Any]]

SHELLY_POLL_S = 1.0             # measured on the real sensor: awake for about 4 s every 6 min
SHELLY_AWAKE_S = 30.0           # after a reading: one report per wake-up is enough
SHELLY_HOSTS_S = 60.0
SHELLY_MAX_AGE_S = 24 * 3600.0
MAX_MEDIA = 12
RELOCATE_S = 60.0                # listening for a Tuya device that stopped answering

VACUUM_STATES = {
    "standby": "standby", "paused": "paused", "charging": "charging", "charge_done": "docked", "goto_charge": "returning",
    "smart_clean": "cleaning", "cleaning": "cleaning", "mop_clean": "cleaning", "wall_clean": "cleaning", "spot_clean": "cleaning",
}
PLAYER_STATES = {
    "PLAYING": "playing", "BUFFERING": "playing", "PAUSED": "paused", "PAUSED_PLAYBACK": "paused", "IDLE": "idle",
    "STOPPED": "idle", "NO_MEDIA_PRESENT": "idle",
}


def _iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def fact(value: Any, unit: str = "", *, observed_at: Optional[str] = None) -> dict[str, Any]:
    out = {"value": value, "observed_at": observed_at or _iso(), "verified": True}
    return {**out, "unit": unit} if unit else out


def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


# ---------- one reader per source ----------
def read_tuya(server: Any) -> dict[str, Facts]:
    """State and battery of the linked Tuya devices. One that is out of reach is left out."""
    linked = (server.fabric_adapters(("tuya",)) or {}).get("tuya")
    adapters = list(linked.values()) if isinstance(linked, Mapping) else list(linked) if isinstance(linked, (list, tuple)) else [linked]
    adapters = [a for a in adapters if a is not None]
    keys = {}
    for key, dev in list(server.fabric_registry.devices.items()):
        handle = (dev.get("handles") or {}).get("TUYA_LOCAL")
        if handle:
            keys[handle] = key

    def one(adapter: Any) -> Optional[tuple[str, Facts]]:
        key = keys.get(getattr(adapter, "device_id", None)) or (next(iter(keys.values())) if len(adapters) == len(keys) == 1 else None)
        if key is None:
            return None
        try:
            seen = {f["name"]: f["value"] for f in adapter.facts()}
        except Exception:  # noqa: BLE001 - switched off or out of reach
            return None
        out: Facts = {}
        if isinstance(seen.get("switch_1"), bool):
            out["state"] = fact("on" if seen["switch_1"] else "off")
        if seen.get("vacuum_status") in VACUUM_STATES:
            out["state"] = fact(VACUUM_STATES[seen["vacuum_status"]])
        for name, source, unit in (("battery_percent", "battery_level", "%"), ("clean_area_m2", "clean_area_m2", "m²"),
                                   ("clean_time_min", "clean_time_min", "min"), ("filter_percent", "filter_life", "%")):
            if _number(seen.get(source)):
                out[name] = fact(seen[source], unit)
        return (key, out) if out else None

    return _together(one, adapters)


def read_media(server: Any) -> dict[str, Facts]:
    """Playback state and volume of the Cast and DLNA devices, over connections of their own. Titles stay on the PC."""
    from ..adapters.cast import Cast, CastTransport
    from ..adapters.dlna import Dlna, DlnaTransport

    def one(item: tuple[str, Mapping[str, Any]]) -> Optional[tuple[str, Facts]]:
        key, dev = item
        transport = None
        try:
            if dev.get("cast"):
                transport = CastTransport(dev["cast"]["host"], port=dev["cast"].get("port", 8009), timeout=3.0)
                rows = Cast(transport).facts()
            else:
                rows = Dlna(DlnaTransport(dev["dlna"]["av_control"], dev["dlna"].get("rc_control"), timeout=3.0)).facts()
        except Exception:  # noqa: BLE001 - a TV that is off does not answer
            return None
        finally:
            if transport is not None:
                transport.close()
        seen = {r["name"]: r["value"] for r in rows}
        out: Facts = {}
        if seen.get("player_state") in PLAYER_STATES:
            out["state"] = fact(PLAYER_STATES[seen["player_state"]])
        if _number(seen.get("volume")):
            out["volume"] = fact(seen["volume"], "%")
        muted = {"on": True, "off": False}.get(seen.get("muted"), seen.get("muted")) if isinstance(seen.get("muted"), (str, bool)) else None
        if isinstance(muted, bool):
            out["muted"] = fact(muted)
        return (key, out) if out else None

    return _together(one, [(k, d) for k, d in list(server.fabric_registry.devices.items()) if d.get("cast") or d.get("dlna")][:MAX_MEDIA])


def _together(one: Callable[[Any], Optional[tuple[str, Facts]]], items: list[Any]) -> dict[str, Facts]:
    if not items:
        return {}
    with ThreadPoolExecutor(max_workers=min(6, len(items))) as pool:
        return dict(found for found in pool.map(one, items) if found is not None)


def router_facts(connection: Any, system: Any, hosts: list[Mapping[str, Any]]) -> Facts:
    out: Facts = {}
    connection = connection if isinstance(connection, Mapping) else {}
    if connection.get("state") in ("up", "down"):
        out["state"] = fact("on" if connection["state"] == "up" else "off")
    for name, source in (("download_mbps", "rate_down"), ("upload_mbps", "rate_up")):
        if _number(connection.get(source)):
            out[name] = fact(round(connection[source] * 8 / 1e6, 2), "Mb/s")
    out["connected_devices"] = fact(sum(1 for h in hosts if h.get("active")))
    sensors = system.get("sensors") if isinstance(system, Mapping) else None
    cpu = [s["value"] for s in sensors or () if isinstance(s, Mapping) and str(s.get("id", "")).startswith("temp_cpu") and _number(s.get("value"))]
    if cpu:
        out["cpu_temp_c"] = fact(max(cpu), "°C")
    return out


class PcReader:
    """Processor, memory and graphics load of this PC, from Windows and nvidia-smi."""

    def __init__(self) -> None:
        self._before: Optional[tuple[int, int]] = None

    def _cpu(self) -> Optional[float]:
        idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        now = (idle.value, kernel.value + user.value)       # the kernel time includes the idle time
        before, self._before = self._before, now
        if before is None or now[1] <= before[1]:
            return None
        return round(100.0 * (1.0 - (now[0] - before[0]) / (now[1] - before[1])), 1)

    @staticmethod
    def _ram() -> Optional[int]:
        class Memory(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(f"f{i}", ctypes.c_ulonglong) for i in range(7)]
        memory = Memory()
        memory.length = ctypes.sizeof(Memory)
        return int(memory.load) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)) else None

    @staticmethod
    def _gpu() -> dict[str, float]:
        exe = shutil.which("nvidia-smi")
        if exe is None:
            return {}
        try:
            text = subprocess.run(
                [exe, "--query-gpu=utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True,
                timeout=4, check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            load, temperature = (float(v) for v in next(csv.reader(text.splitlines()))[:2])
        except (OSError, ValueError, StopIteration, subprocess.SubprocessError):
            return {}
        return {"gpu_percent": load, "gpu_temp_c": temperature}

    def read(self) -> Facts:
        if os.name != "nt":
            return {}
        gpu = self._gpu()
        rows = (("cpu_percent", self._cpu(), "%"), ("ram_percent", self._ram(), "%"),
                ("gpu_percent", gpu.get("gpu_percent"), "%"), ("gpu_temp_c", gpu.get("gpu_temp_c"), "°C"))
        return {name: fact(value, unit) for name, value, unit in rows if _number(value)}


def local_addresses() -> set[str]:
    try:
        return {ip for ip in socket.gethostbyname_ex(socket.gethostname())[2] if not ip.startswith("127.")}
    except OSError:
        return set()


def shelly_reading(ip: str, shelly_id: str) -> Optional[Facts]:
    """What the sensor says right now, or None while it sleeps. Another device at that address is not the sensor."""
    from ..adapters.shelly_ht_g3 import ShellyHtG3, ShellyHtG3HttpTransport
    sensor = ShellyHtG3(ShellyHtG3HttpTransport(ip, timeout=1.5))
    rows = {f["name"]: f["value"] for f in sensor.facts()}
    if getattr(sensor, "last_probe_status", "") != "awake" or str(sensor.read_device_id() or "").strip().lower() != shelly_id:
        return None
    return shelly_facts(rows)


def shelly_facts(rows: Mapping[str, Any]) -> Facts:
    out: Facts = {}
    for name, unit in (("temperature_c", "°C"), ("humidity_pct", "%"), ("battery_pct", "%")):
        if _number(rows.get(name)):
            out[name] = fact(rows[name], unit)
    if rows.get("external_power") is True:
        out["external_power"] = fact(True)
        out.pop("battery_pct", None)        # it reports 0 % when it runs from USB without batteries
    return out


class _Source:
    def __init__(self, every: float, max_age: float, read: Callable[[Any], dict[str, Facts]]) -> None:
        self.every, self.max_age, self.read = every, max_age, read
        self.started: Optional[float] = None
        self.busy = False
        self.rows: dict[str, tuple[float, Facts]] = {}


class LiveStats:
    def __init__(self, server: Callable[[], Any], path: Optional[Path] = None) -> None:
        self._server = server
        self._path = path
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._pc = PcReader()
        self._session: Any = None
        self._relocated: Optional[float] = None
        self._shelly: dict[str, tuple[float, Facts]] = self._load()     # wall clock: it outlives a restart
        self._sources = {
            "tuya": _Source(10.0, 60.0, self._read_tuya),
            "media": _Source(5.0, 30.0, read_media),
            "router": _Source(3.0, 30.0, self._read_router),
            "pc": _Source(2.0, 20.0, self._read_pc),
        }

    # ---------- what the snapshot uses ----------
    def facts(self) -> dict[str, Facts]:
        """The newest readings per device key. Reads that are due start in the background: this never waits."""
        server = self._server()
        out: dict[str, Facts] = {}
        now = time.monotonic()
        with self._lock:
            for name, source in self._sources.items():
                if getattr(server, "fabric_registry", None) is not None and not source.busy and (source.started is None or now - source.started >= source.every):
                    source.started, source.busy = now, True
                    threading.Thread(target=self._refresh, args=(source, server), name=f"spatial-live-{name}", daemon=True).start()
                for key, (at, rows) in source.rows.items():
                    if now - at <= source.max_age:
                        out.setdefault(key, {}).update(rows)
            wall = time.time()
            for key, (at, rows) in self._shelly.items():
                if -60.0 <= wall - at <= SHELLY_MAX_AGE_S:
                    extra = {} if wall - at < SHELLY_AWAKE_S else {"sleep_state": fact("asleep")}
                    out[key] = {**out.get(key, {}), **rows, **extra}
        return out

    def _refresh(self, source: _Source, server: Any) -> None:
        rows: dict[str, Facts] = {}
        try:
            rows = source.read(server)
        except Exception:  # noqa: BLE001 - without an answer the last values expire, which is the truth
            pass
        with self._lock:
            at = time.monotonic()
            source.rows = {k: v for k, v in source.rows.items() if at - v[0] <= source.max_age}
            source.rows.update({key: (at, facts) for key, facts in rows.items() if facts})
            source.busy = False

    # ---------- a robot or a plug whose address changed ----------
    def _read_tuya(self, server: Any) -> dict[str, Facts]:
        rows = read_tuya(server)
        linked = sum(1 for d in list(server.fabric_registry.devices.values()) if (d.get("handles") or {}).get("TUYA_LOCAL"))
        if linked > len(rows) and (self._relocated is None or time.monotonic() - self._relocated >= RELOCATE_S):
            from ..adapters.tuya_local import relocate_links
            self._relocated = time.monotonic()
            threading.Thread(target=relocate_links, name="spatial-tuya-relocate", daemon=True).start()
        return rows

    # ---------- the Freebox and this PC ----------
    def _freebox(self, server: Any) -> Any:
        with self._lock:
            session = self._session
        if session is None:
            session = ((server.fabric_adapters(("freebox",)) or {}).get("freebox") or {}).get("session")
            with self._lock:
                self._session = session
        return session

    def _read_router(self, server: Any) -> dict[str, Facts]:
        keys = [k for k, d in list(server.fabric_registry.devices.items()) if any(i.kind == "freebox_uid" for i in d["identifiers"])]
        if not keys:
            return {}
        session = self._freebox(server)
        if session is None:
            return {}
        rows = router_facts(session.get("connection/"), session.get("system/"), session.lan_hosts())
        return {key: rows for key in keys}

    def _read_pc(self, server: Any) -> dict[str, Facts]:
        here = {("ip", ip) for ip in local_addresses()}
        key = next((k for k, d in list(server.fabric_registry.devices.items()) if d["category"] == "computer" and here & d["weak"]), None)
        return {key: self._pc.read()} if key is not None else {}

    # ---------- the sensor that sleeps ----------
    def start(self) -> None:
        if self._thread is None and getattr(self._server(), "freebox", None) is not None:
            self._stop.clear()
            self._thread = threading.Thread(target=self._watch_shelly, name="spatial-shelly", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread = None

    def _shelly_hosts(self, server: Any) -> list[tuple[str, str, str]]:
        """(device key, address, Shelly id) of every H&T the router knows. The router keeps its address while it sleeps."""
        from ..fabric.freebox_ingest import shelly_id_of
        session = self._freebox(server)
        known = {i.value: key for key, dev in list(server.fabric_registry.devices.items()) for i in dev["identifiers"] if i.kind == "shelly_id"}
        found = []
        for host in session.lan_hosts() if session is not None else ():
            shelly_id = shelly_id_of(host)
            if shelly_id and shelly_id.startswith("shellyht"):
                key = known.get(opaque("shelly_id", shelly_id, server.fabric_salt))
                found += [(key, ip, shelly_id) for ip in (host["ipv4"] or host.get("last_ipv4") or ())[:1] if key]
        return found

    def _watch_shelly(self) -> None:
        hosts: list[tuple[str, str, str]] = []
        listed: Optional[float] = None
        quiet: dict[str, float] = {}
        while not self._stop.wait(SHELLY_POLL_S):
            server = self._server()
            if getattr(server, "fabric_registry", None) is None:
                continue
            if listed is None or time.monotonic() - listed >= (SHELLY_HOSTS_S if hosts else 10.0):
                listed = time.monotonic()
                try:
                    hosts = self._shelly_hosts(server)
                except Exception:  # noqa: BLE001 - the router is asked again a minute later
                    pass
            for key, ip, shelly_id in hosts:
                if time.monotonic() < quiet.get(key, 0.0):
                    continue
                try:
                    rows = shelly_reading(ip, shelly_id)
                except Exception:  # noqa: BLE001 - it fell asleep in the middle of an answer
                    rows = None
                if rows:
                    quiet[key] = time.monotonic() + SHELLY_AWAKE_S
                    with self._lock:
                        self._shelly[key] = (time.time(), rows)
                    self._save()

    def _load(self) -> dict[str, tuple[float, Facts]]:
        try:
            rows = json.loads(self._path.read_text(encoding="utf-8")) if self._path is not None else {}
            return {str(k): (float(v["at"]), dict(v["facts"])) for k, v in rows.items()}
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}

    def _save(self) -> None:
        if self._path is None:
            return
        with self._lock:
            text = json.dumps({k: {"at": at, "facts": rows} for k, (at, rows) in self._shelly.items()})
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            handle, name = tempfile.mkstemp(dir=self._path.parent, prefix=".last-readings-")
            with os.fdopen(handle, "w", encoding="utf-8") as out:
                out.write(text)
            os.replace(name, self._path)
        except OSError:
            pass
