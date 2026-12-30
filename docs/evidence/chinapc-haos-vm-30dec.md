# ChinaPC W6: Home Assistant OS in a virtual machine, 30 Dec 2026

ChinaPC accepted a Home Assistant OS virtual machine for the first functional tests, with Windows and the existing
OpenBridge setup left in place. This page records the installation and the first measurements on the real W6.

**Not run yet:** Home Assistant account and login, ZHA, Zigbee2MQTT under Home Assistant, door sensor to smart plug,
OpenBridge through Home Assistant, and any mains power cut. The Zigbee coordinator was not moved: it stayed with
Zigbee2MQTT on Windows during everything below.

## Setup

| Item | Value |
|---|---|
| Host | ChinaPC W6, Celeron N3450, 5.85 GB usable RAM, Windows 10 Pro |
| Free before | 3.34 GB RAM, 85 GB disk; no hypervisor installed |
| Hypervisor | VirtualBox 7.2.24, SHA-256 and Oracle signature checked |
| Installed parts | Application and USB support only. The bridged and host-only network drivers were left out, so the W6 network was not touched |
| Guest | Home Assistant OS 18.4 (`haos_ova-18.4.vdi.zip`, SHA-256 `e46c3b9b…b7be` checked), EFI, 2 vCPU, 2 GB RAM |
| Network | NAT. Home Assistant is reachable from the W6 only, on `http://127.0.0.1/` |
| Start | On demand. The virtual machine does not start with Windows yet |

## Results

| Check | Result |
|---|---|
| Installation without restarting Windows | Pass. OpenBridge, Mosquitto and Zigbee2MQTT ports all still open afterwards |
| Home Assistant reaches its first setup page | Pass |
| Home Assistant web answer, 100 requests | p50 8.4 ms, p95 12.2 ms, no failure |
| Forced reset of the virtual machine, 3 times | Home Assistant answered again after 72.2 s, 73.8 s and 74.4 s; no failed OpenBridge check |
| Save the virtual machine, then resume | Saved in 13.7 s, answered again 21.8 s after the start; no failed OpenBridge check |
| Clean shutdown by the ACPI power button | **Fail, 2 of 2**: still running after 91 s and 201 s. Shut down from Home Assistant, or save the state |
| Coordinator visible to the hypervisor | Yes: `Sonoff Zigbee 3.0 USB Dongle Plus V2` (`10c4:ea60`), in use by Windows. Handing it to the virtual machine was not tried |

A forced reset restarts the virtual machine only. It is not a mains power cut and does not count for phase 3.

### Cost for OpenBridge on the same W6

100 requests each, on the W6 itself.

| | VM saved (off) | VM running |
|---|---|---|
| OpenBridge p50 / p95 / max (ms) | 6.5 / 8.4 / 317.7 | 6.8 / 247.2 / 374.4 |
| Zigbee2MQTT page p50 / p95 / max (ms) | 9.8 / 13.5 / 16.2 | 9.9 / 12.6 / 14.5 |
| Failed requests | 0 | 0 |
| Free RAM | 3.42 GB | 1.25 GB |

The usual response time does not change, but some OpenBridge answers become slower while the virtual machine runs. One
run of each is too little to give an exact cost. About 1.2 GB of RAM stays free, so 2 GB is a practical limit for this
guest on a 6 GB W6 that also runs OpenBridge.

## What went wrong

- The first recovery measurement was discarded: it watched port `8123`, which this version redirects to port `80`, and
  the reset happened during the first installation.
- A first "VM off" measurement was discarded because the ACPI shutdown had not worked and the machine was still running.
- The Windows bridge connection dropped several times. Two copies of its agent run with the same name on the W6. This
  existed before the installation, and OpenBridge itself was not affected.

## Next, with the coordinator

1. Create the Home Assistant owner account.
2. Zigbee2MQTT comparison: Zigbee2MQTT stays on Windows, and Home Assistant connects to the existing MQTT broker with
   its own login. The coordinator does not move.
3. ZHA comparison: back up the Zigbee2MQTT data, stop Zigbee2MQTT and the motion light, give the coordinator to the
   virtual machine, run the 10 door openings, then restore. OpenBridge loses its Zigbee sensors during this window.
