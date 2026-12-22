# SPDX-License-Identifier: AGPL-3.0-only
"""Real-time Voice Activity Detection (Silero VAD v5 ONNX + deterministic pure-Python fallback).

Provides frame-level speech scoring (`speech_probability`, `is_speech`) and turn-taking event
streaming (`process_chunk`, `process_stream`) emitting `speech_start`, `speech_frame`, and
`speech_end` events with configurable trailing silence (`silence_ms`).
"""
from __future__ import annotations

import array
from dataclasses import dataclass
import math
from pathlib import Path
import sys
from typing import Iterable, Iterator, Sequence


@dataclass(frozen=True)
class VadEvent:
    """Turn-taking event emitted by `SileroVad`."""

    type: str
    chunk: bytes
    probability: float
    timestamp_ms: float
    duration_ms: float = 0.0
    speech_audio: bytes = b''


def _to_pcm_bytes(pcm_chunk: bytes | bytearray | memoryview | Sequence[int | float]) -> bytes:
    if isinstance(pcm_chunk, (bytes, bytearray, memoryview)):
        raw = bytes(pcm_chunk)
        return raw[:-1] if len(raw) % 2 else raw
    if not pcm_chunk:
        return b''
    samples = array.array('h')
    use_float = any(isinstance(v, float) and abs(v) <= 1.0 for v in pcm_chunk) and all(abs(v) <= 1.0 for v in pcm_chunk)
    for value in pcm_chunk:
        if use_float:
            scaled = int(max(-1.0, min(1.0, float(value))) * 32767.0)
        else:
            scaled = max(-32768, min(32767, int(value)))
        samples.append(scaled)
    if sys.byteorder == 'big':
        samples.byteswap()
    return samples.tobytes()


def _pcm_to_floats(raw: bytes) -> list[float]:
    if not raw:
        return []
    samples = array.array('h')
    samples.frombytes(raw)
    if sys.byteorder == 'big':
        samples.byteswap()
    return [sample / 32768.0 for sample in samples]


class SileroVad:
    """Streaming Voice Activity Detector.

    Uses Silero VAD v5 via `onnxruntime` when both `onnxruntime` and an ONNX model path are
    available; otherwise uses a deterministic pure-Python adaptive RMS energy + zero-crossing rate
    (ZCR) detector with zero mandatory external dependencies.
    """

    def __init__(
        self,
        sample_rate: int = 16000,
        threshold: float = 0.5,
        min_speech_ms: float = 64.0,
        silence_ms: float = 500.0,
        model_path: str | Path | None = None,
        energy_threshold: float = 0.02,
        zcr_range: tuple[float, float] = (0.01, 0.45),
        adaptive_noise: bool = True,
        backend: str = 'auto',
    ):
        if sample_rate <= 0:
            raise ValueError('sample_rate must be positive')
        self.sample_rate = int(sample_rate)
        self.threshold = float(threshold)
        self.min_speech_ms = max(0.0, float(min_speech_ms))
        self.silence_ms = max(0.0, float(silence_ms))
        self.model_path = Path(model_path) if model_path is not None else None
        self.energy_threshold = max(1e-6, float(energy_threshold))
        self.zcr_range = (float(zcr_range[0]), float(zcr_range[1]))
        self.adaptive_noise = bool(adaptive_noise)

        self._session = None
        self._np = None
        self._onnx_state = None
        self._onnx_context = None
        self.backend = 'fallback'
        if backend in ('auto', 'onnx') and self.model_path is not None:
            self._init_onnx(self.model_path)

        self._noise_floor = 0.0
        self._elapsed_ms = 0.0
        self._in_speech = False
        self._pending_speech_ms = 0.0
        self._pending_chunks: list[tuple[bytes, float, float, float]] = []
        self._silence_accum_ms = 0.0
        self._speech_accum_ms = 0.0
        self._speech_buffer: list[bytes] = []

    def _init_onnx(self, path: Path) -> None:
        if not path.is_file():
            return
        try:
            import numpy as np
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            session = ort.InferenceSession(str(path), sess_options=opts, providers=['CPUExecutionProvider'])
            self._session = session
            self._np = np
            self.backend = 'onnx'
            self._reset_onnx_state()
        except Exception:  # noqa: BLE001 - optional runtime/model must fall back cleanly
            self._session = None
            self._np = None
            self.backend = 'fallback'

    def _reset_onnx_state(self) -> None:
        if self._np is None:
            return
        ctx_size = 64 if self.sample_rate >= 16000 else 32
        self._onnx_state = self._np.zeros((2, 1, 128), dtype=self._np.float32)
        self._onnx_context = self._np.zeros((1, ctx_size), dtype=self._np.float32)

    def reset(self) -> None:
        """Reset turn-taking state, noise floor estimate, and ONNX recurrent state."""
        self._noise_floor = 0.0
        self._elapsed_ms = 0.0
        self._in_speech = False
        self._pending_speech_ms = 0.0
        self._pending_chunks.clear()
        self._silence_accum_ms = 0.0
        self._speech_accum_ms = 0.0
        self._speech_buffer.clear()
        if self.backend == 'onnx':
            self._reset_onnx_state()

    def _onnx_probability(self, floats: list[float]) -> float:
        np = self._np
        win = 512 if self.sample_rate >= 16000 else 256
        ctx_size = 64 if self.sample_rate >= 16000 else 32
        sr = np.array(self.sample_rate, dtype=np.int64)
        max_prob = 0.0
        for offset in range(0, len(floats), win):
            piece = floats[offset:offset + win]
            if len(piece) < win:
                piece = piece + [0.0] * (win - len(piece))
            frame = np.asarray(piece, dtype=np.float32).reshape(1, win)
            x = np.concatenate([self._onnx_context, frame], axis=1)
            out, state = self._session.run(
                None,
                {'input': x, 'state': self._onnx_state, 'sr': sr},
            )
            self._onnx_state = state
            self._onnx_context = x[:, -ctx_size:]
            prob = float(out.reshape(-1)[0])
            if prob > max_prob:
                max_prob = prob
        return max(0.0, min(1.0, max_prob))

    def _fallback_probability(self, floats: list[float]) -> float:
        n = len(floats)
        if n == 0:
            return 0.0
        rms = math.sqrt(sum(v * v for v in floats) / n)
        if rms <= 1e-9:
            if self.adaptive_noise:
                self._noise_floor *= 0.95
            return 0.0

        crossings = 0
        prev_pos = floats[0] >= 0.0
        for sample in floats[1:]:
            cur_pos = sample >= 0.0
            if cur_pos != prev_pos:
                crossings += 1
                prev_pos = cur_pos
        zcr = crossings / max(1, n - 1)

        eff_threshold = max(self.energy_threshold, self._noise_floor * 2.5) if self.adaptive_noise else self.energy_threshold
        ratio = rms / max(eff_threshold, 1e-6)
        prob = ratio / (ratio + 1.0)

        zcr_min, zcr_max = self.zcr_range
        if not (zcr_min <= zcr <= zcr_max):
            prob *= 0.2

        if self.adaptive_noise and prob < self.threshold:
            self._noise_floor = 0.95 * self._noise_floor + 0.05 * rms

        return max(0.0, min(1.0, prob))

    def speech_probability(self, pcm_chunk: bytes | bytearray | memoryview | Sequence[int | float]) -> float:
        """Return speech probability in [0.0, 1.0] for one mono 16-bit PCM chunk."""
        raw = _to_pcm_bytes(pcm_chunk)
        floats = _pcm_to_floats(raw)
        if not floats:
            return 0.0
        if self.backend == 'onnx' and self._session is not None:
            return self._onnx_probability(floats)
        return self._fallback_probability(floats)

    def is_speech(self, pcm_chunk: bytes | bytearray | memoryview | Sequence[int | float]) -> bool:
        """Return True if `pcm_chunk` exceeds the speech threshold."""
        return self.speech_probability(pcm_chunk) >= self.threshold

    def process_chunk(self, pcm_chunk: bytes | bytearray | memoryview | Sequence[int | float]) -> list[VadEvent]:
        """Process one PCM chunk and return any turn-taking events triggered."""
        raw = _to_pcm_bytes(pcm_chunk)
        if not raw:
            return []
        chunk_ms = (len(raw) / 2.0) * 1000.0 / self.sample_rate
        prob = self.speech_probability(raw)
        speech = prob >= self.threshold
        self._elapsed_ms += chunk_ms
        events: list[VadEvent] = []

        if not self._in_speech:
            if speech:
                self._pending_speech_ms += chunk_ms
                self._pending_chunks.append((raw, prob, chunk_ms, self._elapsed_ms))
                if self._pending_speech_ms >= self.min_speech_ms:
                    self._in_speech = True
                    self._silence_accum_ms = 0.0
                    start_ts = max(0.0, self._elapsed_ms - self._pending_speech_ms)
                    events.append(
                        VadEvent(
                            type='speech_start',
                            chunk=raw,
                            probability=prob,
                            timestamp_ms=start_ts,
                            duration_ms=self._pending_speech_ms,
                        )
                    )
                    for p_chunk, p_prob, p_ms, p_ts in self._pending_chunks:
                        self._speech_buffer.append(p_chunk)
                        self._speech_accum_ms += p_ms
                        events.append(
                            VadEvent(
                                type='speech_frame',
                                chunk=p_chunk,
                                probability=p_prob,
                                timestamp_ms=p_ts,
                                duration_ms=self._speech_accum_ms,
                            )
                        )
                    self._pending_chunks.clear()
                    self._pending_speech_ms = 0.0
            else:
                self._pending_chunks.clear()
                self._pending_speech_ms = 0.0
            return events

        if speech:
            self._silence_accum_ms = 0.0
            self._speech_accum_ms += chunk_ms
            self._speech_buffer.append(raw)
            events.append(
                VadEvent(
                    type='speech_frame',
                    chunk=raw,
                    probability=prob,
                    timestamp_ms=self._elapsed_ms,
                    duration_ms=self._speech_accum_ms,
                )
            )
            return events

        self._silence_accum_ms += chunk_ms
        if self._silence_accum_ms >= self.silence_ms:
            audio = b''.join(self._speech_buffer)
            duration = self._speech_accum_ms
            self._in_speech = False
            self._silence_accum_ms = 0.0
            self._speech_accum_ms = 0.0
            self._speech_buffer.clear()
            events.append(
                VadEvent(
                    type='speech_end',
                    chunk=raw,
                    probability=prob,
                    timestamp_ms=self._elapsed_ms,
                    duration_ms=duration,
                    speech_audio=audio,
                )
            )
        else:
            self._speech_buffer.append(raw)
            events.append(
                VadEvent(
                    type='speech_frame',
                    chunk=raw,
                    probability=prob,
                    timestamp_ms=self._elapsed_ms,
                    duration_ms=self._speech_accum_ms,
                )
            )
        return events

    def flush(self) -> list[VadEvent]:
        """Close an in-progress utterance at end-of-stream."""
        if not self._in_speech:
            self._pending_chunks.clear()
            self._pending_speech_ms = 0.0
            return []
        audio = b''.join(self._speech_buffer)
        duration = self._speech_accum_ms
        self._in_speech = False
        self._silence_accum_ms = 0.0
        self._speech_accum_ms = 0.0
        self._speech_buffer.clear()
        return [
            VadEvent(
                type='speech_end',
                chunk=b'',
                probability=0.0,
                timestamp_ms=self._elapsed_ms,
                duration_ms=duration,
                speech_audio=audio,
            )
        ]

    def process_stream(
        self,
        chunks: Iterable[bytes | bytearray | memoryview | Sequence[int | float]],
        flush: bool = False,
    ) -> Iterator[VadEvent]:
        """Yield `speech_start`, `speech_frame`, and `speech_end` events across a PCM stream."""
        for chunk in chunks:
            for event in self.process_chunk(chunk):
                yield event
        if flush:
            for event in self.flush():
                yield event
