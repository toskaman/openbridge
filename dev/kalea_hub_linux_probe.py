#!/usr/bin/env python3
"""Autonomous stdlib-only Linux probe for Kalea Informatique USB 3.2 Gen2 7-port hub (VIA Labs VL822)."""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PARTNER_NAME = "Kalea Informatique"
PRODUCT_NAME = "Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports (VIA Labs VL822)"
VL822_VID = "2109"
VL822_PID_USB2 = "2822"
VL822_PID_USB3 = "0822"
VL822_PIDS = {VL822_PID_USB2, VL822_PID_USB3}


def _run(cmd: list[str], timeout: int = 20) -> tuple[int, str, str]:
    try:
        cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return cp.returncode, cp.stdout, cp.stderr
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        return -1, "", str(exc)


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        return ""


def detect_linux_usb_environment(
    proc_version: str | None = None,
    sysfs_hcds: list[str] | None = None,
    lsusb_tree: str | None = None,
) -> dict[str, Any]:
    """Classify Linux USB host environment (WSL2_USBIP_DOWNSTREAM vs NATIVE_LINUX_XHCI).

    Ensures a WSL2/usbipd passthrough is never mislabelled as a native Linux xHCI test of the VL822 hub.
    """
    if proc_version is None:
        pv_path = Path("/proc/version")
        proc_version = _read_text(pv_path) if pv_path.is_file() else ""

    hcds: list[str] = list(sysfs_hcds) if sysfs_hcds is not None else []
    if sysfs_hcds is None:
        usb_root = Path("/sys/bus/usb/devices")
        if usb_root.is_dir():
            for entry in sorted(usb_root.glob("usb*")):
                drv_link = entry / "driver"
                if drv_link.is_symlink():
                    hcds.append(os.path.basename(os.path.realpath(drv_link)))
                prod = _read_text(entry / "product")
                if prod:
                    hcds.append(prod)

    tree_text = lsusb_tree or ""
    pv_low = proc_version.lower()
    hcd_blob = " ".join(hcds).lower() + " " + tree_text.lower()

    is_wsl_kernel = ("microsoft" in pv_low) or ("wsl2" in pv_low) or ("wsl" in pv_low)
    has_vhci = ("vhci_hcd" in hcd_blob) or ("usb/ip" in hcd_blob) or ("vhci" in hcd_blob)
    has_xhci = ("xhci_hcd" in hcd_blob) or ("xhci" in hcd_blob)

    if is_wsl_kernel or has_vhci:
        label = "WSL2_USBIP_DOWNSTREAM"
        is_native_hub_test = False
        caveat = (
            "WSL2/usbipd passthrough uses vhci_hcd and attaches individual downstream USB devices; "
            "it does NOT exercise native Linux xhci_hcd enumeration of the Kalea Informatique VL822 hub."
        )
    elif has_xhci:
        label = "NATIVE_LINUX_XHCI"
        is_native_hub_test = True
        caveat = "Native Linux xhci_hcd host controller detected."
    else:
        label = "NATIVE_LINUX_OTHER"
        is_native_hub_test = False
        caveat = "Linux host without detected xhci_hcd or vhci_hcd."

    return {
        "environment_label": label,
        "is_native_linux_hub_test": is_native_hub_test,
        "is_wsl_kernel": is_wsl_kernel,
        "has_vhci_hcd": has_vhci,
        "has_xhci_hcd": has_xhci,
        "detected_hcds": sorted(set(hcds)),
        "proc_version": proc_version[:240],
        "caveat": caveat,
    }


def probe_lsusb_tree() -> dict[str, Any]:
    """Collect lsusb -t tree and VIA Labs VL822 (2109:2822 / 2109:0822) entries."""
    lsusb_bin = shutil.which("lsusb")
    if not lsusb_bin:
        return {
            "partner": PARTNER_NAME,
            "available": False,
            "error": "lsusb not found in PATH",
            "tree": "",
            "vl822_lines": [],
        }
    rc_t, tree_out, err_t = _run([lsusb_bin, "-t"])
    rc_d, dev_out, err_d = _run([lsusb_bin, "-d", f"{VL822_VID}:"])
    vl_lines = [line.strip() for line in dev_out.splitlines() if line.strip()]
    has_2822 = any(f"{VL822_VID}:{VL822_PID_USB2}" in l.lower() for l in vl_lines)
    has_0822 = any(f"{VL822_VID}:{VL822_PID_USB3}" in l.lower() for l in vl_lines)
    speeds = sorted(set(re.findall(r"\b(?:1\.5M|12M|480M|5000M|10000M)\b", tree_out)))
    return {
        "partner": PARTNER_NAME,
        "available": True,
        "rc_tree": rc_t,
        "rc_vl822": rc_d,
        "tree": tree_out,
        "tree_error": err_t.strip() if err_t.strip() else None,
        "vl822_error": err_d.strip() if err_d.strip() else None,
        "vl822_lines": vl_lines,
        "has_pid_2822_usb2": has_2822,
        "has_pid_0822_usb3": has_0822,
        "hs_only_fallback": has_2822 and not has_0822,
        "speeds_in_tree": speeds,
    }


def _classify_sysfs_tier(dev_name: str, vl822_names: set[str]) -> tuple[bool, str, str | None]:
    """Classify a sysfs USB device path (e.g. '2-1.4.2') against detected VL822 hub paths."""
    best_hub = None
    for hub in vl822_names:
        if dev_name != hub and dev_name.startswith(hub + "."):
            if best_hub is None or len(hub) > len(best_hub):
                best_hub = hub
    if not best_hub:
        return False, "outside", None
    # Count how many VL822 hubs are ancestors of best_hub itself
    ancestors = sum(1 for other in vl822_names if other != best_hub and best_hub.startswith(other + "."))
    return True, f"tier-{ancestors + 1}", best_hub


def probe_sysfs_usb(sysfs_root: str = "/sys/bus/usb/devices") -> dict[str, Any]:
    """Inspect /sys/bus/usb/devices for host controllers, Kalea VL822 hubs, and downstream devices."""
    root = Path(sysfs_root)
    if not root.is_dir():
        return {
            "partner": PARTNER_NAME,
            "available": False,
            "sysfs_root": str(root),
            "host_controllers": [],
            "vl822_hubs": [],
            "downstream_devices": [],
            "hs_only_fallback": False,
        }

    hcds: list[dict[str, Any]] = []
    usb_nodes: list[dict[str, Any]] = []
    vl822_names: set[str] = set()

    for entry in sorted(root.iterdir()):
        name = entry.name
        if ":" in name:
            # Skip USB interface nodes (e.g. '1-2:1.0'); focus on device nodes
            continue
        vid = _read_text(entry / "idVendor").lower()
        pid = _read_text(entry / "idProduct").lower()
        speed = _read_text(entry / "speed")
        version = _read_text(entry / "version")
        maxchild = _read_text(entry / "maxchild")
        maxpower = _read_text(entry / "bMaxPower")
        product = _read_text(entry / "product")
        manufacturer = _read_text(entry / "manufacturer")
        drv_path = entry / "driver"
        driver = os.path.basename(os.path.realpath(drv_path)) if drv_path.is_symlink() else _read_text(drv_path)

        if name.startswith("usb"):
            hcds.append({
                "bus": name,
                "driver": driver,
                "product": product,
                "speed_mbps": speed,
                "version": version,
            })
            continue

        if not vid and not pid:
            continue

        node = {
            "sysfs_name": name,
            "vid": vid,
            "pid": pid,
            "speed_mbps": speed,
            "version": version,
            "maxchild": int(maxchild) if maxchild.isdigit() else 0,
            "max_power": maxpower,
            "manufacturer": manufacturer,
            "product": product,
            "driver": driver,
        }
        usb_nodes.append(node)
        if vid == VL822_VID and pid in VL822_PIDS:
            vl822_names.add(name)

    vl822_hubs: list[dict[str, Any]] = []
    downstream: list[dict[str, Any]] = []

    for node in usb_nodes:
        name = node["sysfs_name"]
        if name in vl822_names:
            ancestors = sum(1 for other in vl822_names if other != name and name.startswith(other + "."))
            hub_rec = dict(node)
            hub_rec["bus_type"] = "USB3" if node["pid"] == VL822_PID_USB3 else "USB2"
            hub_rec["tier"] = f"tier-{ancestors + 1}"
            vl822_hubs.append(hub_rec)
        else:
            under, tier, parent_hub = _classify_sysfs_tier(name, vl822_names)
            if under:
                d_rec = dict(node)
                d_rec["tier"] = tier
                d_rec["parent_vl822"] = parent_hub
                downstream.append(d_rec)

    has_2822 = any(h["pid"] == VL822_PID_USB2 for h in vl822_hubs)
    has_0822 = any(h["pid"] == VL822_PID_USB3 for h in vl822_hubs)

    return {
        "partner": PARTNER_NAME,
        "available": True,
        "sysfs_root": str(root),
        "host_controllers": hcds,
        "vl822_hubs": vl822_hubs,
        "downstream_devices": downstream,
        "has_pid_2822_usb2": has_2822,
        "has_pid_0822_usb3": has_0822,
        "cascade_detected": any(h["tier"] == "tier-1" for h in vl822_hubs) and any(
            h["tier"] == "tier-2" for h in vl822_hubs
        ),
        "hs_only_fallback": has_2822 and not has_0822,
    }


def probe_serial_by_id_and_path(dev_serial_root: str = "/dev/serial") -> dict[str, Any]:
    """Inspect /dev/serial/by-id, /dev/serial/by-path, and /dev/ttyUSB*/ttyACM* nodes."""
    root = Path(dev_serial_root)
    by_id: list[dict[str, str]] = []
    by_path: list[dict[str, str]] = []

    for sub, target_list in (("by-id", by_id), ("by-path", by_path)):
        d = root / sub
        if d.is_dir():
            for entry in sorted(d.iterdir()):
                try:
                    resolved = os.path.realpath(entry)
                except OSError:
                    resolved = str(entry)
                target_list.append({"name": entry.name, "target": resolved})

    dev_dir = Path("/dev")
    ttys: list[str] = []
    if dev_dir.is_dir():
        for pattern in ("ttyUSB*", "ttyACM*"):
            ttys.extend(str(p) for p in sorted(dev_dir.glob(pattern)))

    by_id_targets = {x["target"] for x in by_id}
    by_path_only = [x for x in by_path if x["target"] not in by_id_targets]

    return {
        "partner": PARTNER_NAME,
        "serial_root": str(root),
        "by_id": by_id,
        "by_path": by_path,
        "tty_nodes": ttys,
        "by_path_only_count": len(by_path_only),
        "collision_risk_note": (
            "Devices present in by-path without unique by-id entries (e.g. CH340K without iSerialNumber) "
            "can swap /dev/ttyUSB* numbers across reboots or hub port toggles."
            if by_path_only
            else None
        ),
    }


def check_uhubctl_availability() -> dict[str, Any]:
    """Check whether uhubctl is installed and inspect visible smart-hub PPPS capabilities non-destructively."""
    binary = shutil.which("uhubctl")
    if not binary:
        return {
            "partner": PARTNER_NAME,
            "installed": False,
            "binary": None,
            "version": None,
            "vl822_visible": False,
            "output_excerpt": None,
        }
    rc_v, out_v, err_v = _run([binary, "-v"], timeout=10)
    rc_l, out_l, err_l = _run([binary], timeout=15)
    combined = (out_l + "\n" + err_l).strip()
    vl_visible = (VL822_VID in combined.lower()) or ("vl822" in combined.lower()) or ("via labs" in combined.lower())
    return {
        "partner": PARTNER_NAME,
        "installed": True,
        "binary": binary,
        "version": (out_v or err_v).strip().splitlines()[0] if (out_v or err_v).strip() else None,
        "rc_version": rc_v,
        "rc_list": rc_l,
        "vl822_visible": vl_visible,
        "output_excerpt": combined[:1000] if combined else None,
    }


def selftest() -> dict[str, Any]:
    """Run offline self-tests for WSL2 vs native xHCI detection and synthetic sysfs parsing."""
    wsl_env = detect_linux_usb_environment(
        proc_version="Linux version 5.15.153.1-microsoft-standard-WSL2 (root@build)",
        sysfs_hcds=["vhci_hcd"],
        lsusb_tree="/:  Bus 01.Port 1: Dev 1, Class=root_hub, Driver=vhci_hcd/8p, 480M\n",
    )
    assert wsl_env["environment_label"] == "WSL2_USBIP_DOWNSTREAM"
    assert wsl_env["is_native_linux_hub_test"] is False

    native_env = detect_linux_usb_environment(
        proc_version="Linux version 6.8.0-45-generic (buildd@ubuntu)",
        sysfs_hcds=["xhci_hcd"],
        lsusb_tree="/:  Bus 02.Port 1: Dev 1, Class=root_hub, Driver=xhci_hcd/6p, 10000M\n",
    )
    assert native_env["environment_label"] == "NATIVE_LINUX_XHCI"
    assert native_env["is_native_linux_hub_test"] is True

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, files in {
            "usb2": {"product": "xHCI Host Controller", "speed": "10000", "version": "3.10", "driver": "xhci_hcd"},
            "2-1": {"idVendor": "2109", "idProduct": "0822", "speed": "10000", "version": "3.20", "maxchild": "4"},
            "2-1.4": {"idVendor": "2109", "idProduct": "0822", "speed": "10000", "version": "3.20", "maxchild": "4"},
            "2-1.2": {"idVendor": "0bda", "idProduct": "9210", "speed": "10000", "product": "SSK DK204"},
            "2-1.4.1": {"idVendor": "303a", "idProduct": "1001", "speed": "12", "product": "ESP32-S3"},
        }.items():
            d = root / name
            d.mkdir(parents=True, exist_ok=True)
            for k, v in files.items():
                (d / k).write_text(v, encoding="utf-8")
        sysfs_res = probe_sysfs_usb(str(root))
        assert sysfs_res["cascade_detected"] is True
        assert sysfs_res["hs_only_fallback"] is False
        tiers = {x["sysfs_name"]: x["tier"] for x in sysfs_res["downstream_devices"]}
        assert tiers["2-1.2"] == "tier-1" and tiers["2-1.4.1"] == "tier-2"

    out = {
        "selftest": "pass",
        "partner": PARTNER_NAME,
        "wsl_label": wsl_env["environment_label"],
        "native_label": native_env["environment_label"],
        "sysfs_cascade_ok": True,
    }
    print(json.dumps(out, indent=2))
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=f"Linux USB probe for {PRODUCT_NAME}")
    ap.add_argument("--selftest", action="store_true", help="Run offline self-tests")
    ap.add_argument("--out", default=None, help="Optional JSON output file path")
    ap.add_argument("--sysfs-root", default="/sys/bus/usb/devices", help="sysfs USB devices directory")
    args = ap.parse_args(argv)

    if args.selftest:
        selftest()
        return 0

    lsusb_res = probe_lsusb_tree()
    sysfs_res = probe_sysfs_usb(args.sysfs_root)
    hcds = [h.get("driver") or h.get("product") or "" for h in sysfs_res.get("host_controllers", [])]
    env = detect_linux_usb_environment(sysfs_hcds=hcds or None, lsusb_tree=lsusb_res.get("tree"))

    report = {
        "meta": {
            "partner": PARTNER_NAME,
            "product": PRODUCT_NAME,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "platform": platform.platform(),
            "kernel": platform.release(),
        },
        "environment": env,
        "lsusb": lsusb_res,
        "sysfs": sysfs_res,
        "serial": probe_serial_by_id_and_path(),
        "uhubctl": check_uhubctl_availability(),
    }

    payload = json.dumps(report, indent=2)
    if args.out:
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(payload, encoding="utf-8")
        print(f"Saved {PARTNER_NAME} Linux probe report to {out_p} [{env['environment_label']}]")
    else:
        print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
