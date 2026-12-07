"""Windows PC-to-Companion audio bridge (pure stdlib: ctypes WASAPI loopback + aead1 TCP audio stream).

Captures the Windows PC's live render mix (Spotify, browser, games, any system audio) via WASAPI
loopback with zero third-party packages, converts float32/multi-channel audio (mono, stereo, 5.1, 7.1)
to 48 kHz 16-bit PCM stereo, and streams authenticated/encrypted chunks to a paired Android OpenBridge
Companion over Wi-Fi (or ADB forward), which routes playback to Bluetooth A2DP / LE Audio earbuds.
"""
from __future__ import annotations

import array
import ctypes
from ctypes import wintypes
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
import uuid

from src.fabric import aead
from src.fabric import relay as fabric_relay

DEFAULT_RATE = 48000
DEFAULT_CHANNELS = 2
CHUNK_MS = 20
AUDIO_PORT = 47801

# Windows Core Audio / WASAPI GUIDs
_CLSID_MMDEVICE_ENUMERATOR = 'BCDE0395-E52F-467C-8E3D-C4579291692E'
_IID_IMMDEVICE_ENUMERATOR = 'A95664D2-9614-4F35-A746-DE8DB63617E6'
_IID_IAUDIO_CLIENT = '1CB9AD4C-DBFA-4c32-B178-C2F568A703B2'
_IID_IAUDIO_CAPTURE_CLIENT = 'C8ADBD64-E71E-48a0-A4DE-185C395CD317'
_KSDATAFORMAT_SUBTYPE_PCM = uuid.UUID('00000001-0000-0010-8000-00aa00389b71')
_KSDATAFORMAT_SUBTYPE_IEEE_FLOAT = uuid.UUID('00000003-0000-0010-8000-00aa00389b71')
_PKEY_DEVICE_FRIENDLY_NAME_FMTID = 'A45C254E-DF1C-4EFD-8020-67D146A850E0'
_PKEY_DEVICE_FRIENDLY_NAME_PID = 14

_CLSCTX_ALL = 0x17
_ERENDER = 0
_ECONSOLE = 0
_DEVICE_STATE_ACTIVE = 1
_STGM_READ = 0
_AUDCLNT_SHAREMODE_SHARED = 0
_AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
_AUDCLNT_BUFFERFLAGS_SILENT = 0x2
_AUDCLNT_S_BUFFER_EMPTY = 0x08890001
_WAVE_FORMAT_PCM = 1
_WAVE_FORMAT_IEEE_FLOAT = 3
_WAVE_FORMAT_EXTENSIBLE = 0xFFFE
_RPC_E_CHANGED_MODE = 0x80010106


class AudioBridgeError(RuntimeError):
    pass


class _GUID(ctypes.Structure):
    _fields_ = [
        ('Data1', ctypes.c_uint32),          # DWORD: c_ulong is 8 bytes off Windows
        ('Data2', wintypes.WORD),
        ('Data3', wintypes.WORD),
        ('Data4', ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> '_GUID':
        b = uuid.UUID(text).bytes_le
        return cls(
            int.from_bytes(b[0:4], 'little'),
            int.from_bytes(b[4:6], 'little'),
            int.from_bytes(b[6:8], 'little'),
            (ctypes.c_ubyte * 8)(*b[8:16]),
        )

    def to_uuid(self) -> uuid.UUID:
        raw = (
            int(self.Data1).to_bytes(4, 'little')
            + int(self.Data2).to_bytes(2, 'little')
            + int(self.Data3).to_bytes(2, 'little')
            + bytes(self.Data4)
        )
        return uuid.UUID(bytes_le=raw)


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [('fmtid', _GUID), ('pid', ctypes.c_uint32)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ('vt', wintypes.WORD),
        ('wReserved1', wintypes.WORD),
        ('wReserved2', wintypes.WORD),
        ('wReserved3', wintypes.WORD),
        ('val1', ctypes.c_void_p),
        ('val2', ctypes.c_void_p),
    ]


class _WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ('wFormatTag', wintypes.WORD),
        ('nChannels', wintypes.WORD),
        ('nSamplesPerSec', ctypes.c_uint32),   # fixed-width: same layout on every OS
        ('nAvgBytesPerSec', ctypes.c_uint32),
        ('nBlockAlign', wintypes.WORD),
        ('wBitsPerSample', wintypes.WORD),
        ('cbSize', wintypes.WORD),
    ]


class _WAVEFORMATEXTENSIBLE(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ('Format', _WAVEFORMATEX),
        ('Samples', wintypes.WORD),
        ('dwChannelMask', ctypes.c_uint32),
        ('SubFormat', _GUID),
    ]


def _vt(ptr, idx, restype, *argtypes):
    vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtable.contents[idx])


def _release(ptr):
    if ptr:
        try:
            _vt(ptr, 2, wintypes.ULONG)(ptr)
        except Exception:
            pass


def _parse_mix_format(wfx_ptr):
    wfx = wfx_ptr.contents
    is_float = wfx.wFormatTag == _WAVE_FORMAT_IEEE_FLOAT
    if wfx.wFormatTag == _WAVE_FORMAT_EXTENSIBLE and wfx.cbSize >= 22:
        ext = ctypes.cast(wfx_ptr, ctypes.POINTER(_WAVEFORMATEXTENSIBLE)).contents
        sub = ext.SubFormat.to_uuid()
        if sub == _KSDATAFORMAT_SUBTYPE_IEEE_FLOAT:
            is_float = True
        elif sub == _KSDATAFORMAT_SUBTYPE_PCM:
            is_float = False
        else:
            raise AudioBridgeError(f'Unsupported WASAPI mix SubFormat: {sub}')
    elif wfx.wFormatTag not in (_WAVE_FORMAT_PCM, _WAVE_FORMAT_IEEE_FLOAT):
        raise AudioBridgeError(f'Unsupported WASAPI mix format tag: 0x{wfx.wFormatTag:x}')
    return {
        'channels': int(wfx.nChannels),
        'rate': int(wfx.nSamplesPerSec),
        'bits': int(wfx.wBitsPerSample),
        'block_align': int(wfx.nBlockAlign),
        'is_float': is_float,
    }


def _com_init():
    if sys.platform != 'win32':
        raise AudioBridgeError('WASAPI loopback capture is only supported on Windows')
    ole32 = ctypes.windll.ole32
    hr = ole32.CoInitializeEx(None, 0) & 0xFFFFFFFF
    if hr in (0, 1):
        return ole32, True
    if hr == _RPC_E_CHANGED_MODE:
        return ole32, False
    raise AudioBridgeError(f'CoInitializeEx failed: 0x{hr:08x}')


def _read_device_name(ole32, dev_ptr):
    prop_ptr = ctypes.c_void_p()
    hr = _vt(dev_ptr, 4, ctypes.c_long, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p))(
        dev_ptr, _STGM_READ, ctypes.byref(prop_ptr)
    )
    if hr != 0 or not prop_ptr:
        return ''
    pv = _PROPVARIANT()
    try:
        pkey = _PROPERTYKEY(_GUID.from_str(_PKEY_DEVICE_FRIENDLY_NAME_FMTID), _PKEY_DEVICE_FRIENDLY_NAME_PID)
        hr_g = _vt(prop_ptr, 5, ctypes.c_long, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))(
            prop_ptr, ctypes.byref(pkey), ctypes.byref(pv)
        )
        if hr_g == 0 and pv.vt == 31 and pv.val1:  # VT_LPWSTR
            return ctypes.wstring_at(pv.val1)
        return ''
    finally:
        try:
            ole32.PropVariantClear(ctypes.byref(pv))
        except Exception:
            pass
        _release(prop_ptr)


def list_render_devices():
    """Return active Windows playback endpoints [{'id', 'name', 'default'}]."""
    if sys.platform != 'win32':
        return []
    ole32, did_init = _com_init()
    enum_ptr = ctypes.c_void_p()
    col_ptr = ctypes.c_void_p()
    def_ptr = ctypes.c_void_p()
    out = []
    try:
        hr = ole32.CoCreateInstance(
            ctypes.byref(_GUID.from_str(_CLSID_MMDEVICE_ENUMERATOR)),
            None,
            _CLSCTX_ALL,
            ctypes.byref(_GUID.from_str(_IID_IMMDEVICE_ENUMERATOR)),
            ctypes.byref(enum_ptr),
        )
        if hr != 0:
            raise AudioBridgeError(f'IMMDeviceEnumerator creation failed: 0x{hr & 0xFFFFFFFF:08x}')
        def_id = None
        if _vt(enum_ptr, 4, ctypes.c_long, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))(
            enum_ptr, _ERENDER, _ECONSOLE, ctypes.byref(def_ptr)
        ) == 0 and def_ptr:
            id_w = wintypes.LPWSTR()
            if _vt(def_ptr, 5, ctypes.c_long, ctypes.POINTER(wintypes.LPWSTR))(def_ptr, ctypes.byref(id_w)) == 0 and id_w:
                def_id = id_w.value
                ole32.CoTaskMemFree(id_w)
        hr = _vt(enum_ptr, 3, ctypes.c_long, wintypes.UINT, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p))(
            enum_ptr, _ERENDER, _DEVICE_STATE_ACTIVE, ctypes.byref(col_ptr)
        )
        if hr != 0:
            raise AudioBridgeError(f'EnumAudioEndpoints failed: 0x{hr & 0xFFFFFFFF:08x}')
        count = wintypes.UINT(0)
        _vt(col_ptr, 3, ctypes.c_long, ctypes.POINTER(wintypes.UINT))(col_ptr, ctypes.byref(count))
        for idx in range(count.value):
            item_ptr = ctypes.c_void_p()
            if _vt(col_ptr, 4, ctypes.c_long, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))(
                col_ptr, idx, ctypes.byref(item_ptr)
            ) != 0 or not item_ptr:
                continue
            try:
                id_w = wintypes.LPWSTR()
                dev_id = ''
                if _vt(item_ptr, 5, ctypes.c_long, ctypes.POINTER(wintypes.LPWSTR))(item_ptr, ctypes.byref(id_w)) == 0 and id_w:
                    dev_id = id_w.value
                    ole32.CoTaskMemFree(id_w)
                name = _read_device_name(ole32, item_ptr) or dev_id
                out.append({'id': dev_id, 'name': name, 'default': bool(def_id and dev_id == def_id)})
            finally:
                _release(item_ptr)
        return out
    finally:
        _release(def_ptr)
        _release(col_ptr)
        _release(enum_ptr)
        if did_init:
            ole32.CoUninitialize()


_VALID_RATES = (44100, 48000)
_VALID_CHANNELS = (1, 2)


def _validate_audio_params(rate: int, channels: int, chunk_ms: int = CHUNK_MS) -> tuple[int, int, int]:
    if isinstance(rate, bool) or not isinstance(rate, int) or rate not in _VALID_RATES:
        raise ValueError(f'rate must be an int in {_VALID_RATES}, got {rate!r}')
    if isinstance(channels, bool) or not isinstance(channels, int) or channels not in _VALID_CHANNELS:
        raise ValueError(f'channels must be an int in {_VALID_CHANNELS}, got {channels!r}')
    if isinstance(chunk_ms, bool) or not isinstance(chunk_ms, int) or chunk_ms <= 0:
        raise ValueError(f'chunk_ms must be a positive int, got {chunk_ms!r}')
    chunk_bytes = (rate * chunk_ms // 1000) * channels * 2
    if chunk_bytes <= 0:
        raise ValueError(f'chunk_bytes must be > 0 (rate={rate}, channels={channels}, chunk_ms={chunk_ms})')
    return rate, channels, chunk_ms


def _clamp_s16(v: float) -> int:
    iv = int(v * 32767.0)
    if iv > 32767:
        return 32767
    if iv < -32768:
        return -32768
    return iv


def pcm_to_stereo_s16(
    raw: bytes,
    src_channels: int,
    src_rate: int,
    bits: int,
    is_float: bool,
    target_rate: int = DEFAULT_RATE,
    target_channels: int = DEFAULT_CHANNELS,
) -> bytes:
    """Convert raw WASAPI samples (float32 / int16 / int32, 1..N ch) to PCM16 stereo/mono at target_rate."""
    if isinstance(src_channels, bool) or not isinstance(src_channels, int) or src_channels <= 0:
        raise ValueError(f'src_channels must be a positive int, got {src_channels!r}')
    if isinstance(target_channels, bool) or not isinstance(target_channels, int) or target_channels not in _VALID_CHANNELS:
        raise ValueError(f'target_channels must be an int in {_VALID_CHANNELS}, got {target_channels!r}')
    if isinstance(target_rate, bool) or not isinstance(target_rate, int) or target_rate <= 0:
        raise ValueError(f'target_rate must be a positive int, got {target_rate!r}')
    if not raw or isinstance(src_rate, bool) or not isinstance(src_rate, int) or src_rate <= 0:
        return b''
    if is_float and bits == 32:
        samples = array.array('f')
        samples.frombytes(raw[: len(raw) - (len(raw) % 4)])
        floats = samples
    elif not is_float and bits == 16:
        arr = array.array('h')
        arr.frombytes(raw[: len(raw) - (len(raw) % 2)])
        floats = [s / 32768.0 for s in arr]
    elif not is_float and bits == 32:
        arr = array.array('i')
        arr.frombytes(raw[: len(raw) - (len(raw) % 4)])
        floats = [s / 2147483648.0 for s in arr]
    else:
        raise AudioBridgeError(f'Unsupported sample format: bits={bits} float={is_float}')

    n_frames = len(floats) // src_channels
    if n_frames == 0:
        return b''

    # Fast channel fold to stereo floats [-1, 1]
    left = [0.0] * n_frames
    right = [0.0] * n_frames
    if src_channels == 1:
        for i in range(n_frames):
            v = floats[i]
            left[i] = v
            right[i] = v
    elif src_channels == 2:
        left = list(floats[0 : n_frames * 2 : 2])
        right = list(floats[1 : n_frames * 2 : 2])
    elif src_channels == 6:  # 5.1: FL, FR, FC, LFE, BL, BR
        for i in range(n_frames):
            o = i * 6
            fc = 0.707 * floats[o + 2]
            left[i] = floats[o] + fc + 0.5 * floats[o + 4]
            right[i] = floats[o + 1] + fc + 0.5 * floats[o + 5]
    elif src_channels == 8:  # 7.1: FL, FR, FC, LFE, BL, BR, SL, SR
        for i in range(n_frames):
            o = i * 8
            fc = 0.707 * floats[o + 2]
            left[i] = floats[o] + fc + 0.5 * (floats[o + 4] + floats[o + 6])
            right[i] = floats[o + 1] + fc + 0.5 * (floats[o + 5] + floats[o + 7])
    else:
        for i in range(n_frames):
            o = i * src_channels
            left[i] = floats[o]
            right[i] = floats[o + 1]

    if src_rate != target_rate:
        out_frames = max(1, int(round(n_frames * target_rate / float(src_rate))))
        r_left = [0.0] * out_frames
        r_right = [0.0] * out_frames
        ratio = (n_frames - 1) / float(max(1, out_frames - 1)) if n_frames > 1 else 0.0
        for i in range(out_frames):
            pos = i * ratio
            lo = int(pos)
            hi = min(lo + 1, n_frames - 1)
            frac = pos - lo
            r_left[i] = left[lo] + (left[hi] - left[lo]) * frac
            r_right[i] = right[lo] + (right[hi] - right[lo]) * frac
        left, right = r_left, r_right
        n_frames = out_frames

    out = array.array('h')
    if target_channels == 1:
        out.extend(_clamp_s16(0.5 * (left[i] + right[i])) for i in range(n_frames))
    else:
        for i in range(n_frames):
            out.append(_clamp_s16(left[i]))
            out.append(_clamp_s16(right[i]))
    return out.tobytes()


class WasapiLoopbackCapture:
    """Streams fixed-size PCM16 chunks from the Windows WASAPI render loopback device."""

    def __init__(self, device_id: str | None = None, target_rate: int = DEFAULT_RATE, target_channels: int = DEFAULT_CHANNELS, chunk_ms: int = CHUNK_MS):
        target_rate, target_channels, chunk_ms = _validate_audio_params(target_rate, target_channels, chunk_ms)
        self.device_id = device_id
        self.target_rate = target_rate
        self.target_channels = target_channels
        self.chunk_ms = chunk_ms
        self.chunk_bytes = (self.target_rate * self.chunk_ms // 1000) * self.target_channels * 2
        self.source_format: dict | None = None
        self.device_name: str = ''
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error: str | None = None
        self.restarts: int = 0

    def _capture_once(self, ole32, on_chunk, ready: threading.Event, is_initial: bool, clock_ref: list):
        enum_ptr = ctypes.c_void_p()
        dev_ptr = ctypes.c_void_p()
        ac_ptr = ctypes.c_void_p()
        cap_ptr = ctypes.c_void_p()
        wfx_ptr = ctypes.POINTER(_WAVEFORMATEX)()
        started = False
        try:
            hr = ole32.CoCreateInstance(
                ctypes.byref(_GUID.from_str(_CLSID_MMDEVICE_ENUMERATOR)),
                None,
                _CLSCTX_ALL,
                ctypes.byref(_GUID.from_str(_IID_IMMDEVICE_ENUMERATOR)),
                ctypes.byref(enum_ptr),
            )
            if hr != 0:
                raise AudioBridgeError(f'MMDeviceEnumerator failed: 0x{hr & 0xFFFFFFFF:08x}')
            if self.device_id:
                hr = _vt(enum_ptr, 5, ctypes.c_long, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))(
                    enum_ptr, self.device_id, ctypes.byref(dev_ptr)
                )
            else:
                hr = _vt(enum_ptr, 4, ctypes.c_long, wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_void_p))(
                    enum_ptr, _ERENDER, _ECONSOLE, ctypes.byref(dev_ptr)
                )
            if hr != 0 or not dev_ptr:
                raise AudioBridgeError(f'Audio endpoint unavailable: 0x{hr & 0xFFFFFFFF:08x}')
            self.device_name = _read_device_name(ole32, dev_ptr) or 'Default render device'
            hr = _vt(dev_ptr, 3, ctypes.c_long, ctypes.POINTER(_GUID), wintypes.DWORD, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))(
                dev_ptr, ctypes.byref(_GUID.from_str(_IID_IAUDIO_CLIENT)), _CLSCTX_ALL, None, ctypes.byref(ac_ptr)
            )
            if hr != 0 or not ac_ptr:
                raise AudioBridgeError(f'IAudioClient activate failed: 0x{hr & 0xFFFFFFFF:08x}')
            hr = _vt(ac_ptr, 8, ctypes.c_long, ctypes.POINTER(ctypes.POINTER(_WAVEFORMATEX)))(ac_ptr, ctypes.byref(wfx_ptr))
            if hr != 0 or not wfx_ptr:
                raise AudioBridgeError(f'GetMixFormat failed: 0x{hr & 0xFFFFFFFF:08x}')
            fmt = _parse_mix_format(wfx_ptr)
            self.source_format = fmt
            # 200 ms loopback buffer prevents Windows timer jitter / USB headset stalls from overflowing packets
            hr = _vt(
                ac_ptr,
                3,
                ctypes.c_long,
                ctypes.c_int,
                wintypes.DWORD,
                ctypes.c_longlong,
                ctypes.c_longlong,
                ctypes.POINTER(_WAVEFORMATEX),
                ctypes.c_void_p,
            )(ac_ptr, _AUDCLNT_SHAREMODE_SHARED, _AUDCLNT_STREAMFLAGS_LOOPBACK, 2_000_000, 0, wfx_ptr, None)
            if hr != 0:
                raise AudioBridgeError(f'IAudioClient Initialize(LOOPBACK) failed: 0x{hr & 0xFFFFFFFF:08x}')
            hr = _vt(ac_ptr, 14, ctypes.c_long, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
                ac_ptr, ctypes.byref(_GUID.from_str(_IID_IAUDIO_CAPTURE_CLIENT)), ctypes.byref(cap_ptr)
            )
            if hr != 0 or not cap_ptr:
                raise AudioBridgeError(f'IAudioCaptureClient unavailable: 0x{hr & 0xFFFFFFFF:08x}')
            hr = _vt(ac_ptr, 10, ctypes.c_long)(ac_ptr)
            if hr != 0:
                raise AudioBridgeError(f'IAudioClient Start failed: 0x{hr & 0xFFFFFFFF:08x}')
            started = True
            if is_initial:
                ready.set()

            get_next = _vt(cap_ptr, 5, ctypes.c_long, ctypes.POINTER(wintypes.UINT))
            get_buf = _vt(
                cap_ptr,
                3,
                ctypes.c_long,
                ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
                ctypes.POINTER(wintypes.UINT),
                ctypes.POINTER(wintypes.DWORD),
                ctypes.POINTER(ctypes.c_ulonglong),
                ctypes.POINTER(ctypes.c_ulonglong),
            )
            rel_buf = _vt(cap_ptr, 4, ctypes.c_long, wintypes.UINT)

            pending = bytearray()
            silence_chunk = b'\x00' * self.chunk_bytes
            chunk_s = self.chunk_ms / 1000.0
            pkt = wintypes.UINT(0)
            data_ptr = ctypes.POINTER(ctypes.c_ubyte)()
            nframes = wintypes.UINT(0)
            flags = wintypes.DWORD(0)
            dev_pos = ctypes.c_ulonglong(0)
            qpc_pos = ctypes.c_ulonglong(0)

            while not self._stop.is_set():
                hr_n = get_next(cap_ptr, ctypes.byref(pkt))
                if hr_n != 0:
                    raise AudioBridgeError(f'GetNextPacketSize failed: 0x{hr_n & 0xFFFFFFFF:08x}')
                if pkt.value == 0:
                    now = time.monotonic()
                    if now - clock_ref[0] >= chunk_s:
                        if len(pending) < self.chunk_bytes:
                            if pending:
                                on_chunk(bytes(pending) + b'\x00' * (self.chunk_bytes - len(pending)))
                                pending.clear()
                            else:
                                on_chunk(silence_chunk)
                            clock_ref[0] = now
                    time.sleep(0.004)
                    continue
                while pkt.value > 0 and not self._stop.is_set():
                    hr_g = get_buf(
                        cap_ptr,
                        ctypes.byref(data_ptr),
                        ctypes.byref(nframes),
                        ctypes.byref(flags),
                        ctypes.byref(dev_pos),
                        ctypes.byref(qpc_pos),
                    )
                    if (hr_g & 0xFFFFFFFF) == _AUDCLNT_S_BUFFER_EMPTY:
                        time.sleep(0.004)
                        break
                    if hr_g != 0:
                        raise AudioBridgeError(f'GetBuffer failed: 0x{hr_g & 0xFFFFFFFF:08x}')
                    frames = nframes.value
                    if frames > 0:
                        if flags.value & _AUDCLNT_BUFFERFLAGS_SILENT or not data_ptr:
                            s_frames = max(1, int(round(frames * self.target_rate / float(fmt['rate']))))
                            pending.extend(b'\x00' * (s_frames * self.target_channels * 2))
                        else:
                            raw = ctypes.string_at(data_ptr, frames * fmt['block_align'])
                            pending.extend(
                                pcm_to_stereo_s16(
                                    raw,
                                    fmt['channels'],
                                    fmt['rate'],
                                    fmt['bits'],
                                    fmt['is_float'],
                                    self.target_rate,
                                    self.target_channels,
                                )
                            )
                    rel_buf(cap_ptr, frames)
                    while len(pending) >= self.chunk_bytes:
                        on_chunk(bytes(pending[: self.chunk_bytes]))
                        del pending[: self.chunk_bytes]
                        clock_ref[0] = time.monotonic()
                    hr_n = get_next(cap_ptr, ctypes.byref(pkt))
                    if hr_n != 0:
                        raise AudioBridgeError(f'GetNextPacketSize failed: 0x{hr_n & 0xFFFFFFFF:08x}')
        finally:
            if started and ac_ptr:
                try:
                    _vt(ac_ptr, 11, ctypes.c_long)(ac_ptr)
                except Exception:
                    pass
            if wfx_ptr:
                try:
                    ole32.CoTaskMemFree(wfx_ptr)
                except Exception:
                    pass
            _release(cap_ptr)
            _release(ac_ptr)
            _release(dev_ptr)
            _release(enum_ptr)

    def start(self, on_chunk, on_exit=None) -> 'WasapiLoopbackCapture':
        if self._thread is not None:
            return self
        ready = threading.Event()
        err_box = []

        def _worker():
            ole32 = None
            did_init = False
            try:
                ole32, did_init = _com_init()
                clock_ref = [time.monotonic()]
                silence_chunk = b'\x00' * self.chunk_bytes
                chunk_s = self.chunk_ms / 1000.0
                while not self._stop.is_set():
                    try:
                        self._capture_once(ole32, on_chunk, ready, not ready.is_set(), clock_ref)
                        break
                    except Exception as exc:
                        self.error = str(exc)
                        if not ready.is_set():
                            err_box.append(exc)
                            ready.set()
                            break
                        # Transient endpoint reset / USB headset sleep: keep keepalive silence ticking & re-open WASAPI
                        self.restarts += 1
                        wait_until = time.monotonic() + 0.25
                        while not self._stop.is_set() and time.monotonic() < wait_until:
                            now = time.monotonic()
                            if now - clock_ref[0] >= chunk_s:
                                on_chunk(silence_chunk)
                                clock_ref[0] = now
                            time.sleep(0.01)
            except Exception as exc:
                self.error = str(exc)
                err_box.append(exc)
                ready.set()
            finally:
                if did_init and ole32 is not None:
                    try:
                        ole32.CoUninitialize()
                    except Exception:
                        pass
                if on_exit is not None and not self._stop.is_set():
                    try:
                        on_exit(self.error)
                    except Exception:
                        pass

        self._thread = threading.Thread(target=_worker, name='openbridge-wasapi', daemon=True)
        self._thread.start()
        ready.wait(timeout=5.0)
        if err_box:
            raise AudioBridgeError(str(err_box[0]))
        return self

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


# ---------------------------------------------------------------- relay resolution & audio RPC

def _cache_path() -> Path:
    base = Path(os.environ.get('LOCALAPPDATA') or str(Path.home() / '.local' / 'share')) / 'OpenBridge'
    return base / 'audio_relay.json'


def _load_cache() -> dict:
    try:
        data = json.loads(_cache_path().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(rid: str, url: str):
    p = _cache_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        data = _load_cache()
        data[rid] = url
        p.write_text(json.dumps(data, indent=1), encoding='utf-8')
    except OSError:
        pass


def _valid_private_url(url: str) -> bool:
    try:
        host = urlsplit(url).hostname or ''
        ip = ipaddress.ip_address(host)
        return (ip.is_loopback or ip.is_private) and not ip.is_multicast
    except ValueError:
        return False


def _probe_relay_url(rid: str, key: bytes, aead_v: str | None, url: str) -> dict | None:
    if not _valid_private_url(url):
        return None
    raw_send = fabric_relay.http_transport(url, timeout=4.0)
    send = aead.encrypting_send(raw_send, rid) if aead_v else raw_send
    relay = {'url': url, 'urls': [url], 'relay_id': rid, 'key': key, 'seen': {}, 'aead': aead_v, 'send': send}
    try:
        rep = send(relay, fabric_relay.command(key, rid, 'get_status'))
        status = fabric_relay.verify(key, rep, relay['seen']).get('params', {})
        relay['status'] = status
        return relay
    except (fabric_relay.RelayError, OSError, TimeoutError, ValueError):
        return None


def _discover_lan_relay_urls(port: int = 47800) -> list[str]:
    """Fast bounded probe of port 47800 on the local /24 subnet when mDNS misses a sleeping phone."""
    import concurrent.futures
    from src.fabric import mdns
    local_ip = mdns.lan_interface_ip(mdns.default_scope())
    if not local_ip:
        return []
    try:
        net = ipaddress.ip_network(local_ip + '/24', strict=False)
    except ValueError:
        return []
    targets = [str(ip) for ip in net.hosts() if str(ip) != local_ip]

    def _chk(ip: str) -> str | None:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.25)
        try:
            if s.connect_ex((ip, port)) == 0:
                return f'http://{ip}:{port}'
        except OSError:
            pass
        finally:
            try:
                s.close()
            except OSError:
                pass
        return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=48) as ex:
        return [u for u in ex.map(_chk, targets) if u]


def _enrolled_relay_records(relays) -> list[tuple[str, str, bytes, dict, str | None, list[str]]]:
    """Normalize pre-enrolled RelayManager or dict entries into probeable tuples."""
    if relays is None:
        return []
    mapping = getattr(relays, 'relays', relays)
    if not isinstance(mapping, dict):
        return []
    out = []
    for key_rid, entry in mapping.items():
        if not isinstance(entry, dict):
            continue
        rid = entry.get('relay_id') if isinstance(entry.get('relay_id'), str) else key_rid
        key = entry.get('key')
        if not isinstance(rid, str) or not isinstance(key, (bytes, bytearray)):
            continue
        key_bytes = bytes(key)
        serial = next(
            (
                v
                for k in ('serial', 'device_key', 'device_id', 'device')
                if isinstance((v := entry.get(k)), str) and v
            ),
            '',
        )
        declared = next(
            (
                v
                for k in ('status', 'declared', 'info', 'meta')
                if isinstance((v := entry.get(k)), dict)
            ),
            {},
        )
        if not declared and isinstance(entry.get('capabilities'), (list, tuple, set, frozenset)):
            declared = {'capabilities': list(entry['capabilities'])}
        caps = declared.get('capabilities') or ()
        if 'aead' in entry:
            aead_v = entry.get('aead')
        else:
            aead_v = aead.VERSION if aead.VERSION in caps else None
        urls: list[str] = []
        raw_url = entry.get('url')
        if isinstance(raw_url, str) and raw_url:
            urls.append(raw_url)
        raw_urls = entry.get('urls')
        if isinstance(raw_urls, (list, tuple)):
            for u in raw_urls:
                if isinstance(u, str) and u and u not in urls:
                    urls.append(u)
        out.append((rid, serial, key_bytes, declared, aead_v, urls))
    return out


def resolve_audio_relay(
    relay_id: str | None = None,
    host: str | None = None,
    store=None,
    mdns_timeout: float = 1.5,
    relays=None,
) -> dict:
    """Locate and authenticate a paired OpenBridge Companion relay over Wi-Fi LAN or ADB forward."""
    # Fast explicit host validation/probe first if provided
    explicit_url = _normalize_host_url(host) if host else None

    enrolled = _enrolled_relay_records(relays)
    enrolled_filtered = [r for r in enrolled if not relay_id or r[0] == relay_id]
    enrolled_filtered = sorted(
        enrolled_filtered,
        key=lambda r: (
            'audio_sink' not in (r[3].get('capabilities') or ()),
            'glasses_link' not in (r[3].get('capabilities') or ()),
            r[0],
        ),
    )

    probed: set[tuple[str, str]] = set()
    for rid, serial, key, _declared, aead_v, urls in enrolled_filtered:
        candidates = []
        if explicit_url:
            candidates.append(explicit_url)
        for u in urls:
            if u not in candidates:
                candidates.append(u)
        for url in candidates:
            probed.add((rid, url))
            found = _probe_relay_url(rid, key, aead_v, url)
            if found is not None:
                found['serial'] = found.get('serial') or serial
                if urlsplit(url).hostname != '127.0.0.1':
                    _save_cache(rid, url)
                return found

    if store is None and relays is None:
        from src.fabric.relay_store import default_owner_store
        store = default_owner_store()
    store_records = list(store.load()) if store is not None else []

    by_rid: dict[str, tuple[str, str, bytes, dict, str | None]] = {}
    for rid, serial, key, declared, aead_v, _urls in enrolled:
        by_rid[rid] = (rid, serial, key, declared, aead_v)
    for rid, serial, key, declared, aead_v in store_records:
        by_rid.setdefault(rid, (rid, serial, key, declared, aead_v))
    records = list(by_rid.values())

    if not records:
        raise AudioBridgeError('No paired OpenBridge Companion found. Pair a phone first.')
    if relay_id:
        records = [r for r in records if r[0] == relay_id]
        if not records:
            raise AudioBridgeError(f'Unknown paired relay: {relay_id}')

    from src.adapters.android import AndroidAdapter

    cache = _load_cache()
    android = AndroidAdapter()
    try:
        attached = {d['id'] for d in android.discover().get('devices', []) if d.get('state') == 'device'}
    except Exception:
        attached = set()

    # Prefer records whose capabilities already mention bt_audio/audio_sink or glasses_link
    records = sorted(
        records,
        key=lambda r: (
            'audio_sink' not in (r[3].get('capabilities') or ()),
            'glasses_link' not in (r[3].get('capabilities') or ()),
            r[0],
        ),
    )

    last_errors = []
    lan_scanned = None
    for rid, serial, key, declared, aead_v in records:
        candidates = []
        if explicit_url:
            candidates.append(explicit_url)
        if isinstance(cache.get(rid), str) and cache[rid] not in candidates:
            candidates.append(cache[rid])
        if serial in attached:
            try:
                for u in android.relay_urls(android.handle_for(serial)):
                    if u not in candidates:
                        candidates.append(u)
            except Exception:
                pass
        lan = android.lan_url_for_relay(rid, timeout=mdns_timeout)
        if lan and lan not in candidates:
            candidates.append(lan)
        for url in candidates:
            if (rid, url) in probed:
                continue
            probed.add((rid, url))
            found = _probe_relay_url(rid, key, aead_v, url)
            if found is not None:
                found['serial'] = serial
                if urlsplit(url).hostname != '127.0.0.1':
                    _save_cache(rid, url)
                return found
        if not explicit_url:
            if lan_scanned is None:
                lan_scanned = _discover_lan_relay_urls(47800)
            for url in lan_scanned:
                if url in candidates or (rid, url) in probed:
                    continue
                probed.add((rid, url))
                found = _probe_relay_url(rid, key, aead_v, url)
                if found is not None:
                    found['serial'] = serial
                    _save_cache(rid, url)
                    return found
        last_errors.append(f'{rid} ({serial})')

    raise AudioBridgeError(
        'Paired Companion unreachable over Wi-Fi/ADB (%s). Open OpenBridge Companion on the phone or pass --host <IP>.'
        % ', '.join(last_errors)
    )


def _normalize_host_url(host: str) -> str:
    if host.startswith('http://'):
        url = host
    elif ':' in host:
        url = f'http://{host}'
    else:
        url = f'http://{host}:47800'
    if not _valid_private_url(url):
        raise AudioBridgeError('Relay host must be a private LAN or loopback IPv4 address')
    return url


def _pending_pair_path() -> Path:
    return _cache_path().with_name('audio_pair_pending.json')


def save_pending_pair(pending: dict):
    p = _pending_pair_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    data = dict(pending, expires_at=time.time() + 120.0)
    p.write_text(json.dumps(data), encoding='utf-8')


def load_pending_pair(clear: bool = False) -> dict | None:
    p = _pending_pair_path()
    try:
        data = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if clear:
        try:
            p.unlink()
        except OSError:
            pass
    if not isinstance(data, dict) or time.time() > float(data.get('expires_at', 0)):
        try:
            p.unlink()
        except OSError:
            pass
        return None
    return data


def _resolve_lan_pair_url(host: str | None = None) -> str:
    if host:
        return _normalize_host_url(host)
    found = _discover_lan_relay_urls(47800)
    if not found:
        raise AudioBridgeError('No OpenBridge Companion listening on LAN port 47800. Open the app on the phone.')
    if len(found) > 1:
        hosts = ', '.join(urlsplit(u).hostname or u for u in found)
        raise AudioBridgeError(f'Multiple Companions found on LAN ({hosts}); pass --host <IP>.')
    return found[0]


def pair_lan_start(host: str | None = None, transport_factory=None) -> dict:
    """Start Wi-Fi Companion pairing directly over LAN port 47800 (shows 6-digit code on phone)."""
    url = _resolve_lan_pair_url(host)
    make_send = transport_factory or (lambda u: fabric_relay.http_transport(u, timeout=6.0))
    send = make_send(url)
    pc_nonce = secrets.token_hex(16)
    hello = send(None, {'op': 'pair_request', 'pc_nonce': pc_nonce, 'pake': [fabric_relay.PAKE]})
    if not isinstance(hello, dict) or hello.get('protocol') != fabric_relay.PROTOCOL or not isinstance(hello.get('relay_nonce'), str):
        raise AudioBridgeError('Target is not an OpenBridge Companion')
    rid = hello.get('relay_id')
    if not isinstance(rid, str) or not fabric_relay.RELAY_ID.match(rid):
        raise AudioBridgeError('Companion omitted a valid relay_id')
    if fabric_relay.pake_offered(hello) is None and fabric_relay.require_pake():
        raise AudioBridgeError('This Companion is too old for secure pairing; update it first.')
    return {'url': url, 'pc_nonce': pc_nonce, 'hello': hello, 'direct_sync': bool(hello.get('direct_sync'))}


def _pair_lan_complete(
    url: str,
    pc_nonce: str,
    hello: dict,
    secret: str,
    store=None,
    transport_factory=None,
    pairing_kind: str = 'cpace',
) -> dict:
    """Complete CPace/relay pairing over LAN and persist into OpenBridge's relay store + cache."""
    from src.fabric.relay_store import default_owner_store
    rid = hello['relay_id']
    make_send = transport_factory or (lambda u: fabric_relay.http_transport(u, timeout=6.0))
    send = make_send(url)
    share = fabric_relay.pake_offered(hello)
    if share is not None:
        key, mine = fabric_relay.pake_key(secret, rid, hello['relay_nonce'], pc_nonce, share)
        first = fabric_relay.command(key, rid, 'discover_capabilities', extra={'pake_share': mine})
        resolved_kind = pairing_kind
    else:
        if pairing_kind == 'cpace-direct' or fabric_relay.require_pake():
            raise AudioBridgeError('This Companion is too old for secure pairing; update it first.')
        key = fabric_relay.derive_key(secret, hello['relay_nonce'], pc_nonce)
        first = fabric_relay.command(key, rid, 'discover_capabilities')
        resolved_kind = 'legacy-v1'
    reply = send(None, first)
    declared = fabric_relay.verify(key, reply, None).get('params', {})
    caps = declared.get('capabilities') or []
    aead_v = aead.VERSION if aead.VERSION in caps else None
    host_label = urlsplit(url).hostname or 'lan'
    serial = f'wifi-{host_label}'
    target_store = store if store is not None else default_owner_store()
    if not target_store.save(rid, serial, key, declared, aead_v):
        raise AudioBridgeError(target_store.error or 'Could not save pairing in OS vault')
    _save_cache(rid, url)
    return {
        'state': 'PAIRED',
        'relay_id': rid,
        'relay_url': url,
        'serial': serial,
        'app_version': declared.get('app_version'),
        'capabilities': caps,
        'aead': aead_v,
        'pairing': resolved_kind,
    }


def pair_lan_finish(pending: dict, code: str, store=None, transport_factory=None) -> dict:
    """Complete CPace/relay pairing over LAN and persist into OpenBridge's relay store + cache."""
    code_clean = re.sub(r'\s+', '', str(code or '').strip())
    if not code_clean.isdigit() or len(code_clean) < 4:
        raise AudioBridgeError('Pairing code must be digits shown on the phone screen')
    return _pair_lan_complete(
        pending['url'],
        pending['pc_nonce'],
        pending['hello'],
        code_clean,
        store=store,
        transport_factory=transport_factory,
        pairing_kind='cpace',
    )


def pair_lan_direct(host: str | None = None, store=None, transport_factory=None) -> dict:
    """One-tap direct Wi-Fi Companion pairing over LAN port 47800 (requires CPace + direct_sync)."""
    url = _resolve_lan_pair_url(host)
    make_send = transport_factory or (lambda u: fabric_relay.http_transport(u, timeout=6.0))
    send = make_send(url)
    pc_nonce = secrets.token_hex(16)
    hello = send(None, {'op': 'pair_request', 'pc_nonce': pc_nonce, 'pake': [fabric_relay.PAKE], 'direct': True})
    if not isinstance(hello, dict) or hello.get('protocol') != fabric_relay.PROTOCOL or not isinstance(hello.get('relay_nonce'), str):
        raise AudioBridgeError('Target is not an OpenBridge Companion')
    rid = hello.get('relay_id')
    if not isinstance(rid, str) or not fabric_relay.RELAY_ID.match(rid):
        raise AudioBridgeError('Companion omitted a valid relay_id')
    if fabric_relay.pake_offered(hello) is None:
        raise AudioBridgeError('Direct pairing requires CPace; update the Companion first.')
    if hello.get('direct_sync') is not True:
        raise AudioBridgeError('Companion does not offer Direct Sync; pair with a code or QR instead.')
    token = hello.get('direct_token')
    if not isinstance(token, str) or not fabric_relay.DIRECT_TOKEN.fullmatch(token):
        raise AudioBridgeError('Companion omitted a valid direct pairing token')
    return _pair_lan_complete(
        url,
        pc_nonce,
        hello,
        token,
        store=store,
        transport_factory=lambda _u: send,
        pairing_kind='cpace-direct',
    )


def relay_call(relay_ctx: dict, op: str, params: dict | None = None, timeout: float = 20.0) -> dict:
    """Send one signed (+ aead1 if negotiated) command to a resolved relay."""
    rid = relay_ctx['relay_id']
    key = relay_ctx['key']
    url = relay_ctx['url']
    raw_send = fabric_relay.http_transport(url, timeout=timeout)
    send = aead.encrypting_send(raw_send, rid) if relay_ctx.get('aead') else raw_send
    msg = fabric_relay.command(key, rid, op, params or {})
    rep = send(relay_ctx, msg)
    return fabric_relay.verify(key, rep, relay_ctx.setdefault('seen', {})).get('params') or {}


def seal_audio_frame(kenc: bytes, kmac: bytes, relay_id: str, seq: int, pcm: bytes) -> bytes:
    """Binary aead1 frame matching Aead.java sealVoice/openBinary: nonce(16) | tag(32) | ct."""
    nonce = os.urandom(aead.NONCE_BYTES)
    ct = aead._xor_stream(kenc, nonce, pcm)
    aad = f'{aead.VERSION}|{relay_id}|audio|{seq}'
    tag_bytes = bytes.fromhex(aead._tag(kmac, aad, nonce, ct))
    return nonce + tag_bytes + ct


class AudioBridgeSession:
    """Manages an active PC WASAPI -> Phone Companion audio stream."""

    def __init__(
        self,
        relay_ctx: dict,
        device_id: str | None = None,
        rate: int = DEFAULT_RATE,
        channels: int = DEFAULT_CHANNELS,
        require_bt: bool = True,
        chunk_ms: int = CHUNK_MS,
    ):
        rate, channels, chunk_ms = _validate_audio_params(rate, channels, chunk_ms)
        self.relay_ctx = relay_ctx
        self.device_id = device_id
        self.rate = rate
        self.channels = channels
        self.chunk_ms = chunk_ms
        self.require_bt = bool(require_bt)
        self._sock: socket.socket | None = None
        self._capture: WasapiLoopbackCapture | None = None
        self._sender_thread: threading.Thread | None = None
        self._queue: queue.Queue[bytes] | None = None
        self._lock = threading.Lock()
        self._stop_lock = threading.Lock()
        self._stop_notified = False
        self.running = False
        self.frames_sent = 0
        self.bytes_sent = 0
        self.reconnects = 0
        self.capture_restarts = 0
        self.started_at: float | None = None
        self.last_error: str | None = None
        self.stream_info: dict = {}
        self._pc_device_name: str | None = None
        self._pc_source_format: dict | None = None

    def _connect_audio_socket(self, port: int, token: str) -> socket.socket:
        parsed = urlsplit(self.relay_ctx['url'])
        host = parsed.hostname
        if host == '127.0.0.1' and self.relay_ctx.get('serial'):
            # Ensure ADB forward exists for audio port when operating over USB ADB loopback
            try:
                subprocess.run(
                    ['adb', '-s', self.relay_ctx['serial'], 'forward', f'tcp:{port}', f'tcp:{port}'],
                    capture_output=True,
                    timeout=4,
                    check=False,
                )
            except OSError:
                pass
        sock = socket.create_connection((host, port), timeout=5.0)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.settimeout(5.0)
        key = self.relay_ctx['key']
        mac = hmac.new(key, f'audio-v1|{token}'.encode('ascii'), hashlib.sha256).hexdigest()
        hello = json.dumps({
            'token': token,
            'hmac': mac,
            'rate': self.rate,
            'channels': self.channels,
            'aead': bool(self.relay_ctx.get('aead')),
        }, separators=(',', ':')).encode('utf-8') + b'\n'
        sock.sendall(hello)
        buf = bytearray()
        while b'\n' not in buf and len(buf) < 4096:
            chunk = sock.recv(1024)
            if not chunk:
                raise AudioBridgeError('Companion closed audio handshake')
            buf.extend(chunk)
        line = bytes(buf).split(b'\n', 1)[0].decode('utf-8', 'replace')
        ack = json.loads(line)
        if not ack.get('ok'):
            raise AudioBridgeError('Companion refused audio stream: %s' % ack.get('error', 'unknown'))
        sock.settimeout(5.0)
        return sock

    def _reconnect_socket(self, timeout_s: float = 12.0) -> socket.socket | None:
        self._close_socket()
        deadline = time.monotonic() + timeout_s
        backoff = 0.25
        while self.running and time.monotonic() < deadline:
            try:
                info = relay_call(
                    self.relay_ctx,
                    'audio_stream_start',
                    {'rate': self.rate, 'channels': self.channels, 'require_bt': self.require_bt},
                    timeout=5.0,
                )
                port = int(info.get('port') or AUDIO_PORT)
                token = str(info.get('token') or '')
                if not token:
                    raise AudioBridgeError('Companion omitted audio session token')
                sock = self._connect_audio_socket(port, token)
                self.stream_info = info
                self._sock = sock
                self.reconnects += 1
                # Discard stale frames queued while reconnecting so live music catches up cleanly
                if self._queue is not None:
                    while True:
                        try:
                            self._queue.get_nowait()
                        except queue.Empty:
                            break
                return sock
            except Exception as exc:
                self.last_error = str(exc)
                time.sleep(backoff)
                backoff = min(1.5, backoff * 1.5)
        return None

    def start(self) -> dict:
        with self._lock:
            if self.running:
                return self.snapshot()
            caps = set((self.relay_ctx.get('status') or {}).get('capabilities') or ())
            if 'audio_sink' not in caps:
                raise AudioBridgeError(
                    'Companion app does not declare audio_sink (update phone APK to OpenBridge Companion 0.37.0+).'
                )
            info = relay_call(
                self.relay_ctx,
                'audio_stream_start',
                {'rate': self.rate, 'channels': self.channels, 'require_bt': self.require_bt},
            )
            port = int(info.get('port') or AUDIO_PORT)
            token = str(info.get('token') or '')
            if not token:
                raise AudioBridgeError('Companion omitted audio session token')
            sock = self._connect_audio_socket(port, token)
            self._sock = sock
            self.stream_info = info
            self.frames_sent = 0
            self.bytes_sent = 0
            self.reconnects = 0
            self.capture_restarts = 0
            self.last_error = None
            self.started_at = time.time()
            self._stop_notified = False
            use_aead = bool(self.relay_ctx.get('aead'))
            kenc, kmac = aead.subkeys(self.relay_ctx['key']) if use_aead else (b'', b'')
            rid = self.relay_ctx['relay_id']
            pcm_q: queue.Queue[bytes] = queue.Queue(maxsize=16)
            self._queue = pcm_q

            def _on_chunk(pcm: bytes):
                if not self.running:
                    return
                try:
                    pcm_q.put_nowait(pcm)
                except queue.Full:
                    try:
                        pcm_q.get_nowait()
                    except queue.Empty:
                        pass
                    try:
                        pcm_q.put_nowait(pcm)
                    except queue.Full:
                        pass

            def _on_capture_exit(err: str | None):
                if err and not self.last_error:
                    self.last_error = err
                self.running = False
                self._close_socket()
                self._notify_stream_stop()

            def _sender_loop():
                seq = 0
                try:
                    while self.running:
                        try:
                            pcm = pcm_q.get(timeout=0.2)
                        except queue.Empty:
                            continue
                        cur_sock = self._sock
                        if cur_sock is None:
                            cur_sock = self._reconnect_socket()
                            seq = 0
                            if cur_sock is None:
                                self.running = False
                                break
                            continue
                        payload = seal_audio_frame(kenc, kmac, rid, seq, pcm) if use_aead else pcm
                        frame = struct.pack('!I', len(payload)) + payload
                        try:
                            cur_sock.sendall(frame)
                            seq += 1
                            self.frames_sent += 1
                            self.bytes_sent += len(pcm)
                        except OSError as exc:
                            if not self.running:
                                break
                            self.last_error = str(exc)
                            cur_sock = self._reconnect_socket()
                            seq = 0
                            if cur_sock is None:
                                self.running = False
                                break
                finally:
                    self.running = False
                    self._close_socket()
                    cap_ref = self._capture
                    self._capture = None
                    if cap_ref is not None:
                        self.capture_restarts = getattr(cap_ref, 'restarts', self.capture_restarts)
                        self._pc_device_name = getattr(cap_ref, 'device_name', None) or self._pc_device_name
                        self._pc_source_format = getattr(cap_ref, 'source_format', None) or self._pc_source_format
                        if getattr(cap_ref, 'error', None) and not self.last_error:
                            self.last_error = cap_ref.error
                        try:
                            cap_ref.stop()
                        except Exception:
                            pass

            cap = WasapiLoopbackCapture(
                device_id=self.device_id,
                target_rate=self.rate,
                target_channels=self.channels,
                chunk_ms=self.chunk_ms,
            )
            self.running = True
            self._sender_thread = threading.Thread(target=_sender_loop, name='openbridge-audio-tx', daemon=True)
            self._sender_thread.start()
            try:
                cap.start(_on_chunk, on_exit=_on_capture_exit)
            except Exception:
                self.running = False
                if self._sender_thread is not None:
                    self._sender_thread.join(timeout=1.0)
                    self._sender_thread = None
                self._close_socket()
                self._notify_stream_stop()
                raise
            self._capture = cap
            self._pc_device_name = cap.device_name
            self._pc_source_format = cap.source_format
            if not self.running:
                cap_ref = self._capture
                self._capture = None
                if cap_ref is not None:
                    cap_ref.stop()
            return self.snapshot()

    def _close_socket(self):
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _notify_stream_stop(self):
        with self._stop_lock:
            if self._stop_notified:
                return
            self._stop_notified = True
        try:
            relay_call(self.relay_ctx, 'audio_stream_stop', {})
        except Exception:
            pass

    def stop(self) -> dict:
        with self._lock:
            self.running = False
            cap_ref = self._capture
            self._capture = None
            if cap_ref is not None:
                self.capture_restarts = cap_ref.restarts
                self._pc_device_name = cap_ref.device_name or self._pc_device_name
                self._pc_source_format = cap_ref.source_format or self._pc_source_format
                if cap_ref.error and not self.last_error:
                    self.last_error = cap_ref.error
                cap_ref.stop()
            if self._sender_thread is not None:
                self._sender_thread.join(timeout=1.5)
                self._sender_thread = None
            self._close_socket()
            self._notify_stream_stop()
            return self.snapshot()

    def snapshot(self) -> dict:
        cap = self._capture
        return {
            'running': self.running,
            'relay_id': self.relay_ctx.get('relay_id'),
            'relay_url': self.relay_ctx.get('url'),
            'pc_device': (cap.device_name if cap else None) or self._pc_device_name,
            'pc_source_format': (cap.source_format if cap else None) or self._pc_source_format,
            'rate': self.rate,
            'channels': self.channels,
            'require_bt': self.require_bt,
            'frames_sent': self.frames_sent,
            'bytes_sent': self.bytes_sent,
            'reconnects': self.reconnects,
            'capture_restarts': cap.restarts if cap else self.capture_restarts,
            'last_error': self.last_error or (cap.error if cap else None),
            'stream_info': self.stream_info,
        }
