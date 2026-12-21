"""OS-protected secret storage.

- Windows: DPAPI (CryptProtectData, current user).
- Linux: libsecret via ``secret-tool`` when available.
- macOS: Keychain via ``security`` when available.
- Non-Windows fallback: locally encrypted file store (PBKDF2-HMAC-SHA256 + Encrypt-then-MAC HMAC-SHA256,
  file mode 0600) rather than failing or writing plaintext. Secrets are never logged.
"""
import ctypes
import hashlib
import hmac
import os
import shutil
import subprocess
import sys
from pathlib import Path

_BLOB_MAGIC = b'OBV1'
_PBKDF2_ITERATIONS = 200_000


class VaultUnavailable(RuntimeError):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [('cbData', ctypes.c_uint32), ('pbData', ctypes.POINTER(ctypes.c_char))]


def _dpapi(data, protect, entropy):
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    src = _Blob(len(data), ctypes.cast(ctypes.create_string_buffer(data, len(data)), ctypes.POINTER(ctypes.c_char)))
    ent = _Blob(len(entropy), ctypes.cast(ctypes.create_string_buffer(entropy, len(entropy)), ctypes.POINTER(ctypes.c_char)))
    out = _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    ok = fn(ctypes.byref(src), None, ctypes.byref(ent), None, None, 0x1, ctypes.byref(out))  # UI_FORBIDDEN
    if not ok:
        raise VaultUnavailable('DPAPI operation failed')
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def _write_private(path: Path, data: bytes):
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, 'O_BINARY', 0)
    fd = os.open(str(path), flags, 0o600)
    try:
        view = memoryview(data)
        while view:
            written = os.write(fd, view)
            view = view[written:]
    finally:
        os.close(fd)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _ensure_local_key(root: Path) -> bytes:
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(root, 0o700)
    except OSError:
        pass
    key_path = root / '.vault.key'
    if key_path.exists():
        raw = key_path.read_bytes()
    else:
        raw = os.urandom(32)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
        try:
            fd = os.open(str(key_path), flags, 0o600)
        except FileExistsError:
            raw = key_path.read_bytes()
        else:
            try:
                view = memoryview(raw)
                while view:
                    written = os.write(fd, view)
                    view = view[written:]
            finally:
                os.close(fd)
            try:
                os.chmod(key_path, 0o600)
            except OSError:
                pass
    env_key = os.environ.get('OPENBRIDGE_VAULT_KEY', '')
    uid = str(getattr(os, 'getuid', lambda: 0)()).encode('ascii')
    return hashlib.sha256(raw + b'|' + uid + b'|' + env_key.encode('utf-8')).digest()


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < length:
        out.extend(hmac.new(enc_key, nonce + counter.to_bytes(4, 'big'), hashlib.sha256).digest())
        counter += 1
    return bytes(out[:length])


def _local_protect(root: Path, data: bytes, entropy: bytes) -> bytes:
    master = _ensure_local_key(root)
    salt = os.urandom(16)
    nonce = os.urandom(16)
    dk = hashlib.pbkdf2_hmac('sha256', master, salt + b'\x00' + entropy, _PBKDF2_ITERATIONS, dklen=64)
    enc_key, mac_key = dk[:32], dk[32:]
    ks = _keystream(enc_key, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, ks))
    mac_input = _BLOB_MAGIC + salt + nonce + len(entropy).to_bytes(4, 'big') + entropy + ct
    tag = hmac.new(mac_key, mac_input, hashlib.sha256).digest()
    return _BLOB_MAGIC + salt + nonce + tag + ct


def _local_unprotect(root: Path, blob: bytes, entropy: bytes) -> bytes:
    if len(blob) < 68 or blob[:4] != _BLOB_MAGIC:
        raise VaultUnavailable('Invalid encrypted vault blob')
    salt, nonce, tag, ct = blob[4:20], blob[20:36], blob[36:68], blob[68:]
    master = _ensure_local_key(root)
    dk = hashlib.pbkdf2_hmac('sha256', master, salt + b'\x00' + entropy, _PBKDF2_ITERATIONS, dklen=64)
    enc_key, mac_key = dk[:32], dk[32:]
    mac_input = _BLOB_MAGIC + salt + nonce + len(entropy).to_bytes(4, 'big') + entropy + ct
    expected = hmac.new(mac_key, mac_input, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise VaultUnavailable('Vault integrity check failed')
    ks = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks))


class _LibsecretStore:
    def __init__(self, service='openbridge'):
        self.service = service

    def put(self, name: str, secret: str):
        res = subprocess.run(
            ['secret-tool', 'store', '--label', 'OpenBridge: ' + name, 'service', self.service, 'account', name],
            input=secret.encode('utf-8'), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5,
        )
        if res.returncode != 0:
            raise VaultUnavailable('secret-tool store failed')

    def get(self, name: str):
        res = subprocess.run(
            ['secret-tool', 'lookup', 'service', self.service, 'account', name],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5,
        )
        if res.returncode == 0:
            return res.stdout.decode('utf-8')
        if res.returncode == 1 and not res.stderr.strip():
            return None
        raise VaultUnavailable('secret-tool lookup failed')

    def delete(self, name: str):
        subprocess.run(
            ['secret-tool', 'clear', 'service', self.service, 'account', name],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )


class _KeychainStore:
    def __init__(self, service='openbridge'):
        self.service = service

    def put(self, name: str, secret: str):
        res = subprocess.run(
            ['security', 'add-generic-password', '-U', '-s', self.service, '-a', name, '-w', secret],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5,
        )
        if res.returncode != 0:
            raise VaultUnavailable('Keychain store failed')

    def get(self, name: str):
        res = subprocess.run(
            ['security', 'find-generic-password', '-s', self.service, '-a', name, '-w'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=5,
        )
        if res.returncode == 0:
            return res.stdout.rstrip(b'\r\n').decode('utf-8')
        if res.returncode == 44:
            return None
        raise VaultUnavailable('Keychain lookup failed')

    def delete(self, name: str):
        subprocess.run(
            ['security', 'delete-generic-password', '-s', self.service, '-a', name],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
        )


class Vault:
    def __init__(self, root=None, backend=None):
        self.root = Path(root or os.environ.get('LOCALAPPDATA', str(Path.home() / '.local/share'))) / 'OpenBridge' / 'vault'
        self._os_store = None
        if backend is not None:
            self.protect, self.unprotect = backend
            self.backend_name = 'custom'
        elif sys.platform == 'win32':
            self.protect = lambda d, e: _dpapi(d, True, e)
            self.unprotect = lambda d, e: _dpapi(d, False, e)
            self.backend_name = 'dpapi'
        else:
            self.protect = lambda d, e: _local_protect(self.root, d, e)
            self.unprotect = lambda d, e: _local_unprotect(self.root, d, e)
            if sys.platform.startswith('linux') and shutil.which('secret-tool'):
                self._os_store = _LibsecretStore()
                self.backend_name = 'libsecret'
            elif sys.platform == 'darwin' and shutil.which('security'):
                self._os_store = _KeychainStore()
                self.backend_name = 'keychain'
            else:
                self.backend_name = 'encrypted-file'

    @property
    def available(self):
        return self._os_store is not None or self.protect is not None

    def _path(self, name):
        if not name.replace('-', '').replace('_', '').isalnum() or len(name) > 64:
            raise ValueError('Invalid secret name')
        return self.root / (name + '.bin')

    def put(self, name, secret: str):
        path = self._path(name)
        if not self.available:
            raise VaultUnavailable('No OS secret store on this platform; secret kept in memory only')
        if self._os_store is not None:
            try:
                self._os_store.put(name, secret)
                return
            except (VaultUnavailable, OSError, subprocess.SubprocessError):
                self._os_store = None
                self.backend_name = 'encrypted-file'
        self.root.mkdir(parents=True, exist_ok=True)
        blob = self.protect(secret.encode(), name.encode())
        if sys.platform == 'win32':
            path.write_bytes(blob)
        else:
            _write_private(path, blob)

    def get(self, name):
        path = self._path(name)
        if self._os_store is not None:
            try:
                val = self._os_store.get(name)
                if val is not None or not path.exists():
                    return val
            except (VaultUnavailable, OSError, subprocess.SubprocessError):
                pass
        if not self.available or not path.exists():
            return None
        try:
            return self.unprotect(path.read_bytes(), name.encode()).decode()
        except (VaultUnavailable, UnicodeError):
            return None

    def delete(self, name):
        path = self._path(name)
        if self._os_store is not None:
            try:
                self._os_store.delete(name)
            except (VaultUnavailable, OSError, subprocess.SubprocessError):
                pass
        try:
            path.unlink()
        except FileNotFoundError:
            pass
