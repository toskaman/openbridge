# ChinaPC W6 phase 4: OpenBridge drives the plug through Home Assistant, 30 Dec 2026

## In short

- **Phase 4 passes, twice out of two runs.** OpenBridge switched the real plug through Home Assistant, only with consent,
  confirmed the change on another channel, put the plug back exactly as it was, and refused an action that is not allowed.
- **No miss in a short endurance test.** In 26 s the plug really switched 40 times: 20 times on by command and 20 times
  off by undo. Every command and every undo was confirmed.
- No Home Assistant rule was involved: the two door automations of [phase 2](chinapc-phase2-30dec.md) were off.

## Results

| Step | What must happen | Run 1 (15:46:29 UTC) | Run 2 (15:46:49 UTC) |
|---|---|---|---|
| Without consent | Refused, plug unchanged | `BLOCKED` | `BLOCKED` |
| With consent | Plug on, confirmed on Zigbee2MQTT's own topic | `VERIFIED` | `VERIFIED` |
| Undo | Plug back to its first state (off) | `REVERTED` | `REVERTED` |
| Action that is not allowed (`unlock`) | Refused, plug unchanged | `BLOCKED` | `BLOCKED` |
| **Official result** | | **PASS** | **PASS** |

| Endurance test, 20 cycles | Runs | Verified | Exact undo |
|---|---|---|---|
| Turn on (plug was off) | 20 | 20 | 20, plug really switched off |
| Turn off (plug was **already off**) | 20 | 20 | 20, nothing to change |

## For R&D: setup and method

| Item | Value |
|---|---|
| Path | OpenBridge executor, Home Assistant 2026.12.4 (virtual machine on the W6), Mosquitto, Zigbee2MQTT 2.14.4, ZBDongle-E |
| Plug | SONOFF S60ZBTPF, `switch.s60_plug`, with a lamp |
| Phase 4 command | `python -m dev.w6_eval phase4 --plug switch.s60_plug --z2m-plug s60_plug --mqtt-host 127.0.0.1 --consent ALLOW` |
| Endurance command | `python -m src.cli ha soak --entity switch.s60_plug --cycles 20 --consent ALLOW` |

- In phase 4, the change is confirmed by Home Assistant and, separately, on Zigbee2MQTT's topic. In the endurance test it
  is confirmed by Home Assistant only.
- The commands ran on the W6 from a copy of OpenBridge kept apart from the one in service. The access token was passed in
  memory; the server in service is not connected to this Home Assistant.
- The endurance tool reports 40 verified actions out of 40. Each undo leaves the plug off, so its "turn off" commands
  found the plug already off and prove little. The Home Assistant history shows 20 changes to on and 20 to off.

Raw reports: [run 1](chinapc-phase4-30dec/phase4-20261230T154632Z.json),
[run 2](chinapc-phase4-30dec/phase4-20261230T154651Z.json),
[endurance](chinapc-phase4-30dec/ha-soak-20261230T154655Z.json).

## What this does not show

- Only one device was driven, a plug. Phase 4 has not been run under ZHA.
- 26 seconds of repeated commands is not a 30-day test.
