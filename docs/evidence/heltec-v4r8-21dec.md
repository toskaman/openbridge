# Heltec WiFi LoRa 32 V4R8 — Real Hardware Verification, Day 2 (2026-12-21)

- **Public Device ID:** `heltec-v4r8-01`
- **Model:** Heltec WiFi LoRa 32 V4R8 (ESP32-S3 + SX1262 + KCT8103L FEM)
- **Firmware:** `ob-heltec-0.1` (ESP-IDF 5.5.6, v5 sealed)
- **Timestamp (UTC):** 2026-12-21 (session run from the PC1 bench host)
- **Base commit SHA:** `8147c41205a735c5762d50eb3adadf3da507ecd1`
- **Transport:** Wi-Fi STA TCP v5 sealed session (board dials the PC listener on LAN port 9876)

## Why this session exists

The 2026-12-09 session recorded 4 qualifying runs on a single UTC day, and the
2026-12-11 session was explicitly **not** badge-qualifying (no independent
oracle). `docs/partners/VERIFIED.md` needs runs on at least 2 different UTC
days. This 2026-12-21 session is that second day.

## Observed results

| Operation | Result |
|---|---|
| v5 sealed handshake (Wi-Fi STA TCP) | `channel: sealed`, hello `agent_id: HELTEC-V4R8`, version `4.0.0` |
| `sys.ping` ×10 | p50 **6.74 ms**, max 20.39 ms |
| `sys.diag` | `xtensa-esp32`, 2 cores, RAM total 327680 B, avail 200000 B |
| `heltec.info` | board `heltec_wifi_lora_32_v4_r8`, `sx1262_ok: true`, FEM `KCT8103L`, `vbat_mv: 3689`, uptime 24 410 512 ms |
| LED on (reversible) | `before: off`, `after: on`, **verified: true** |
| LED Undo | `restored: off`, **exact: true** |
| OLED text (timestamped token) | ok — screen shows `OB 2026-12-21 HH:MM` / `heltec-v4r8-01 day2` |
| LoRa SF 9 → 10 (reversible) | **verified: true** |
| SF Undo | restored 9, **exact: true** |
| LoRa TX `send_text` (868 MHz) | ok, 32 bytes, tx_ms 264 |
| Device TX counter (independent read via `lora.status`) | `tx_count` 1 → **2** (delta matches exactly one TX) |
| Wi-Fi host restore | board host set back to the W6 server (`192.168.1.28:9876`) for future sessions |

Radio state before/after: 868 MHz, SF9, BW125, CR5, SX power 10 dBm, sync
`private`, preamble 8, `crc_err_count: 0`, `device_errors: 0` — unchanged
except `tx_count`, as expected.

## Independent oracle

Same precedent as the qualifying 2026-12-09 Wi-Fi run: the PC-side listener
accepted the board's v5 sealed LAN session and verified the AEAD handshake,
`sys.ping` timing from the host clock, LED/SF read-back (exact Undo), and the
device-side `tx_count` counter advancing by exactly one after the TX. The
OLED token is a screen-dump oracle: anyone holding the board can photograph
the timestamped text to confirm the session happened on this date without
trusting OpenBridge logs.

## Limitations

- n=1 board this session (the dual-node bidirectional RF proof remains the
  2026-12-09 Run C/D evidence).
- `rx_count` stayed 0: no second transmitter was keyed during this session.
- The board's Wi-Fi host now points at the W6 server; a bridge listener must
  run there (or the host be re-pointed) for the next session.
