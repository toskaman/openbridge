#!/usr/bin/env python3
"""SSK DK204 dual-bay integrity, sustained thermal stress, Event Log & CLI runner."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import multiprocessing as mp
import queue
import struct
import subprocess
import sys
import time
from ctypes import wintypes
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from dev.ssk_bench_pro import (
    CDI_TXT, CREATE_ALWAYS, FILE_SHARE_RW, FLAG_UNBUFFERED, GENERIC_READ, GENERIC_WRITE,
    INVALID_HANDLE, MEM_RELEASE, OPEN_EXISTING, SECTOR, _alloc_aligned, bench_dir_for,
    bench_file_for, build_integrity_chunk, build_xorshift64_pool, calc_stats,
    check_free_space, cleanup_bench_dir, collect_forensics, compute_smart_delta,
    decode_usb_v2_flags, k32, norm_drive, parse_cdi_text,
    parse_storage_device_id_descriptor, run_dual_bay_matrix, run_single_bay_matrix,
    sample_cdi_smart, validate_safe_path, verify_integrity_chunk,
)


def _unbuffered_integrity_pass(path: Path | str, bay_tag: bytes, mib: int, pool: bytes, bay_seed: int) -> dict[str, Any]:
    safe_path = validate_safe_path(str(path))
    Path(safe_path).parent.mkdir(parents=True, exist_ok=True)
    chunk_sz, blks_per_chunk = 1 << 20, (1 << 20) // SECTOR
    lib = k32()
    ptr = _alloc_aligned(chunk_sz)
    addr = ptr.value if isinstance(ptr, ctypes.c_void_p) else int(ptr)
    h = None
    try:
        exp_h, act_h, done = hashlib.sha256(), hashlib.sha256(), wintypes.DWORD(0)
        t0 = time.perf_counter()
        h = lib.CreateFileW(safe_path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_RW, None, CREATE_ALWAYS, FLAG_UNBUFFERED, None)
        if h in (None, 0, INVALID_HANDLE):
            raise OSError(ctypes.get_last_error(), f"CreateFileW write failed: {safe_path}")
        for c in range(mib):
            chunk = build_integrity_chunk(bay_tag, c * blks_per_chunk, blks_per_chunk, pool, bay_seed)
            exp_h.update(chunk)
            ctypes.memmove(addr, bytes(chunk), chunk_sz)
            if not lib.WriteFile(h, addr, chunk_sz, ctypes.byref(done), None) or done.value != chunk_sz:
                raise OSError(ctypes.get_last_error(), f"WriteFile failed on {safe_path}")
        if not lib.FlushFileBuffers(h):
            raise OSError(ctypes.get_last_error(), f"FlushFileBuffers failed on {safe_path}")
        lib.CloseHandle(h)
        h = None
        write_s = max(time.perf_counter() - t0, 1e-6)

        mismatches, t1 = 0, time.perf_counter()
        h = lib.CreateFileW(safe_path, GENERIC_READ, FILE_SHARE_RW, None, OPEN_EXISTING, FLAG_UNBUFFERED, None)
        if h in (None, 0, INVALID_HANDLE):
            raise OSError(ctypes.get_last_error(), f"CreateFileW read failed: {safe_path}")
        for c in range(mib):
            if not lib.ReadFile(h, addr, chunk_sz, ctypes.byref(done), None) or done.value != chunk_sz:
                raise OSError(ctypes.get_last_error(), f"ReadFile failed on {safe_path}")
            read_buf = ctypes.string_at(addr, chunk_sz)
            act_h.update(read_buf)
            mismatches += verify_integrity_chunk(read_buf, bay_tag, c * blks_per_chunk)
        lib.CloseHandle(h)
        h = None
        verify_s = max(time.perf_counter() - t1, 1e-6)

        exp_hex, act_hex = exp_h.hexdigest(), act_h.hexdigest()
        return {
            "bytes_verified": mib * chunk_sz, "mismatches": mismatches, "sha256_match": exp_hex == act_hex,
            "expected_sha256": exp_hex, "actual_sha256": act_hex,
            "write_mib_s": round(mib / write_s, 2), "verify_mib_s": round(mib / verify_s, 2),
        }
    finally:
        if h not in (None, 0, INVALID_HANDLE):
            lib.CloseHandle(h)
        if addr:
            lib.VirtualFree(addr, 0, MEM_RELEASE)


def _dual_integrity_worker(drive: str, bay_idx: int, integrity_mib: int, barrier: Any, out_q: Any) -> None:
    try:
        letter = norm_drive(drive)[0]
        check_free_space(drive, integrity_mib * (1 << 20))
        bay_tag = f"BAY{bay_idx}_{letter}!!".encode("ascii")[:8].ljust(8, b"_")
        bay_seed = 0x517CC1B727220A95 ^ ((bay_idx + 1) * 0x9E3779B97F4A7C15)
        pool = build_xorshift64_pool(bay_seed, 1 << 20)
        path = bench_file_for(drive, f"integrity_{letter}.bin")
        barrier.wait(timeout=60)
        res = _unbuffered_integrity_pass(path, bay_tag, integrity_mib, pool, bay_seed)
        out_q.put((drive, res, None))
    except Exception as exc:
        out_q.put((drive, None, str(exc)))
    finally:
        cleanup_bench_dir(drive)


def verify_dual_integrity(drives: list[str], integrity_mib: int = 512) -> dict[str, Any]:
    barrier, out_q = mp.Barrier(2), mp.Queue()
    procs = [mp.Process(target=_dual_integrity_worker, args=(drives[i], i, integrity_mib, barrier, out_q)) for i in range(2)]
    results: dict[str, Any] = {}
    try:
        for p in procs:
            p.start()
        for _ in range(2):
            drv, data, err = out_q.get()
            if err:
                for p in procs:
                    p.terminate()
                raise RuntimeError(f"Dual integrity worker failed on {drv}: {err}")
            results[drv] = data
        for p in procs:
            p.join()
        return {drives[0]: results[drives[0]], drives[1]: results[drives[1]]}
    finally:
        for p in procs:
            if p.is_alive():
                p.terminate()
            p.join(timeout=5)
        for d in drives:
            cleanup_bench_dir(d)


def query_event_log_errors(start_utc_iso: str, end_utc_iso: str) -> dict[str, Any]:
    D = chr(36)
    s_iso, e_iso = start_utc_iso.replace("'", ""), end_utc_iso.replace("'", "")
    ps = "\n".join([
        f"{D}ErrorActionPreference = 'Stop'",
        f"{D}ci = [Globalization.CultureInfo]::InvariantCulture",
        f"{D}s = [DateTimeOffset]::Parse('{s_iso}', {D}ci).UtcDateTime",
        f"{D}e = [DateTimeOffset]::Parse('{e_iso}', {D}ci).UtcDateTime",
        f"{D}ev = @()",
        "try {",
        f"  {D}ev = @(Get-WinEvent -FilterHashtable @{{LogName='System';StartTime={D}s;EndTime={D}e;Level=@(1,2,3);ProviderName=@('disk','Ntfs','Microsoft-Windows-Ntfs','UASPStor','stornvme')}} -ErrorAction Stop)",
        "} catch {",
        f"  if ({D}_.FullyQualifiedErrorId -notmatch 'NoMatchingEventsFound') {{ throw }}",
        f"  {D}ev = @()",
        "}",
        f"{D}rows = @({D}ev | ForEach-Object {{ [pscustomobject]@{{time={D}_.TimeCreated.ToUniversalTime().ToString('o');id={D}_.Id;level={D}_.Level;provider={D}_.ProviderName;message=if ({D}_.Message) {{ ({D}_.Message -replace '\\s+',' ').Trim() }} else {{ '' }}}} }})",
        f"ConvertTo-Json -InputObject @({D}rows) -Depth 3 -Compress",
    ])
    try:
        cp = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True, timeout=30)
        if cp.returncode != 0:
            return {"ok": False, "total_count": 0, "error_count": 0, "warning_count": 0, "events": [], "error": (cp.stderr or cp.stdout).strip()[:300]}
        raw = json.loads(cp.stdout.strip()) if cp.stdout.strip() else []
        events = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
        for ev in events:
            ev["message"] = str(ev.get("message", ""))[:240]
        return {
            "ok": True, "total_count": len(events),
            "error_count": sum(1 for e in events if e.get("level") in (1, 2)),
            "warning_count": sum(1 for e in events if e.get("level") == 3),
            "events": events,
        }
    except Exception as exc:
        return {"ok": False, "total_count": 0, "error_count": 0, "warning_count": 0, "events": [], "error": str(exc)}


def _extract_temps(snap: dict[str, Any], drive: str) -> tuple[Any, Any]:
    src = snap.get("drives") or snap.get("by_drive") or snap
    nd = norm_drive(drive)
    info = src.get(drive) or src.get(nd) or src.get(nd[0]) or src.get(f"{nd[0]}:") or {}
    t1 = info.get("temperature_c") if info.get("temperature_c") is not None else info.get("temp_c")
    s2 = next((info[k] for k in ("temp_sensor2_c", "temperature_sensor2_c", "temperature_sensor_2_c", "sensor2_c", "s2_c") if info.get(k) is not None), None)
    return t1, s2


def _compute_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    try:
        res = compute_smart_delta(before, after)
        if isinstance(res, dict) and (not before or any(k in res for k in before)):
            return res
    except Exception:
        pass
    return {k: compute_smart_delta(before[k], after[k]) for k in before if k in after and isinstance(before[k], dict) and isinstance(after[k], dict)}


def _stress_worker(drive: str, bay_idx: int, chunk_mib: int, stop_monotonic: float, barrier: Any, out_q: Any) -> None:
    try:
        letter = norm_drive(drive)[0]
        check_free_space(drive, chunk_mib * (1 << 20))
        bay_tag = f"STR{bay_idx}_{letter}!!".encode("ascii")[:8].ljust(8, b"_")
        bay_seed = 0x517CC1B727220A95 ^ ((bay_idx + 11) * 0x9E3779B97F4A7C15)
        pool = build_xorshift64_pool(bay_seed, 1 << 20)
        path = bench_file_for(drive, f"stress_{letter}.bin")
        barrier.wait(timeout=60)
        t0, pass_idx = time.monotonic(), 0
        while time.monotonic() < stop_monotonic:
            pass_idx += 1
            res = _unbuffered_integrity_pass(path, bay_tag, chunk_mib, pool, bay_seed ^ pass_idx)
            out_q.put({
                "bay": bay_idx, "elapsed_s": round(time.monotonic() - t0, 2), "pass_idx": pass_idx,
                "write_mib_s": res["write_mib_s"], "verify_mib_s": res["verify_mib_s"],
                "mismatches": res["mismatches"], "sha256_match": res["sha256_match"], "bytes_verified": res["bytes_verified"],
            })
    except Exception as exc:
        out_q.put({"bay": bay_idx, "error": str(exc)})
    finally:
        cleanup_bench_dir(drive)


def run_sustained_stress(drives: list[str], stress_s: int = 300, cooldown_s: int = 60, interval_s: int = 15, chunk_mib: int = 256) -> dict[str, Any]:
    t_start = time.monotonic()
    stop_monotonic, end_total = t_start + stress_s, t_start + stress_s + cooldown_s
    barrier, out_q = mp.Barrier(2), mp.Queue()
    procs = [mp.Process(target=_stress_worker, args=(drives[i], i, chunk_mib, stop_monotonic, barrier, out_q)) for i in range(2)]
    passes: dict[int, list[dict[str, Any]]] = {0: [], 1: []}
    latest: dict[int, tuple[float | None, float | None]] = {0: (None, None), 1: (None, None)}
    timeseries: list[dict[str, Any]] = []
    errors: list[str] = []

    def _drain() -> None:
        while True:
            try:
                msg = out_q.get_nowait()
            except queue.Empty:
                break
            if "error" in msg:
                errors.append(f"bay{msg['bay']}: {msg['error']}")
            else:
                passes[msg["bay"]].append(msg)
                latest[msg["bay"]] = (msg["write_mib_s"], msg["verify_mib_s"])
                if msg["mismatches"] or not msg["sha256_match"]:
                    errors.append(f"bay{msg['bay']} pass {msg['pass_idx']}: mismatch={msg['mismatches']}")

    try:
        for p in procs:
            p.start()
        next_sample = t_start
        while True:
            _drain()
            now = time.monotonic()
            if now >= next_sample:
                phase = "stress" if now < stop_monotonic else "cooldown"
                try:
                    snap = sample_cdi_smart(drives)
                except Exception:
                    snap = {}
                b0_t, _ = _extract_temps(snap, drives[0])
                b1_t, b1_s2 = _extract_temps(snap, drives[1])
                b0w, b0v = (0.0, 0.0) if (phase == "cooldown" and not procs[0].is_alive()) else latest[0]
                b1w, b1v = (0.0, 0.0) if (phase == "cooldown" and not procs[1].is_alive()) else latest[1]
                timeseries.append({
                    "elapsed_s": round(now - t_start, 1), "phase": phase,
                    "bay0_write_mib_s": b0w, "bay0_verify_mib_s": b0v,
                    "bay1_write_mib_s": b1w, "bay1_verify_mib_s": b1v,
                    "agg_write_mib_s": round((b0w or 0.0) + (b1w or 0.0), 2) if (b0w is not None or b1w is not None) else None,
                    "agg_verify_mib_s": round((b0v or 0.0) + (b1v or 0.0), 2) if (b0v is not None or b1v is not None) else None,
                    "bay0_temp_c": b0_t, "bay1_temp_c": b1_t, "bay1_s2_c": b1_s2, "errors": len(errors),
                })
                next_sample = max(next_sample + interval_s, time.monotonic())
            if now >= end_total:
                break
            time.sleep(min(0.5, max(0.05, next_sample - time.monotonic())))
        for p in procs:
            p.join(timeout=15)
        _drain()
        summary_per_bay = {
            drives[i]: {
                "passes": len(passes[i]),
                "bytes_verified": sum(x["bytes_verified"] for x in passes[i]),
                "total_mismatches": sum(x["mismatches"] for x in passes[i]),
                "all_sha256_match": all(x["sha256_match"] for x in passes[i]),
                "write_mib_s": calc_stats([x["write_mib_s"] for x in passes[i]]) if passes[i] else {},
                "verify_mib_s": calc_stats([x["verify_mib_s"] for x in passes[i]]) if passes[i] else {},
            }
            for i in range(2)
        }
        return {"stress_s": stress_s, "cooldown_s": cooldown_s, "interval_s": interval_s, "chunk_mib": chunk_mib, "summary_per_bay": summary_per_bay, "timeseries": timeseries, "errors": errors}
    finally:
        for p in procs:
            if p.is_alive():
                p.terminate()
            p.join(timeout=5)
        for d in drives:
            cleanup_bench_dir(d)


def selftest() -> dict[str, Any]:
    naa, t10 = bytes.fromhex("60014050112233445566778899aabbcc"), b"SSK     DK204-BAY0      "
    e1 = struct.pack("<IIHHI", 1, 3, len(naa), 16 + len(naa), 0) + naa
    e2 = struct.pack("<IIHHI", 2, 1, len(t10), 16 + len(t10), 0) + t10
    vpd = parse_storage_device_id_descriptor(struct.pack("<3I", 12, 12 + len(e1) + len(e2), 2) + e1 + e2)
    assert vpd, "VPD 0x83 parse failed"
    uflags = decode_usb_v2_flags(0xB)
    assert uflags and (any(uflags.values()) if isinstance(uflags, dict) else len(uflags) >= 2)
    st = calc_stats([1.0, 2.0, 3.0, 4.0, 5.0])
    assert st["min_ms"] == 1.0 and st["max_ms"] == 5.0 and st["p50_ms"] == 3.0 and st["p99_ms"] == 5.0

    def _cdi_sample(temp: int, writes_gb: int, w_hex: str) -> str:
        return (
            "----------------------------------------------------------------------------\n"
            " (01) Samsung SSD 980 PRO 1TB\n"
            "----------------------------------------------------------------------------\n"
            "           Model : Samsung SSD 980 PRO 1TB\n        Firmware : 5B2QGXA7\n"
            "   Serial Number : S5GXNX0R123456A\n       Disk Size : 1000,2 GB\n"
            "       Interface : UASP (NVM Express)\n  Power On Hours : 120 heures\n"
            f"  Power On Count : 45 fois\n      Host Reads : 1000 GB\n     Host Writes : {writes_gb} GB\n"
            f"     Temperature : {temp} C ({int(temp * 9 / 5 + 32)} F)\n   Health Status : Correct (100 %)\n"
            "    Drive Letter : G:\n\n-- S.M.A.R.T. --------------------------------------------------------------\n"
            "ID RawValues(6) Attribute Name\n"
            f"02 000000000137 Température composite\n07 {w_hex} Unités de données écrites\n"
            "0E 000000000000 Nombre d'erreurs d'intégrité des médias et des données\n"
        )

    c1, c2 = parse_cdi_text(_cdi_sample(38, 2000, "0000000007D0")), parse_cdi_text(_cdi_sample(44, 2010, "0000000007DA"))
    assert c1 and c2, "French CDI parse failed"
    delta = _compute_delta(c1, c2) if isinstance(c1, dict) else compute_smart_delta(c1[0], c2[0])
    assert delta is not None
    pool, tag = build_xorshift64_pool(0xCAFEBABE, 65536), b"BAY0_T!!"
    chunk = build_integrity_chunk(tag, 0, 4, pool, 0xCAFEBABE)
    assert verify_integrity_chunk(bytes(chunk), tag, 0) == 0
    bad = bytearray(chunk)
    bad[SECTOR + 2] ^= 0xFF
    mm = verify_integrity_chunk(bytes(bad), tag, 0)
    assert mm >= 1, "verify_integrity_chunk failed to detect tag/header corruption"
    bad_payload = bytearray(chunk)
    bad_payload[SECTOR + 64] ^= 0xFF
    assert hashlib.sha256(bytes(bad_payload)).hexdigest() != hashlib.sha256(bytes(chunk)).hexdigest()
    refused = False
    try:
        validate_safe_path(r"C:\Windows\System32\evil.bin")
    except Exception:
        refused = True
    assert refused, "validate_safe_path must refuse outside path"
    out = {"selftest": "pass", "vpd_ok": True, "usb_flags": uflags, "stats": st, "cdi_ok": True, "mismatches_detected": mm, "safe_path_refused": refused}
    print(json.dumps(out, indent=2, default=str))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SSK DK204 Pro Windows Benchmark & Integrity Runner")
    ap.add_argument("--drives", default="G,F")
    ap.add_argument("--seq-mib", type=int, default=512)
    ap.add_argument("--rand-mib", type=int, default=256)
    ap.add_argument("--rand-q1-ops", type=int, default=2000)
    ap.add_argument("--rand-q32-ops", type=int, default=4000)
    ap.add_argument("--mixed-ops", type=int, default=3000)
    ap.add_argument("--integrity-mib", type=int, default=512)
    ap.add_argument("--stress-s", type=int, default=300)
    ap.add_argument("--cooldown-s", type=int, default=60)
    ap.add_argument("--sample-interval-s", type=int, default=15)
    ap.add_argument("--out", default="artifacts/bench/ssk_dk204_windows_pro.json")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--forensics-only", action="store_true")
    ap.add_argument("--skip-matrix", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    drives = [norm_drive(x.strip()) for x in args.drives.split(",") if x.strip()]
    if not args.forensics_only and len(drives) != 2:
        raise ValueError("Dual-bay benchmark requires exactly 2 drives (e.g. --drives G,F)")
    cfg = {"seq_mib": args.seq_mib, "rand_mib": args.rand_mib, "rand_q1_ops": args.rand_q1_ops, "rand_q32_ops": args.rand_q32_ops, "mixed_ops": args.mixed_ops}
    started_utc = datetime.now(timezone.utc).isoformat()
    report: dict[str, Any] = {"meta": {"started_utc": started_utc, "drives": drives, "cfg": cfg, "integrity_mib": args.integrity_mib, "stress_s": args.stress_s, "cooldown_s": args.cooldown_s, "sample_interval_s": args.sample_interval_s}}
    try:
        report["forensics"] = collect_forensics(drives)
        smart_before = sample_cdi_smart(drives)
        report["smart_before"] = smart_before
        if not args.forensics_only:
            if not args.skip_matrix:
                report["single_bay"] = {d: run_single_bay_matrix(d, cfg) for d in drives}
                report["dual_bay"] = run_dual_bay_matrix(drives, cfg)
            if args.integrity_mib > 0:
                report["dual_integrity"] = verify_dual_integrity(drives, args.integrity_mib)
            if args.stress_s > 0:
                report["sustained_stress"] = run_sustained_stress(drives, args.stress_s, args.cooldown_s, args.sample_interval_s)
        smart_after = sample_cdi_smart(drives)
        report["smart_after"] = smart_after
        report["smart_delta"] = _compute_delta(smart_before, smart_after)
        finished_utc = datetime.now(timezone.utc).isoformat()
        report["meta"]["finished_utc"] = finished_utc
        report["event_log"] = query_event_log_errors(started_utc, finished_utc)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"Saved benchmark report to {out_path}")
        return 0
    finally:
        for d in drives:
            cleanup_bench_dir(d)
        try:
            Path(CDI_TXT).unlink(missing_ok=True)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())


def query_event_log_errors(start_utc_iso: str, end_utc_iso: str) -> dict[str, Any]:
    D = chr(36)
    s_iso, e_iso = start_utc_iso.replace("'", ""), end_utc_iso.replace("'", "")
    ps = "\n".join([
        f"{D}ErrorActionPreference = 'Stop'",
        f"{D}ci = [Globalization.CultureInfo]::InvariantCulture",
        f"{D}s = [DateTimeOffset]::Parse('{s_iso}', {D}ci).UtcDateTime",
        f"{D}e = [DateTimeOffset]::Parse('{e_iso}', {D}ci).UtcDateTime",
        f"{D}ev = @()",
        "try {",
        f"  {D}ev = @(Get-WinEvent -FilterHashtable @{{LogName='System';StartTime={D}s;EndTime={D}e;Level=@(1,2,3);ProviderName=@('disk','Ntfs','Microsoft-Windows-Ntfs','UASPStor','stornvme')}} -ErrorAction Stop)",
        "} catch {",
        f"  if ({D}_.FullyQualifiedErrorId -notmatch 'NoMatchingEventsFound') {{ throw }}",
        f"  {D}ev = @()",
        "}",
        f"{D}rows = @({D}ev | ForEach-Object {{ [pscustomobject]@{{time={D}_.TimeCreated.ToUniversalTime().ToString('o');id={D}_.Id;level={D}_.Level;provider={D}_.ProviderName;message=if ({D}_.Message) {{ ({D}_.Message -replace '\\s+',' ').Trim() }} else {{ '' }}}} }})",
        f"ConvertTo-Json -InputObject @({D}rows) -Depth 3 -Compress",
    ])
    try:
        cp = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True, text=True, timeout=30)
        if cp.returncode != 0:
            return {"ok": False, "total_count": 0, "error_count": 0, "warning_count": 0, "events": [], "error": (cp.stderr or cp.stdout).strip()[:300]}
        raw = json.loads(cp.stdout.strip()) if cp.stdout.strip() else []
        events = raw if isinstance(raw, list) else ([raw] if isinstance(raw, dict) else [])
        for ev in events:
            ev["message"] = str(ev.get("message", ""))[:240]
        return {
            "ok": True, "total_count": len(events),
            "error_count": sum(1 for e in events if e.get("level") in (1, 2)),
            "warning_count": sum(1 for e in events if e.get("level") == 3),
            "events": events,
        }
    except Exception as exc:
        return {"ok": False, "total_count": 0, "error_count": 0, "warning_count": 0, "events": [], "error": str(exc)}


def _extract_temps(snap: dict[str, Any], drive: str) -> tuple[Any, Any]:
    src = snap.get("drives") or snap.get("by_drive") or snap
    nd = norm_drive(drive)
    info = src.get(drive) or src.get(nd) or src.get(nd[0]) or src.get(f"{nd[0]}:") or {}
    t1 = info.get("temperature_c") if info.get("temperature_c") is not None else info.get("temp_c")
    s2 = next((info[k] for k in ("temp_sensor2_c", "temperature_sensor2_c", "temperature_sensor_2_c", "sensor2_c", "s2_c") if info.get(k) is not None), None)
    return t1, s2


def _compute_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    try:
        res = compute_smart_delta(before, after)
        if isinstance(res, dict) and (not before or any(k in res for k in before)):
            return res
    except Exception:
        pass
    return {k: compute_smart_delta(before[k], after[k]) for k in before if k in after and isinstance(before[k], dict) and isinstance(after[k], dict)}


def _stress_worker(drive: str, bay_idx: int, chunk_mib: int, stop_monotonic: float, barrier: Any, out_q: Any) -> None:
    try:
        letter = norm_drive(drive)[0]
        check_free_space(drive, chunk_mib * (1 << 20))
        bay_tag = f"STR{bay_idx}_{letter}!!".encode("ascii")[:8].ljust(8, b"_")
        bay_seed = 0x517CC1B727220A95 ^ ((bay_idx + 11) * 0x9E3779B97F4A7C15)
        pool = build_xorshift64_pool(bay_seed, 1 << 20)
        path = bench_file_for(drive, f"stress_{letter}.bin")
        barrier.wait(timeout=60)
        t0, pass_idx = time.monotonic(), 0
        while time.monotonic() < stop_monotonic:
            pass_idx += 1
            res = _unbuffered_integrity_pass(path, bay_tag, chunk_mib, pool, bay_seed ^ pass_idx)
            out_q.put({
                "bay": bay_idx, "elapsed_s": round(time.monotonic() - t0, 2), "pass_idx": pass_idx,
                "write_mib_s": res["write_mib_s"], "verify_mib_s": res["verify_mib_s"],
                "mismatches": res["mismatches"], "sha256_match": res["sha256_match"], "bytes_verified": res["bytes_verified"],
            })
    except Exception as exc:
        out_q.put({"bay": bay_idx, "error": str(exc)})
    finally:
        cleanup_bench_dir(drive)


def run_sustained_stress(drives: list[str], stress_s: int = 300, cooldown_s: int = 60, interval_s: int = 15, chunk_mib: int = 256) -> dict[str, Any]:
    t_start = time.monotonic()
    stop_monotonic, end_total = t_start + stress_s, t_start + stress_s + cooldown_s
    barrier, out_q = mp.Barrier(2), mp.Queue()
    procs = [mp.Process(target=_stress_worker, args=(drives[i], i, chunk_mib, stop_monotonic, barrier, out_q)) for i in range(2)]
    passes: dict[int, list[dict[str, Any]]] = {0: [], 1: []}
    latest: dict[int, tuple[float | None, float | None]] = {0: (None, None), 1: (None, None)}
    timeseries: list[dict[str, Any]] = []
    errors: list[str] = []

    def _drain() -> None:
        while True:
            try:
                msg = out_q.get_nowait()
            except queue.Empty:
                break
            if "error" in msg:
                errors.append(f"bay{msg['bay']}: {msg['error']}")
            else:
                passes[msg["bay"]].append(msg)
                latest[msg["bay"]] = (msg["write_mib_s"], msg["verify_mib_s"])
                if msg["mismatches"] or not msg["sha256_match"]:
                    errors.append(f"bay{msg['bay']} pass {msg['pass_idx']}: mismatch={msg['mismatches']}")

    try:
        for p in procs:
            p.start()
        next_sample = t_start
        while True:
            _drain()
            now = time.monotonic()
            if now >= next_sample:
                phase = "stress" if now < stop_monotonic else "cooldown"
                try:
                    snap = sample_cdi_smart(drives)
                except Exception:
                    snap = {}
                b0_t, _ = _extract_temps(snap, drives[0])
                b1_t, b1_s2 = _extract_temps(snap, drives[1])
                b0w, b0v = (0.0, 0.0) if (phase == "cooldown" and not procs[0].is_alive()) else latest[0]
                b1w, b1v = (0.0, 0.0) if (phase == "cooldown" and not procs[1].is_alive()) else latest[1]
                timeseries.append({
                    "elapsed_s": round(now - t_start, 1), "phase": phase,
                    "bay0_write_mib_s": b0w, "bay0_verify_mib_s": b0v,
                    "bay1_write_mib_s": b1w, "bay1_verify_mib_s": b1v,
                    "agg_write_mib_s": round((b0w or 0.0) + (b1w or 0.0), 2) if (b0w is not None or b1w is not None) else None,
                    "agg_verify_mib_s": round((b0v or 0.0) + (b1v or 0.0), 2) if (b0v is not None or b1v is not None) else None,
                    "bay0_temp_c": b0_t, "bay1_temp_c": b1_t, "bay1_s2_c": b1_s2, "errors": len(errors),
                })
                next_sample = max(next_sample + interval_s, time.monotonic())
            if now >= end_total:
                break
            time.sleep(min(0.5, max(0.05, next_sample - time.monotonic())))
        for p in procs:
            p.join(timeout=15)
        _drain()
        summary_per_bay = {
            drives[i]: {
                "passes": len(passes[i]),
                "bytes_verified": sum(x["bytes_verified"] for x in passes[i]),
                "total_mismatches": sum(x["mismatches"] for x in passes[i]),
                "all_sha256_match": all(x["sha256_match"] for x in passes[i]),
                "write_mib_s": calc_stats([x["write_mib_s"] for x in passes[i]]) if passes[i] else {},
                "verify_mib_s": calc_stats([x["verify_mib_s"] for x in passes[i]]) if passes[i] else {},
            }
            for i in range(2)
        }
        return {"stress_s": stress_s, "cooldown_s": cooldown_s, "interval_s": interval_s, "chunk_mib": chunk_mib, "summary_per_bay": summary_per_bay, "timeseries": timeseries, "errors": errors}
    finally:
        for p in procs:
            if p.is_alive():
                p.terminate()
            p.join(timeout=5)
        for d in drives:
            cleanup_bench_dir(d)


def selftest() -> dict[str, Any]:
    naa, t10 = bytes.fromhex("60014050112233445566778899aabbcc"), b"SSK     DK204-BAY0      "
    e1 = struct.pack("<IIHHI", 1, 3, len(naa), 16 + len(naa), 0) + naa
    e2 = struct.pack("<IIHHI", 2, 1, len(t10), 16 + len(t10), 0) + t10
    vpd = parse_storage_device_id_descriptor(struct.pack("<3I", 12, 12 + len(e1) + len(e2), 2) + e1 + e2)
    assert vpd, "VPD 0x83 parse failed"
    uflags = decode_usb_v2_flags(0xB)
    assert uflags and (any(uflags.values()) if isinstance(uflags, dict) else len(uflags) >= 2)
    st = calc_stats([1.0, 2.0, 3.0, 4.0, 5.0])
    assert st["min_ms"] == 1.0 and st["max_ms"] == 5.0 and st["p50_ms"] == 3.0 and st["p99_ms"] == 5.0

    def _cdi_sample(temp: int, writes_gb: int, w_hex: str) -> str:
        return (
            "----------------------------------------------------------------------------\n"
            " (01) Samsung SSD 980 PRO 1TB\n"
            "----------------------------------------------------------------------------\n"
            "           Model : Samsung SSD 980 PRO 1TB\n        Firmware : 5B2QGXA7\n"
            "   Serial Number : S5GXNX0R123456A\n       Disk Size : 1000,2 GB\n"
            "       Interface : UASP (NVM Express)\n  Power On Hours : 120 heures\n"
            f"  Power On Count : 45 fois\n      Host Reads : 1000 GB\n     Host Writes : {writes_gb} GB\n"
            f"     Temperature : {temp} C ({int(temp * 9 / 5 + 32)} F)\n   Health Status : Correct (100 %)\n"
            "    Drive Letter : G:\n\n-- S.M.A.R.T. --------------------------------------------------------------\n"
            "ID RawValues(6) Attribute Name\n"
            f"02 000000000137 Température composite\n07 {w_hex} Unités de données écrites\n"
            "0E 000000000000 Nombre d'erreurs d'intégrité des médias et des données\n"
        )

    c1, c2 = parse_cdi_text(_cdi_sample(38, 2000, "0000000007D0")), parse_cdi_text(_cdi_sample(44, 2010, "0000000007DA"))
    assert c1 and c2, "French CDI parse failed"
    delta = _compute_delta(c1, c2) if isinstance(c1, dict) else compute_smart_delta(c1[0], c2[0])
    assert delta is not None
    pool, tag = build_xorshift64_pool(0xCAFEBABE, 65536), b"BAY0_T!!"
    chunk = build_integrity_chunk(tag, 0, 4, pool, 0xCAFEBABE)
    assert verify_integrity_chunk(bytes(chunk), tag, 0) == 0
    bad = bytearray(chunk)
    bad[SECTOR + 2] ^= 0xFF
    mm = verify_integrity_chunk(bytes(bad), tag, 0)
    assert mm >= 1, "verify_integrity_chunk failed to detect tag/header corruption"
    bad_payload = bytearray(chunk)
    bad_payload[SECTOR + 64] ^= 0xFF
    assert hashlib.sha256(bytes(bad_payload)).hexdigest() != hashlib.sha256(bytes(chunk)).hexdigest()
    refused = False
    try:
        validate_safe_path(r"C:\Windows\System32\evil.bin")
    except Exception:
        refused = True
    assert refused, "validate_safe_path must refuse outside path"
    out = {"selftest": "pass", "vpd_ok": True, "usb_flags": uflags, "stats": st, "cdi_ok": True, "mismatches_detected": mm, "safe_path_refused": refused}
    print(json.dumps(out, indent=2, default=str))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SSK DK204 Pro Windows Benchmark & Integrity Runner")
    ap.add_argument("--drives", default="G,F")
    ap.add_argument("--seq-mib", type=int, default=512)
    ap.add_argument("--rand-mib", type=int, default=256)
    ap.add_argument("--rand-q1-ops", type=int, default=2000)
    ap.add_argument("--rand-q32-ops", type=int, default=4000)
    ap.add_argument("--mixed-ops", type=int, default=3000)
    ap.add_argument("--integrity-mib", type=int, default=512)
    ap.add_argument("--stress-s", type=int, default=300)
    ap.add_argument("--cooldown-s", type=int, default=60)
    ap.add_argument("--sample-interval-s", type=int, default=15)
    ap.add_argument("--out", default="artifacts/bench/ssk_dk204_windows_pro.json")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--forensics-only", action="store_true")
    ap.add_argument("--skip-matrix", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        selftest()
        return 0
    drives = [norm_drive(x.strip()) for x in args.drives.split(",") if x.strip()]
    if not args.forensics_only and len(drives) != 2:
        raise ValueError("Dual-bay benchmark requires exactly 2 drives (e.g. --drives G,F)")
    cfg = {"seq_mib": args.seq_mib, "rand_mib": args.rand_mib, "rand_q1_ops": args.rand_q1_ops, "rand_q32_ops": args.rand_q32_ops, "mixed_ops": args.mixed_ops}
    started_utc = datetime.now(timezone.utc).isoformat()
    report: dict[str, Any] = {"meta": {"started_utc": started_utc, "drives": drives, "cfg": cfg, "integrity_mib": args.integrity_mib, "stress_s": args.stress_s, "cooldown_s": args.cooldown_s, "sample_interval_s": args.sample_interval_s}}
    try:
        report["forensics"] = collect_forensics(drives)
        smart_before = sample_cdi_smart(drives)
        report["smart_before"] = smart_before
        if not args.forensics_only:
            if not args.skip_matrix:
                report["single_bay"] = {d: run_single_bay_matrix(d, cfg) for d in drives}
                report["dual_bay"] = run_dual_bay_matrix(drives, cfg)
            if args.integrity_mib > 0:
                report["dual_integrity"] = verify_dual_integrity(drives, args.integrity_mib)
            if args.stress_s > 0:
                report["sustained_stress"] = run_sustained_stress(drives, args.stress_s, args.cooldown_s, args.sample_interval_s)
        smart_after = sample_cdi_smart(drives)
        report["smart_after"] = smart_after
        report["smart_delta"] = _compute_delta(smart_before, smart_after)
        finished_utc = datetime.now(timezone.utc).isoformat()
        report["meta"]["finished_utc"] = finished_utc
        report["event_log"] = query_event_log_errors(started_utc, finished_utc)
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        print(f"Saved benchmark report to {out_path}")
        return 0
    finally:
        for d in drives:
            cleanup_bench_dir(d)
        try:
            Path(CDI_TXT).unlink(missing_ok=True)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())
