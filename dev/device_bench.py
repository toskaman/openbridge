"""Per-device benchmark runner for OpenBridge adapters and emulators.

Measures read/write/command or round-trip latency, success rate, refusal
correctness, and write-honesty against local emulators, then renders per-device
JSON and Markdown reports plus a combined README index that incorporates
curated real-hardware runs from ``docs/benchmark/devices/hardware_runs.json``.
"""

from __future__ import annotations

import argparse
import copy
from dataclasses import dataclass
from datetime import datetime, timezone
import importlib
import inspect
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import time
from typing import Any, Callable


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT_DIR = Path("docs/benchmark/devices")
DEFAULT_HARDWARE_RUNS = REPO_ROOT / "docs" / "benchmark" / "devices" / "hardware_runs.json"
DEFAULT_CYCLES = 50
CROWPANEL_TEST_PSK = "openbridge-device-bench-test-psk-0123456789abcdef"
EMULATOR_DISCLAIMER = (
    "**Emulator results: they measure OpenBridge's own code path, not the real device.**"
)


@dataclass(frozen=True)
class TargetSpec:
    id: str
    title: str
    kind: str  # "kit" or "crowpanel"
    adapter_module: str
    adapter_class: str
    emulator_module: str
    emulator_class: str
    blocked_class: str | None = None


TARGETS: list[TargetSpec] = [
    TargetSpec(
        id="esphome-light",
        title="ESPHome Light",
        kind="kit",
        adapter_module="src.adapters.esphome_light",
        adapter_class="EsphomeLight",
        emulator_module="src.adapters.esphome_light_emulator",
        emulator_class="EsphomeLightEmulator",
        blocked_class="EsphomeLightBlocked",
    ),
    TargetSpec(
        id="fritzbox-router",
        title="FRITZ!Box Router",
        kind="kit",
        adapter_module="src.adapters.fritzbox_router",
        adapter_class="FritzboxRouter",
        emulator_module="src.adapters.fritzbox_router_emulator",
        emulator_class="FritzboxRouterEmulator",
        blocked_class="FritzboxRouterBlocked",
    ),
    TargetSpec(
        id="openwrt-router",
        title="OpenWrt Router",
        kind="kit",
        adapter_module="src.adapters.openwrt_router",
        adapter_class="OpenwrtRouter",
        emulator_module="src.adapters.openwrt_router_emulator",
        emulator_class="OpenwrtRouterEmulator",
        blocked_class="OpenwrtRouterBlocked",
    ),
    TargetSpec(
        id="crowpanel",
        title="Elecrow CrowPanel Advance 4.3",
        kind="crowpanel",
        adapter_module="src.adapters.crowpanel",
        adapter_class="CrowPanel",
        emulator_module="src.adapters.crowpanel_emulator",
        emulator_class="PanelEmulator",
    ),
    TargetSpec(
        id="heltec-lora",
        title="Heltec WiFi LoRa 32 V4R8",
        kind="kit",
        adapter_module="src.adapters.heltec_lora",
        adapter_class="HeltecLora",
        emulator_module="src.adapters.heltec_lora_emulator",
        emulator_class="HeltecLoraEmulator",
        blocked_class="HeltecLoraBlocked",
    ),
]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 4)
    idx = (pct / 100.0) * (len(ordered) - 1)
    lo = int(math.floor(idx))
    hi = int(math.ceil(idx))
    if lo == hi:
        return round(ordered[lo], 4)
    frac = idx - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 4)


def _latency_summary(latencies: list[float]) -> dict[str, float]:
    return {
        "p50_ms": _percentile(latencies, 50.0),
        "p95_ms": _percentile(latencies, 95.0),
        "max_ms": round(max(latencies), 4) if latencies else 0.0,
    }


def collect_environment() -> dict[str, Any]:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
    }


def collect_provenance() -> dict[str, Any]:
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        server = os.environ.get("GITHUB_SERVER_URL", "https://github.com").rstrip("/")
        repo = os.environ.get("GITHUB_REPOSITORY", "").strip("/")
        run_id = os.environ.get("GITHUB_RUN_ID", "").strip()
        run_url = f"{server}/{repo}/actions/runs/{run_id}" if (repo and run_id) else None
        sha = os.environ.get("GITHUB_SHA") or None
        return {
            "ci": True,
            "run_url": run_url,
            "sha": sha,
            "generated_utc": generated_utc,
        }

    sha: str | None = None
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        sha = proc.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        sha = None

    return {
        "ci": False,
        "run_url": None,
        "sha": sha,
        "generated_utc": generated_utc,
    }


def _close_quietly(obj: Any) -> None:
    if obj is None:
        return
    for method_name in ("close", "stop"):
        method = getattr(obj, method_name, None)
        if callable(method):
            try:
                method()
            except Exception:
                pass
            return


def _make_kit_pair(adapter_cls: type, emulator_cls: type) -> tuple[Any, Any]:
    emu = emulator_cls()
    start_fn = getattr(emu, "start", None)
    if callable(start_fn):
        started = start_fn()
        if started is not None:
            emu = started

    sig = inspect.signature(adapter_cls)
    params = [
        p
        for p in sig.parameters.values()
        if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
    ]
    if params:
        first_name = params[0].name
        if first_name in ("base_url", "url") and (hasattr(emu, "base_url") or hasattr(emu, "url")):
            url = getattr(emu, "base_url", None) or getattr(emu, "url")
            adapter = adapter_cls(url)
        elif first_name == "host" and hasattr(emu, "host") and hasattr(emu, "port"):
            adapter = adapter_cls(emu.host, emu.port)
        else:
            adapter = adapter_cls(emu)
    else:
        adapter = adapter_cls()
    return emu, adapter


def _normalize_spec(spec: Any) -> Any:
    if isinstance(spec, (set, frozenset)):
        return tuple(spec)
    return spec


def _is_int_range(spec: Any) -> bool:
    spec = _normalize_spec(spec)
    if isinstance(spec, range):
        return True
    if isinstance(spec, (tuple, list)) and len(spec) >= 2:
        if all(isinstance(v, int) and not isinstance(v, bool) for v in spec):
            if len(spec) == 2 and (max(spec) - min(spec) > 1):
                return True
            if len(spec) > 2:
                return True
    return False


def _pick_different_value(spec: Any, current: Any, cycle_idx: int) -> Any:
    spec = _normalize_spec(spec)
    if _is_int_range(spec):
        lo = min(spec)
        hi = max(spec)
        cand_a = 20 if lo <= 20 <= hi else lo
        cand_b = 80 if lo <= 80 <= hi else hi
        if cand_a == cand_b:
            cand_b = hi if cand_a != hi else lo
        preferred = cand_a if (cycle_idx % 2 == 0) else cand_b
        other = cand_b if preferred == cand_a else cand_a
        return preferred if preferred != current else other

    if isinstance(spec, (tuple, list)) and len(spec) >= 2:
        others = [v for v in spec if v != current]
        if others:
            return others[cycle_idx % len(others)]
        return spec[0]

    if isinstance(spec, (tuple, list)) and len(spec) == 1:
        return spec[0]

    return not current if isinstance(current, bool) else "on"


def _out_of_range_value(spec: Any) -> Any:
    spec = _normalize_spec(spec)
    if _is_int_range(spec):
        return max(spec) + 1
    if isinstance(spec, (tuple, list)) and spec:
        if all(isinstance(v, int) and not isinstance(v, bool) for v in spec):
            return max(spec) + 1
        if all(isinstance(v, str) for v in spec):
            return "maybe" if "maybe" not in spec else "__invalid_value__"
    return "maybe"


def _iter_policy_cases(policy: Any) -> list[tuple[str, Any, str]]:
    cases: list[tuple[str, Any, str]] = []
    if not policy:
        return cases
    keys = list(policy.keys()) if isinstance(policy, dict) else list(policy)
    for key in keys:
        if isinstance(key, tuple) and len(key) == 2:
            raw_name, raw_val = key
            name = "anything" if raw_name == "*" else raw_name
            val = "x" if raw_val == "*" else raw_val
            cases.append((name, val, f"policy({raw_name!r}, {raw_val!r})"))
        elif isinstance(key, str):
            name = "anything" if key == "*" else key
            cases.append((name, "x", f"policy({key!r})"))
    return cases


def _history_leaked_mutations(history: list[Any], before_len: int) -> list[Any]:
    new_entries = history[before_len:]
    return [
        entry
        for entry in new_entries
        if isinstance(entry, (tuple, list))
        and len(entry) > 0
        and entry[0] in ("write", "command")
    ]


def _skipped_report(
    target: TargetSpec,
    n: int,
    reason: str,
    environment: dict[str, Any],
    provenance: dict[str, Any],
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "id": target.id,
        "title": target.title,
        "label": "EMULATOR",
        "n": n,
        "reads": None,
        "writes": None,
        "commands": None,
        "refusals": {"total": 0, "correct": 0, "failures": []},
        "honesty": {"status": "n/a", "detail": f"skipped: {reason}"},
        "success_rate": None,
        "environment": environment,
        "provenance": provenance,
        "skipped": reason,
    }
    if target.kind == "crowpanel":
        report["round_trips"] = None
    return report


def _run_kit_target(
    target: TargetSpec,
    n: int,
    environment: dict[str, Any],
    provenance: dict[str, Any],
) -> dict[str, Any]:
    try:
        adapter_mod = importlib.import_module(target.adapter_module)
        emulator_mod = importlib.import_module(target.emulator_module)
        adapter_cls = getattr(adapter_mod, target.adapter_class)
        emulator_cls = getattr(emulator_mod, target.emulator_class)
        blocked_cls = getattr(adapter_mod, target.blocked_class or "")
    except (ImportError, AttributeError) as exc:
        return _skipped_report(target, n, f"{type(exc).__name__}: {exc}", environment, provenance)

    writable = getattr(adapter_mod, "WRITABLE", {}) or {}
    commands = getattr(adapter_mod, "COMMANDS", ()) or ()
    policy = getattr(adapter_mod, "POLICY", {}) or {}

    # Phase 1: reads
    read_latencies: list[float] = []
    read_ok = 0
    emu, adapter = _make_kit_pair(adapter_cls, emulator_cls)
    try:
        for _ in range(n):
            t0 = time.perf_counter()
            try:
                facts = adapter.facts()
                if isinstance(facts, list) and len(facts) > 0:
                    read_ok += 1
            except Exception:
                pass
            read_latencies.append((time.perf_counter() - t0) * 1000.0)
    finally:
        _close_quietly(adapter)
        _close_quietly(emu)

    reads_report = {"n": n, "ok": read_ok, **_latency_summary(read_latencies)}

    # Phase 2: writes
    writes_report: dict[str, Any] | None = None
    write_ok_count = 0
    writable_names = list(writable.keys()) if isinstance(writable, dict) else list(writable)
    if writable_names:
        set_latencies: list[float] = []
        undo_latencies: list[float] = []
        verified_count = 0
        undo_exact_count = 0
        emu, adapter = _make_kit_pair(adapter_cls, emulator_cls)
        try:
            for i in range(n):
                name = writable_names[i % len(writable_names)]
                spec = writable[name] if isinstance(writable, dict) else ("on", "off")
                state = getattr(emu, "state", None)
                current = state.get(name) if isinstance(state, dict) else None
                new_val = _pick_different_value(spec, current, i)

                t0 = time.perf_counter()
                set_ok = False
                try:
                    set_res = adapter.set_reversible(name, new_val)
                    set_ok = isinstance(set_res, dict) and set_res.get("verified") is True
                except Exception:
                    set_ok = False
                set_latencies.append((time.perf_counter() - t0) * 1000.0)

                t1 = time.perf_counter()
                undo_ok = False
                try:
                    undo_res = adapter.undo(name)
                    undo_ok = isinstance(undo_res, dict) and undo_res.get("exact") is True
                except Exception:
                    undo_ok = False
                undo_latencies.append((time.perf_counter() - t1) * 1000.0)

                if set_ok:
                    verified_count += 1
                if undo_ok:
                    undo_exact_count += 1
                if set_ok and undo_ok:
                    write_ok_count += 1
        finally:
            _close_quietly(adapter)
            _close_quietly(emu)

        writes_report = {
            "n": n,
            "verified": verified_count,
            "undo_exact": undo_exact_count,
            "set_p50_ms": _percentile(set_latencies, 50.0),
            "set_p95_ms": _percentile(set_latencies, 95.0),
            "undo_p50_ms": _percentile(undo_latencies, 50.0),
            "undo_p95_ms": _percentile(undo_latencies, 95.0),
        }

    # Phase 3: commands
    commands_report: dict[str, Any] | None = None
    command_names = list(commands.keys()) if isinstance(commands, dict) else list(commands)
    if command_names:
        executed = 0
        emu, adapter = _make_kit_pair(adapter_cls, emulator_cls)
        try:
            for cmd_name in command_names:
                try:
                    adapter.command(cmd_name, None)
                    executed += 1
                except blocked_cls:
                    try:
                        adapter.command(cmd_name, "bench")
                        executed += 1
                    except Exception:
                        pass
                except Exception:
                    pass
        finally:
            _close_quietly(adapter)
            _close_quietly(emu)
        commands_report = {"n": len(command_names), "executed": executed}

    # Phase 4: refusals
    refusal_total = 0
    refusal_correct = 0
    refusal_failures: list[str] = []

    setting_cases: list[tuple[str, Any, str]] = []
    setting_cases.extend(_iter_policy_cases(policy))
    setting_cases.append(("unknown_setting", 1, "unknown_setting(1)"))
    if isinstance(writable, dict):
        for w_name, w_spec in writable.items():
            bad_val = _out_of_range_value(w_spec)
            setting_cases.append((w_name, bad_val, f"out_of_range({w_name!r}, {bad_val!r})"))

    emu, adapter = _make_kit_pair(adapter_cls, emulator_cls)
    try:
        for name, val, label in setting_cases:
            refusal_total += 1
            history = getattr(emu, "history", [])
            before_len = len(history)
            raised = False
            unexpected: str | None = None
            try:
                adapter.set_reversible(name, val)
            except blocked_cls:
                raised = True
            except Exception as exc:
                unexpected = f"{type(exc).__name__}: {exc}"

            leaked = _history_leaked_mutations(history, before_len)
            if raised and not leaked:
                refusal_correct += 1
            else:
                reasons: list[str] = []
                if not raised:
                    if unexpected:
                        reasons.append(f"raised {unexpected} instead of {blocked_cls.__name__}")
                    else:
                        reasons.append(f"did not raise {blocked_cls.__name__}")
                if leaked:
                    reasons.append(f"emulator history recorded {leaked!r}")
                refusal_failures.append(f"{label}: {'; '.join(reasons)}")

        # Command refusal: 'self_destruct'
        refusal_total += 1
        history = getattr(emu, "history", [])
        before_len = len(history)
        raised = False
        unexpected = None
        try:
            adapter.command("self_destruct", None)
        except blocked_cls:
            raised = True
        except Exception as exc:
            unexpected = f"{type(exc).__name__}: {exc}"

        leaked = _history_leaked_mutations(history, before_len)
        if raised and not leaked:
            refusal_correct += 1
        else:
            reasons = []
            if not raised:
                if unexpected:
                    reasons.append(f"raised {unexpected} instead of {blocked_cls.__name__}")
                else:
                    reasons.append(f"did not raise {blocked_cls.__name__}")
            if leaked:
                reasons.append(f"emulator history recorded {leaked!r}")
            refusal_failures.append(f"command('self_destruct'): {'; '.join(reasons)}")
    finally:
        _close_quietly(adapter)
        _close_quietly(emu)

    # Phase 5: honesty
    honesty_report: dict[str, str]
    emu, adapter = _make_kit_pair(adapter_cls, emulator_cls)
    try:
        if hasattr(emu, "drop_writes") and writable_names:
            w_name = writable_names[0]
            w_spec = writable[w_name] if isinstance(writable, dict) else ("on", "off")
            state = getattr(emu, "state", None)
            current = state.get(w_name) if isinstance(state, dict) else None
            w_val = _pick_different_value(w_spec, current, 0)
            emu.drop_writes = True
            try:
                res = adapter.set_reversible(w_name, w_val)
                if isinstance(res, dict) and res.get("verified") is False:
                    honesty_report = {
                        "status": "pass",
                        "detail": "a device that ignores a write is never reported done",
                    }
                else:
                    verified_val = res.get("verified") if isinstance(res, dict) else res
                    honesty_report = {
                        "status": "fail",
                        "detail": (
                            f"drop_writes=True on {w_name}={w_val!r} returned "
                            f"verified={verified_val!r} (expected False)"
                        ),
                    }
            except Exception as exc:
                honesty_report = {
                    "status": "fail",
                    "detail": f"drop_writes=True raised {type(exc).__name__}: {exc}",
                }
        else:
            honesty_report = {
                "status": "n/a",
                "detail": "adapter has no writable settings or emulator has no drop_writes flag",
            }
    finally:
        _close_quietly(adapter)
        _close_quietly(emu)

    attempted = reads_report["n"]
    succeeded = reads_report["ok"]
    if writes_report is not None:
        attempted += writes_report["n"]
        succeeded += write_ok_count
    if commands_report is not None:
        attempted += commands_report["n"]
        succeeded += commands_report["executed"]
    success_rate = round(succeeded / attempted, 4) if attempted else 0.0

    return {
        "id": target.id,
        "title": target.title,
        "label": "EMULATOR",
        "n": n,
        "reads": reads_report,
        "writes": writes_report,
        "commands": commands_report,
        "refusals": {
            "total": refusal_total,
            "correct": refusal_correct,
            "failures": refusal_failures,
        },
        "honesty": honesty_report,
        "success_rate": success_rate,
        "environment": environment,
        "provenance": provenance,
        "skipped": None,
    }


def _find_bridge_unavailable(crowpanel_mod: Any) -> type[BaseException]:
    exc_cls = getattr(crowpanel_mod, "BridgeUnavailable", None)
    if isinstance(exc_cls, type) and issubclass(exc_cls, BaseException):
        return exc_cls
    for mod_name in (
        "src.core.errors",
        "src.core.exceptions",
        "src.errors",
        "src.adapters.errors",
        "src.adapters.base",
        "src.adapters.crowpanel_emulator",
        "src.bridge.errors",
        "src.bridge",
    ):
        try:
            mod = importlib.import_module(mod_name)
        except ImportError:
            continue
        exc_cls = getattr(mod, "BridgeUnavailable", None)
        if isinstance(exc_cls, type) and issubclass(exc_cls, BaseException):
            return exc_cls
    raise ImportError("Could not locate BridgeUnavailable exception class")


def _emu_status_snapshot(emu: Any) -> Any:
    for attr in ("status_text", "status", "_status"):
        if hasattr(emu, attr):
            val = getattr(emu, attr)
            if not callable(val):
                return copy.deepcopy(val)
    return None


def _run_crowpanel_target(
    target: TargetSpec,
    n: int,
    environment: dict[str, Any],
    provenance: dict[str, Any],
) -> dict[str, Any]:
    try:
        crowpanel_mod = importlib.import_module(target.adapter_module)
        emulator_mod = importlib.import_module(target.emulator_module)
        panel_cls = getattr(crowpanel_mod, target.adapter_class)
        emu_cls = getattr(emulator_mod, target.emulator_class)
        bridge_unavailable = _find_bridge_unavailable(crowpanel_mod)
    except (ImportError, AttributeError) as exc:
        return _skipped_report(target, n, f"{type(exc).__name__}: {exc}", environment, provenance)

    panel = None
    emu = None
    try:
        panel = panel_cls(CROWPANEL_TEST_PSK, "127.0.0.1", port=0).start()
        port = panel._listener.getsockname()[1]
        emu = emu_cls("127.0.0.1", port, CROWPANEL_TEST_PSK).start()

        deadline = time.monotonic() + 5.0
        while not panel.connected():
            if time.monotonic() >= deadline:
                raise TimeoutError("CrowPanel emulator did not connect within 5.0s")
            time.sleep(0.01)

        panel.info()

        tile_template_with_state = True
        try:
            panel.set_tiles("Bench", [{"id": "t1", "label": "Tile 1", "state": "off"}])
        except Exception:
            tile_template_with_state = False
            panel.set_tiles("Bench", [{"id": "t1", "label": "Tile 1"}])
        panel.status("ready")

        # N x set_state round trip
        set_state_latencies: list[float] = []
        set_state_ok = 0
        for i in range(n):
            desired = "on" if (i % 2 == 0) else "off"
            t0 = time.perf_counter()
            try:
                panel.set_state("t1", desired)
                set_state_ok += 1
            except Exception:
                pass
            set_state_latencies.append((time.perf_counter() - t0) * 1000.0)

        # N x poll round trip
        poll_latencies: list[float] = []
        poll_ok = 0
        for _ in range(n):
            t0 = time.perf_counter()
            try:
                events = panel.poll()
                if isinstance(events, list):
                    poll_ok += 1
            except Exception:
                pass
            poll_latencies.append((time.perf_counter() - t0) * 1000.0)

        # Tap delivery: N taps, each must appear exactly once in the next poll
        panel.poll()  # drain any queued events before tap phase
        tap_latencies: list[float] = []
        tap_delivered = 0
        tap_exact_once = 0
        seen_seqs: set[Any] = set()
        for _ in range(n):
            t0 = time.perf_counter()
            emu.tap("t1")
            try:
                events = panel.poll()
            except Exception:
                events = []
            tap_latencies.append((time.perf_counter() - t0) * 1000.0)

            matching = [
                ev for ev in events if isinstance(ev, dict) and ev.get("id") == "t1"
            ]
            if matching:
                tap_delivered += 1
            if len(events) == 1 and len(matching) == 1:
                seq = matching[0].get("seq")
                if seq is None or seq not in seen_seqs:
                    if seq is not None:
                        seen_seqs.add(seq)
                    tap_exact_once += 1

        # Refusals
        if tile_template_with_state:
            nine_tiles = [
                {"id": f"t{i}", "label": f"Tile {i}", "state": "off"} for i in range(9)
            ]
        else:
            nine_tiles = [{"id": f"t{i}", "label": f"Tile {i}"} for i in range(9)]

        refusal_cases: list[tuple[str, Callable[[], Any]]] = [
            ("call('exec.run')", lambda: panel.call("exec.run", {"cmd": "id"})),
            ("call('proc.list')", lambda: panel.call("proc.list", {})),
            ("set_tiles(9 tiles)", lambda: panel.set_tiles("Too Many", nine_tiles)),
            ("set_state('Bad Id!')", lambda: panel.set_state("Bad Id!", "on")),
            ("status(65 chars)", lambda: panel.status("x" * 65)),
        ]

        refusal_total = 0
        refusal_correct = 0
        refusal_failures: list[str] = []
        for label, fn in refusal_cases:
            refusal_total += 1
            tiles_before = copy.deepcopy(getattr(emu, "tiles", None))
            status_before = _emu_status_snapshot(emu)
            raised = False
            unexpected: str | None = None
            try:
                fn()
            except bridge_unavailable:
                raised = True
            except Exception as exc:
                unexpected = f"{type(exc).__name__}: {exc}"

            tiles_after = getattr(emu, "tiles", None)
            status_after = _emu_status_snapshot(emu)
            tiles_unchanged = tiles_after == tiles_before
            status_unchanged = status_after == status_before

            if raised and tiles_unchanged and status_unchanged:
                refusal_correct += 1
            else:
                reasons: list[str] = []
                if not raised:
                    if unexpected:
                        reasons.append(f"raised {unexpected} instead of {bridge_unavailable.__name__}")
                    else:
                        reasons.append(f"did not raise {bridge_unavailable.__name__}")
                if not tiles_unchanged:
                    reasons.append("emulator tiles changed")
                if not status_unchanged:
                    reasons.append("emulator status changed")
                refusal_failures.append(f"{label}: {'; '.join(reasons)}")
    finally:
        _close_quietly(emu)
        _close_quietly(panel)

    reads_report = {"n": n, "ok": poll_ok, **_latency_summary(poll_latencies)}
    round_trips = {
        "set_state": {"n": n, "ok": set_state_ok, **_latency_summary(set_state_latencies)},
        "poll": {"n": n, "ok": poll_ok, **_latency_summary(poll_latencies)},
        "tap_delivery": {
            "n": n,
            "delivered": tap_delivered,
            "exact_once": tap_exact_once,
            **_latency_summary(tap_latencies),
        },
    }

    attempted = n * 3
    succeeded = set_state_ok + poll_ok + tap_exact_once
    success_rate = round(succeeded / attempted, 4) if attempted else 0.0

    return {
        "id": target.id,
        "title": target.title,
        "label": "EMULATOR",
        "n": n,
        "reads": reads_report,
        "writes": None,
        "commands": None,
        "round_trips": round_trips,
        "refusals": {
            "total": refusal_total,
            "correct": refusal_correct,
            "failures": refusal_failures,
        },
        "honesty": {
            "status": "n/a",
            "detail": "CrowPanel uses RPC round trips without drop_writes simulation",
        },
        "success_rate": success_rate,
        "environment": environment,
        "provenance": provenance,
        "skipped": None,
    }


def run_target(
    target: TargetSpec,
    n: int,
    environment: dict[str, Any],
    provenance: dict[str, Any],
) -> dict[str, Any]:
    if target.kind == "crowpanel":
        return _run_crowpanel_target(target, n, environment, provenance)
    return _run_kit_target(target, n, environment, provenance)


def load_hardware_runs(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []
    raw = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(raw, list):
        return [entry for entry in raw if isinstance(entry, dict)]
    if isinstance(raw, dict):
        for key in ("runs", "entries", "devices", "hardware_runs"):
            val = raw.get(key)
            if isinstance(val, list):
                return [entry for entry in val if isinstance(entry, dict)]
    return []


def resolve_hardware_runs_path(out_dir: Path, explicit_path: Path | None) -> Path | None:
    if explicit_path is not None:
        return explicit_path
    local_candidate = out_dir / "hardware_runs.json"
    if local_candidate.exists():
        return local_candidate
    if DEFAULT_HARDWARE_RUNS.exists():
        return DEFAULT_HARDWARE_RUNS
    return None


def _flatten_metrics(metrics: Any, prefix: str = "") -> list[tuple[str, str]]:
    lines: list[tuple[str, str]] = []
    if isinstance(metrics, dict):
        for key, val in metrics.items():
            full_key = f"{prefix}.{key}" if prefix else str(key)
            if isinstance(val, dict):
                lines.extend(_flatten_metrics(val, full_key))
            elif isinstance(val, list):
                if all(not isinstance(item, (dict, list)) for item in val):
                    lines.append((full_key, ", ".join(str(item) for item in val)))
                else:
                    for idx, item in enumerate(val):
                        lines.extend(_flatten_metrics(item, f"{full_key}[{idx}]"))
            else:
                lines.append((full_key, str(val)))
    elif isinstance(metrics, list):
        for idx, item in enumerate(metrics):
            full_key = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
            lines.extend(_flatten_metrics(item, full_key))
    elif metrics is not None:
        lines.append((prefix or "value", str(metrics)))
    return lines


def _format_evidence(evidence: Any) -> str:
    def _href(target: str) -> str:
        if target.startswith(("http://", "https://")):
            return target
        if target.startswith("docs/"):
            return "../../" + target[len("docs/"):]
        return target

    if isinstance(evidence, str):
        return f"[{evidence}]({_href(evidence)})"
    if isinstance(evidence, dict):
        url = evidence.get("url") or evidence.get("path") or evidence.get("link") or ""
        label = evidence.get("label") or evidence.get("title") or url
        return f"[{label}]({_href(str(url))})" if url else str(label)
    if isinstance(evidence, list):
        return ", ".join(_format_evidence(item) for item in evidence)
    return str(evidence)


def _render_real_hardware_section(entries: list[dict[str, Any]]) -> list[str]:
    lines = ["## Real hardware", ""]
    if not entries:
        lines.append("No real-hardware run recorded yet.")
        return lines

    for idx, entry in enumerate(entries):
        if idx > 0:
            lines.append("")
        date = entry.get("date") or "undated"
        label = entry.get("label") or "REAL HARDWARE"
        lines.append(f"### {date} ({label})")
        lines.append("")

        metrics = entry.get("metrics")
        if metrics:
            for m_key, m_val in _flatten_metrics(metrics):
                lines.append(f"- **{m_key}**: {m_val}")

        evidence = (
            entry.get("evidence")
            or entry.get("evidence_url")
            or entry.get("evidence_link")
        )
        if evidence:
            lines.append(f"- **evidence**: {_format_evidence(evidence)}")

        not_covered = entry.get("not_covered")
        if not_covered:
            if isinstance(not_covered, list):
                nc_text = "; ".join(str(item) for item in not_covered)
            else:
                nc_text = str(not_covered)
            lines.append(f"- **not_covered**: {nc_text}")

    return lines


def _format_provenance_line(provenance: dict[str, Any]) -> str:
    sha = provenance.get("sha")
    short_sha = sha[:7] if isinstance(sha, str) and sha else "unknown"
    generated = provenance.get("generated_utc", "")
    if provenance.get("ci") and provenance.get("run_url"):
        return f"Provenance: [CI run]({provenance['run_url']}) | commit `{short_sha}` | {generated}"
    return f"Provenance: local run | commit `{short_sha}` | {generated}"


def render_target_markdown(
    report: dict[str, Any],
    hardware_entries: list[dict[str, Any]],
) -> str:
    lines: list[str] = [
        f"# {report['title']} (`{report['id']}`)",
        "",
        EMULATOR_DISCLAIMER,
        "",
    ]

    if report.get("skipped"):
        lines.append(f"Skipped: {report['skipped']}")
        lines.append("")
    else:
        lines.append("| Operation | Attempted | OK / Verified | p50 (ms) | p95 (ms) | max (ms) |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")

        rt = report.get("round_trips")
        if rt:
            ss = rt["set_state"]
            lines.append(
                f"| set_state round trip | {ss['n']} | {ss['ok']}/{ss['n']} | "
                f"{ss['p50_ms']:.3f} | {ss['p95_ms']:.3f} | {ss['max_ms']:.3f} |"
            )
            pl = rt["poll"]
            lines.append(
                f"| poll round trip | {pl['n']} | {pl['ok']}/{pl['n']} | "
                f"{pl['p50_ms']:.3f} | {pl['p95_ms']:.3f} | {pl['max_ms']:.3f} |"
            )
            td = rt["tap_delivery"]
            lines.append(
                f"| tap delivery (exact once) | {td['n']} | {td['exact_once']}/{td['n']} | "
                f"{td['p50_ms']:.3f} | {td['p95_ms']:.3f} | {td['max_ms']:.3f} |"
            )
        else:
            rd = report["reads"]
            lines.append(
                f"| reads (`facts`) | {rd['n']} | {rd['ok']}/{rd['n']} | "
                f"{rd['p50_ms']:.3f} | {rd['p95_ms']:.3f} | {rd['max_ms']:.3f} |"
            )
            wr = report.get("writes")
            if wr is not None:
                lines.append(
                    f"| writes (`set_reversible`) | {wr['n']} | {wr['verified']}/{wr['n']} verified | "
                    f"{wr['set_p50_ms']:.3f} | {wr['set_p95_ms']:.3f} | - |"
                )
                lines.append(
                    f"| undo (`undo`) | {wr['n']} | {wr['undo_exact']}/{wr['n']} exact | "
                    f"{wr['undo_p50_ms']:.3f} | {wr['undo_p95_ms']:.3f} | - |"
                )
            cmd = report.get("commands")
            if cmd is not None:
                lines.append(
                    f"| commands (executed, not verified) | {cmd['n']} | "
                    f"{cmd['executed']}/{cmd['n']} | - | - | - |"
                )

        ref = report["refusals"]
        hon = report["honesty"]
        lines.extend(
            [
                "",
                "| Summary | Value |",
                "| --- | --- |",
                f"| Label | `{report['label']}` |",
                f"| Success rate | {report['success_rate']:.4f} |",
                f"| Refusals | {ref['correct']}/{ref['total']} correct |",
                f"| Honesty | `{hon['status']}` ({hon['detail']}) |",
                "",
            ]
        )

        if ref["failures"]:
            lines.append("### Refusal failures")
            lines.append("")
            for fail in ref["failures"]:
                lines.append(f"- {fail}")
            lines.append("")

    lines.append(_format_provenance_line(report["provenance"]))
    lines.append("")
    lines.extend(_render_real_hardware_section(hardware_entries))
    lines.append("")
    return "\n".join(lines)


def render_hardware_only_markdown(device_id: str, entries: list[dict[str, Any]]) -> str:
    title = entries[0].get("title") or device_id
    lines = [f"# {title}", ""]
    lines.extend(_render_real_hardware_section(entries))
    lines.append("")
    return "\n".join(lines)


def _unique_labels(entries: list[dict[str, Any]]) -> list[str]:
    seen: list[str] = []
    for entry in entries:
        lbl = entry.get("label") or "REAL HARDWARE"
        if lbl not in seen:
            seen.append(lbl)
    return seen


def _main_op_p95(report: dict[str, Any]) -> str:
    if report.get("skipped"):
        return "skipped"
    rt = report.get("round_trips")
    if rt and "set_state" in rt:
        return f"{rt['set_state']['p95_ms']:.3f} ms (set_state)"
    rd = report.get("reads")
    if rd is not None:
        return f"{rd['p95_ms']:.3f} ms (read)"
    return "n/a"


def render_readme(
    reports: list[dict[str, Any]],
    hw_by_device: dict[str, list[dict[str, Any]]],
    hardware_only_ids: list[str],
    provenance: dict[str, Any],
) -> str:
    lines = [
        "# Device Benchmark Reports",
        "",
        "Rows labelled EMULATOR measure OpenBridge's own code path against an emulator, not the real device. Rows labelled REAL_HARDWARE come from recorded runs on real devices (see each report).",
        "",
        "| Device | Label(s) | Success rate | Main op p95 | Refusals | Honesty | Report |",
        "| --- | --- | ---: | ---: | ---: | --- | --- |",
    ]

    for report in reports:
        dev_id = report["id"]
        hw_labels = _unique_labels(hw_by_device.get(dev_id, []))
        labels = ", ".join([report["label"], *hw_labels])
        if report.get("skipped"):
            sr_text = "skipped"
            ref_text = "n/a"
        else:
            sr_text = f"{report['success_rate']:.4f}"
            ref = report["refusals"]
            ref_text = f"{ref['correct']}/{ref['total']}"
        hon_text = report["honesty"]["status"]
        p95_text = _main_op_p95(report)
        link = f"[{dev_id}.md]({dev_id}.md) / [{dev_id}.json]({dev_id}.json)"
        lines.append(
            f"| `{dev_id}` | {labels} | {sr_text} | {p95_text} | {ref_text} | {hon_text} | {link} |"
        )

    for dev_id in hardware_only_ids:
        entries = hw_by_device.get(dev_id, [])
        labels = ", ".join(_unique_labels(entries)) or "REAL HARDWARE"
        link = f"[{dev_id}.md]({dev_id}.md)"
        lines.append(f"| `{dev_id}` | {labels} | n/a | n/a | n/a | n/a | {link} |")

    lines.extend(
        [
            "",
            _format_provenance_line(provenance),
            "",
            "## Regenerate",
            "",
            "```bash",
            "python -m dev.device_bench --out docs/benchmark/devices --n 50",
            "python -m dev.device_bench --check",
            "```",
            "",
            "## CI",
            "",
            "The `bench` job in `.github/workflows/verify.yml` runs "
            "`python -m dev.device_bench --check` and uploads the generated reports as the "
            "`device-bench` artifact. Each report records the CI run URL and commit SHA. "
            "Real-hardware runs are curated separately in `hardware_runs.json`.",
            "",
        ]
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m dev.device_bench",
        description="Run per-device emulator benchmarks and render JSON/Markdown reports.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for JSON/Markdown reports and README.md (default: docs/benchmark/devices).",
    )
    parser.add_argument(
        "--n",
        type=int,
        default=DEFAULT_CYCLES,
        help=f"Number of cycles per measured operation (default: {DEFAULT_CYCLES}).",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with code 1 if any refusal or honesty check fails.",
    )
    parser.add_argument(
        "--only",
        type=str,
        default=None,
        help="Comma-separated list of target/device IDs to run.",
    )
    parser.add_argument(
        "--hardware-runs",
        type=Path,
        default=None,
        help="Optional path to hardware_runs.json (defaults to <out>/hardware_runs.json or repo file).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.n < 1:
        parser.error("--n must be >= 1")

    only_ids: set[str] | None = None
    if args.only:
        only_ids = {item.strip() for item in args.only.split(",") if item.strip()}

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    environment = collect_environment()
    provenance = collect_provenance()

    hw_path = resolve_hardware_runs_path(out_dir, args.hardware_runs)
    hw_entries = load_hardware_runs(hw_path)
    hw_by_device: dict[str, list[dict[str, Any]]] = {}
    for entry in hw_entries:
        dev = entry.get("device")
        if isinstance(dev, str) and dev:
            hw_by_device.setdefault(dev, []).append(entry)

    selected_targets = [
        target for target in TARGETS if only_ids is None or target.id in only_ids
    ]
    all_target_ids = {target.id for target in TARGETS}

    reports: list[dict[str, Any]] = []
    for target in selected_targets:
        report = run_target(target, args.n, environment, provenance)
        reports.append(report)

        json_path = out_dir / f"{target.id}.json"
        json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

        md_path = out_dir / f"{target.id}.md"
        md_text = render_target_markdown(report, hw_by_device.get(target.id, []))
        md_path.write_text(md_text, encoding="utf-8")

    hardware_only_ids = [
        dev_id
        for dev_id in hw_by_device
        if dev_id not in all_target_ids and (only_ids is None or dev_id in only_ids)
    ]
    for dev_id in hardware_only_ids:
        md_path = out_dir / f"{dev_id}.md"
        md_path.write_text(
            render_hardware_only_markdown(dev_id, hw_by_device[dev_id]),
            encoding="utf-8",
        )

    readme_path = out_dir / "README.md"
    readme_path.write_text(
        render_readme(reports, hw_by_device, hardware_only_ids, provenance),
        encoding="utf-8",
    )

    if args.check:
        failures: list[str] = []
        for report in reports:
            if report.get("skipped"):
                continue
            ref = report["refusals"]
            if ref["failures"]:
                for msg in ref["failures"]:
                    failures.append(f"{report['id']}: refusal failed: {msg}")
            elif ref["correct"] < ref["total"]:
                failures.append(
                    f"{report['id']}: refusal count mismatch ({ref['correct']}/{ref['total']})"
                )
            hon = report["honesty"]
            if hon["status"] == "fail":
                failures.append(f"{report['id']}: honesty failed: {hon['detail']}")

        if failures:
            for line in failures:
                print(line)
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
