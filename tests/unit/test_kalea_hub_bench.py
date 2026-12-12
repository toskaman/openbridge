"""Offline unit tests for Kalea Informatique VL822 hub benchmark and Linux probe."""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import io
import json
import struct
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from dev import device_registry
from dev import kalea_hub_bench as bench
from dev import kalea_hub_linux_probe as linux_probe
from src.adapters import windows_bridge


class TestKaleaHubBench(unittest.TestCase):
    """100% offline tests covering VL822 cascade parsing, anomaly detection, redaction, tiers, and Linux env."""

    def test_parse_vl822_cascade_hs_vs_ss(self) -> None:
        root = "USB\\ROOT_HUB30\\4&100000&0&0"
        ss_pnp = [
            {"InstanceId": root, "Parent": "PCI\\VEN_8086&DEV_A12F", "Present": True, "Status": "OK"},
            {"InstanceId": "USB\\VID_2109&PID_0822\\5&A1&0&1", "Parent": root, "Present": True, "Status": "OK"},
            {
                "InstanceId": "USB\\VID_2109&PID_0822\\6&B2&0&4",
                "Parent": "USB\\VID_2109&PID_0822\\5&A1&0&1",
                "Present": True,
                "Status": "OK",
            },
            {"InstanceId": "USB\\VID_2109&PID_2822\\5&A1&0&2", "Parent": root, "Present": True, "Status": "OK"},
            {
                "InstanceId": "USB\\VID_2109&PID_2822\\6&B2&0&5",
                "Parent": "USB\\VID_2109&PID_2822\\5&A1&0&2",
                "Present": True,
                "Status": "OK",
            },
        ]
        ioctl_ssp = [
            {
                "vid": "2109",
                "pid": "0822",
                "bNbrPorts": 4,
                "hub_characteristics": bench.decode_hub_characteristics(0x0089),
                "ports": [{"port": 1, "connected": True, "negotiated_speed": "SSP 10G"}],
            }
        ]
        res_ss = bench.analyze_vl822_topology(ss_pnp, ioctl_hubs=ioctl_ssp)
        self.assertTrue(res_ss["hub_detected"])
        self.assertTrue(res_ss["cascade_detected"])
        self.assertFalse(res_ss["hs_only_fallback"])
        self.assertEqual(res_ss["negotiated_mode"], "SSP_10G")
        self.assertEqual(res_ss["counts"]["present_pid_0822_usb3"], 2)
        self.assertEqual(res_ss["counts"]["present_pid_2822_usb2"], 2)
        self.assertEqual(res_ss["anomalies"], [])
        self.assertTrue(ioctl_ssp[0]["hub_characteristics"]["ppps_supported"])

        # Compare against an HS-only cascade (no PID_0822)
        hs_pnp = [
            {"InstanceId": root, "Parent": "PCI\\VEN_8086&DEV_A12F", "Present": True, "Status": "OK"},
            {"InstanceId": "USB\\VID_2109&PID_2822\\5&A1&0&2", "Parent": root, "Present": True, "Status": "OK"},
            {
                "InstanceId": "USB\\VID_2109&PID_2822\\6&B2&0&5",
                "Parent": "USB\\VID_2109&PID_2822\\5&A1&0&2",
                "Present": True,
                "Status": "OK",
            },
        ]
        res_hs = bench.analyze_vl822_topology(hs_pnp)
        self.assertTrue(res_hs["cascade_detected"])
        self.assertTrue(res_hs["hs_only_fallback"])
        self.assertEqual(res_hs["negotiated_mode"], "HS_ONLY_USB2")

    def test_detects_missing_pid_0822_anomaly(self) -> None:
        root = "USB\\ROOT_HUB30\\4&100000&0&0"
        # Case A: PID_2822 Present=True, PID_0822 Present=False (ghost)
        ghost_pnp = [
            {"InstanceId": root, "Parent": "PCI\\VEN_8086&DEV_A12F", "Present": True, "Status": "OK"},
            {"InstanceId": "USB\\VID_2109&PID_2822\\5&A1&0&2", "Parent": root, "Present": True, "Status": "OK"},
            {
                "InstanceId": "USB\\VID_2109&PID_2822\\6&B2&0&5",
                "Parent": "USB\\VID_2109&PID_2822\\5&A1&0&2",
                "Present": True,
                "Status": "OK",
            },
            {"InstanceId": "USB\\VID_2109&PID_0822\\5&A1&0&1", "Parent": root, "Present": False, "Status": "Unknown"},
        ]
        res_ghost = bench.analyze_vl822_topology(ghost_pnp)
        self.assertTrue(res_ghost["hs_only_fallback"])
        self.assertEqual(res_ghost["counts"]["present_pid_0822_usb3"], 0)
        self.assertEqual(res_ghost["counts"]["ghost_pid_0822_usb3"], 1)
        self.assertTrue(any(a["code"] == "VL822_HS_ONLY_FALLBACK" for a in res_ghost["anomalies"]))

        # Case B: PID_2822 Present=True, PID_0822 completely absent
        absent_pnp = [row for row in ghost_pnp if "PID_0822" not in row["InstanceId"]]
        res_absent = bench.analyze_vl822_topology(absent_pnp)
        self.assertTrue(res_absent["hs_only_fallback"])
        self.assertEqual(res_absent["negotiated_mode"], "HS_ONLY_USB2")
        self.assertTrue(any(a["code"] == "VL822_HS_ONLY_FALLBACK" for a in res_absent["anomalies"]))

    def test_redacts_mac_addresses_and_private_ips(self) -> None:
        raw = (
            "Device USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44 "
            "alt DE-AD-BE-EF-12-34 "
            "host=192.168.1.42 vpn=10.0.12.7 lab=172.20.4.88 "
            "owner=operator.test@example.com hub=VID_2109&PID_0822"
        )
        redacted = bench.redact_serial_or_mac(raw)
        self.assertIn("f8:5b:1b:xx:xx:xx", redacted)
        self.assertIn("de:ad:be:xx:xx:xx", redacted)
        self.assertNotIn("F8:5B:1B:01:47:44", redacted)
        self.assertNotIn("DE-AD-BE-EF-12-34", redacted)
        self.assertIn("192.168.x.x", redacted)
        self.assertIn("10.x.x.x", redacted)
        self.assertIn("172.20.x.x", redacted)
        self.assertNotIn("192.168.1.42", redacted)
        self.assertNotIn("10.0.12.7", redacted)
        self.assertNotIn("172.20.4.88", redacted)
        self.assertIn("[REDACTED_EMAIL]", redacted)
        self.assertNotIn("operator.test@example.com", redacted)
        self.assertIn("VID_2109&PID_0822", redacted)

        # Ensure redacted output passes OpenBridge public registry privacy patterns
        for pat in device_registry.PRIVATE:
            self.assertIsNone(pat.search(redacted), f"Private pattern {pat.pattern} still matched: {redacted}")

        # Recursive redaction for nested reports
        nested = bench.redact_data({"mac": "F8:5B:1B:01:47:44", "ips": ["192.168.0.10", "10.1.2.3"]})
        self.assertEqual(nested["mac"], "f8:5b:1b:xx:xx:xx")
        self.assertEqual(nested["ips"], ["192.168.x.x", "10.x.x.x"])

    def test_topology_tier_classification(self) -> None:
        root = "USB\\ROOT_HUB30\\4&100000&0&0"
        t1_u3 = "USB\\VID_2109&PID_0822\\5&100&0&1"
        t2_u3 = "USB\\VID_2109&PID_0822\\6&200&0&4"
        t1_u2 = "USB\\VID_2109&PID_2822\\5&100&0&2"
        t2_u2 = "USB\\VID_2109&PID_2822\\6&200&0&5"

        pnp = [
            {"InstanceId": root, "Parent": "PCI\\VEN_8086&DEV_A12F", "Present": True, "Status": "OK"},
            {"InstanceId": t1_u3, "Parent": root, "Present": True, "Status": "OK"},
            {"InstanceId": t2_u3, "Parent": t1_u3, "Present": True, "Status": "OK"},
            {"InstanceId": t1_u2, "Parent": root, "Present": True, "Status": "OK"},
            {"InstanceId": t2_u2, "Parent": t1_u2, "Present": True, "Status": "OK"},
            # Tier-1 direct USB3 storage (SSK DK204)
            {"InstanceId": "USB\\VID_0BDA&PID_9210\\0123456789AB", "Parent": t1_u3, "Present": True, "Status": "OK"},
            # Tier-1 composite USB2 ESP32-S3 -> MI_00 child
            {"InstanceId": "USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44", "Parent": t1_u2, "Present": True, "Status": "OK"},
            {
                "InstanceId": "USB\\VID_303A&PID_1001&MI_00\\7&AA&0&0000",
                "Parent": "USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44",
                "Present": True,
                "Status": "OK",
            },
            # Tier-2 CH340K
            {"InstanceId": "USB\\VID_1A86&PID_7523\\7&BB&0&2", "Parent": t2_u2, "Present": True, "Status": "OK"},
            # Outside device directly on host root hub
            {"InstanceId": "USB\\VID_046D&PID_0825\\LOCALCAM", "Parent": root, "Present": True, "Status": "OK"},
        ]
        topo = bench.analyze_vl822_topology(pnp)
        pmap, htiers = topo["parent_map"], topo["hub_tiers"]

        r_ssd = bench.classify_device_tier("USB\\VID_0BDA&PID_9210\\0123456789AB", pmap, htiers)
        self.assertTrue(r_ssd["under_kalea_hub"])
        self.assertEqual(r_ssd["tier"], "tier-1")
        self.assertEqual(r_ssd["hub_bus"], "USB3")
        self.assertEqual(r_ssd["hop_depth"], 1)

        r_esp_mi = bench.classify_device_tier("USB\\VID_303A&PID_1001&MI_00\\7&AA&0&0000", pmap, htiers)
        self.assertTrue(r_esp_mi["under_kalea_hub"])
        self.assertEqual(r_esp_mi["tier"], "tier-1")
        self.assertEqual(r_esp_mi["hub_bus"], "USB2")
        self.assertEqual(r_esp_mi["hop_depth"], 2)

        r_ch340 = bench.classify_device_tier("USB\\VID_1A86&PID_7523\\7&BB&0&2", pmap, htiers)
        self.assertTrue(r_ch340["under_kalea_hub"])
        self.assertEqual(r_ch340["tier"], "tier-2")
        self.assertEqual(r_ch340["hub_bus"], "USB2")

        r_out = bench.classify_device_tier("USB\\VID_046D&PID_0825\\LOCALCAM", pmap, htiers)
        self.assertFalse(r_out["under_kalea_hub"])
        self.assertEqual(r_out["tier"], "outside")

    def test_linux_probe_distinguishes_wsl_vhci_from_native_xhci(self) -> None:
        wsl_res = linux_probe.detect_linux_usb_environment(
            proc_version="Linux version 5.15.167.4-microsoft-standard-WSL2 (root@build)",
            sysfs_hcds=["vhci_hcd"],
            lsusb_tree="/:  Bus 01.Port 1: Dev 1, Class=root_hub, Driver=vhci_hcd/8p, 480M\n",
        )
        self.assertEqual(wsl_res["environment_label"], "WSL2_USBIP_DOWNSTREAM")
        self.assertFalse(wsl_res["is_native_linux_hub_test"])
        self.assertTrue(wsl_res["has_vhci_hcd"])
        self.assertTrue(wsl_res["is_wsl_kernel"])

        # vhci_hcd alone must still never be mislabelled as native xHCI
        vhci_only = linux_probe.detect_linux_usb_environment(
            proc_version="Linux version 6.6.0-custom",
            sysfs_hcds=["vhci_hcd"],
        )
        self.assertEqual(vhci_only["environment_label"], "WSL2_USBIP_DOWNSTREAM")
        self.assertFalse(vhci_only["is_native_linux_hub_test"])

        native_res = linux_probe.detect_linux_usb_environment(
            proc_version="Linux version 6.8.0-49-generic (buildd@lcy02-amd64-001)",
            sysfs_hcds=["xhci_hcd"],
            lsusb_tree="/:  Bus 02.Port 1: Dev 1, Class=root_hub, Driver=xhci_hcd/6p, 10000M\n",
        )
        self.assertEqual(native_res["environment_label"], "NATIVE_LINUX_XHCI")
        self.assertTrue(native_res["is_native_linux_hub_test"])
        self.assertTrue(native_res["has_xhci_hcd"])
        self.assertFalse(native_res["has_vhci_hcd"])

        # Verify synthetic sysfs VL822 HS-only fallback detection
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, files in {
                "usb1": {"product": "xHCI Host Controller", "speed": "480", "driver": "xhci_hcd"},
                "1-2": {"idVendor": "2109", "idProduct": "2822", "speed": "480", "maxchild": "4"},
                "1-2.4": {"idVendor": "2109", "idProduct": "2822", "speed": "480", "maxchild": "4"},
            }.items():
                d = root / name
                d.mkdir(parents=True, exist_ok=True)
                for k, v in files.items():
                    (d / k).write_text(v, encoding="utf-8")
            sysfs = linux_probe.probe_sysfs_usb(str(root))
            self.assertTrue(sysfs["cascade_detected"])
            self.assertTrue(sysfs["hs_only_fallback"])
            self.assertEqual(len(sysfs["vl822_hubs"]), 2)

    def test_pnputil_french_cp850_with_0xa0_and_english_parsing(self) -> None:
        # Simulate French Windows pnputil binary OEM CP850 output containing byte 0xa0 before ':'
        # and CP850 accented bytes (0x82 = 'é'), plus multiline Enfants with colon-bearing MAC serial.
        fr_cp850_stdout = (
            b"Utilitaire PnP Microsoft\r\n\r\n"
            b"ID d'instance\xa0:                 USB\\VID_2109&PID_0822\\5&1A2B3C4D&0&1\r\n"
            b"Description de l'appareil\xa0:     Concentrateur USB g\x82n\x82rique SuperSpeed\r\n"
            b"Nom de la classe\xa0:              USB\r\n"
            b"Statut\xa0:                        D\x82marr\x82\r\n"
            b"Parent\xa0:                        USB\\ROOT_HUB30\\4&100000&0&0\r\n"
            b"Enfants\xa0:                       USB\\VID_2109&PID_0822\\6&B2&0&4\r\n"
            b"                                USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44\r\n\r\n"
            b"ID d'instance\xa0:                 USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44\r\n"
            b"Description de l'appareil\xa0:     P\x82riph\x82rique USB composite\r\n"
            b"Statut\xa0:                        D\x82marr\x82\r\n"
            b"Parent\xa0:                        USB\\VID_2109&PID_0822\\5&1A2B3C4D&0&1\r\n"
        )
        fake_cp = subprocess.CompletedProcess(
            args=["pnputil", "/enum-devices", "/relations"],
            returncode=0,
            stdout=fr_cp850_stdout,
            stderr=b"",
        )
        with (
            mock.patch.object(bench.sys, "platform", "win32"),
            mock.patch.object(bench.subprocess, "run", return_value=fake_cp) as mock_run,
        ):
            res = bench._query_pnputil_vl822_summary()

        _, kwargs = mock_run.call_args
        self.assertTrue(kwargs.get("capture_output"))
        self.assertFalse(kwargs.get("text", False))
        self.assertTrue(res["ok"])
        self.assertEqual(res["vl822_block_count"], 1)
        self.assertEqual(len(res["vl822_devices"]), 1)
        dev = res["vl822_devices"][0]
        self.assertEqual(dev["instance_id"], "USB\\VID_2109&PID_0822\\5&1A2B3C4D&0&1")
        self.assertEqual(dev["device_description"], "Concentrateur USB générique SuperSpeed")
        self.assertEqual(dev["status"], "Démarré")
        self.assertTrue(dev["present"])
        self.assertEqual(dev["parent"], "USB\\ROOT_HUB30\\4&100000&0&0")
        self.assertEqual(
            dev["children"],
            [
                "USB\\VID_2109&PID_0822\\6&B2&0&4",
                "USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44",
            ],
        )

        # Verify English pnputil output parsing
        en_stdout = (
            b"Microsoft PnP Utility\r\n\r\n"
            b"Instance ID:                USB\\VID_2109&PID_2822\\5&1A2B3C4D&0&2\r\n"
            b"Device Description:         Generic USB Hub\r\n"
            b"Status:                     Started\r\n"
            b"Parent:                     USB\\ROOT_HUB30\\4&100000&0&0\r\n"
            b"Children:                   USB\\VID_2109&PID_2822\\6&B2&0&5\r\n"
        )
        fake_en_cp = subprocess.CompletedProcess(
            args=["pnputil", "/enum-devices", "/relations"],
            returncode=0,
            stdout=en_stdout,
            stderr=b"",
        )
        with (
            mock.patch.object(bench.sys, "platform", "win32"),
            mock.patch.object(bench.subprocess, "run", return_value=fake_en_cp),
        ):
            res_en = bench._query_pnputil_vl822_summary()

        self.assertTrue(res_en["ok"])
        self.assertEqual(res_en["vl822_block_count"], 1)
        dev_en = res_en["vl822_devices"][0]
        self.assertEqual(dev_en["instance_id"], "USB\\VID_2109&PID_2822\\5&1A2B3C4D&0&2")
        self.assertEqual(dev_en["device_description"], "Generic USB Hub")
        self.assertEqual(dev_en["status"], "Started")
        self.assertTrue(dev_en["present"])
        self.assertEqual(dev_en["parent"], "USB\\ROOT_HUB30\\4&100000&0&0")
        self.assertEqual(dev_en["children"], ["USB\\VID_2109&PID_2822\\6&B2&0&5"])

        # Verify None stdout never triggers TypeError
        fake_none_cp = subprocess.CompletedProcess(
            args=["pnputil", "/enum-devices", "/relations"],
            returncode=0,
            stdout=None,
            stderr=None,
        )
        with (
            mock.patch.object(bench.sys, "platform", "win32"),
            mock.patch.object(bench.subprocess, "run", return_value=fake_none_cp),
        ):
            res_none = bench._query_pnputil_vl822_summary()
        self.assertTrue(res_none["ok"])
        self.assertEqual(res_none["vl822_block_count"], 0)
        self.assertEqual(res_none["vl822_devices"], [])

    def test_pnputil_french_cp1252_real_bytes_and_ioctl_pyserial_enrichment(self) -> None:
        # Real French Windows 10 pnputil binary CP1252 output: 0xa0 = NBSP, 0xe9 = 'é'
        fr_cp1252_stdout = (
            b"Utilitaire PnP Microsoft\r\n\r\n"
            b"ID d'instance\xa0:                 USB\\VID_2109&PID_2822\\5&1A2B3C4D&0&8\r\n"
            b"Description de l'appareil\xa0:     Concentrateur USB g\xe9n\xe9rique\r\n"
            b"Nom de la classe\xa0:              USB\r\n"
            b"Statut\xa0:                        D\xe9but\r\n"
            b"Parent\xa0:                        USB\\ROOT_HUB30\\4&100000&0&0\r\n"
            b"Enfants\xa0:                       USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44\r\n"
            b"                                USB\\VID_1A86&PID_7522\\6&2B3C4D5E&0&3\r\n"
            b"                                USB\\VID_2109&PID_2822\\6&3C4D5E6F&0&4\r\n\r\n"
            b"ID d'instance\xa0:                 USB\\VID_2109&PID_2822\\6&3C4D5E6F&0&4\r\n"
            b"Description de l'appareil\xa0:     Concentrateur USB g\xe9n\xe9rique\r\n"
            b"Nom de la classe\xa0:              USB\r\n"
            b"Statut\xa0:                        D\xe9but\r\n"
            b"Parent\xa0:                        USB\\VID_2109&PID_2822\\5&1A2B3C4D&0&8\r\n\r\n"
            b"ID d'instance\xa0:                 USB\\VID_2109&PID_0822\\5&1A2B3C4D&0&1\r\n"
            b"Description de l'appareil\xa0:     Concentrateur USB g\xe9n\xe9rique SuperSpeed\r\n"
            b"Nom de la classe\xa0:              USB\r\n"
            b"Statut\xa0:                        D\xe9connect\xe9\r\n"
            b"Parent\xa0:                        USB\\ROOT_HUB30\\4&100000&0&0\r\n"
        )
        fake_cp = subprocess.CompletedProcess(
            args=["pnputil", "/enum-devices", "/relations"],
            returncode=0,
            stdout=fr_cp1252_stdout,
            stderr=b"",
        )
        with (
            mock.patch.object(bench.sys, "platform", "win32"),
            mock.patch.object(bench.subprocess, "run", return_value=fake_cp),
        ):
            summary = bench._query_pnputil_vl822_summary()

        self.assertTrue(summary["ok"])
        self.assertEqual(summary["vl822_block_count"], 3)
        by_iid = {d["instance_id"]: d for d in summary["vl822_devices"]}
        t1 = by_iid["USB\\VID_2109&PID_2822\\5&1A2B3C4D&0&8"]
        t2 = by_iid["USB\\VID_2109&PID_2822\\6&3C4D5E6F&0&4"]
        ghost_u3 = by_iid["USB\\VID_2109&PID_0822\\5&1A2B3C4D&0&1"]

        self.assertEqual(t1["device_description"], "Concentrateur USB générique")
        self.assertEqual(t1["status"], "Début")
        self.assertTrue(t1["present"])
        self.assertEqual(
            t1["children"],
            [
                "USB\\VID_303A&PID_1001\\F8:5B:1B:01:47:44",
                "USB\\VID_1A86&PID_7522\\6&2B3C4D5E&0&3",
                "USB\\VID_2109&PID_2822\\6&3C4D5E6F&0&4",
            ],
        )
        self.assertEqual(t2["status"], "Début")
        self.assertTrue(t2["present"])
        self.assertEqual(ghost_u3["status"], "Déconnecté")
        self.assertFalse(ghost_u3["present"])

        ioctl_hubs = [
            {
                "device_path": "\\\\?\\usb#vid_2109&pid_2822#5&1a2b3c4d&0&8#{f18a0e88-c30c-11d0-8815-00a0c906bed8}",
                "vid": "2109",
                "pid": "2822",
                "bus": "USB2",
                "bNbrPorts": 4,
                "hub_characteristics": bench.decode_hub_characteristics(0x00E9),
                "hub_is_bus_powered": False,
                "ports": [
                    {"port": 1, "connected": False, "is_hub": False, "vid": None, "pid": None, "negotiated_speed": "UNCONNECTED"},
                    {"port": 2, "connected": True, "is_hub": False, "vid": "303A", "pid": "1001", "negotiated_speed": "FS 12M", "max_power_ma": 500},
                    {"port": 3, "connected": True, "is_hub": False, "vid": "1A86", "pid": "7522", "negotiated_speed": "FS 12M", "max_power_ma": 98},
                    {
                        "port": 4,
                        "connected": True,
                        "is_hub": True,
                        "vid": "2109",
                        "pid": "2822",
                        "negotiated_speed": "HS 480M",
                        "v2_flags": {"ssp_capable_or_higher": True, "operating_ssp_or_higher": False},
                    },
                ],
            },
            {
                "device_path": "\\\\?\\usb#vid_2109&pid_2822#6&3c4d5e6f&0&4#{f18a0e88-c30c-11d0-8815-00a0c906bed8}",
                "vid": "2109",
                "pid": "2822",
                "bus": "USB2",
                "bNbrPorts": 4,
                "hub_characteristics": bench.decode_hub_characteristics(0x00E9),
                "hub_is_bus_powered": False,
                "ports": [],
            },
        ]
        fake_pyserial = [
            {
                "device": "COM15",
                "description": "Périphérique série USB (COM15)",
                "hwid": "USB VID:PID=303A:1001 SER=F8:5B:1B:01:47:44 LOCATION=1-8.2:x.0",
                "vid": "303A",
                "pid": "1001",
                "serial_number": "F8:5B:1B:01:47:44",
                "manufacturer": "Espressif",
                "location": "1-8.2:x.0",
            },
            {
                "device": "COM18",
                "description": "USB-SERIAL CH340 (COM18)",
                "hwid": "USB VID:PID=1A86:7522 LOCATION=1-8.3",
                "vid": "1A86",
                "pid": "7522",
                "serial_number": None,
                "manufacturer": "wch.cn",
                "location": "1-8.3",
            },
        ]

        # Case 1: PowerShell PnP returns empty, pnputil CP1252 + IOCTL + pyserial recover full topology & COMs
        with (
            mock.patch.object(bench.sys, "platform", "win32"),
            mock.patch.object(bench, "_query_windows_pnp_usb_tree", return_value=([], {"ok": False, "rc": -1})),
            mock.patch.object(bench.subprocess, "run", return_value=fake_cp),
            mock.patch.object(bench, "_probe_win32_usb_hub_ioctls", return_value=ioctl_hubs),
            mock.patch.object(bench, "_list_serial_ports_dynamic", return_value=(fake_pyserial, True)),
        ):
            topo = bench.probe_vl822_topology()
            inv = bench.inventory_downstream_ports(topo)

        self.assertTrue(topo["hub_detected"])
        self.assertTrue(topo["cascade_detected"])
        self.assertTrue(topo["hs_only_fallback"])
        self.assertEqual(topo["negotiated_mode"], "HS_ONLY_USB2")
        self.assertEqual(topo["counts"]["present_pid_2822_usb2"], 2)
        self.assertEqual(topo["counts"]["ghost_pid_0822_usb3"], 1)
        self.assertFalse(any(a["code"] == "VL822_PNP_STATUS_DEGRADED" for a in topo["anomalies"]))
        self.assertEqual(inv["total_downstream"], 2)
        self.assertEqual(inv["tier_1_count"], 2)
        self.assertEqual({p["com_port"] for p in inv["com_ports"]}, {"COM15", "COM18"})

        # Case 2: Both PowerShell PnP and pnputil fail -> IOCTL + pyserial still recover cascade & COMs
        with (
            mock.patch.object(bench, "_query_windows_pnp_usb_tree", return_value=([], {"ok": False, "rc": -1})),
            mock.patch.object(bench, "_query_pnputil_vl822_summary", return_value={"ok": False, "rc": 1}),
            mock.patch.object(bench, "_probe_win32_usb_hub_ioctls", return_value=ioctl_hubs),
            mock.patch.object(bench, "_list_serial_ports_dynamic", return_value=(fake_pyserial, True)),
        ):
            topo_ioctl = bench.probe_vl822_topology()
            inv_ioctl = bench.inventory_downstream_ports(topo_ioctl)

        self.assertTrue(topo_ioctl["hub_detected"])
        self.assertTrue(topo_ioctl["cascade_detected"])
        self.assertTrue(topo_ioctl["hs_only_fallback"])
        self.assertEqual(len(topo_ioctl["vl822_nodes"]), 2)
        self.assertEqual(inv_ioctl["total_downstream"], 2)
        self.assertEqual({p["com_port"] for p in inv_ioctl["com_ports"]}, {"COM15", "COM18"})

        # Verify PowerShell PnP query forces UTF-8 console output encoding, filtered classes, and 15s timeout
        fake_ps_cp = subprocess.CompletedProcess(args=["powershell"], returncode=0, stdout=b"[]", stderr=b"")
        with (
            mock.patch.object(bench.sys, "platform", "win32"),
            mock.patch.object(bench.subprocess, "run", return_value=fake_ps_cp) as mock_ps,
        ):
            rows, meta = bench._query_windows_pnp_usb_tree()
        ps_cmd = mock_ps.call_args[0][0][-1]
        self.assertEqual(rows, [])
        self.assertTrue(meta["ok"])
        self.assertIn("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8", ps_cmd)
        self.assertIn(
            "Get-PnpDevice -PresentOnly -Class USB,Ports,USBDevice,DiskDrive,SCSIAdapter,WPD,Camera,AudioEndpoint",
            ps_cmd,
        )
        self.assertEqual(mock_ps.call_args.kwargs.get("timeout"), 15)

    def test_crowpanel_v5_sealed_through_hub_and_auth_failure(self) -> None:
        test_psk = "openbridge-kalea-v5-test-psk-0123456789"
        wrong_psk = "wrong-crowpanel-psk-9876543210-abcdef"

        class _FakeSealedSession:
            PREFIX = b"V5SEALED_MOCK_HEADER_001"

            def __init__(self) -> None:
                self.bytes_sent = 0
                self.bytes_received = 0

            def seal(self, plain: bytes) -> bytes:
                self.bytes_sent += len(plain)
                return self.PREFIX + plain

            def open(self, record: bytes) -> bytes:
                if not record.startswith(self.PREFIX):
                    raise ValueError("bad mock sealed prefix")
                plain = record[len(self.PREFIX) :]
                self.bytes_received += len(plain)
                return plain

        class _FakeSealedMod:
            class SealedError(Exception):
                pass

            @staticmethod
            def psk_from_token(token: str) -> bytes:
                return hashlib.sha256(token.encode("utf-8")).digest()

            @staticmethod
            def answer_b(psk32: bytes, aid: bytes, m1: bytes) -> tuple[bytes, bytes]:
                return psk32, b"\x22" * 48

            @staticmethod
            def finish_b(psk32: bytes, aid: bytes, st: bytes, m3: bytes) -> _FakeSealedSession:
                return _FakeSealedSession()

        class _FakeCrowPanelSerial:
            def __init__(self, agent_psk: str, agent_id: str = "CROWPANEL-43") -> None:
                self.agent_psk = agent_psk
                self.agent_id = agent_id
                self.agent_nonce = "a1b2c3d4e5f60718293a4b5c6d7e8f90"
                self.timeout = 0.05
                self.dtr = False
                self.rts = False
                self.is_open = True
                self._lock = threading.Lock()
                self._cv = threading.Condition(self._lock)
                self._out = bytearray()
                self._in = bytearray()
                self._state = "wait_challenge"
                self._sealed = _FakeSealedSession()
                self.received_devices: list[dict] = []
                self._emit_boot_and_hello()

            def _emit_boot_and_hello(self) -> None:
                hello = {
                    "jsonrpc": "2.0",
                    "method": "agent.hello",
                    "params": {
                        "agent_id": self.agent_id,
                        "agent_nonce": self.agent_nonce,
                        "version": "4.2",
                        "arch": "esp32s3",
                        "sealed": "v5",
                    },
                }
                banner = (
                    b"ESP-ROM:esp32s3\r\n"
                    b"OB-DIAG v5 selftest: ok (x25519+hkdf+xchacha20)\r\n"
                    b"OB-SER-SYNC\r\n"
                )
                with self._cv:
                    self._out.extend(banner + windows_bridge.frame(hello))
                    self._cv.notify_all()

            @property
            def in_waiting(self) -> int:
                with self._lock:
                    return len(self._out)

            def reset_input_buffer(self) -> None:
                pass

            def read(self, n: int = 1) -> bytes:
                with self._cv:
                    if not self._out:
                        self._cv.wait(timeout=0.02)
                    if not self._out:
                        return b""
                    data = bytes(self._out[:n])
                    del self._out[:n]
                    return data

            def write(self, data: bytes) -> int:
                with self._cv:
                    self._in.extend(data)
                    self._process_frames_locked()
                    self._cv.notify_all()
                return len(data)

            def flush(self) -> None:
                pass

            def close(self) -> None:
                self.is_open = False
                with self._cv:
                    self._cv.notify_all()

            def _process_frames_locked(self) -> None:
                while len(self._in) >= 4:
                    (flen,) = struct.unpack("!I", self._in[:4])
                    if len(self._in) < 4 + flen:
                        break
                    payload = bytes(self._in[4 : 4 + flen])
                    del self._in[: 4 + flen]
                    if self._state == "sealed_rpc":
                        req = json.loads(self._sealed.open(payload).decode("utf-8"))
                        method = req.get("method")
                        rid = req.get("id")
                        if method == "sys.ping":
                            res = {"ok": True, "uptime_ms": 42000}
                        elif method == "sys.diag":
                            res = {"v5_selftest": "ok", "heap_free": 192000}
                        elif method == "panel.info":
                            res = {
                                "fw": "ob-crowpanel-0.2",
                                "transport": "serial",
                                "features": ["tiles", "devices", "confirm"],
                            }
                        elif method == "panel.set_devices":
                            self.received_devices = list((req.get("params") or {}).get("devices") or [])
                            res = {"ok": True, "count": len(self.received_devices)}
                        elif method == "panel.set_tiles":
                            res = {"ok": True}
                        else:
                            res = {"ok": False}
                        rec = self._sealed.seal(json.dumps({"jsonrpc": "2.0", "id": rid, "result": res}).encode("utf-8"))
                        self._out.extend(struct.pack("!I", len(rec)) + rec)
                        continue

                    msg = json.loads(payload.decode("utf-8"))
                    method = msg.get("method")
                    params = msg.get("params") or {}
                    if self._state == "wait_challenge" and method == "auth.challenge":
                        master_nonce = params["master_nonce"]
                        mac = hmac.new(
                            self.agent_psk.encode("utf-8"),
                            (self.agent_nonce + master_nonce + self.agent_id).encode("utf-8"),
                            hashlib.sha256,
                        ).hexdigest()
                        self._out.extend(
                            windows_bridge.frame({
                                "jsonrpc": "2.0",
                                "method": "auth.response",
                                "params": {"agent_id": self.agent_id, "hmac": mac},
                            })
                        )
                        self._state = "wait_confirm"
                    elif self._state == "wait_confirm" and method == "auth.confirm":
                        self._out.extend(
                            windows_bridge.frame({
                                "jsonrpc": "2.0",
                                "method": "sealed.hello",
                                "params": {"m": (b"\x11" * 48).hex()},
                            })
                        )
                        self._state = "wait_sealed_answer"
                    elif self._state == "wait_sealed_answer" and method == "sealed.answer":
                        self._out.extend(
                            windows_bridge.frame({
                                "jsonrpc": "2.0",
                                "method": "sealed.finish",
                                "params": {"m": (b"\x33" * 32).hex()},
                            })
                        )
                        self._state = "sealed_rpc"

        fake_inv = {
            "com_ports": [
                {
                    "com_port": "COM18",
                    "vid": "1A86",
                    "pid": "7522",
                    "tier": "tier-1",
                    "hub_bus": "USB2",
                    "pyserial_location": "1-8.3",
                }
            ]
        }

        # Case 1: Successful v5 sealed handshake + ping + panel.info + exec.run security refusal
        fake_ser_ok = _FakeCrowPanelSerial(agent_psk=test_psk)
        with (
            mock.patch.object(windows_bridge, "sealed", _FakeSealedMod),
            mock.patch.object(bench, "_open_serial_port", return_value=fake_ser_ok),
            mock.patch.object(bench, "_discover_crowpanel_psks", return_value=([("vault:windows-bridge-psk", test_psk)], [])),
        ):
            res_ok = bench.bench_crowpanel_v5_through_hub(
                inventory=fake_inv,
                ping_count=5,
                passive_wait_s=1.0,
                handshake_timeout_s=5.0,
            )

        self.assertTrue(res_ok["ok"], res_ok)
        self.assertFalse(res_ok["auth_blocked"])
        self.assertEqual(res_ok["handshake"]["agent_id"], "CROWPANEL-43")
        self.assertEqual(res_ok["handshake"]["channel"], "sealed")
        self.assertTrue(res_ok["handshake"]["v5_selftest"]["passed"])
        self.assertEqual(res_ok["ping"]["n"], 5)
        self.assertIsNotNone(res_ok["ping"]["p50_ms"])
        self.assertIsNotNone(res_ok["ping"]["p95_ms"])
        self.assertIsNotNone(res_ok["ping"]["max_ms"])
        self.assertEqual(res_ok["panel_info"]["fw"], "ob-crowpanel-0.2")
        self.assertEqual(res_ok["panel_info"]["transport"], "serial")
        self.assertIn("devices", res_ok["panel_info"]["features"])
        self.assertTrue(res_ok["security_exec_refusal"]["blocked"])
        self.assertTrue(res_ok["security_exec_refusal"]["exec_run_blocked"])
        self.assertTrue(res_ok["security_exec_refusal"]["run_job_blocked"])

        # Case 2: Mismatched PSK -> honest auth error + raw OB-DIAG & agent.hello capture, never fabricated ok
        fake_ser_bad = _FakeCrowPanelSerial(agent_psk=wrong_psk)
        with (
            mock.patch.object(windows_bridge, "sealed", _FakeSealedMod),
            mock.patch.object(bench, "_open_serial_port", return_value=fake_ser_bad),
            mock.patch.object(bench, "_discover_crowpanel_psks", return_value=([("vault:windows-bridge-psk", test_psk)], [])),
        ):
            res_bad = bench.bench_crowpanel_v5_through_hub(
                inventory=fake_inv,
                ping_count=5,
                passive_wait_s=1.0,
                handshake_timeout_s=3.0,
            )

        self.assertFalse(res_bad["ok"])
        self.assertTrue(res_bad["auth_blocked"])
        self.assertIn("authentication", (res_bad["error"] or "").lower())
        self.assertTrue(res_bad["raw_capture"]["ob_ser_sync_seen"])
        self.assertTrue(res_bad["raw_capture"]["v5_selftest"]["passed"])
        self.assertEqual(res_bad["raw_capture"]["agent_hello"]["params"]["agent_id"], "CROWPANEL-43")
        self.assertEqual(res_bad["raw_capture"]["agent_hello"]["params"]["sealed"], "v5")

        # Case 3: No local PSK -> honest BridgeAuthError + raw capture preserved
        fake_ser_nopsk = _FakeCrowPanelSerial(agent_psk=test_psk)
        with (
            mock.patch.object(bench, "_open_serial_port", return_value=fake_ser_nopsk),
            mock.patch.object(bench, "_discover_crowpanel_psks", return_value=([], ["vault_unavailable"])),
        ):
            res_nopsk = bench.bench_crowpanel_v5_through_hub(
                inventory=fake_inv,
                passive_wait_s=1.0,
            )

        self.assertFalse(res_nopsk["ok"])
        self.assertTrue(res_nopsk["auth_blocked"])
        self.assertEqual(res_nopsk["error_type"], "BridgeAuthError")
        self.assertTrue(res_nopsk["raw_capture"]["ob_ser_sync_seen"])
        self.assertEqual(res_nopsk["raw_capture"]["agent_hello"]["params"]["agent_id"], "CROWPANEL-43")

    def test_airgradient_serial_telemetry_redaction_and_parsing(self) -> None:
        sample_stream = (
            "AirGradient ONE I-9PSL ESP32-C3 Firmware Version: 3.1.4\r\n"
            "Device MAC F8:5B:1B:01:47:44 local=192.168.1.77 token=ag_secret_999\r\n"
            'Configuration: {"model":"I-9PSL","country":"FR","disableCloudConnection":true,"serialno":"f85b1b014744","api_key":"topsecret123"}\r\n'
            'Payload: {"wifi":-51,"rco2":642,"pm02":5,"pm01":3,"pm10":7,"atmp":22.6,"rhum":44,"tvocIndex":108,"noxIndex":1,"ip":"192.168.1.77"}\r\n'
        ).encode("utf-8")

        class _FakeAirGradientSerial:
            def __init__(self, payload: bytes) -> None:
                self._buf = bytearray(payload)
                self.is_open = True

            @property
            def in_waiting(self) -> int:
                return len(self._buf)

            def read(self, n: int = 1) -> bytes:
                if not self._buf:
                    return b""
                out = bytes(self._buf[:n])
                del self._buf[:n]
                return out

            def close(self) -> None:
                self.is_open = False

        fake_inv = {
            "com_ports": [
                {
                    "com_port": "COM15",
                    "vid": "303A",
                    "pid": "1001",
                    "tier": "tier-1",
                    "hub_bus": "USB2",
                    "pyserial_location": "1-8.2:x.0",
                }
            ]
        }
        with mock.patch.object(bench, "_open_serial_port", return_value=_FakeAirGradientSerial(sample_stream)):
            res = bench.bench_airgradient_serial_through_hub(inventory=fake_inv, capture_s=0.35)

        self.assertTrue(res["ok"])
        self.assertTrue(res["open_ok"])
        self.assertTrue(res["telemetry_received"])
        self.assertEqual(res["model_identification"]["mcu"], "ESP32-C3")
        self.assertEqual(res["model_identification"]["model"], "AirGradient ONE I-9PSL")
        self.assertEqual(res["model_identification"]["firmware_version"], "3.1.4")
        self.assertIs(res["local_connection_status"]["disableCloudConnection"], True)
        self.assertEqual(res["local_connection_status"]["mode"], "local_only")
        self.assertEqual(res["local_connection_status"]["wifi_rssi_dbm"], -51)
        for sensor in ("co2", "pm25", "pm1", "pm10", "temperature", "humidity", "tvoc", "nox"):
            self.assertIn(sensor, res["active_sensors"])
        self.assertEqual(res["latest_measurements"]["co2_ppm"], 642)
        self.assertEqual(res["latest_measurements"]["pm25_ugm3"], 5)

        serialized = json.dumps(res)
        self.assertNotIn("F8:5B:1B:01:47:44", serialized)
        self.assertNotIn("f85b1b014744", serialized)
        self.assertNotIn("192.168.1.77", serialized)
        self.assertNotIn("ag_secret_999", serialized)
        self.assertNotIn("topsecret123", serialized)
        self.assertIn("f85b1bxxxxxx", serialized)
        self.assertIn("[REDACTED]", serialized)
        for pat in device_registry.PRIVATE:
            self.assertIsNone(pat.search(serialized), f"Private pattern {pat.pattern} leaked in AirGradient report")

    def test_interdevice_correlation_routing_and_cli_mode(self) -> None:
        fake_topo = {
            "hub_detected": True,
            "cascade_detected": True,
            "hs_only_fallback": False,
            "negotiated_mode": "SS_5G",
            "parent_map": {},
            "hub_tiers": {},
            "_pnp_rows": [],
        }
        fake_inv = {
            "com_ports": [
                {"com_port": "COM15", "vid": "303A", "pid": "1001", "tier": "tier-1", "hub_bus": "USB2"},
                {"com_port": "COM18", "vid": "1A86", "pid": "7522", "tier": "tier-1", "hub_bus": "USB2"},
            ],
            "all_downstream": [
                {"vid": "303A", "pid": "1001", "friendly_name": "AirGradient ONE", "category": "serial", "tier": "tier-1", "hub_bus": "USB2", "com_port": "COM15"},
                {"vid": "1A86", "pid": "7522", "friendly_name": "CrowPanel-43", "category": "serial", "tier": "tier-1", "hub_bus": "USB2", "com_port": "COM18"},
                {"vid": "0BDA", "pid": "9210", "friendly_name": "SSK DK204 NVMe", "category": "storage_uas", "tier": "tier-1", "hub_bus": "USB3", "negotiated_speed": "SS 5G"},
                {"vid": "EBA4", "pid": "6579", "friendly_name": "UGREEN Camera 4K", "category": "camera", "tier": "tier-1", "hub_bus": "USB3", "negotiated_speed": "SS 5G"},
                {"vid": "1B1C", "pid": "0A88", "friendly_name": "CORSAIR HS80", "category": "audio", "tier": "tier-2", "hub_bus": "USB2"},
            ],
        }
        fake_ob_live = {
            "checks": {
                "devices_list": {
                    "ok": True,
                    "json": {
                        "devices": [
                            {"id": "freebox-v7", "name": "Freebox v7", "kind": "router", "state": "online", "model": "Freebox Delta v7"},
                            {"id": "phh-treble-relay", "name": "Phh-Treble Companion", "kind": "android", "state": "online", "transport": "relay"},
                            {"id": "airgradient-one", "name": "AirGradient ONE", "kind": "sensor", "state": "online"},
                        ]
                    },
                },
                "devices_discover": {"ok": True, "json": {"discovered": []}},
            }
        }
        fake_ag = {
            "ok": True,
            "local_connection_status": {"mode": "local_only", "disableCloudConnection": True},
            "latest_measurements": {"co2_ppm": 610},
        }

        class _MockPanel:
            def __init__(self) -> None:
                self.pushed: list[dict] = []

            def set_devices(self, devices: list[dict], title: str | None = None) -> dict:
                self.pushed = list(devices)
                return {"ok": True, "count": len(devices), "title": title}

            def set_tiles(self, title: str, tiles: list[dict]) -> dict:
                return {"ok": True, "count": len(tiles)}

        mock_panel = _MockPanel()

        def _fake_cp_bench(**kwargs):
            cb = kwargs.get("post_connect_fn")
            info = {"fw": "ob-crowpanel-0.2", "transport": "serial", "features": ["tiles", "devices"]}
            if cb is not None:
                cb(mock_panel, info)
            return {
                "ok": True,
                "auth_blocked": False,
                "handshake": {"ok": True, "agent_id": "CROWPANEL-43", "channel": "sealed"},
                "panel_info": {"fw": "ob-crowpanel-0.2", "transport": "serial", "features": ["tiles", "devices"]},
            }

        with mock.patch.object(bench, "bench_crowpanel_v5_through_hub", side_effect=_fake_cp_bench):
            res = bench.bench_interdevice_through_hub(
                topology=fake_topo,
                inventory=fake_inv,
                openbridge_live=fake_ob_live,
                airgradient_result=fake_ag,
            )

        self.assertTrue(res["ok"])
        self.assertTrue(res["routing_test"]["ok"])
        self.assertEqual(res["routing_test"]["method_used"], "panel.set_devices")
        self.assertEqual(res["routing_test"]["response"]["ok"], True)

        ids = {d["id"] for d in res["correlated_devices"]}
        for expected_id in ("freebox-v7", "phh-treble-relay", "airgradient-one", "crowpanel-43", "ssk-dk204", "ugreen-cam-4k", "corsair-hs80"):
            self.assertIn(expected_id, ids)
        ag_corr = next(d for d in res["correlated_devices"] if d["id"] == "airgradient-one")
        self.assertTrue(ag_corr["via_kalea_hub"])
        self.assertIn("kalea_hub_usb", ag_corr["sources"])
        self.assertIn("devices_list", ag_corr["sources"])
        self.assertGreaterEqual(len(mock_panel.pushed), 7)
        self.assertEqual(mock_panel.pushed[0]["id"], "kalea-vl822-hub")

        # Verify CLI --mode interdevice wires all sections cleanly
        buf = io.StringIO()
        with (
            mock.patch.object(bench, "probe_vl822_topology", return_value=fake_topo),
            mock.patch.object(bench, "inventory_downstream_ports", return_value=fake_inv),
            mock.patch.object(bench, "bench_openbridge_live_through_hub", return_value=fake_ob_live),
            mock.patch.object(bench, "bench_airgradient_serial_through_hub", return_value=fake_ag),
            mock.patch.object(bench, "bench_crowpanel_v5_through_hub", side_effect=_fake_cp_bench),
            contextlib.redirect_stdout(buf),
        ):
            rc = bench.main(["--mode", "interdevice"])
        self.assertEqual(rc, 0)
        cli_report = json.loads(buf.getvalue())
        for key in ("topology", "downstream_inventory", "openbridge_live", "airgradient_serial", "crowpanel_v5", "interdevice"):
            self.assertIn(key, cli_report)
        self.assertTrue(cli_report["interdevice"]["ok"])

    def test_selftest_passes(self) -> None:
        buf_win = io.StringIO()
        with contextlib.redirect_stdout(buf_win):
            res_win = bench.selftest()
        self.assertEqual(res_win["selftest"], "pass")
        self.assertTrue(res_win["hs_fallback_detected"])

        buf_cli = io.StringIO()
        with contextlib.redirect_stdout(buf_cli):
            rc_win = bench.main(["--selftest"])
        self.assertEqual(rc_win, 0)

        buf_lin = io.StringIO()
        with contextlib.redirect_stdout(buf_lin):
            res_lin = linux_probe.selftest()
        self.assertEqual(res_lin["selftest"], "pass")

        buf_lin_cli = io.StringIO()
        with contextlib.redirect_stdout(buf_lin_cli):
            rc_lin = linux_probe.main(["--selftest"])
        self.assertEqual(rc_lin, 0)


if __name__ == "__main__":
    unittest.main()
