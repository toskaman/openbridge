# Real-hardware evidence: Elecrow CrowPanel Advance 4.3" V1.4 + ESP32-H2 (`ot_rcp`) Test 1

| Field | Value |
|---|---|
| Date (UTC) | `2027-01-01` (`14:27:08Z` – `14:39:12Z`) |
| Evidence class | `REAL_HARDWARE` |
| Panel | Elecrow CrowPanel Advance 4.3" HMI, hardware revision `V1.4` (received `2026-12-31`), ESP32-S3 QFN56 rev v0.2, 16 MB flash, 8 MB PSRAM, MAC `[REDACTED]` |
| Wireless module | Elecrow ESP32-H2 module running Espressif `ot_rcp` (`openthread-esp32/-; esp32h2;  2026-12-08 13:01:36 UTC`) |
| CrowPanel firmware | `ob-crowpanel-0.2` (USB transport, UI strings sanitized to pure ASCII for LVGL built-in Montserrat 20/28 fonts) |
| Host interface | USB-serial on `COM10` (`wm.probe`, then `wm.passthrough` at `460800` baud, `rx=19, tx=20`, `swap=False`) |
| Verdict | **Test 1 VERIFIED** (detection, Spinel HDLC-Lite identity, radio read-back, refusal, `20/20` RCP channel-toggle stability). Tests 2–6 not run yet; Test 7 not supported on `ot_rcp`; Test 8 Matter on/off cycles not run yet. |

## Raw evidence files

The hardware addresses of the panel and of the module are replaced by `[REDACTED]` in this page and in the JSON files.
In the `PROP_HWADDR` frames the checksum is hidden too; `fcs_valid` is the result recorded during the run.

- [`elecrow-h2-v14-01jan/wm_probe.json`](elecrow-h2-v14-01jan/wm_probe.json) (`2027-01-01T14:27:08.527629+00:00`) — `wm.probe` sweep across both pin orientations and `115200` / `460800` baud.
- [`elecrow-h2-v14-01jan/spinel_t1_results.json`](elecrow-h2-v14-01jan/spinel_t1_results.json) (`2027-01-01T14:36:23.157584+00:00`) — Run 1: 10 Spinel identity queries + radio/refusal checks (`26` transactions, `26/26` FCS-valid).
- [`elecrow-h2-v14-01jan/spinel_v2_results.json`](elecrow-h2-v14-01jan/spinel_v2_results.json) (`2027-01-01T14:39:12.709394+00:00`) — Run 2: 10 Spinel identity queries + `PHY_ENABLED=1` radio read-back + refusal + `20/20` channel-toggle stability (`68` transactions, `68/68` FCS-valid).

## Replacement panel intake (`V1.4`, received `2026-12-31`)

- **Schematic verification:** Official Elecrow `Eagle_SCH&PCB/1.4/ESP32 Display 4.3 inch V1.4.sch` is byte-for-byte identical to `V1.3.sch`.
- **Function switch `K1` (`DSHP02TS-S`) mapping verified from schematic:** lever `1` = `SEL1` (`S1`), lever `2` = `SEL0` (`S0`). Mode `0 1` (WM / ESP32-H2) = lever `1` OFF, lever `2` ON.
- **Wireless-module header `J12` pinout:** pin 1 = `IO19_RX_IRQ`, pin 2 = `IO20_TX_CE`, pin 3 = `3V3_OUT` (switched by `Q8`), pin 4 = `GND`.
- **Hardware health check:** Both `K1 = 0 0` and `K1 = 0 1` (including with the ESP32-H2 module seated) keep the display and PWR LED ON on `V1.4`. The board fault observed on the first unit is not present on `V1.4`.
- **Factory flash backup:** Full 16 MB factory flash backed up at `460800` baud before flashing `ob-crowpanel-0.2` (SHA-256 `FC733FC72E92538B408F94335E5A3451091D9D689B17A47E19A2BC3505FEF2C1`).

## Step 1: `wm.probe` detection (`wm_probe.json`)

Panel uptime at probe: `21438 ms` (`fw: ob-crowpanel-0.2`, `reset: poweron`).

| `rx` | `tx` | Baud | `passive` | `cli` | `spinel` | Decoded prefix |
|---|---|---|---|---|---|---|
| 19 | 20 | 115200 | 0 | 0 | 0 | — |
| **19** | **20** | **460800** | **0** | **0** | **61** | `openthread-esp32/-; esp32h2;` |
| 20 | 19 | 115200 | 0 | 0 | 0 | — |
| 20 | 19 | 460800 | 0 | 0 | 0 | — |

`wm.probe` verdict: **`"spinel"`**.

## Step 2: Spinel HDLC-Lite identity (`spinel_t1_results.json` & `spinel_v2_results.json`)

Every Spinel transaction over `wm.passthrough` (`baud=460800, rx=19, tx=20, swap=False`) passed HDLC-Lite FCS validation (`fcs_residue = 0xf0b8`): `26/26` in Run 1 and `68/68` in Run 2 (`94/94`, `100%` FCS-valid).

| Property | ID | Decoded value | Run 1 latency | Run 2 latency | FCS |
|---|---|---|---|---|---|
| `PROP_PROTOCOL_VERSION` | `0x01` | `4.3` | `62.58 ms` | `63.09 ms` | Valid |
| `PROP_NCP_VERSION` | `0x02` | `openthread-esp32/-; esp32h2;  2026-12-08 13:01:36 UTC` (53 bytes, NUL-terminated) | `62.65 ms` | `62.91 ms` | Valid |
| `PROP_INTERFACE_TYPE` | `0x03` | `3` (`THREAD`) | `62.63 ms` | `61.93 ms` | Valid |
| `PROP_HWADDR` | `0x08` | `[REDACTED]` | `62.52 ms` | `63.12 ms` | Valid |
| `PROP_PHY_CHAN_SUPPORTED` | `0x22` | `[11..26]` (16 channels) | `62.90 ms` | `61.72 ms` | Valid |
| `PROP_PHY_CHAN` | `0x21` | `11` (Run 1 initial) / `99` (Run 2 initial, carried over from Run 1 gap below) | `61.30 ms` | `63.22 ms` | Valid |
| `PROP_PHY_ENABLED` | `0x20` | `false` (`0`) | `62.16 ms` | `62.26 ms` | Valid |
| `PROP_MAC_15_4_PANID` | `0x36` | `0xffff` (`65535`) | `60.88 ms` | `63.41 ms` | Valid |
| `PROP_MAC_15_4_LADDR` | `0x34` | `00:00:00:00:00:00:00:00` | `63.90 ms` | `63.23 ms` | Valid |
| `PROP_MAC_15_4_SADDR` | `0x35` | `0xfffe` (`65534`) | `62.52 ms` | `62.10 ms` | Valid |

## Step 3: Radio read-back, refusal & firmware findings

- **State ordering (`spinel_t1_results.json`):** Sending `SET PROP_PHY_CHAN=15` or `SET PROP_MAC_15_4_PANID=0x1234` while `PROP_PHY_ENABLED=0` returned `PROP_LAST_STATUS=4 (STATUS_INVALID_STATE)` and left channel (`11`) and PAN ID (`0xffff`) unchanged.
- **Radio write & read-back (`spinel_v2_results.json`):** After setting `PROP_PHY_ENABLED=1` first:
  - `PROP_PHY_ENABLED=1` -> read-back `True` (`passed=true`)
  - `PROP_PHY_CHAN=15` -> read-back `15` (`passed=true`)
  - `PROP_MAC_15_4_PANID=0x1234` -> read-back `0x1234` (`4660`, `passed=true`)
  - `PROP_PHY_RSSI (0x26)`: 5/5 FCS-valid replies (`0 dBm`, `59.02–63.94 ms` in Run 2; `59.53–73.57 ms` in Run 1).
- **Unknown property refusal:** `GET 0x7FFF` returned `PROP_LAST_STATUS=13 (STATUS_PROP_NOT_FOUND)` in both runs (`62.55 ms` Run 1, `62.91 ms` Run 2).
- **Firmware validation gap (`SET PROP_PHY_CHAN=99`):** With `PROP_PHY_ENABLED=1`, `SET PROP_PHY_CHAN=99` (outside IEEE 802.15.4 `11..26`) was accepted and echoed `channel: 99` (`is_last_status=false`, `firmware_validation_gap=true`) instead of returning an error status. OpenBridge must enforce IEEE 802.15.4 channel bounds (`11..26`) host-side before transmitting to the RCP.

## Step 4: Spinel RCP stability (`spinel_v2_results.json`)

20 consecutive cycles alternating `SET PROP_PHY_CHAN` between `15` and `11`, each followed by `GET PROP_PHY_CHAN` read-back:

| Metric | Measured value |
|---|---|
| Cycles passed | `20 / 20` (`100%` FCS-valid) |
| Minimum cycle latency (`SET` + `GET`) | `123.02 ms` |
| Median (`p50`) cycle latency | `125.69 ms` |
| `p95` cycle latency | `126.32 ms` |
| Maximum cycle latency | `127.67 ms` |

**Post-test cleanup:** After the automated restore in Run 2, a cleanup pass restored the radio to legal channel `11` with `PROP_PHY_ENABLED=0` and reset the panel back to the OpenBridge UI.

## Scope & honest status of Tests 2–8

- **Test 1 (Module detected & RCP identity):** **VERIFIED** (`2027-01-01`).
- **Tests 2–3 (Thread network / Border Router IPv6):** Not run yet — `ot_rcp` delegates the Thread MLE/IPv6 stack to a host OpenThread stack (`ot-cli` / `otbr-agent`), not yet run on a Linux/Docker host.
- **Tests 4–6 (Matter over Thread commissioning, control, refusal):** Not run yet — requires a physical Matter-over-Thread end device on the bench.
- **Test 7 (Zigbee):** Not supported by the current `ot_rcp` image (`PROP_INTERFACE_TYPE = 3 = THREAD`).
- **Test 8 (Stability):** Spinel RCP channel-toggle stability verified `20/20` (`p50 125.69 ms`, `p95 126.32 ms`); Matter on/off cycles not run yet (requires a Matter end device).
