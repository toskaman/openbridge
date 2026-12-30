# ChinaPC W6: Home Assistant OS in a virtual machine, 30 Dec 2026

> This page describes the state at midday. The Zigbee2MQTT door test and OpenBridge
> through Home Assistant passed later the same day: [phase 2 record](chinapc-phase2-30dec.md),
> [phase 4 record](chinapc-phase4-30dec.md). ZHA passed in the evening: [phase 1 record](chinapc-phase1-30dec.md).

## In short

ChinaPC accepted a Home Assistant OS virtual machine for the first functional tests, with Windows and the existing
OpenBridge setup left in place. That virtual machine now runs on the real W6.

- **It works.** Home Assistant starts, restarts, saves its state and shuts down cleanly. OpenBridge missed no request.
- **It fits, without much room.** Between 1.2 and 1.8 GB of RAM stayed free with everything running, against about
  3.3 GB without the virtual machine.
- **OpenBridge feels the same most of the time.** The usual answer takes 6.4 ms in both cases. Slow answers (over 50 ms)
  already happen without the virtual machine; they were about twice as frequent with it.
- **The Zigbee tests have not started.** No Home Assistant account, no Zigbee device, no door-to-plug run and no mains
  power cut yet. The coordinator stayed with Zigbee2MQTT on Windows the whole time.

## What ChinaPC asked for, and where it stands

From the plan in [issue #243](https://github.com/toskaman/openbridge/issues/243) and the agreement on the virtual machine.

| Request | Status on 30 Dec 2026 | What is missing |
|---|---|---|
| Virtual machine with enough RAM, Windows kept intact | **Done** | - |
| Coordinator can be given to the virtual machine without disturbing OpenBridge | **Partly checked.** The hypervisor sees it | The transfer itself, in a planned window, because it stops the Zigbee sensors |
| Phase 1: Home Assistant + ZHA, door sensor to plug, 10 openings | **Not run** | Owner account, coordinator transfer, plug pairing, someone to open the door |
| Phase 2: Home Assistant + Zigbee2MQTT, same scenario, comparison with ZHA | **Prepared.** Home Assistant reaches the existing MQTT broker | Owner account, MQTT login, plug pairing, someone to open the door |
| Phase 3: mains power cut and automatic start | **Not run**, agreed as a separate test | Spare drive or second W6, BIOS setting *Restore on AC Power Loss* and its photo |
| Phase 4: OpenBridge through Home Assistant | **Not run.** The same checks passed on 21 Dec on another device ([record](airgradient-phase4-21dec.md)) | Phases 1 and 2 |
| Day 14 and Day 30 reports | **In progress** | The results above |

## Results

| Check | Runs | Result |
|---|---|---|
| Installation without restarting Windows | 1 | Pass. The five ports used by OpenBridge, Mosquitto and Zigbee2MQTT were open before and after |
| Home Assistant answers its web page | 450 requests | Pass, no failure. p50 7.9 ms, p95 9.6 ms, max 13.5 ms |
| Clean shutdown from Home Assistant (`ha host shutdown`) | 2 | Pass, 24.1 s and 26.5 s |
| Cold start, until Home Assistant answers | 2 | Pass, 93.2 s and 78.7 s |
| Save the state | 4 | Pass, 12.7 to 13.7 s |
| Resume, until Home Assistant answers | 4 | Pass, 20.8 to 21.8 s |
| Forced reset, until Home Assistant answers | 3 | Pass, 72.2 s, 73.8 s and 74.4 s |
| Shutdown with the virtual power button (ACPI) | 2 | **Fail.** Still running after 91 s and 201 s. Use the clean shutdown above |
| Home Assistant reaches the MQTT broker on Windows | 1 | Pass. The broker answers and refuses a login without password, as it should |
| Coordinator visible to the hypervisor | 1 | Pass. `Sonoff Zigbee 3.0 USB Dongle Plus V2` (`10c4:ea60`), in use by Windows |

No OpenBridge check failed during any of these restarts. A forced reset restarts the virtual machine only: it is not a
mains power cut and does not count for phase 3.

### Effect on OpenBridge

Three rounds, each with the virtual machine running and then saved. 150 requests per service and per phase, sent from
the W6 to itself.

| Round | Virtual machine | p50 | p95 | Max | Answers over 50 ms | Free RAM |
|---|---|---|---|---|---|---|
| 1 | running | 6.4 ms | 121.4 ms | 463.9 ms | 11 of 150 | 1780 MB |
| 1 | saved | 6.2 ms | 10.9 ms | 403.1 ms | 6 of 150 | 3354 MB |
| 2 | running | 6.4 ms | 237.1 ms | 417.0 ms | 15 of 150 | 1702 MB |
| 2 | saved | 6.2 ms | 149.5 ms | 346.3 ms | 8 of 150 | 3345 MB |
| 3 | running | 6.4 ms | 195.9 ms | 404.4 ms | 12 of 150 | 1713 MB |
| 3 | saved | 6.3 ms | 8.7 ms | 292.5 ms | 3 of 150 | 3346 MB |
| **All** | **running** | **6.4 ms** | **202.8 ms** | **463.9 ms** | **38 of 450** | |
| **All** | **saved** | **6.3 ms** | **9.9 ms** | **403.1 ms** | **17 of 450** | |

Zigbee2MQTT's page did not change: p95 11.8 ms running and 12.5 ms saved, no answer over 50 ms in either case.

**How to read this.** The direction is the same in the three rounds, so the effect is probably real. Its exact size is
not established: slow answers come in groups, the order was always running then saved, and the cause of the slow
answers was not investigated. An earlier single run on the same day gave p95 values of 247.2 ms running and 8.4 ms saved.

## For R&D: setup and method

| Item | Value |
|---|---|
| Host | ChinaPC W6, Celeron N3450 (4 cores), 5.85 GB usable RAM, Windows 10 Pro |
| Before installation | 3.34 GB RAM and 85 GB disk free, no hypervisor |
| Hypervisor | VirtualBox 7.2.24 r175303, SHA-256 `689ce8e0…454bb5` and Oracle signature checked |
| Installed parts | `VBoxApplication` and `VBoxUSB` only. The bridged and host-only network drivers were left out, so the W6 network was not touched |
| Guest image | `haos_ova-18.4.vdi.zip`, SHA-256 `e46c3b9b…a33b7be` checked |
| Guest versions | Home Assistant OS 18.4, Core 2026.12.4, kernel 6.18.58-haos |
| Guest resources | EFI, 2 vCPU, 2 GB RAM (1954 MB seen by the guest, 1333 MB available when idle), about 5.9 GB used on disk |
| Network | NAT. Home Assistant is reachable from the W6 only, on `http://127.0.0.1/` (guest port 80) |
| Start | On demand, through a Windows task without trigger. It does not start with Windows |

- **Response times:** `curl` total time, one request per service in turn, 60 ms pause between turns. Percentiles use the
  nearest-rank method and were recomputed from the raw samples. While the virtual machine runs, each turn also includes
  one request to Home Assistant.
- **Recovery times:** from the start command to the first `200` from Home Assistant, checked about every 0.5 s with one
  OpenBridge request each time. For the three forced resets, the script waited 2 s before starting its clock; those 2 s
  are included in the values above.
- **MQTT check:** an MQTT 3.1.1 `CONNECT` without login, sent from the Home Assistant container. Reply `20 02 00 05`:
  connection refused, not authorised.
- **Free RAM:** `FreePhysicalMemory` from Windows. The lowest value seen that day with the virtual machine running was 1253 MB.

Raw data, in [chinapc-haos-vm-30dec/](chinapc-haos-vm-30dec/):

| File | Content |
|---|---|
| [response-times.csv](chinapc-haos-vm-30dec/response-times.csv) | The 2250 individual requests of the three rounds (UTC time, phase, round, service, HTTP code, ms) |
| [cycles.jsonl](chinapc-haos-vm-30dec/cycles.jsonl) | Summary of the three rounds, clean shutdowns and cold starts |
| [first-runs.jsonl](chinapc-haos-vm-30dec/first-runs.jsonl) | First runs of the day: forced resets, failed ACPI shutdowns, single comparison |
| [cycles.ps1](chinapc-haos-vm-30dec/cycles.ps1) | The script that produced the three rounds |

## What went wrong

- The first recovery measurement was discarded: it watched port `8123`, which this installation redirects to port `80`,
  and the reset happened during the first installation.
- In [first-runs.jsonl](chinapc-haos-vm-30dec/first-runs.jsonl), the first `vm_off` and `cold_start` lines are not
  valid: the ACPI shutdown had failed, so the virtual machine was still running.
- The first version of this page compared one run of each kind and concluded that slow answers came with the virtual
  machine. The repeated rounds show that they also happen without it.
- The Windows bridge connection dropped several times. Two copies of its agent run with the same name on the W6. This
  existed before the installation, and OpenBridge itself was not affected.

## Next, with the coordinator

1. Create the Home Assistant owner account, and an MQTT login reserved for Home Assistant.
2. Zigbee2MQTT comparison: Zigbee2MQTT stays on Windows and Home Assistant connects to the existing broker. The
   coordinator does not move.
3. ZHA comparison: back up the Zigbee2MQTT data, stop Zigbee2MQTT and the motion light, give the coordinator to the
   virtual machine, run the 10 door openings, then restore. OpenBridge loses its Zigbee sensors during this window.
