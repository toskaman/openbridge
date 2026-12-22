"""Durable relay pairings: a server restart no longer forces the owner to re-pair every Companion.

Metadata (relay id, stable ADB serial, declared capabilities, negotiated transport) lives in a small JSON file written
atomically; the pairing key itself is stored only in the OS vault (DPAPI on Windows), never in the file. Without a
vault the store is disabled and pairings stay in memory, as before (no silent plaintext key on disk).
A corrupt file fails closed: nothing is restored, the error is reported, the file is left for inspection.
Read-modify-write cycles hold a thread lock plus an OS file lock (.lock sidecar, mirroring StateStore._locked),
so two processes sharing one store file can no longer lose pairings.
"""
import json
import os
import re
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from ..fabric.atomic_write import write_text_atomic

RID = re.compile(r'^relay-[0-9a-f]{6,32}$')
SERIAL = re.compile(r'^[A-Za-z0-9_.:-]{1,128}$')
VERSION = 1


class RelayStoreError(OSError):
    def __init__(self, code, detail):
        super().__init__(f'{code}: {detail}')
        self.code = code


def default_owner_store():
    """Owner dev-tool store: LOCALAPPDATA/OpenBridge/relays.json + OS vault.

    Single spelling of the owner path shared by relay_pair, preflight and
    the flagship vehicle, so a pairing made by one tool is visible to all.

    The server historically kept its file under data_dir() instead (ProgramData
    on Windows), so pairings made by the owner tools were invisible to the
    server and vice versa — the phone stayed unpaired forever (W6, 2026-12-22).
    When the canonical file does not exist yet, fall back to that legacy path
    so neither side loses existing pairings; new pairings go to the canonical path.
    """
    from ..fabric.credential_vault import Vault
    root = Path(os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge'
    canonical = root / 'relays.json'
    if canonical.exists():
        return RelayStore(canonical, Vault())
    try:
        from ..runtime.paths import data_dir
        legacy = data_dir() / 'relays.json'
    except Exception:
        legacy = None
    if legacy is not None and legacy.exists():
        return RelayStore(legacy, Vault())
    return RelayStore(canonical, Vault())


class RelayStore:
    def __init__(self, path, vault):
        self.path, self.vault = Path(path), vault
        self._lock = threading.Lock()
        self.error = None

    @property
    def enabled(self):
        return bool(self.vault is not None and getattr(self.vault, 'available', False))

    @contextmanager
    def _locked(self):
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.with_suffix('.lock').open('a+b') as handle:
                if os.fstat(handle.fileno()).st_size == 0:
                    handle.write(b'0'); handle.flush()
                deadline = time.monotonic() + 5
                while True:
                    try:
                        handle.seek(0)
                        if os.name == 'nt':
                            import msvcrt
                            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                        else:
                            import fcntl
                            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError:
                        if time.monotonic() >= deadline:
                            raise RelayStoreError('RELAY_STORE_LOCK_FAILED', 'Relay store is busy; operation blocked') from None
                        time.sleep(.01)
                try:
                    yield
                finally:
                    handle.seek(0)
                    if os.name == 'nt':
                        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _read_doc(self):
        if not self.path.exists():
            return {}, {}
        try:
            doc = json.loads(self.path.read_text(encoding='utf-8'))
            if not isinstance(doc, dict) or doc.get('version') != VERSION or not isinstance(doc.get('relays'), dict):
                raise ValueError('unexpected layout')
            relays = {}
            for rid, r in doc['relays'].items():
                if not RID.match(rid) or not isinstance(r, dict) or not SERIAL.match(str(r.get('serial', ''))):
                    raise ValueError('bad entry %r' % rid)
                relays[rid] = r
            raw_history = doc.get('history')
            history = {}
            if raw_history is not None:
                if not isinstance(raw_history, dict):
                    raise ValueError('bad history')
                for rid, h in raw_history.items():
                    if not RID.match(rid) or not isinstance(h, dict) or not SERIAL.match(str(h.get('serial', ''))):
                        raise ValueError('bad history entry %r' % rid)
                    first_ts = h.get('first_paired_at')
                    last_ts = h.get('last_paired_at')
                    if (not isinstance(first_ts, int) or isinstance(first_ts, bool)
                            or not isinstance(last_ts, int) or isinstance(last_ts, bool)):
                        raise ValueError('bad history timestamps %r' % rid)
                    history[rid] = {'serial': h['serial'], 'first_paired_at': first_ts, 'last_paired_at': last_ts}
            for rid, r in relays.items():
                if rid not in history:
                    ts = r.get('paired_at')
                    ts = ts if isinstance(ts, int) and not isinstance(ts, bool) else 0
                    history[rid] = {'serial': r['serial'], 'first_paired_at': ts, 'last_paired_at': ts}
            self.error = None
            return relays, history
        except (OSError, ValueError) as e:
            self.error = 'relay store unreadable (%s); nothing restored, re-pair devices' % type(e).__name__
            raise

    def _read(self):
        return self._read_doc()[0]

    def _write(self, relays, history=None):
        payload = {'version': VERSION, 'relays': relays}
        if history is not None:
            payload['history'] = history
        write_text_atomic(self.path, json.dumps(payload, indent=1, sort_keys=True))

    def save(self, relay_id, serial, key, declared, aead=None):
        if not self.enabled or not RID.match(str(relay_id)) or not SERIAL.match(str(serial or '')):
            return False
        try:
            with self._locked():
                try:
                    relays, history = self._read_doc()
                except (OSError, ValueError):
                    return False                                  # never overwrite a file we could not parse
                for other, r in list(relays.items()):            # one pairing per device: a re-pair replaces the old one
                    if r.get('serial') == serial and other != relay_id:
                        relays.pop(other)
                        self.vault.delete('relay-key-' + other[6:])
                now = int(time.time())
                self.vault.put('relay-key-' + relay_id[6:], key.hex())
                relays[relay_id] = {'serial': serial, 'aead': aead, 'paired_at': now,
                                    'declared': {'capabilities': sorted(str(c) for c in (declared.get('capabilities') or [])),
                                                 'battery_powered': bool(declared.get('battery_powered'))}}
                prev = history.get(relay_id)
                first_ts = prev['first_paired_at'] if prev is not None else now
                history[relay_id] = {'serial': serial, 'first_paired_at': first_ts, 'last_paired_at': now}
                self._write(relays, history)
                return True
        except RelayStoreError as e:
            self.error = 'relay store busy (%s); pairing not saved' % e.code
            return False

    def remove(self, relay_id):
        if not self.enabled:
            return
        try:
            with self._locked():
                try:
                    relays, history = self._read_doc()
                except (OSError, ValueError):
                    return
                if relays.pop(relay_id, None) is not None:
                    self._write(relays, history)
                self.vault.delete('relay-key-' + str(relay_id)[6:])
        except RelayStoreError as e:
            self.error = 'relay store busy (%s); removal not applied' % e.code

    def ever_paired(self, relay_id=None, serial=None):
        """True if currently paired or present in ever-paired history (by relay_id, serial, or any device)."""
        if not self.enabled:
            return False
        try:
            with self._locked():
                try:
                    relays, history = self._read_doc()
                except (OSError, ValueError):
                    return False
        except RelayStoreError as e:
            self.error = 'relay store busy (%s); history unavailable' % e.code
            return False
        if relay_id is None and serial is None:
            return bool(history or relays)
        if relay_id is not None and (relay_id in relays or relay_id in history):
            return True
        if serial is not None and (
            any(r.get('serial') == serial for r in relays.values())
            or any(h.get('serial') == serial for h in history.values())
        ):
            return True
        return False

    def known_history(self):
        """Shallow copy of ever-paired metadata {relay_id: {serial, first_paired_at, last_paired_at}}; never exposes keys."""
        if not self.enabled:
            return {}
        try:
            with self._locked():
                try:
                    _relays, history = self._read_doc()
                except (OSError, ValueError):
                    return {}
        except RelayStoreError as e:
            self.error = 'relay store busy (%s); history unavailable' % e.code
            return {}
        return {rid: dict(meta) for rid, meta in history.items()}

    def load(self):
        """[(relay_id, serial, key bytes, declared, aead)]; entries whose key is missing are skipped."""
        if not self.enabled:
            return []
        try:
            with self._locked():
                try:
                    relays = self._read()
                except (OSError, ValueError):
                    return []
        except RelayStoreError as e:
            self.error = 'relay store busy (%s); nothing restored' % e.code
            return []
        out = []
        for rid, r in sorted(relays.items()):
            k = self.vault.get('relay-key-' + rid[6:])
            if not k or not re.fullmatch(r'[0-9a-f]{64}', k):
                continue
            out.append((rid, r['serial'], bytes.fromhex(k), r.get('declared') or {}, r.get('aead')))
        return out
