# Elecrow CrowPanel Advance 4.3: approval dialog, devices list, audio, reconnection (2026-12-05)

Board: the same CrowPanel Advance 4.3 as in [crowpanel-43-05dec.md](crowpanel-43-05dec.md), function switch on `0 0`,
USB on COM7. Firmware: `ob-crowpanel-0.2` from BridgeWindows-v4 `agents/esp32-ob/crowpanel` (ESP-IDF 5.4.1, LVGL 9.1),
throwaway test PSK. Master: OpenBridge `CrowPanel` adapter, gateway `serial_gateway.py`, same Windows PC. The owner
stood at the panel and followed instructions shown in its status line. Times are Paris time.

## Verdict

| Check | Result |
|---|---|
| `panel.info` | `fw ob-crowpanel-0.2`, features `tiles, status, confirm, devices, audio`, `max_devices 12` |
| Devices list (`panel.set_devices`, 5 devices, all 5 states) and `panel.set_view` | Pass; owner tapped the NAS row, event `{"id":"nas","device":true}` arrived (7.0 s and 8.6 s after the prompt, two runs) |
| Approval dialog, Approve | Pass: decision `approve` 1.4 s after the dialog opened |
| Approval dialog, Reject | Pass: decision `reject` at 23:49 (owner tapped the red button) |
| Approval dialog, countdown | Pass: `timeout_s 8`, decision `timeout` after 8.2 s with no touch |
| Touch orientation | Pass: the top-left tile reported `top-left`, the right-hand button `reject` |
| Tile taps after the display fix | Pass: 34 taps in 40 s while the master changed tile states every 0.4 s, 4 view switches, no reboot; owner: smooth |
| Microphone (`audio.level`, `audio.record`) | Pass on the left PDM slot: a 2 s recording made while the owner counted aloud was played back to the owner, who recognised the voice. The right slot returns a constant value. Levels are low: about -36 dBFS silent and -37 to -39 dBFS while speaking, so the level alone does not tell speech from silence. |
| Recording transfer | 3 s of 16 kHz mono (96,000 bytes) read back in 2048-byte chunks in 20.2 s |
| Speaker (`audio.tone`) | Not verified: the tones were played without error, but no speaker was connected to the board's speaker connector |
| Reconnection, 5 cycles each (`reconnect_bench.py`) | Board reset: 0.94 s. Gateway restart: 2.25 s (median). OpenBridge restart: 3.65 s (median). All 15 cycles recovered. |

## Problems found and fixed during the runs

- **Reconnection after an OpenBridge or gateway restart took 61 s** (5/5 cycles): the panel only noticed the old
  session was gone after its 60 s receive timeout. The gateway now sends `OB-SER-RESYNC` when it opens the serial side;
  the panel reads it as an invalid frame and starts a new handshake. Then an OpenBridge restart still took 33 s
  because the gateway's serial read waited up to 30 s before noticing the dropped master; the read timeout is now
  0.5 s. Final figures above.
- **Buttons looked like they were shaking when pressed**: LVGL's default theme grows a pressed button with an
  animation, and the tiles slid 3 px. Fixed by turning the theme grow off, setting theme transitions to 0 ms and
  removing the slide; the dialog backdrop is now opaque.
- **A first version of that fix rebooted the board on the first tap**: it set a NULL transition style, which LVGL
  9.1 dereferences on every press. Replaced by the Kconfig settings above; the firmware now keeps a core dump in flash
  and reports the last reset reason in `panel.info`.
- **One unexplained link drop** in the first run (23:26), just before the first dialog: the master saw the agent
  disconnect while the panel kept its tiles (no reboot). It did not happen again in the following runs.

## Addendum, 6 Dec: v5 sealed channel on the panel

Firmware with the v5 sealed channel (BridgeWindows-v4 PR #11), same board and PC:

| Check | Result |
|---|---|
| Sealed self-test at boot | `v5_selftest: 0` in `panel.info` |
| Channel with a master that allows plain v4 | `sealed` |
| Channel with a master that requires v5 (`require_sealed=True`) | `sealed`, link up in 2.3 s |
| `sys.ping` over the sealed channel, n=20 | p50 19.5 ms, p95 20.0 ms, max 20.6 ms (v4 on 5 Dec: p50 93 ms) |
| `exec.run` | refused (`method not allowed`) |
| Panel RPCs (tiles, state, status, 1 s microphone recording) | pass |
| Reconnection, 5 cycles each, all on the sealed channel | OpenBridge restart 3.74 s, gateway restart 2.33 s, board reset 1.13 s; 15/15 recovered |

A first build of this firmware never started: its extra 16 KB buffer left too little internal RAM for the display
and the tasks. The released version shares the v4 and v5 buffers and uses less RAM than firmware 0.2.

## Not covered

- Speaker sound (no speaker connected).
- ESP32-H2 module: blocked, see [ESP32-H2 notes](../partners/elecrow/ESP32-H2_MATTER_THREAD.md).

Raw logs, kept on the test PC (`crowpanel_test/`): `features_20261205-232736.json`, `mic_20261205-233011.json`,
`mic_slot0_20261205-233011.wav`, `record_20261205-232736.wav`, `reconnect_20261205-*.json`, and the run outputs.
