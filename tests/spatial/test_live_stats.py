"""Current measurements for the XR cards. EMULATED devices: this checks names, freshness and identity, not hardware."""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import pytest

from src.fabric.contracts import Identifier, opaque
from src.spatial import live_stats
from src.spatial.live_stats import LiveStats, fact, read_tuya, router_facts, shelly_facts, shelly_reading

SALT = b"salt"
SHELLY = "shellyhtg3-80b54e000001"


def device(category="sensor", identifiers=(), **extra):
    return {"category": category, "identifiers": set(identifiers), "weak": set(), **extra}


def server(devices, **extra):
    return SimpleNamespace(fabric_registry=SimpleNamespace(devices=devices), fabric_salt=SALT, freebox=object(), **extra)


def wait_for(check):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        found = check()
        if found:
            return found
        time.sleep(0.01)
    raise AssertionError("nothing arrived")


def shelly_server(host):
    session = SimpleNamespace(lan_hosts=lambda: [host])
    return server({"dev-s": device(identifiers=[Identifier("shelly_id", opaque("shelly_id", SHELLY, SALT), True)])},
                  fabric_adapters=lambda providers: {"freebox": {"session": session}})


def test_a_sleeping_shelly_is_caught_when_it_wakes_and_its_reading_survives_a_restart(tmp_path, monkeypatch):
    path = tmp_path / "last.json"
    host = {"name": SHELLY, "mac": "80:b5:4e:00:00:01", "active": False, "ipv4": [], "last_ipv4": ["192.168.1.40"]}
    asked = []

    def reading(ip, shelly_id):
        asked.append((ip, shelly_id))
        return shelly_facts({"temperature_c": 21.4, "humidity_pct": 48.2, "battery_pct": 0, "external_power": True}) if len(asked) >= 3 else None

    monkeypatch.setattr(live_stats, "shelly_reading", reading)
    monkeypatch.setattr(live_stats, "SHELLY_POLL_S", 0.01)
    live = LiveStats(lambda: shelly_server(host), path)
    live._sources.clear()
    live.start()
    try:
        facts = wait_for(lambda: live.facts().get("dev-s"))
        time.sleep(0.1)
    finally:
        live.stop()
    assert {k: v["value"] for k, v in facts.items()} == {"temperature_c": 21.4, "humidity_pct": 48.2, "external_power": True}, \
        "0 % without batteries is not a measurement"
    assert asked == [("192.168.1.40", SHELLY)] * 3, "once it answered, it is left alone until its next report"

    again = LiveStats(lambda: None, path)
    assert again.facts()["dev-s"]["temperature_c"] == facts["temperature_c"], "with the time it was really taken"
    at, rows = again._shelly["dev-s"]
    again._shelly["dev-s"] = (at - 240, rows)
    assert again.facts()["dev-s"]["sleep_state"]["value"] == "asleep"
    again._shelly["dev-s"] = (at - 25 * 3600, rows)
    assert again.facts() == {}


def test_another_device_at_the_address_of_the_shelly_is_not_the_shelly(monkeypatch):
    from src.adapters import shelly_ht_g3
    said = {"id": SHELLY}
    monkeypatch.setattr(shelly_ht_g3, "ShellyHtG3HttpTransport", lambda ip, timeout: SimpleNamespace(
        read=lambda: {"temperature_c": 21.4}, read_device_id=lambda: said["id"]))
    assert shelly_reading("192.168.1.40", SHELLY)["temperature_c"]["value"] == 21.4
    said["id"] = "shellyhtg3-000000000000"
    assert shelly_reading("192.168.1.40", SHELLY) is None


def test_tuya_state_and_battery_reach_the_right_device():
    robot = SimpleNamespace(device_id="r", facts=lambda: [
        {"name": "vacuum_status", "value": "charge_done"}, {"name": "battery_level", "value": 100}, {"name": "fault_code", "value": 0}])
    lamp = SimpleNamespace(device_id="l", facts=lambda: [{"name": "switch_1", "value": False}])

    def unreachable():
        raise OSError("no answer")

    off = SimpleNamespace(device_id="x", facts=unreachable)
    devices = {f"dev-{h}": device(handles={"TUYA_LOCAL": h}) for h in "rlx"}
    rows = read_tuya(server(devices, fabric_adapters=lambda providers: {"tuya": [robot, lamp, off]}))
    assert {k: {n: v["value"] for n, v in f.items()} for k, f in rows.items()} == {
        "dev-r": {"state": "docked", "battery_percent": 100}, "dev-l": {"state": "off"}}


def test_a_silent_tuya_device_is_looked_for_once_a_minute(monkeypatch):
    from src.adapters import tuya_local
    looked = []
    monkeypatch.setattr(tuya_local, "relocate_links", lambda: looked.append(1))
    lamp = SimpleNamespace(device_id="l", facts=lambda: [{"name": "switch_1", "value": True}])

    def unreachable():
        raise OSError("no answer")

    robot = SimpleNamespace(device_id="r", facts=unreachable)
    devices = {f"dev-{h}": device(handles={"TUYA_LOCAL": h}) for h in "rl"}
    both = server(devices, fabric_adapters=lambda providers: {"tuya": [robot, lamp]})
    live = LiveStats(lambda: both)
    assert set(live._read_tuya(both)) == {"dev-l"} and set(live._read_tuya(both)) == {"dev-l"}
    wait_for(lambda: looked)
    assert looked == [1]
    robot.facts, live._relocated = (lambda: [{"name": "battery_level", "value": 50}]), None
    assert set(live._read_tuya(both)) == {"dev-l", "dev-r"} and looked == [1]


def test_router_rates_are_megabits_and_missing_values_stay_missing():
    rows = router_facts({"state": "up", "rate_down": 1_250_000}, {"sensors": [{"id": "temp_cpu_ap", "value": 60}, {"id": "temp_hdd1", "value": 31}]},
                        [{"active": True}, {"active": False}])
    assert {k: v["value"] for k, v in rows.items()} == {"state": "on", "download_mbps": 10.0, "connected_devices": 1, "cpu_temp_c": 60}
    assert set(router_facts(None, None, [])) == {"connected_devices"}


def test_a_slow_source_is_read_once_at_a_time_and_old_values_expire():
    release, reads = threading.Event(), []

    def slow(_server):
        reads.append(1)
        release.wait(5)
        return {"dev": {"volume": fact(20, "%")}}

    live = LiveStats(lambda: server({}))
    live._sources = {"slow": live_stats._Source(0.0, 60.0, slow)}
    for _ in range(5):
        assert live.facts() == {}
    assert len(reads) == 1
    live._sources["slow"].every = 3600.0      # no second read, which would renew the value made old below
    release.set()
    assert wait_for(live.facts)["dev"]["volume"]["value"] == 20
    at, rows = live._sources["slow"].rows["dev"]
    live._sources["slow"].busy = True
    live._sources["slow"].rows["dev"] = (at - 61, rows)
    assert live.facts() == {}


@pytest.mark.parametrize("text", ["", "[]", '{"dev": 3}', '{"dev": {"at": "x", "facts": {}}}'])
def test_a_damaged_file_of_last_readings_is_ignored(tmp_path, text):
    path = tmp_path / "last.json"
    path.write_text(text, encoding="utf-8")
    assert LiveStats(lambda: None, path).facts() == {}


def test_live_facts_replace_the_start_up_ones_and_prove_presence():
    from src.spatial.gateway import with_live_facts
    old, new = "2026-12-30T10:00:00+00:00", "2026-12-30T11:00:00+00:00"
    graph = {"devices": [{"key": "a", "last_seen": old, "facts": {"state": fact("on", observed_at=old), "volume": fact(3, observed_at=old)}}, {"key": "b"}]}
    a, b = with_live_facts(graph, {"a": {"state": fact("off", observed_at=new), "sleep_state": fact("asleep")}})["devices"]
    assert (a["facts"]["state"]["value"], a["facts"]["volume"]["value"], a["last_seen"]) == ("off", 3, new)
    assert b == {"key": "b"} and json.dumps(graph).count("off") == 0
