#!/usr/bin/env python3
"""Pure-stdlib unittest suite for scripts_w6/device_monitor.py.

Fast, zero real hardware or network calls, cross-platform (Windows + POSIX,
Python 3.9 through 3.14).
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Ensure workspace root is importable whether invoked directly or via unittest discover
_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts_w6 import device_monitor as dm


class TestRedactDetails(unittest.TestCase):
    def test_strips_sensitive_keys_recursively_and_truncates_strings(self) -> None:
        long_val = "x" * 400
        raw = {
            "local_key": "super_secret_tuya_key",
            "password": "my_password",
            "secret": "top_secret",
            "token": "jwt_token",
            "network_key": [1, 2, 3],
            "api_key": "abc-123",
            "nested": {
                "tuya_local_key": "nested_secret",
                "mqttPassword": "nope",
                "safe_metric": 42,
                "deep_list": [
                    {"auth_token": "strip_me", "model": "TS011F"},
                    long_val,
                ],
            },
            "lqi": 148,
            "note": long_val,
        }

        cleaned = dm.redact_details(raw)

        for forbidden in ("local_key", "password", "secret", "token", "network_key", "api_key"):
            self.assertNotIn(forbidden, cleaned)

        self.assertEqual(cleaned["lqi"], 148)
        self.assertLessEqual(len(cleaned["note"]), 240)
        self.assertTrue(cleaned["note"].endswith("..."))

        nested = cleaned["nested"]
        self.assertNotIn("tuya_local_key", nested)
        self.assertNotIn("mqttPassword", nested)
        self.assertEqual(nested["safe_metric"], 42)
        self.assertEqual(nested["deep_list"][0], {"model": "TS011F"})
        self.assertLessEqual(len(nested["deep_list"][1]), 240)

    def test_none_returns_empty_dict(self) -> None:
        self.assertEqual(dm.redact_details(None), {})


class TestClassifyOsError(unittest.TestCase):
    def test_known_network_errors(self) -> None:
        self.assertEqual(dm.classify_os_error(ConnectionRefusedError(111, "refused")), "connection_refused")
        self.assertEqual(dm.classify_os_error(OSError(10061, "win refused")), "connection_refused")
        self.assertEqual(dm.classify_os_error(TimeoutError("timed out")), "tcp_timeout")
        self.assertEqual(dm.classify_os_error(socket.timeout("timed out")), "tcp_timeout")
        self.assertEqual(dm.classify_os_error(ConnectionResetError(104, "reset")), "connection_reset")
        self.assertEqual(dm.classify_os_error(OSError(10054, "win reset")), "connection_reset")
        self.assertEqual(dm.classify_os_error(OSError(113, "no route")), "host_unreachable")
        self.assertEqual(dm.classify_os_error(OSError(10065, "win host unreach")), "host_unreachable")
        self.assertEqual(dm.classify_os_error(OSError(101, "net unreach")), "network_unreachable")
        self.assertEqual(dm.classify_os_error(OSError(10051, "win net unreach")), "network_unreachable")
        self.assertEqual(dm.classify_os_error(EOFError("eof")), "socket_closed_eof")

    def test_generic_os_and_non_os_errors(self) -> None:
        self.assertEqual(dm.classify_os_error(OSError(22, "invalid")), "oserror_22")
        self.assertEqual(dm.classify_os_error(ValueError("bad")), "valueerror")


class TestAppendEvent(unittest.TestCase):
    def test_writes_valid_single_line_jsonl_and_rotates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "events.jsonl"
            rec = dm.append_event(
                "OFFLINE",
                category="tuya",
                device="Living Room Plug",
                device_id="bf123456",
                target="192.168.1.50:6668",
                reason="tcp_timeout",
                prev_state="online",
                downtime_s=12.34,
                details={"local_key": "DO_NOT_LOG", "latency_ms": 2001.2},
                now_ts=1700000000.5,
                log_path=log_path,
                max_bytes=500,
                backup_count=2,
            )
            self.assertIsNotNone(rec)
            assert rec is not None
            self.assertEqual(rec["downtime_s"], 12.3)
            self.assertNotIn("local_key", rec["details"])
            self.assertTrue(rec["ts"].endswith("Z"))

            raw_lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(raw_lines), 1)
            parsed = json.loads(raw_lines[0])
            self.assertEqual(parsed["event"], "OFFLINE")
            self.assertNotIn("DO_NOT_LOG", raw_lines[0])

            # Trigger multiple rotations with small max_bytes
            for idx in range(10):
                dm.append_event(
                    "DEVICE_EVENT",
                    category="zigbee",
                    device=f"sensor_{idx}",
                    device_id=f"0x00{idx}",
                    target="zigbee2mqtt/bridge/event",
                    reason="device_announce",
                    details={"seq": idx, "pad": "a" * 80},
                    log_path=log_path,
                    max_bytes=400,
                    backup_count=2,
                )

            self.assertTrue(log_path.exists())
            self.assertTrue(Path(f"{log_path}.1").exists())
            self.assertTrue(Path(f"{log_path}.2").exists())
            self.assertFalse(Path(f"{log_path}.3").exists())

    def test_never_raises_on_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "locked.jsonl"
            with mock.patch("builtins.open", side_effect=PermissionError("Access denied")):
                res = dm.append_event(
                    "OFFLINE",
                    category="service",
                    device="mosquitto",
                    device_id="mosquitto",
                    target="127.0.0.1:1883",
                    reason="connection_refused",
                    log_path=log_path,
                )
            self.assertIsNone(res)


class TestStateTracker(unittest.TestCase):
    def test_antiflap_offline_and_online_downtime(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "monitor_state.json"
            log_path = Path(tmp) / "events.jsonl"
            tracker = dm.StateTracker(state_path=state_path, events_log_path=log_path)

            # Establish healthy baseline at t=1000
            ev0 = tracker.record_success(
                "tuya:dev1",
                category="tuya",
                device="Hall Plug",
                device_id="dev1",
                target="192.168.1.20:6668",
                metadata={"model": "SP10", "lqi": 120, "battery": 95, "voltage": 3010},
                now_ts=1000.0,
            )
            self.assertIsNone(ev0)

            # Single transient failure blip at t=1015 -> ignored (threshold=2)
            blip = tracker.record_failure(
                "tuya:dev1",
                category="tuya",
                device="Hall Plug",
                device_id="dev1",
                target="192.168.1.20:6668",
                reason="tcp_timeout",
                offline_threshold=2,
                now_ts=1015.0,
            )
            self.assertIsNone(blip)
            self.assertEqual(tracker.get_entity("tuya:dev1")["state"], "online")

            # Recovery clears fail_count
            rec_ok = tracker.record_success(
                "tuya:dev1",
                category="tuya",
                device="Hall Plug",
                device_id="dev1",
                target="192.168.1.20:6668",
                now_ts=1030.0,
            )
            self.assertIsNone(rec_ok)
            self.assertEqual(tracker.get_entity("tuya:dev1")["fail_count"], 0)

            # Two consecutive failures at t=1100 and t=1115 -> confirms OFFLINE
            f1 = tracker.record_failure(
                "tuya:dev1",
                category="tuya",
                device="Hall Plug",
                device_id="dev1",
                target="192.168.1.20:6668",
                reason="tcp_timeout",
                offline_threshold=2,
                now_ts=1100.0,
            )
            self.assertIsNone(f1)

            f2 = tracker.record_failure(
                "tuya:dev1",
                category="tuya",
                device="Hall Plug",
                device_id="dev1",
                target="192.168.1.20:6668",
                reason="tcp_timeout",
                offline_threshold=2,
                now_ts=1115.0,
            )
            self.assertIsNotNone(f2)
            assert f2 is not None
            self.assertEqual(f2["event"], "OFFLINE")
            self.assertEqual(f2["prev_state"], "online")
            self.assertEqual(f2["details"]["first_failure_utc"], dm.format_utc_iso(1100.0))
            self.assertEqual(f2["details"]["last_seen_s_ago"], 85.0)
            self.assertEqual(f2["details"]["lqi"], 120)
            self.assertEqual(f2["details"]["battery"], 95)
            self.assertEqual(f2["details"]["voltage"], 3010)
            self.assertEqual(f2["details"]["model"], "SP10")

            # Recovery at t=1160.5 -> exact downtime from first_fail_ts (1100.0) = 60.5s
            back = tracker.record_success(
                "tuya:dev1",
                category="tuya",
                device="Hall Plug",
                device_id="dev1",
                target="192.168.1.20:6668",
                reason="tcp_ok",
                now_ts=1160.5,
            )
            self.assertIsNotNone(back)
            assert back is not None
            self.assertEqual(back["event"], "ONLINE")
            self.assertEqual(back["prev_state"], "offline")
            self.assertEqual(back["downtime_s"], 60.5)

            # Verify atomic reload from monitor_state.json
            reloaded = dm.StateTracker(state_path=state_path, events_log_path=log_path)
            self.assertEqual(reloaded.get_entity("tuya:dev1")["state"], "online")


class TestBootGapAndPowerEvents(unittest.TestCase):
    def test_record_boot_gap_classifications(self) -> None:
        cases = [
            ({"event_id": 41, "provider": "Microsoft-Windows-Kernel-Power"}, "POWER_LOSS"),
            ({"event_id": 6008, "provider": "EventLog"}, "POWER_LOSS"),
            ({"event_id": 1074, "provider": "User32"}, "RESTART"),
            ({"event_id": 1, "provider": "Microsoft-Windows-Power-Troubleshooter"}, "WAKE"),
            (None, "BOOT"),
        ]
        for boot_info, expected_event in cases:
            with self.subTest(expected=expected_event):
                with tempfile.TemporaryDirectory() as tmp:
                    tracker = dm.StateTracker(
                        state_path=Path(tmp) / "state.json",
                        events_log_path=Path(tmp) / "events.jsonl",
                    )
                    tracker.touch_heartbeat(now_ts=1000.0)
                    ev = tracker.record_boot_gap(
                        now_ts=1305.4,
                        boot_event_info=boot_info,
                        gap_threshold_s=60.0,
                    )
                    self.assertIsNotNone(ev)
                    assert ev is not None
                    self.assertEqual(ev["event"], expected_event)
                    self.assertEqual(ev["category"], "power")
                    self.assertEqual(ev["downtime_s"], 305.4)

    def test_record_boot_gap_ignores_short_gap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tracker = dm.StateTracker(
                state_path=Path(tmp) / "state.json",
                events_log_path=Path(tmp) / "events.jsonl",
            )
            tracker.touch_heartbeat(now_ts=1000.0)
            ev = tracker.record_boot_gap(now_ts=1030.0, gap_threshold_s=60.0)
            self.assertIsNone(ev)

    def test_parse_power_events_json_variants(self) -> None:
        # List of events
        list_json = json.dumps(
            [
                {
                    "Id": 41,
                    "ProviderName": "Microsoft-Windows-Kernel-Power",
                    "TimeCreated": "2026-12-24T10:00:00.0000000Z",
                    "Message": "The system has rebooted without cleanly shutting down first.",
                },
                {
                    "Id": 1074,
                    "ProviderName": "User32",
                    "TimeCreated": "/Date(1766560000000)/",
                    "Message": "Restart initiated",
                },
            ]
        )
        parsed = dm.parse_power_events_json(list_json)
        self.assertEqual(len(parsed), 2)
        self.assertEqual({e["event_id"] for e in parsed}, {41, 1074})

        # Single dict (PowerShell ConvertTo-Json single-object behavior)
        single_json = json.dumps(
            {
                "Id": 6008,
                "ProviderName": "EventLog",
                "TimeCreated": "2026-12-24T09:00:00Z",
                "Message": "Unexpected shutdown",
            }
        )
        single = dm.parse_power_events_json(single_json)
        self.assertEqual(len(single), 1)
        self.assertEqual(single[0]["event_id"], 6008)

        # Empty, null, corrupt
        self.assertEqual(dm.parse_power_events_json(""), [])
        self.assertEqual(dm.parse_power_events_json("null"), [])
        self.assertEqual(dm.parse_power_events_json("{corrupt json"), [])

    def test_parse_power_events_xml(self) -> None:
        xml_sample = (
            "<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'>"
            "<System>"
            "<Provider Name='Microsoft-Windows-Kernel-Power'/>"
            "<EventID>41</EventID>"
            "<TimeCreated SystemTime='2026-12-24T10:00:00.1234567Z'/>"
            "</System>"
            "</Event>"
        )
        parsed = dm.parse_power_events_xml(xml_sample)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["event_id"], 41)
        self.assertEqual(parsed[0]["provider"], "Microsoft-Windows-Kernel-Power")
        self.assertEqual(dm.parse_power_events_xml("<broken"), [])


class TestMqttMessageProcessor(unittest.TestCase):
    def test_devices_telemetry_availability_and_bridge_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tracker = dm.StateTracker(
                state_path=Path(tmp) / "state.json",
                events_log_path=Path(tmp) / "events.jsonl",
            )
            proc = dm.MqttMessageProcessor(tracker)

            # 1. Populate device metadata from bridge/devices
            devices_payload = json.dumps(
                [
                    {
                        "ieee_address": "0x00158d0001234567",
                        "friendly_name": "kitchen_motion",
                        "type": "EndDevice",
                        "definition": {"model": "RTCGQ11LM", "vendor": "Aqara"},
                    }
                ]
            )
            self.assertEqual(
                proc.handle_message("zigbee2mqtt/bridge/devices", devices_payload, now_ts=1000.0),
                [],
            )

            # 2. Seed retained online baseline (no spam event)
            self.assertEqual(
                proc.handle_message(
                    "zigbee2mqtt/kitchen_motion/availability",
                    json.dumps({"state": "online"}),
                    retained=True,
                    now_ts=1001.0,
                ),
                [],
            )

            # 3. Telemetry updates LQI / battery / voltage / last_seen
            proc.handle_message(
                "zigbee2mqtt/kitchen_motion",
                json.dumps({"linkquality": 165, "battery": 88, "voltage": 2985}),
                retained=False,
                now_ts=1010.0,
            )

            # 4. Availability drops offline -> immediate OFFLINE with telemetry & last_seen_s_ago
            off_events = proc.handle_message(
                "zigbee2mqtt/kitchen_motion/availability",
                json.dumps({"state": "offline"}),
                retained=False,
                now_ts=1050.0,
            )
            self.assertEqual(len(off_events), 1)
            off = off_events[0]
            self.assertEqual(off["event"], "OFFLINE")
            self.assertEqual(off["category"], "zigbee")
            self.assertEqual(off["device"], "kitchen_motion")
            self.assertEqual(off["device_id"], "0x00158d0001234567")
            self.assertEqual(off["details"]["lqi"], 165)
            self.assertEqual(off["details"]["battery"], 88)
            self.assertEqual(off["details"]["voltage"], 2985)
            self.assertEqual(off["details"]["model"], "RTCGQ11LM")
            self.assertEqual(off["details"]["last_seen_s_ago"], 40.0)

            # 5. Availability returns online -> exact downtime_s = 75.5
            on_events = proc.handle_message(
                "zigbee2mqtt/kitchen_motion/availability",
                "online",
                retained=False,
                now_ts=1125.5,
            )
            self.assertEqual(len(on_events), 1)
            self.assertEqual(on_events[0]["event"], "ONLINE")
            self.assertEqual(on_events[0]["downtime_s"], 75.5)

            # 6. Bridge events: device_leave & device_announce
            leave_events = proc.handle_message(
                "zigbee2mqtt/bridge/event",
                json.dumps(
                    {
                        "type": "device_leave",
                        "data": {"ieee_address": "0x00158d0001234567", "friendly_name": "kitchen_motion"},
                    }
                ),
                now_ts=1130.0,
            )
            self.assertEqual(len(leave_events), 1)
            self.assertEqual(leave_events[0]["event"], "DEVICE_EVENT")
            self.assertEqual(leave_events[0]["reason"], "device_leave")

            announce_events = proc.handle_message(
                "zigbee2mqtt/bridge/event",
                json.dumps(
                    {
                        "type": "device_announce",
                        "data": {"ieee_address": "0x00158d0001234567", "friendly_name": "kitchen_motion"},
                    }
                ),
                now_ts=1135.0,
            )
            self.assertEqual(len(announce_events), 1)
            self.assertEqual(announce_events[0]["event"], "DEVICE_EVENT")
            self.assertEqual(announce_events[0]["reason"], "device_announce")

            # 7. Retained offline device on startup IS still recorded
            retained_off = proc.handle_message(
                "zigbee2mqtt/garage_plug/availability",
                json.dumps({"state": "offline"}),
                retained=True,
                now_ts=1140.0,
            )
            self.assertEqual(len(retained_off), 1)
            self.assertEqual(retained_off[0]["event"], "OFFLINE")
            self.assertEqual(retained_off[0]["device"], "garage_plug")


class TestTuyaProbe(unittest.TestCase):
    def test_tuya_probe_never_leaks_local_key_and_classifies_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "state.json"
            log_path = Path(tmp) / "events.jsonl"
            tracker = dm.StateTracker(state_path=state_path, events_log_path=log_path)

            dev = {
                "id": "bf999999",
                "name": "Desk Lamp",
                "ip": "192.168.1.99",
                "port": 6668,
                "local_key": "ULTRA_SECRET_TUYA_KEY_999",
                "model": "SmartBulb",
            }

            class _DummySock:
                def close(self) -> None:
                    pass

            # Baseline OK
            ok_ev = dm.probe_tuya_device(
                dev,
                tracker,
                offline_threshold=2,
                now_ts=2000.0,
                connector=lambda addr, timeout: _DummySock(),
            )
            self.assertIsNone(ok_ev)

            # Connection refused (2 failures -> OFFLINE)
            def _refused(addr, timeout):
                raise ConnectionRefusedError(111, "refused")

            self.assertIsNone(
                dm.probe_tuya_device(dev, tracker, offline_threshold=2, now_ts=2015.0, connector=_refused)
            )
            off_ev = dm.probe_tuya_device(
                dev, tracker, offline_threshold=2, now_ts=2030.0, connector=_refused
            )
            self.assertIsNotNone(off_ev)
            assert off_ev is not None
            self.assertEqual(off_ev["event"], "OFFLINE")
            self.assertEqual(off_ev["reason"], "connection_refused")

            # Recovery -> ONLINE with downtime_s
            on_ev = dm.probe_tuya_device(
                dev,
                tracker,
                offline_threshold=2,
                now_ts=2075.0,
                connector=lambda addr, timeout: _DummySock(),
            )
            self.assertIsNotNone(on_ev)
            assert on_ev is not None
            self.assertEqual(on_ev["event"], "ONLINE")
            self.assertEqual(on_ev["downtime_s"], 60.0)

            # Timeout classification (threshold=1)
            def _timeout(addr, timeout):
                raise TimeoutError("timed out")

            to_ev = dm.probe_tuya_device(
                dev, tracker, offline_threshold=1, now_ts=2100.0, connector=_timeout
            )
            self.assertIsNotNone(to_ev)
            assert to_ev is not None
            self.assertEqual(to_ev["reason"], "tcp_timeout")

            # Verify local_key never appears anywhere on disk
            self.assertNotIn("ULTRA_SECRET_TUYA_KEY_999", log_path.read_text(encoding="utf-8"))
            self.assertNotIn("ULTRA_SECRET_TUYA_KEY_999", state_path.read_text(encoding="utf-8"))

    def test_load_tuya_devices_w6_list_and_dict_schemas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tuya_path = Path(tmp) / "tuya.json"
            w6_payload = {
                "schema": 1,
                "devices": [
                    {
                        "profile": "tuya-vacuum-v1",
                        "device_id": "bfc91e10f3a1445e3140ds",
                        "ip": "192.168.1.25",
                        "version": "3.4",
                        "local_key": "VACUUM_SECRET_KEY",
                    },
                    {
                        "profile": "tuya-switch-v1",
                        "device_id": "55745024bcddc2008103",
                        "ip": "192.168.1.50",
                        "version": "3.1",
                        "label": "Lumière Couloir",
                        "local_key": "COULOIR_SECRET_KEY",
                    },
                    {
                        "profile": "tuya-switch-v1",
                        "device_id": "55745024ecfabc1fb00f",
                        "ip": "192.168.1.20",
                        "version": "3.1",
                        "label": "Lumière Salon",
                    },
                ],
            }
            tuya_path.write_text(
                json.dumps(w6_payload, ensure_ascii=False),
                encoding="utf-8",
            )

            devices = dm.load_tuya_devices(tuya_path)
            self.assertEqual(len(devices), 3)

            vacuum, couloir, salon = devices
            self.assertEqual(vacuum["device_id"], "bfc91e10f3a1445e3140ds")
            self.assertEqual(vacuum["id"], "bfc91e10f3a1445e3140ds")
            self.assertEqual(vacuum["label"], "tuya-vacuum-v1")
            self.assertEqual(vacuum["name"], "tuya-vacuum-v1")
            self.assertEqual(vacuum["profile"], "tuya-vacuum-v1")
            self.assertEqual(vacuum["ip"], "192.168.1.25")
            self.assertEqual(vacuum["port"], 6668)
            self.assertEqual(vacuum["version"], "3.4")
            self.assertNotIn("local_key", vacuum)

            self.assertEqual(couloir["device_id"], "55745024bcddc2008103")
            self.assertNotEqual(couloir["device_id"], "1")
            self.assertEqual(couloir["id"], "55745024bcddc2008103")
            self.assertEqual(couloir["label"], "Lumière Couloir")
            self.assertEqual(couloir["name"], "Lumière Couloir")
            self.assertEqual(couloir["profile"], "tuya-switch-v1")
            self.assertEqual(couloir["ip"], "192.168.1.50")
            self.assertEqual(couloir["port"], 6668)
            self.assertEqual(couloir["version"], "3.1")
            self.assertNotIn("local_key", couloir)

            self.assertEqual(salon["device_id"], "55745024ecfabc1fb00f")
            self.assertEqual(salon["label"], "Lumière Salon")
            self.assertEqual(salon["name"], "Lumière Salon")
            self.assertNotIn("local_key", salon)

            # Verify probing records real device_id and label without leaking secrets
            state_path = Path(tmp) / "state.json"
            log_path = Path(tmp) / "events.jsonl"
            tracker = dm.StateTracker(state_path=state_path, events_log_path=log_path)

            def _refused(addr, timeout):
                raise ConnectionRefusedError(111, "refused")

            ev = dm.probe_tuya_device(
                couloir,
                tracker,
                offline_threshold=1,
                now_ts=2500.0,
                connector=_refused,
            )
            self.assertIsNotNone(ev)
            assert ev is not None
            self.assertEqual(ev["device_id"], "55745024bcddc2008103")
            self.assertEqual(ev["device"], "Lumière Couloir")
            self.assertIn("tuya:55745024bcddc2008103", tracker.snapshot()["entities"])
            self.assertNotIn("COULOIR_SECRET_KEY", log_path.read_text(encoding="utf-8"))

            # Verify dict form of devices
            dict_path = Path(tmp) / "tuya_dict.json"
            dict_path.write_text(
                json.dumps(
                    {
                        "schema": 1,
                        "devices": {
                            "dev_key_1": {
                                "ip": "192.168.1.77",
                                "port": 6669,
                                "label": "Garage Plug",
                                "profile": "tuya-switch-v1",
                                "version": "3.3",
                                "local_key": "DICT_SECRET",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            dict_devices = dm.load_tuya_devices(dict_path)
            self.assertEqual(len(dict_devices), 1)
            self.assertEqual(dict_devices[0]["device_id"], "dev_key_1")
            self.assertEqual(dict_devices[0]["label"], "Garage Plug")
            self.assertEqual(dict_devices[0]["name"], "Garage Plug")
            self.assertEqual(dict_devices[0]["port"], 6669)
            self.assertEqual(dict_devices[0]["profile"], "tuya-switch-v1")
            self.assertNotIn("local_key", dict_devices[0])


class TestUsbCoordinatorCheck(unittest.TestCase):
    def test_usb_disconnected_renumbered_and_reconnected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tracker = dm.StateTracker(
                state_path=Path(tmp) / "state.json",
                events_log_path=Path(tmp) / "events.jsonl",
            )

            # Baseline present on COM3
            ev0 = dm.check_usb_coordinator(
                tracker,
                expected_port="COM3",
                available_ports=["COM1", "COM3"],
                cp210x_ports=["COM3"],
                now_ts=3000.0,
            )
            self.assertIsNone(ev0)

            # Unplugged -> USB_DISCONNECTED
            disc = dm.check_usb_coordinator(
                tracker,
                expected_port="COM3",
                available_ports=["COM1"],
                cp210x_ports=[],
                now_ts=3015.0,
            )
            self.assertIsNotNone(disc)
            assert disc is not None
            self.assertEqual(disc["event"], "USB_DISCONNECTED")
            self.assertEqual(disc["device_id"], "COM3")

            # Plugged back in on COM4 -> USB_RENUMBERED
            renum = dm.check_usb_coordinator(
                tracker,
                expected_port="COM3",
                available_ports=["COM1", "COM4"],
                cp210x_ports=["COM4"],
                now_ts=3030.0,
            )
            self.assertIsNotNone(renum)
            assert renum is not None
            self.assertEqual(renum["event"], "USB_RENUMBERED")
            self.assertEqual(renum["reason"], "expected=COM3 detected=COM4")
            self.assertEqual(renum["device_id"], "COM4")

            # Back on expected COM3 -> USB_RECONNECTED with downtime_s
            recon = dm.check_usb_coordinator(
                tracker,
                expected_port="COM3",
                available_ports=["COM1", "COM3"],
                cp210x_ports=["COM3"],
                now_ts=3060.0,
            )
            self.assertIsNotNone(recon)
            assert recon is not None
            self.assertEqual(recon["event"], "USB_RECONNECTED")
            self.assertEqual(recon["downtime_s"], 45.0)

    def test_unplug_is_detected_as_launched_without_z2m_config_argument(self) -> None:
        from scripts_w6 import z2m_supervisor as sup

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "configuration.yaml").write_text("serial:\n  port: COM3\n", encoding="utf-8")
            tracker = dm.StateTracker(
                state_path=Path(tmp) / "state.json",
                events_log_path=Path(tmp) / "events.jsonl",
            )
            with mock.patch.dict(os.environ, {"ZIGBEE2MQTT_DATA": tmp}), \
                 mock.patch.object(sup, "list_serial_ports", return_value=["COM1"]), \
                 mock.patch.object(sup, "detect_cp210x_ports", return_value=[]):
                self.assertEqual(dm.get_usb_coordinator_snapshot(), ("COM3", ["COM1"], []))
                dm.run_probe_cycle(tracker, services=())
            entity = tracker.get_entity("usb:zigbee_coordinator")
            assert entity is not None
            self.assertEqual(entity["state"], "offline")

    def test_unplug_and_renumber_are_detected_even_if_the_z2m_config_is_unreadable(self) -> None:
        for ports, event in (([], "USB_DISCONNECTED"), (["COM4"], "USB_RENUMBERED")):
            with self.subTest(event=event), tempfile.TemporaryDirectory() as tmp:
                tracker = dm.StateTracker(
                    state_path=Path(tmp) / "state.json",
                    events_log_path=Path(tmp) / "events.jsonl",
                )
                self.assertIsNone(dm.check_usb_coordinator(
                    tracker, expected_port=None, available_ports=["COM3"], cp210x_ports=["COM3"], now_ts=1.0))
                ev = dm.check_usb_coordinator(
                    tracker, expected_port=None, available_ports=ports, cp210x_ports=ports, now_ts=2.0)
                assert ev is not None
                self.assertEqual(ev["event"], event)


class TestCliModes(unittest.TestCase):
    def test_status_tail_and_check_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_path = tmp_dir / "monitor_state.json"
            log_path = tmp_dir / "connectivity_events.jsonl"
            tuya_path = tmp_dir / "tuya.json"
            tuya_path.write_text("[]", encoding="utf-8")

            tracker = dm.StateTracker(state_path=state_path, events_log_path=log_path)
            tracker.record_failure(
                "service:mosquitto",
                category="service",
                device="mosquitto",
                device_id="mosquitto",
                target="127.0.0.1:1883",
                reason="connection_refused",
                offline_threshold=1,
                now_ts=4000.0,
            )
            tracker.record_success(
                "service:mosquitto",
                category="service",
                device="mosquitto",
                device_id="mosquitto",
                target="127.0.0.1:1883",
                reason="tcp_ok",
                now_ts=4010.0,
            )

            # --status --json
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dm.main(
                    ["--status", "--json", "--state-file", str(state_path), "--events-log", str(log_path)]
                )
            self.assertEqual(rc, 0)
            status_data = json.loads(buf.getvalue())
            self.assertIn("service:mosquitto", status_data["entities"])

            # --status (text)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dm.main(
                    ["--status", "--state-file", str(state_path), "--events-log", str(log_path)]
                )
            self.assertEqual(rc, 0)
            self.assertIn("mosquitto", buf.getvalue())

            # --tail 1 --json
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dm.main(["--tail", "1", "--json", "--events-log", str(log_path)])
            self.assertEqual(rc, 0)
            tailed = json.loads(buf.getvalue())
            self.assertEqual(len(tailed), 1)
            self.assertEqual(tailed[0]["event"], "ONLINE")

            # --tail 2 (text)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dm.main(["--tail", "2", "--events-log", str(log_path)])
            self.assertEqual(rc, 0)
            self.assertIn("OFFLINE", buf.getvalue())
            self.assertIn("ONLINE", buf.getvalue())

            # --check OK
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dm.main(
                    [
                        "--check",
                        "--events-log",
                        str(log_path),
                        "--state-file",
                        str(state_path),
                        "--tuya-config",
                        str(tuya_path),
                    ]
                )
            self.assertEqual(rc, 0)

            # --check FAIL (parent path is a regular file, not a directory)
            blocker = tmp_dir / "not_a_dir"
            blocker.write_text("x", encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dm.main(
                    [
                        "--check",
                        "--events-log",
                        str(blocker / "events.jsonl"),
                        "--state-file",
                        str(state_path),
                    ]
                )
            self.assertEqual(rc, 1)


class TestEmitEventIntegration(unittest.TestCase):
    def test_emit_event_wrappers_write_valid_jsonl_without_mocks(self) -> None:
        from scripts_w6 import motion_light, z2m_supervisor

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "events.jsonl"
            prev_env = os.environ.get("OPENBRIDGE_EVENTS_LOG")
            os.environ["OPENBRIDGE_EVENTS_LOG"] = str(log_path)
            try:
                sup_rec = z2m_supervisor._emit_event(
                    "SUPERVISOR_START",
                    "supervisor",
                    "z2m",
                    "z2m",
                    target="z2m.log",
                    reason="startup",
                    prev_state="offline",
                    downtime_s=3.5,
                    details={"mode": "z2m"},
                )
                ml_rec = motion_light._emit_event(
                    "TUYA_ERROR",
                    "tuya",
                    "Lumière Couloir",
                    "55745024bcddc2008103",
                    target="192.168.1.50:6668",
                    reason="tcp_timeout",
                    prev_state="online",
                    downtime_s=1.2,
                    details={"cmd": "turn_on", "attempt": 1},
                )
                opt_rec = dm.append_event("HEARTBEAT_PING")
            finally:
                if prev_env is None:
                    os.environ.pop("OPENBRIDGE_EVENTS_LOG", None)
                else:
                    os.environ["OPENBRIDGE_EVENTS_LOG"] = prev_env

            self.assertIsNotNone(sup_rec)
            self.assertIsNotNone(ml_rec)
            self.assertIsNotNone(opt_rec)
            self.assertTrue(log_path.exists())

            lines = log_path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 3)

            parsed_sup = json.loads(lines[0])
            self.assertEqual(parsed_sup["event"], "SUPERVISOR_START")
            self.assertEqual(parsed_sup["category"], "supervisor")
            self.assertEqual(parsed_sup["device"], "z2m")
            self.assertEqual(parsed_sup["device_id"], "z2m")
            self.assertEqual(parsed_sup["target"], "z2m.log")
            self.assertEqual(parsed_sup["reason"], "startup")
            self.assertEqual(parsed_sup["prev_state"], "offline")
            self.assertEqual(parsed_sup["downtime_s"], 3.5)
            self.assertEqual(parsed_sup["details"], {"mode": "z2m"})

            parsed_ml = json.loads(lines[1])
            self.assertEqual(parsed_ml["event"], "TUYA_ERROR")
            self.assertEqual(parsed_ml["category"], "tuya")
            self.assertEqual(parsed_ml["device"], "Lumière Couloir")
            self.assertEqual(parsed_ml["device_id"], "55745024bcddc2008103")
            self.assertEqual(parsed_ml["target"], "192.168.1.50:6668")
            self.assertEqual(parsed_ml["reason"], "tcp_timeout")
            self.assertEqual(parsed_ml["prev_state"], "online")
            self.assertEqual(parsed_ml["downtime_s"], 1.2)
            self.assertEqual(parsed_ml["details"], {"cmd": "turn_on", "attempt": 1})

            parsed_opt = json.loads(lines[2])
            self.assertEqual(parsed_opt["event"], "HEARTBEAT_PING")
            self.assertEqual(parsed_opt["category"], "")
            self.assertEqual(parsed_opt["device"], "")
            self.assertEqual(parsed_opt["device_id"], "")

    def test_mqtt_watcher_sends_pingreq_during_continuous_qos0_publish(self) -> None:
        import threading
        from unittest.mock import patch
        stop_event = threading.Event()
        tracker = dm.StateTracker()
        watcher = dm.MqttWatcher(tracker, keepalive=10)
        sent_packets: list[bytes] = []
        publish_pkt = (
            3,
            0,
            dm._encode_mqtt_str("zigbee2mqtt/s60_plug") + b'{"state":"ON"}',
        )
        pingresp_pkt = (13, 0, b"")
        # Return CONNACK first, then continuous QoS 0 PUBLISHes, then PINGRESP and stop.
        stream = [
            (2, 0, b"\x00\x00"),
            publish_pkt,
            publish_pkt,
            publish_pkt,
            pingresp_pkt,
        ]
        # Time moves with the packets, not with each clock read: the patch is process-wide, and a thread left by
        # another test also reads the clock.
        clock = [100.0]

        class _FakeMqttSock:
            def settimeout(self, _timeout: float) -> None:
                return None

            def sendall(self, data: bytes) -> None:
                sent_packets.append(data)

            def close(self) -> None:
                return None

        def _fake_read(_sock) -> tuple[int, int, bytes] | None:
            if not stream:
                stop_event.set()
                return None
            item = stream.pop(0)
            clock[0] += 2.0
            if item is pingresp_pkt:
                stop_event.set()
            return item

        with patch.object(dm.socket, "create_connection", return_value=_FakeMqttSock()), \
             patch.object(watcher, "_read_packet", side_effect=_fake_read), \
             patch.object(dm.time, "monotonic", side_effect=lambda: clock[0]):
            watcher.run(stop_event)

        self.assertIn(dm.build_pingreq_packet(), sent_packets)


if __name__ == "__main__":
    unittest.main()
