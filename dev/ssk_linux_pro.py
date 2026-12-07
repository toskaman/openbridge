#!/usr/bin/env python3
"""Non-destructive Linux forensics & benchmark suite for SSK DK204 (0bda:9210)."""
from __future__ import annotations

import argparse
import concurrent.futures
import glob
import hashlib
import json
import os
import platform
import random
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

VID, PID = "0bda", "9210"
SAFE_DIR_NAME = "_ob_linux_pro"
MIN_FREE_BYTES = 2 * 1024**3
DMESG_RE = re.compile(r"usb|scsi|uas|sd[a-z]|blk|I/O error|reset", re.I)
DMESG_ERR_RE = re.compile(r"error|reset|fail|timeout|abort|offline", re.I)
SMART_NUM_KEYS = (
    "temp_c", "sensor1_c", "sensor2_c", "data_units_read", "data_units_written",
    "host_read_cmds", "host_write_cmds", "power_on_hours", "unsafe_shutdowns",
    "media_errors", "error_log_entries",
)


def _run(cmd: list[str], timeout: int = 120) -> tuple[int, str, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return -1, "", str(exc)


def _int(val: str | None) -> int | None:
    return int(val.replace(",", "")) if val else None


def validate_safe_test_dir(path: str, mount: str) -> str:
    if ".." in Path(path).parts or ".." in Path(mount).parts:
        raise ValueError(f"Path traversal rejected: {path}")
    m, p = Path(mount).resolve(), Path(path).resolve()
    if m == m.parent or p == m or p.name != SAFE_DIR_NAME or p.parent != m:
        raise ValueError(f"Unsafe target (must be <mount>/{SAFE_DIR_NAME}): {path}")
    return str(p)


def parse_lsusb_bos(text: str) -> dict:
    def _m(pat: str, flags: int = 0) -> str | None:
        m = re.search(pat, text, flags)
        return m.group(1).strip() if m else None

    caps = []
    if re.search(r"USB 2\.0 Extension", text):
        caps.append("USB 2.0 Extension")
    if re.search(r"SuperSpeed USB Device Capability", text):
        caps.append("SuperSpeed")
    if re.search(r"SuperSpeedPlus|10Gbps", text, re.I):
        caps.append("SuperSpeedPlus 10Gbps")
    alts = []
    for blk in re.split(r"(?m)^\s*Interface Descriptor:", text)[1:]:
        alt = _int(re.search(r"bAlternateSetting\s+(\d+)", blk).group(1)) if re.search(r"bAlternateSetting\s+(\d+)", blk) else None
        proto_m = re.search(r"bInterfaceProtocol\s+(\d+)(?:\s+(.*))?", blk)
        streams = [int(x) for x in re.findall(r"MaxStreams\s+(\d+)", blk)]
        if proto_m:
            code = int(proto_m.group(1))
            mode = "UAS" if code == 98 else ("BOT" if code == 80 else f"proto_{code}")
            alts.append({"alt": alt, "mode": mode, "protocol": code, "max_streams": max(streams) if streams else 0})
    return {
        "bcdUSB": _m(r"bcdUSB\s+([0-9A-Fa-f.]+)"),
        "bcdDevice": _m(r"bcdDevice\s+([0-9A-Fa-f.]+)"),
        "iSerial": _m(r"iSerial\s+\d+\s+(.+)"),
        "bos_capabilities": caps,
        "altsettings": alts,
        "max_streams": max((a["max_streams"] for a in alts), default=0),
    }


def _scan_dk204_bays(lsblk_map: dict) -> tuple[list[str], list[str], list[dict]]:
    bays, devs, parts = [], [], []
    for blk in sorted(glob.glob("/sys/block/sd*")):
        name = os.path.basename(blk)
        cur = Path(os.path.realpath(f"{blk}/device"))
        usb_dir, driver = None, None
        while cur != cur.parent:
            if driver is None and (cur / "driver").is_symlink():
                drv = os.path.basename(os.path.realpath(cur / "driver"))
                if drv in ("uas", "usb-storage"):
                    driver = drv
            if (cur / "idVendor").is_file() and (cur / "idProduct").is_file():
                if (cur / "idVendor").read_text(encoding="utf-8").strip().lower() == VID and (cur / "idProduct").read_text(encoding="utf-8").strip().lower() == PID:
                    usb_dir = cur
                    break
            cur = cur.parent
        if not usb_dir:
            continue
        spd_raw = (usb_dir / "speed").read_text(encoding="utf-8").strip() if (usb_dir / "speed").is_file() else ""
        info = lsblk_map.get(name, {})
        ntfs_cands = [c for c in info.get("children", []) if (c.get("fstype") or "").lower() == "ntfs"]
        ntfs_cands.sort(key=lambda c: int(c.get("size") or 0), reverse=True)
        ntfs = [f"/dev/{ntfs_cands[0]['name']}"] if ntfs_cands else []
        dev_path = f"/dev/{name}"
        devs.append(dev_path)
        parts.extend(ntfs)
        bays.append({
            "dev": dev_path, "driver": driver or "unknown",
            "link_speed": f"{spd_raw}M" if spd_raw.isdigit() else spd_raw,
            "usb_sysfs": str(usb_dir), "lsblk": info, "ntfs_parts": ntfs,
        })
    return devs, parts, bays


def discover_dk204_devices() -> dict:
    _, lsusb_v, _ = _run(["lsusb", "-v", "-d", f"{VID}:{PID}"])
    _, lsusb_t, _ = _run(["lsusb", "-t"])
    stanzas = [s for s in re.split(r"(?m)^(?=Bus \d+ Device \d+:)", lsusb_v) if f"{VID}:{PID}" in s]
    bos_list = [parse_lsusb_bos(s) for s in stanzas]
    devs, parts, bays = [], [], []
    for _ in range(15):
        _, lsblk_raw, _ = _run(["lsblk", "-J", "-b", "-o", "NAME,TYPE,FSTYPE,SIZE,VENDOR,MODEL,SERIAL,WWN"])
        lsblk_map = {}
        try:
            for d in json.loads(lsblk_raw).get("blockdevices", []):
                lsblk_map[d["name"]] = d
        except Exception:
            pass
        devs, parts, bays = _scan_dk204_bays(lsblk_map)
        if len(devs) >= 2:
            break
        time.sleep(1)
    out = {"devices": devs, "partitions": parts, "bays": bays, "lsusb_bos": bos_list, "lsusb_tree": lsusb_t, "lsusb_v_raw": lsusb_v}
    if len(devs) < 2:
        out["debug_dmesg_tail"] = _run(["dmesg"])[1].splitlines()[-40:]
    return out


def collect_linux_forensics(devs: list[str]) -> dict:
    scsi_id_bin = "/usr/lib/udev/scsi_id" if os.path.exists("/usr/lib/udev/scsi_id") else "/lib/udev/scsi_id"
    id_keys = ("ID_WWN", "ID_SERIAL", "ID_SCSI_SERIAL", "ID_SERIAL_SHORT")
    by_bay, id_matrix = {}, {k: {} for k in id_keys}
    for dev in devs:
        vpds = {
            "0x00": _run(["sg_vpd", "--page=0x00", dev])[1],
            "0x80": _run(["sg_vpd", "--page=0x80", dev])[1],
            "0x80_hex": _run(["sg_vpd", "--page=0x80", "--hex", dev])[1],
            "0x83": _run(["sg_vpd", "--page=0x83", dev])[1],
            "0x83_hex": _run(["sg_vpd", "--page=0x83", "--hex", dev])[1],
            "0xb0": _run(["sg_vpd", "--page=0xb0", dev])[1],
            "0xb1": _run(["sg_vpd", "--page=0xb1", dev])[1],
            "0xb2": _run(["sg_vpd", "--page=0xb2", dev])[1],
        }
        disc_raw = _run(["lsblk", "-D", "-J", "-o", "NAME,DISC-ALN,DISC-GRAN,DISC-MAX,DISC-ZERO", dev])[1]
        try:
            disc = json.loads(disc_raw)
        except Exception:
            disc = disc_raw
        udev_out = _run(["udevadm", "info", "--query=all", f"--name={dev}"])[1]
        scsi_out = _run([scsi_id_bin, "--whitelisted", "--export", f"--device={dev}"])[1]
        ids = {}
        for line in (udev_out + "\n" + scsi_out).splitlines():
            m = re.match(r"^(?:E:\s*)?(ID_(?:WWN|SERIAL|SCSI_SERIAL|SERIAL_SHORT))=(.+)$", line.strip())
            if m and m.group(1) not in ids:
                ids[m.group(1)] = m.group(2).strip()
        for k in id_keys:
            if k in ids:
                id_matrix[k][dev] = ids[k]
        by_bay[dev] = {
            "sg_inq": _run(["sg_inq", dev])[1], "sg_inq_hex": _run(["sg_inq", "--hex", dev])[1],
            "vpd": vpds, "sg_modes_0x08": _run(["sg_modes", "--page=0x08", dev])[1],
            "discard": disc, "ids": ids, "udevadm": udev_out, "scsi_id": scsi_out,
        }
    collisions = {}
    for k, mapping in id_matrix.items():
        inv: dict[str, list[str]] = {}
        for d, v in mapping.items():
            if v:
                inv.setdefault(v, []).append(d)
        dups = [{"value": v, "devices": ds} for v, ds in inv.items() if len(ds) > 1]
        if dups:
            collisions[k] = dups
    return {"bays": by_bay, "by_id_symlinks": _run(["ls", "-l", "/dev/disk/by-id"])[1], "collisions": collisions}


def parse_smartctl_nvme(text: str) -> dict:
    def _s(pat: str) -> str | None:
        m = re.search(pat, text, re.M)
        return m.group(1).strip() if m else None

    return {
        "model": _s(r"^Model Number:\s*(.+)$"),
        "serial": _s(r"^Serial Number:\s*(.+)$"),
        "firmware": _s(r"^Firmware Version:\s*(.+)$"),
        "eui64": _s(r"IEEE EUI-64:\s*([0-9a-fA-F\s:-]+)$"),
        "health": _s(r"SMART overall-health self-assessment test result:\s*(\S+)"),
        "temp_c": _int(_s(r"^Temperature:\s*(-?\d+)\s*Celsius")),
        "sensor1_c": _int(_s(r"^Temperature Sensor 1:\s*(-?\d+)\s*Celsius")),
        "sensor2_c": _int(_s(r"^Temperature Sensor 2:\s*(-?\d+)\s*Celsius")),
        "data_units_read": _int(_s(r"^Data Units Read:\s*([\d,]+)")),
        "data_units_written": _int(_s(r"^Data Units Written:\s*([\d,]+)")),
        "host_read_cmds": _int(_s(r"^Host Read Commands:\s*([\d,]+)")),
        "host_write_cmds": _int(_s(r"^Host Write Commands:\s*([\d,]+)")),
        "power_on_hours": _int(_s(r"^Power On Hours:\s*([\d,]+)")),
        "unsafe_shutdowns": _int(_s(r"^Unsafe Shutdowns:\s*([\d,]+)")),
        "media_errors": _int(_s(r"^Media and Data Integrity Errors:\s*([\d,]+)")),
        "error_log_entries": _int(_s(r"^Error Information Log Entries:\s*([\d,]+)")),
    }


def sample_smartctl(devs: list[str]) -> dict:
    out = {}
    for dev in devs:
        rc, txt, err = _run(["smartctl", "-x", "-d", "sntrealtek", dev], timeout=30)
        parsed = parse_smartctl_nvme(txt)
        parsed["rc"] = rc
        if rc not in (0, 4) and err:
            parsed["error"] = err.strip()
        out[dev] = parsed
    return out


def compute_linux_smart_delta(pre: dict, post: dict) -> dict:
    if any(k in pre for k in SMART_NUM_KEYS):
        return {k: post[k] - pre[k] for k in SMART_NUM_KEYS if isinstance(pre.get(k), int) and isinstance(post.get(k), int)}
    return {d: compute_linux_smart_delta(pre[d], post[d]) for d in pre if d in post and isinstance(pre[d], dict) and isinstance(post[d], dict)}


def _parse_fio_job(job: dict, op: str = "read") -> dict:
    sec = job.get(op, {})
    bw = sec.get("bw_bytes", sec.get("bw", 0) * 1024)
    clat = sec.get("clat_ns") or sec.get("lat_ns") or {}
    pct = clat.get("percentile") or {}
    return {
        "job": job.get("jobname"), "mib_s": round(bw / 1048576, 3), "iops": round(sec.get("iops", 0.0), 2),
        "mean_lat_ms": round(clat.get("mean", 0.0) / 1e6, 4),
        "p95_lat_ms": round(pct.get("95.000000", 0.0) / 1e6, 4),
        "p99_lat_ms": round(pct.get("99.000000", 0.0) / 1e6, 4),
    }


def run_raw_fio_matrix(devs: list[str]) -> dict:
    base = ["fio", "--readonly", "--direct=1", "--ioengine=libaio", "--output-format=json"]
    profiles = [
        ("seq_1m_q1", "read", "1M", 1, "512M", None), ("seq_1m_q4", "read", "1M", 4, "512M", None),
        ("seq_1m_q8", "read", "1M", 8, "512M", None), ("seq_1m_q32", "read", "1M", 32, "512M", None),
        ("rand_4k_q1", "randread", "4k", 1, "256M", 1500), ("rand_4k_q32", "randread", "4k", 32, "256M", 3000),
    ]
    single, dual = {}, {}
    for dev in devs:
        single[dev] = {}
        for name, rw, bs, qd, sz, nios in profiles:
            cmd = base + [f"--name={name}", f"--filename={dev}", f"--rw={rw}", f"--bs={bs}", f"--iodepth={qd}", f"--size={sz}"]
            if nios:
                cmd.append(f"--number_ios={nios}")
            rc, out, err = _run(cmd, timeout=180)
            single[dev][name] = _parse_fio_job(json.loads(out)["jobs"][0]) if rc == 0 and out else {"error": err.strip(), "rc": rc}
    if len(devs) >= 2:
        for name, rw, bs, qd, sz, nios in (profiles[2], profiles[5]):
            cmd = list(base)
            for idx, dev in enumerate(devs[:2]):
                cmd += [f"--name=bay{idx}", f"--filename={dev}", f"--rw={rw}", f"--bs={bs}", f"--iodepth={qd}", f"--size={sz}"]
                if nios:
                    cmd.append(f"--number_ios={nios}")
            rc, out, err = _run(cmd, timeout=240)
            if rc == 0 and out:
                jobs = [_parse_fio_job(j) for j in json.loads(out)["jobs"]]
                dual[name] = {"bays": jobs, "total_mib_s": round(sum(j["mib_s"] for j in jobs), 3), "total_iops": round(sum(j["iops"] for j in jobs), 2)}
            else:
                dual[name] = {"error": err.strip(), "rc": rc}
    return {"readonly_enforced": True, "single_bay": single, "dual_bay": dual}


def _integrity_worker(args: tuple[str, int, int]) -> dict:
    test_dir, mib, seed = args
    path = os.path.join(test_dir, f"integrity_{seed}.bin")
    base = random.Random(seed).randbytes(1024 * 1024)
    w_hash, r_hash, mismatches = hashlib.sha256(), hashlib.sha256(), 0
    try:
        t0 = time.monotonic()
        with open(path, "wb", buffering=0) as f:
            for i in range(mib):
                chunk = struct.pack("<II", seed, i) + base[8:]
                f.write(chunk)
                w_hash.update(chunk)
            os.fsync(f.fileno())
            if hasattr(os, "posix_fadvise"):
                os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        w_dt = max(time.monotonic() - t0, 1e-6)
        t1 = time.monotonic()
        with open(path, "rb", buffering=0) as f:
            for i in range(mib):
                buf = f.read(1024 * 1024)
                expected = struct.pack("<II", seed, i) + base[8:]
                r_hash.update(buf)
                if buf != expected:
                    mismatches += 1
        r_dt = max(time.monotonic() - t1, 1e-6)
    finally:
        if os.path.exists(path):
            os.unlink(path)
    wd, rd = w_hash.hexdigest(), r_hash.hexdigest()
    return {
        "mib": mib, "write_mib_s": round(mib / w_dt, 3), "verify_mib_s": round(mib / r_dt, 3),
        "sha256_write": wd, "sha256_read": rd, "sha256_match": wd == rd and mismatches == 0, "mismatches": mismatches,
    }


def run_ntfs_direct_suite(parts: list[str], devs: list[str], stress_s: int = 60, cooldown_s: int = 20, interval_s: int = 15, integrity_mib: int = 256) -> dict:
    if not parts:
        return {"skipped": True, "reason": "no_ntfs_partitions"}
    dmesg_pre = _run(["dmesg"])[1].splitlines()
    mounts, test_dirs = [], []
    result: dict = {"integrity": {}, "stress_fio": {}, "timeseries": [], "dmesg": {}}
    try:
        for idx, part in enumerate(parts[:2]):
            mnt = f"/tmp/_ob_mnt_bay{idx}"
            os.makedirs(mnt, exist_ok=True)
            rc, _, err = _run(["ntfs-3g", "-o", "direct_io,noatime,big_writes", part, mnt])
            if rc != 0:
                raise RuntimeError(f"ntfs-3g mount failed on {part}: {err.strip()}")
            mounts.append(mnt)
            free_b = shutil.disk_usage(mnt).free
            if free_b < MIN_FREE_BYTES:
                raise RuntimeError(f"Insufficient free space on {part}: {free_b} < {MIN_FREE_BYTES}")
            td = validate_safe_test_dir(os.path.join(mnt, SAFE_DIR_NAME), mnt)
            os.makedirs(td, exist_ok=True)
            test_dirs.append(td)
        with concurrent.futures.ProcessPoolExecutor(max_workers=len(test_dirs)) as ex:
            futs = {parts[i]: ex.submit(_integrity_worker, (td, integrity_mib, 9210 + i)) for i, td in enumerate(test_dirs)}
            result["integrity"] = {p: f.result() for p, f in futs.items()}
        fio_cmd = [
            "fio", "--direct=1", "--ioengine=libaio", "--rw=randrw", "--rwmixread=50", "--bs=128k",
            "--iodepth=4", f"--runtime={stress_s}", "--time_based", "--size=512M", "--output-format=json",
        ]
        for i, td in enumerate(test_dirs):
            fio_cmd += [f"--name=bay{i}", f"--filename={os.path.join(td, 'fio_stress.bin')}"]
        t_start = time.monotonic()
        proc = subprocess.Popen(fio_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        while proc.poll() is None:
            result["timeseries"].append({"t_s": round(time.monotonic() - t_start, 1), "phase": "stress", "smart": sample_smartctl(devs)})
            for _ in range(interval_s):
                if proc.poll() is not None:
                    break
                time.sleep(1)
        out, err = proc.communicate()
        if proc.returncode != 0:
            fio_fb = [x for x in fio_cmd if x not in ("--direct=1", "--ioengine=libaio")] + ["--direct=0", "--ioengine=psync"]
            rc2, out2, err2 = _run(fio_fb, timeout=max(120, stress_s + 60))
            if rc2 == 0 and out2:
                out, proc_rc = out2, 0
            else:
                out, proc_rc, err = out2, rc2, f"{err.strip()} | fallback: {err2.strip()}"
        else:
            proc_rc = proc.returncode
        if proc_rc == 0 and out:
            jobs = json.loads(out)["jobs"]
            result["stress_fio"] = {j["jobname"]: {"read": _parse_fio_job(j, "read"), "write": _parse_fio_job(j, "write")} for j in jobs}
        else:
            result["stress_fio"] = {"error": err.strip(), "rc": proc_rc}
        cool_end = time.monotonic() + cooldown_s
        while time.monotonic() < cool_end:
            time.sleep(min(interval_s, max(0.0, cool_end - time.monotonic())))
            result["timeseries"].append({"t_s": round(time.monotonic() - t_start, 1), "phase": "cooldown", "smart": sample_smartctl(devs)})
    finally:
        for td in test_dirs:
            shutil.rmtree(td, ignore_errors=True)
        for mnt in reversed(mounts):
            _run(["umount", mnt])
            try:
                os.rmdir(mnt)
            except OSError:
                pass
    dmesg_post = _run(["dmesg"])[1].splitlines()
    new_lines = dmesg_post[len(dmesg_pre):] if len(dmesg_post) >= len(dmesg_pre) else dmesg_post[-200:]
    matched = [l for l in new_lines if DMESG_RE.search(l)]
    result["dmesg"] = {"matched_count": len(matched), "error_lines": [l for l in matched if DMESG_ERR_RE.search(l)], "tail": matched[-40:]}
    return result


def run_selftest() -> int:
    sample_usb = (
        "Bus 002 Device 004: ID 0bda:9210 Realtek Semiconductor Corp.\n"
        "  bcdUSB               3.20\n  bcdDevice           20.01\n  iSerial                 3 0123456789AB\n"
        "  Interface Descriptor:\n    bAlternateSetting       0\n    bInterfaceProtocol     80 Bulk-Only\n"
        "  Interface Descriptor:\n    bAlternateSetting       1\n    bInterfaceProtocol     98\n"
        "      SuperSpeed USB Endpoint Companion:\n        MaxStreams 32\n"
        "  USB 2.0 Extension Device Capability:\n  SuperSpeed USB Device Capability:\n"
        "  SuperSpeedPlus USB Device Capability:\n    Sublink Speed Attribute: 10Gbps\n"
    )
    bos = parse_lsusb_bos(sample_usb)
    assert bos["bcdUSB"] == "3.20" and bos["bcdDevice"] == "20.01" and bos["iSerial"] == "0123456789AB"
    assert bos["max_streams"] == 32 and len(bos["bos_capabilities"]) == 3
    sample_smart = (
        "Model Number:                       Samsung SSD 980 PRO 1TB\n"
        "Serial Number:                      S5GXNX0R123456A\nFirmware Version:                   5B2QGXA7\n"
        "Namespace 1 IEEE EUI-64:            002538 b111500001\n"
        "SMART overall-health self-assessment test result: PASSED\n"
        "Temperature:                        42 Celsius\nTemperature Sensor 1:               41 Celsius\n"
        "Temperature Sensor 2:               48 Celsius\nData Units Read:                    1,234,567\n"
        "Data Units Written:                 765,432\nHost Read Commands:                 10,000,000\n"
        "Host Write Commands:                5,000,000\nPower On Hours:                     123\n"
        "Unsafe Shutdowns:                   4\nMedia and Data Integrity Errors:    0\n"
        "Error Information Log Entries:      2\n"
    )
    pre = parse_smartctl_nvme(sample_smart)
    assert pre["health"] == "PASSED" and pre["temp_c"] == 42 and pre["data_units_read"] == 1234567 and pre["media_errors"] == 0
    post = dict(pre, temp_c=49, data_units_read=1235067, data_units_written=765682, host_read_cmds=10001000)
    delta = compute_linux_smart_delta(pre, post)
    assert delta["temp_c"] == 7 and delta["data_units_read"] == 500 and delta["data_units_written"] == 250
    assert validate_safe_test_dir("/mnt/bay0/_ob_linux_pro", "/mnt/bay0").endswith(SAFE_DIR_NAME)
    for bad, mnt in (("/mnt/bay0/other", "/mnt/bay0"), ("/mnt/bay0/_ob_linux_pro/../etc", "/mnt/bay0"), ("/_ob_linux_pro", "/")):
        try:
            validate_safe_test_dir(bad, mnt)
            raise AssertionError(f"Should reject {bad}")
        except ValueError:
            pass
    print(json.dumps({"selftest": "pass", "bos": bos, "smart_delta": delta, "safe_path_guard": "ok"}, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="SSK DK204 (0bda:9210) Linux forensics & non-destructive benchmark suite")
    ap.add_argument("--out", default="/tmp/ssk_dk204_linux_pro.json")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--stress-s", type=int, default=60)
    ap.add_argument("--cooldown-s", type=int, default=20)
    ap.add_argument("--integrity-mib", type=int, default=256)
    args = ap.parse_args()
    if args.selftest:
        return run_selftest()
    disc = discover_dk204_devices()
    devs = disc["devices"]
    smart_pre = sample_smartctl(devs)
    report = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "host": {"platform": platform.platform(), "kernel": platform.release()},
        "discovery": disc,
        "forensics": collect_linux_forensics(devs),
        "smart_pre": smart_pre,
        "raw_fio": run_raw_fio_matrix(devs),
        "ntfs_suite": run_ntfs_direct_suite(disc["partitions"], devs, args.stress_s, args.cooldown_s, 15, args.integrity_mib),
    }
    report["smart_post"] = sample_smartctl(devs)
    report["smart_delta"] = compute_linux_smart_delta(smart_pre, report["smart_post"])
    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"status": "ok", "out": args.out, "devices": devs, "collisions": report["forensics"]["collisions"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
