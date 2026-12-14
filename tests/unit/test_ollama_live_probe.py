"""Live probe of a REAL local Ollama model on THIS machine -- not cloud, not a mock.

This test sends one short deterministic prompt to the Ollama server installed
locally (default http://127.0.0.1:11434, following the same env overrides as
src/ai/glimmer.py: OB_OLLAMA_ENDPOINT / OLLAMA_HOST / OB_OLLAMA_PORT) and
prints the measured wall-clock latency for the report. The <120 s bound is an
anti-hang guard only; it is not a performance claim.

Honest labelling: the model is a local model already installed on this host.
No model is ever downloaded here (no ``ollama pull``). On a machine without
the ``ollama`` binary -- typical CI -- or without any preferred model
installed, every test skips cleanly and quickly via a setUp guard (``self.skipTest``).

Call path: the repository helpers cannot serve this probe contract
(``src.ai.oracle._call_ollama`` fixes its own model/system prompt and swallows
errors into ``None``; ``src.cli._ollama_intent`` forces a JSON intent schema;
``src.forge.v4_metaclient.ollama_transport`` hides the HTTP status behind
TransportFailed), so this test calls ``/api/generate`` directly with stdlib
``urllib`` -- the same endpoint the Oracle uses -- and asserts HTTP 200 itself.
This file imports the standard library only.
"""

import json
import os
import shutil
import subprocess
import time
import unittest
import urllib.error
import urllib.request

_PREFERENCE = ("openbridge-intent", "llama3.2:3b-instruct-q4_K_M", "qwen3:8b")
_PROMPT = "Réponds uniquement : OK"
_HTTP_TIMEOUT_S = 120.0
_TAGS_TIMEOUT_S = 5.0
_LIST_TIMEOUT_S = 10.0
_MAX_WALL_S = 120.0


def _endpoint():
    """Mirror src.ai.glimmer.resolve_ollama_endpoint (stdlib copy, no repo import)."""
    explicit = (os.environ.get("OB_OLLAMA_ENDPOINT") or "").strip()
    if explicit:
        return explicit.rstrip("/")
    host = (os.environ.get("OLLAMA_HOST") or "").strip()
    if host:
        host = host.rstrip("/")
        if host.startswith(("http://", "https://")):
            return host
        if host.startswith(":"):
            return "http://127.0.0.1%s" % host
        if ":" in host:
            return "http://%s" % host
        return "http://%s:11434" % host
    port = (os.environ.get("OB_OLLAMA_PORT") or "").strip()
    if port.isdigit():
        return "http://127.0.0.1:%s" % port
    return "http://127.0.0.1:11434"


def _opener():
    # Bypass any env proxy for the loopback server, like the repo transports do.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _installed_via_list(binary):
    proc = subprocess.run(
        [binary, "list"], capture_output=True, text=True, timeout=_LIST_TIMEOUT_S
    )
    if proc.returncode != 0:
        return []
    names = []
    for line in proc.stdout.splitlines()[1:]:  # skip the NAME header
        parts = line.split()
        if parts:
            names.append(parts[0])
    return names


def _installed_via_tags(base):
    with _opener().open(base + "/api/tags", timeout=_TAGS_TIMEOUT_S) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [m["name"] for m in data.get("models", []) if m.get("name")]


def _detect_installed(binary, base):
    """Installed local model names via `ollama list`, falling back to /api/tags.

    Returns an empty list on any failure (server down, timeout, bad output);
    the caller then skips instead of failing. Detection never pulls a model.
    """
    if binary is None:
        return []
    try:
        names = _installed_via_list(binary)
    except (OSError, subprocess.TimeoutExpired):
        names = []
    if not names:
        try:
            names = _installed_via_tags(base)
        except Exception:  # server unreachable etc. -> honest skip upstream
            names = []
    return names


def _normalise(name):
    return name[: -len(":latest")] if name.endswith(":latest") else name


def _available_in_preference(installed):
    """Installed tag (exact name to call) for each preferred model present, in order."""
    available = []
    for pref in _PREFERENCE:
        match = next(
            (n for n in sorted(installed) if n == pref or _normalise(n) == _normalise(pref)),
            None,
        )
        if match:
            available.append(match)
    return available


_BINARY = shutil.which("ollama")
_BASE = _endpoint()
_AVAILABLE = _available_in_preference(_detect_installed(_BINARY, _BASE))
if _BINARY is None:
    _SKIP_REASON = "live local Ollama probe skipped: ollama binary not on PATH (typical in CI)"
elif not _AVAILABLE:
    _SKIP_REASON = (
        "live local Ollama probe skipped: none of the preferred models "
        "(%s) is installed locally; no pull attempted" % ", ".join(_PREFERENCE)
    )
else:
    _SKIP_REASON = "live local Ollama unavailable"


def _probe(model):
    """One timed POST /api/generate. Returns (http_status, response_text, elapsed_s)."""
    payload = {
        "model": model,
        "prompt": _PROMPT,
        "stream": False,
        "think": False,
        "options": {"temperature": 0, "num_predict": 64},
    }
    req = urllib.request.Request(
        _BASE + "/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with _opener().open(req, timeout=_HTTP_TIMEOUT_S) as resp:
            status = resp.status
            raw = resp.read()
    except urllib.error.HTTPError as exc:  # surface the status to the assertion below
        status = exc.code
        raw = exc.read()
    elapsed = time.perf_counter() - t0
    text = ""
    if status == 200:
        data = json.loads(raw.decode("utf-8"))
        text = data.get("response") or (data.get("message") or {}).get("content") or ""
    return status, text.strip(), elapsed


class TestOllamaLiveProbe(unittest.TestCase):
    """Real local-model probes: HTTP 200, non-empty reply, wall time < 120 s."""

    def setUp(self):
        if not (_BINARY and _AVAILABLE):
            self.skipTest(_SKIP_REASON)

    def _run_probe(self, model):
        status, text, elapsed = _probe(model)
        print(
            "[ollama-live-probe] LOCAL model=%s http=%s latency_s=%.3f response=%r"
            % (model, status, elapsed, text[:80]),
            flush=True,
        )
        self.assertEqual(status, 200)
        self.assertTrue(text, "empty response from local model %s" % model)
        self.assertLess(
            elapsed,
            _MAX_WALL_S,
            "anti-hang guard tripped (>120 s) for local model %s" % model,
        )

    def test_first_preferred_model(self):
        self._run_probe(_AVAILABLE[0])

    def test_second_preferred_model(self):
        if len(_AVAILABLE) < 2:
            self.skipTest("fewer than two preferred local models installed")
        self._run_probe(_AVAILABLE[1])


if __name__ == "__main__":
    unittest.main()
