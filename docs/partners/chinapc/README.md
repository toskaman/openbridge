# ChinaPC W6 evaluation

Everything for the ChinaPC W6 evaluation ([partner page](../CHINAPC.md), [issue #243](https://github.com/toskaman/openbridge/issues/243)).

| File | What it is | Status |
|---|---|---|
| [W6_REPRODUCIBILITY.md](W6_REPRODUCIBILITY.md) | How to set up the W6 and run each phase, so anyone can repeat it | Ready |
| [W6_OPENBRIDGE_HOST.md](W6_OPENBRIDGE_HOST.md) | Permanent Windows 10 Pro OpenBridge `0.7.0 [all]` + Mosquitto `2.1.4` + Zigbee2MQTT `2.14.4` host guide (including `SNZB-03P` without Android app) | Delivered (`2026-12-18`, LIVE on W6) |
| [TECHNICAL_FEEDBACK.md](TECHNICAL_FEEDBACK.md) | OEM/R&D technical feedback (`P1`/`P2`/`P3` findings: RAM, BIOS/SMBIOS, drivers, GbE, CP210x, RF) | Delivered (`2026-12-18`) |
| [chinapc-w6-18dec.md](../../evidence/chinapc-w6-18dec.md) | `REAL_HARDWARE` evidence record for the W6 audit, ZBDongle-E check, and live OpenBridge host | Delivered (`2026-12-18`) |
| [chinapc-haos-vm-30dec.md](../../evidence/chinapc-haos-vm-30dec.md) | Home Assistant OS in a virtual machine on the W6: installation, repeated measurements, raw data | Delivered (`2026-12-30`) |
| [chinapc-phase1-30dec.md](../../evidence/chinapc-phase1-30dec.md) | Phase 1, door sensor to smart plug with ZHA: ten openings, comparison with Zigbee2MQTT, abrupt stop of the virtual machine, raw reports | Delivered (`2026-12-30`) |
| [chinapc-phase2-30dec.md](../../evidence/chinapc-phase2-30dec.md) | Phase 2, door sensor to smart plug with Zigbee2MQTT: three runs of ten openings, raw reports | Delivered (`2026-12-30`) |
| [chinapc-phase3-31dec.md](../../evidence/chinapc-phase3-31dec.md) | Phase 3, three real power cuts with Home Assistant OS on a USB drive: recovery times, BIOS setting with photo, raw reports | Delivered (`2026-12-31`) |
| [chinapc-phase4-30dec.md](../../evidence/chinapc-phase4-30dec.md) | Phase 4, OpenBridge drives the plug through Home Assistant: two runs and a short endurance test, raw reports | Delivered (`2026-12-30`) |
| [DAY14_DAY30_PROTOCOL.md](DAY14_DAY30_PROTOCOL.md) | Exact data to capture on Day 14 and Day 30: fields, sources, units and where each value lands in the reports | Ready, no measurement yet |
| [DAY_14_REPORT.md](DAY_14_REPORT.md) | Phases 1 to 4, first results | Written: phases 1, 2 and 4 passed in a virtual machine, phase 3 on a USB drive |
| [DAY_30_REPORT.md](DAY_30_REPORT.md) | Thirty days on the bench: stability, power cuts, OpenBridge on top | In progress until 2027-01-15, on the Windows deployment |

![ChinaPC W6 dual-mode architecture](../../assets/partners/chinapc-w6-architecture.svg)

## Windows 10 pre-bench unit audit & driver pack

Before moving the W6 to the Home Assistant OS / Zigbee bench, the factory Windows 10 Pro image was audited, updated (`21H2 -> 22H2`, build `19045.6466`), fixed (SM Bus `5AD4` Error 28 and platform drivers), and debloated on the real unit (`DESKTOP-MO9NGSS`):

- **Comparative Before/After reports:** [W6_WINDOWS10_REPORT.md](windows10/W6_WINDOWS10_REPORT.md) (English) · [W6_WINDOWS10_REPORT.fr.md](windows10/W6_WINDOWS10_REPORT.fr.md) (Français)
- **Reproducible debloat & revert scripts:** [`scripts_w6/`](../../../scripts_w6/README.md)
- **Reproducible OpenBridge host installer (`-DryRun`):** [`scripts_w6/w6_install_openbridge_host.ps1`](../../../scripts_w6/w6_install_openbridge_host.ps1)
- **SHA-256 verified Windows 10 driver pack:** [`w6_driver_pack/`](../../../w6_driver_pack/README.md)

## The runner

`python -m dev.w6_eval` measures each phase and logs it. It uses OpenBridge's own Home Assistant bridge and MQTT client
(no third-party package) and only needs Home Assistant to be connected first (`python -m src.cli ha connect ...`).

| Command | Phase | What it records |
|---|---|---|
| `preflight --stack zha\|z2m` | before each phase | Home Assistant version; which Zigbee stack is live; stops if ZHA and Zigbee2MQTT are both live |
| `phase1 --door ... --plug ... --trials 10 --firmware ...` | 1 (ZHA) | per door opening: latency from Home Assistant's own timestamps, plug read back, lamp seen on (optional prompt) |
| `phase2 ... --z2m-plug ... --mqtt-host ...` | 2 (Zigbee2MQTT) | the same, with the plug read back on Zigbee2MQTT's own topic, plus the coordinator type and firmware Zigbee2MQTT reports |
| `compare phase1.json phase2.json` | 1 vs 2 | p50 / p95 / max latency, success rate, failures and firmware side by side; no verdict under 5 verified trials per stack |
| `power-before`, then `power-after --usb-list ... --trial` | 3 | reboot after the cut, uptime, three separate waits (API, Zigbee2MQTT bridge, entities), ZBDongle-E on USB with serial pinning, door and plug availability (a battery door in `unknown` is flagged, not failed), automation enabled and firing again |
| `diagnose [--door ... --plug ...] [--mqtt-host ...] [--wifi-channel ...] [--usb-list ...]` | any | read-only layered diagnosis: layer 1 host and Home Assistant REST, layer 2 integrations and entities (including the ZHA + Zigbee2MQTT conflict), layer 3 broker and bridge (a retained `online` is cross-checked before it is trusted; with `--wifi-channel` the Zigbee/Wi-Fi overlap is computed in MHz; device `last_seen` and availability are read when a Z2M device is given), layer 4 USB hardware; each finding is marked OBSERVED or INFERRED, with the recovery the layer points to |
| `phase4 --plug ... --consent ALLOW` | 4 | through the OpenBridge executor: refused without consent, change with consent and independent read-back, exact Undo, safety refusal |
| `soak [--door ... --plug ...] [--duration-h 720] [--interval-s 300]` | 30 days | unattended health sample every interval (API, door with battery and linkquality, plug, automation, last boot, optional CPU temperature, bridge freshness), flushed to a JSONL file as it goes, with per-tag failure counts and reboot detection in the summary |
| `history` | all | one line per run |

Each run writes `artifacts/partners/chinapc/<phase>-<UTC>.json` and `.md` and appends `history.jsonl`. Nothing is
copied into `docs/` automatically: results reach the reports only after a run on the real W6, with the run files as
evidence. `--measured-on` defaults to the W6; if you run it anywhere else (a test VM, another PC), say so with that flag.

The runner's own tests use a simulated Home Assistant and a simulated broker. `tests/unit/test_w6_eval.py` checks
the runner's logic (latency, read-back timeout, dongle missing after a reboot, ZHA and Zigbee2MQTT live at once).
`tests/unit/test_w6_eval_emulated.py` adds real loopback HTTP and TCP servers in hostile modes (SIMULATED): partial
HA-alive/Zigbee2MQTT-dead failure, broker unreachable or cut mid-run, stale retained bridge state, HTTP 503, 401,
truncated and reset replies, refused subscriptions, slow retained delivery, the double-stack conflict, USB serial
drift, NTP clock skew, a battery door sensor in `unknown`, an uncertain plug change with no blind undo, watcher
loss and recovery, five emulated power cycles with exact Undo, firmware floor and join checks, computed
Wi-Fi/Zigbee channel overlap in MHz, device `last_seen` and availability reads, low-battery warnings from the
Home Assistant door attribute and the device payload, and the soak recorder. `tests/unit/test_ha_soak.py` covers the OpenBridge CLI `ha soak` on the same simulated Home Assistant.
They say nothing about the W6. Latest emulated check (`SIMULATED`, 2026-12-20): `pytest tests/unit/test_w6_eval_emulated.py tests/unit/test_partner_commitments.py -q` (`61 passed, 95 subtests passed`).
