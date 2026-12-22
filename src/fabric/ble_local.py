"""Bounded passive BLE advertisement scan on this PC (optional dependency: bleak). Never connects or pairs.
BLE only: Bluetooth Classic inquiry is not implemented (no reliable cross-OS API in this stack).

The real scan runs in a CHILD process with a hard timeout: a hung WinRT BLE
watcher teardown (observed on the W6: the bench process lingered in bleak
cleanup long after its own timeout) must never hang the calling process.
The child os._exit()s right after flushing results, skipping watcher
teardown entirely; the parent kills it if discover() itself wedges."""
import asyncio
import json
import subprocess
import sys

MAX_SECONDS = 10.0
MAX_DEVICES = 300
BTHOME_V2_UUID = '0000fcd2-0000-1000-8000-00805f9b34fb'
MAX_BTHOME_BYTES = 64


def available():
    try:
        import bleak  # noqa: F401
        return True
    except Exception:
        return False


def address_kind(addr):
    """Top two bits of a BLE random address: 11 static (stable until power cycle), 01 resolvable private (rotates)."""
    try:
        top = int(addr.split(':')[0], 16) >> 6
    except (ValueError, IndexError):
        return 'unknown'
    return {3: 'static_random', 1: 'resolvable_private', 0: 'non_resolvable_or_public', 2: 'reserved'}[top]


def _extract_bthome_hex(service_data):
    if not isinstance(service_data, dict):
        return None
    for uuid, raw in service_data.items():
        if str(uuid).lower() == BTHOME_V2_UUID and isinstance(raw, (bytes, bytearray, memoryview)):
            data = bytes(raw)
            if data:
                return data[:MAX_BTHOME_BYTES].hex()
    return None


def normalize(address, name, rssi, manufacturer_data, service_uuids, service_data):
    out = {'address': str(address)[:40], 'name': (name or '')[:60], 'rssi': rssi if isinstance(rssi, int) else None,
           'company_ids': sorted(int(k) for k in (manufacturer_data or {}) if isinstance(k, int))[:8],
           'service_uuids': sorted(str(u).lower() for u in (service_uuids or []))[:12],
           'service_data_uuids': sorted(str(u).lower() for u in (service_data or {}))[:8],
           'address_kind': address_kind(str(address))}
    bthome = _extract_bthome_hex(service_data)
    if bthome is not None:
        out['service_data_bthome'] = bthome
    return out


_BLE_DISCOVER_CODE = r"""
import asyncio, json, os, sys
try:
    from bleak import BleakScanner
    seconds = float(sys.argv[1])
    found = asyncio.run(BleakScanner.discover(timeout=seconds, return_adv=True))
    rows = []
    for dev, adv in found.values():
        mfr = {str(int(cid)): bytes(val).hex() for cid, val in (adv.manufacturer_data or {}).items()}
        svc = {str(u): bytes(val).hex() for u, val in (adv.service_data or {}).items()}
        rows.append([dev.address, adv.local_name or dev.name, adv.rssi, mfr,
                     [str(u) for u in (adv.service_uuids or [])], svc])
    sys.stdout.write(json.dumps(rows))
    sys.stdout.flush()
    os._exit(0)  # skip WinRT watcher teardown: it can hang indefinitely
except Exception as exc:
    sys.stderr.write("BLE_ERR:%s\n" % type(exc).__name__)
    sys.stderr.flush()
    os._exit(1)
"""


def _scan_subprocess(seconds):
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _BLE_DISCOVER_CODE, str(seconds)],
            capture_output=True, text=True, timeout=seconds + 10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0)
    except subprocess.TimeoutExpired:
        return {'status': 'TIMEOUT', 'devices': []}
    except Exception as error:  # noqa: BLE001 - spawn failure is a status, never an exception
        return {'status': 'BLE_UNAVAILABLE', 'reason': type(error).__name__, 'devices': []}
    if proc.returncode != 0:
        reason = 'discover_failed'
        for line in reversed((proc.stderr or '').splitlines()):
            if line.strip().startswith('BLE_ERR:'):
                reason = line.strip().split(':', 1)[1].strip() or reason
                break
        if reason == 'TimeoutError':
            return {'status': 'TIMEOUT', 'devices': []}
        return {'status': 'BLE_UNAVAILABLE', 'reason': reason, 'devices': []}
    try:
        rows = json.loads(proc.stdout)
        devices = [normalize(address, name, rssi,
                             {int(cid): bytes.fromhex(h) for cid, h in (mfr or {}).items()},
                             uuids,
                             {str(u): bytes.fromhex(h) for u, h in (svc or {}).items()})
                   for address, name, rssi, mfr, uuids, svc in rows]
    except Exception:  # noqa: BLE001 - malformed child output is a status, never an exception
        return {'status': 'BLE_UNAVAILABLE', 'reason': 'discover_failed', 'devices': []}
    return {'status': 'OK', 'devices': devices[:MAX_DEVICES], 'seconds': seconds}


def scan(seconds=5.0, scanner=None):
    seconds = min(max(seconds, 1.0), MAX_SECONDS)
    if scanner is None:
        if not available():
            return {'status': 'NOT_SUPPORTED', 'reason': 'bleak not installed', 'devices': []}
        return _scan_subprocess(seconds)
    try:
        devices = asyncio.run(asyncio.wait_for(scanner(), seconds + 5))
    except asyncio.TimeoutError:
        return {'status': 'TIMEOUT', 'devices': []}
    except Exception as error:   # adapter off, permission denied, no radio
        return {'status': 'BLE_UNAVAILABLE', 'reason': type(error).__name__, 'devices': []}
    return {'status': 'OK', 'devices': devices[:MAX_DEVICES], 'seconds': seconds}
