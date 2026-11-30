# ChinaPC W6 evaluation

Everything for the ChinaPC W6 evaluation ([partner page](../CHINAPC.md), [issue #243](https://github.com/toskaman/openbridge/issues/243)).

| File | What it is | Status |
|---|---|---|
| [W6_REPRODUCIBILITY.md](W6_REPRODUCIBILITY.md) | How to set up the W6 and run each phase, so anyone can repeat it | Ready |
| [DAY_14_REPORT.md](DAY_14_REPORT.md) | Phases 1 to 4, first results | Template, planned / pending hardware delivery |
| [DAY_30_REPORT.md](DAY_30_REPORT.md) | Thirty days on the bench: stability, power cuts, OpenBridge on top | Template, planned / pending hardware delivery |

## The runner

`python -m dev.w6_eval` measures each phase and logs it. It uses OpenBridge's own Home Assistant bridge and MQTT client
(no third-party package) and only needs Home Assistant to be connected first (`python -m src.cli ha connect ...`).

| Command | Phase | What it records |
|---|---|---|
| `preflight --stack zha\|z2m` | before each phase | Home Assistant version; which Zigbee stack is live; stops if ZHA and Zigbee2MQTT are both live |
| `phase1 --door ... --plug ... --trials 10 --firmware ...` | 1 (ZHA) | per door opening: latency from Home Assistant's own timestamps, plug read back, lamp seen on (optional prompt) |
| `phase2 ... --z2m-plug ... --mqtt-host ...` | 2 (Zigbee2MQTT) | the same, with the plug read back on Zigbee2MQTT's own topic, plus the coordinator type and firmware Zigbee2MQTT reports |
| `compare phase1.json phase2.json` | 1 vs 2 | p50 / p95 / max latency, success rate, failures and firmware side by side; no verdict under 5 verified trials per stack |
| `power-before`, then `power-after --usb-list ... --trial` | 3 | reboot after the cut, uptime, time until the API answers, ZBDongle-E on USB, Zigbee devices available, automation enabled and firing again |
| `phase4 --plug ... --consent ALLOW` | 4 | through the OpenBridge executor: refused without consent, change with consent and independent read-back, exact Undo, safety refusal |
| `history` | all | one line per run |

Each run writes `artifacts/partners/chinapc/<phase>-<UTC>.json` and `.md` and appends `history.jsonl`. Nothing is
copied into `docs/` automatically: results reach the reports only after a run on the real W6, with the run files as
evidence. `--measured-on` defaults to the W6; if you run it anywhere else (a test VM, another PC), say so with that flag.

The runner's own tests (`tests/unit/test_w6_eval.py`) use a simulated Home Assistant and a simulated broker. They check
the runner's logic (latency, read-back timeout, dongle missing after a reboot, ZHA and Zigbee2MQTT live at once). They
say nothing about the W6.
