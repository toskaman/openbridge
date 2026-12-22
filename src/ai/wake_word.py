# SPDX-License-Identifier: AGPL-3.0-only
"""Local wake-word detection with pluggable backends, second-opinion confirmation, and cooldown.

Supports `openwakeword`, `microwakeword` ONNX via `onnxruntime`, custom injectable scorers, and a
deterministic pure-Python energy + keyword fallback with zero mandatory external dependencies.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
import re
import time
from typing import Callable, Iterable, Iterator, Sequence

from src.ai.vad import SileroVad, _pcm_to_floats, _to_pcm_bytes


@dataclass(frozen=True)
class WakeWordDetection:
    """Confirmed wake-word detection event."""

    wake_word: str
    score: float
    backend: str
    timestamp: float
    confirmed: bool = True
    second_opinion_score: float | None = None
    audio_window: bytes = b''


class WakeWordDetector:
    """Pluggable wake-word detector with second-opinion verification and cooldown gating."""

    def __init__(
        self,
        wake_words: str | Sequence[str] = ('hey openbridge',),
        threshold: float = 0.5,
        cooldown_s: float = 2.0,
        sample_rate: int = 16000,
        backend: str = 'auto',
        model_path: str | Path | None = None,
        second_opinion: Callable[[bytes, WakeWordDetection], bool | float] | None = None,
        second_opinion_threshold: float = 0.5,
        confirm_frames: int = 1,
        scorer: Callable[[bytes], float | tuple[str, float] | dict[str, float]] | None = None,
        energy_threshold: float = 0.05,
        ring_buffer_ms: int = 1500,
        clock: Callable[[], float] = time.monotonic,
    ):
        words = (wake_words,) if isinstance(wake_words, str) else tuple(w for w in wake_words if w)
        if not words:
            raise ValueError('wake_words must contain at least one phrase')
        self.wake_words = words
        self.threshold = float(threshold)
        self.cooldown_s = max(0.0, float(cooldown_s))
        self.sample_rate = int(sample_rate)
        self.model_path = Path(model_path) if model_path is not None else None
        self._second_opinion = second_opinion
        self.second_opinion_threshold = float(second_opinion_threshold)
        self.confirm_frames = max(1, int(confirm_frames))
        self._scorer = scorer
        self._clock = clock

        self._ring: deque[bytes] = deque()
        self._ring_bytes = 0
        self._max_ring_bytes = max(2, int(self.sample_rate * 2 * max(0, ring_buffer_ms) / 1000.0))

        self._oww_model = None
        self._onnx_session = None
        self._np = None
        self._fallback_vad = SileroVad(
            sample_rate=self.sample_rate,
            threshold=self.threshold,
            energy_threshold=energy_threshold,
            adaptive_noise=False,
            backend='fallback',
        )
        self._patterns = [
            (word, re.compile(r'(?<!\w)' + re.escape(word) + r'(?!\w)', re.IGNORECASE))
            for word in self.wake_words
        ]

        self.backend = 'fallback'
        if scorer is not None:
            self.backend = 'custom'
        else:
            self._init_backend(backend)

        self._last_trigger_at: float | None = None
        self._consecutive_hits = 0
        self.detections_count = 0
        self.rejected_count = 0
        self.cooldown_suppressed_count = 0

    def _init_backend(self, requested: str) -> None:
        if requested in ('auto', 'openwakeword'):
            if self._try_init_openwakeword(explicit=(requested == 'openwakeword')):
                return
        if requested in ('auto', 'microwakeword') and self.model_path is not None:
            if self._try_init_microwakeword(self.model_path):
                return
        self.backend = 'fallback'

    def _try_init_openwakeword(self, explicit: bool) -> bool:
        if not explicit and self.model_path is None:
            return False
        try:
            import numpy as np
            from openwakeword.model import Model

            kwargs = {}
            if self.model_path is not None and self.model_path.exists():
                kwargs['wakeword_models'] = [str(self.model_path)]
            self._oww_model = Model(**kwargs)
            self._np = np
            self.backend = 'openwakeword'
            return True
        except Exception:  # noqa: BLE001 - optional dependency must fall back cleanly
            self._oww_model = None
            return False

    def _try_init_microwakeword(self, path: Path) -> bool:
        if not path.is_file():
            return False
        try:
            import numpy as np
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.inter_op_num_threads = 1
            opts.intra_op_num_threads = 1
            self._onnx_session = ort.InferenceSession(str(path), sess_options=opts, providers=['CPUExecutionProvider'])
            self._np = np
            self.backend = 'microwakeword'
            return True
        except Exception:  # noqa: BLE001 - optional dependency must fall back cleanly
            self._onnx_session = None
            return False

    def reset(self) -> None:
        """Reset buffers, hit counters, cooldown state, and backend state."""
        self._ring.clear()
        self._ring_bytes = 0
        self._last_trigger_at = None
        self._consecutive_hits = 0
        self._fallback_vad.reset()
        if self._oww_model is not None and hasattr(self._oww_model, 'reset'):
            self._oww_model.reset()

    def _push_ring(self, raw: bytes) -> None:
        if not raw:
            return
        self._ring.append(raw)
        self._ring_bytes += len(raw)
        while self._ring_bytes > self._max_ring_bytes and len(self._ring) > 1:
            dropped = self._ring.popleft()
            self._ring_bytes -= len(dropped)

    def _audio_window(self) -> bytes:
        return b''.join(self._ring)

    def _in_cooldown(self, now: float) -> bool:
        return self._last_trigger_at is not None and (now - self._last_trigger_at) < self.cooldown_s

    def _score_chunk(self, raw: bytes) -> tuple[str, float]:
        if self._scorer is not None:
            result = self._scorer(raw)
            if isinstance(result, dict):
                if not result:
                    return self.wake_words[0], 0.0
                best_word, best_score = max(result.items(), key=lambda item: float(item[1]))
                return str(best_word), float(best_score)
            if isinstance(result, tuple) and len(result) == 2:
                return str(result[0]), float(result[1])
            return self.wake_words[0], float(result)

        if self.backend == 'openwakeword' and self._oww_model is not None:
            samples = self._np.frombuffer(raw, dtype=self._np.int16)
            preds = self._oww_model.predict(samples) or {}
            if not preds:
                return self.wake_words[0], 0.0
            best_word, best_score = max(preds.items(), key=lambda item: float(item[1]))
            return str(best_word), float(best_score)

        if self.backend == 'microwakeword' and self._onnx_session is not None:
            floats = _pcm_to_floats(raw)
            inp_name = self._onnx_session.get_inputs()[0].name
            arr = self._np.asarray(floats, dtype=self._np.float32).reshape(1, -1)
            out = self._onnx_session.run(None, {inp_name: arr})[0]
            return self.wake_words[0], float(self._np.max(out))

        return self.wake_words[0], self._fallback_vad.speech_probability(raw)

    def _confirm_and_emit(
        self,
        wake_word: str,
        score: float,
        audio_window: bytes,
        now: float,
    ) -> WakeWordDetection | None:
        if self._in_cooldown(now):
            self.cooldown_suppressed_count += 1
            return None

        candidate = WakeWordDetection(
            wake_word=wake_word,
            score=score,
            backend=self.backend,
            timestamp=now,
            confirmed=False,
            second_opinion_score=None,
            audio_window=audio_window,
        )

        second_score: float | None = None
        if self._second_opinion is not None:
            verdict = self._second_opinion(audio_window, candidate)
            if isinstance(verdict, bool):
                ok = verdict
                second_score = 1.0 if verdict else 0.0
            else:
                second_score = float(verdict)
                ok = second_score >= self.second_opinion_threshold
            if not ok:
                self.rejected_count += 1
                self._consecutive_hits = 0
                return None

        self._last_trigger_at = now
        self._consecutive_hits = 0
        self.detections_count += 1
        return WakeWordDetection(
            wake_word=wake_word,
            score=score,
            backend=self.backend,
            timestamp=now,
            confirmed=True,
            second_opinion_score=second_score,
            audio_window=audio_window,
        )

    def process_chunk(self, pcm_chunk: bytes | bytearray | memoryview | Sequence[int | float]) -> WakeWordDetection | None:
        """Evaluate one mono 16-bit PCM chunk and return a confirmed detection or None."""
        raw = _to_pcm_bytes(pcm_chunk)
        if not raw:
            return None
        self._push_ring(raw)
        wake_word, score = self._score_chunk(raw)
        if score < self.threshold:
            self._consecutive_hits = 0
            return None
        self._consecutive_hits += 1
        if self._consecutive_hits < self.confirm_frames:
            return None
        return self._confirm_and_emit(wake_word, score, self._audio_window(), self._clock())

    def detect_text(self, text: str, audio: bytes = b'') -> WakeWordDetection | None:
        """Keyword-match a transcript (useful for fallback or STT-backed wake-word confirmation)."""
        if not isinstance(text, str) or not text.strip():
            return None
        for word, pattern in self._patterns:
            if pattern.search(text):
                window = audio if audio else self._audio_window()
                return self._confirm_and_emit(word, 1.0, window, self._clock())
        return None

    def process_stream(
        self,
        chunks: Iterable[bytes | bytearray | memoryview | Sequence[int | float]],
    ) -> Iterator[WakeWordDetection]:
        """Yield confirmed wake-word detections across a PCM stream."""
        for chunk in chunks:
            hit = self.process_chunk(chunk)
            if hit is not None:
                yield hit

    def status(self) -> dict:
        return {
            'backend': self.backend,
            'wake_words': list(self.wake_words),
            'threshold': self.threshold,
            'cooldown_s': self.cooldown_s,
            'confirm_frames': self.confirm_frames,
            'second_opinion': self._second_opinion is not None,
            'detections': self.detections_count,
            'rejected': self.rejected_count,
            'cooldown_suppressed': self.cooldown_suppressed_count,
        }
