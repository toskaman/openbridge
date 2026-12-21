# SSK DK204 — bounded re-verification (2026-12-21)

Follow-up to the 2026-12-06/07 validation (`ssk-dk204-06dec.md`). Host:
Windows 10 Pro `DESKTOP-38SCKI9` (PC1), dock `USB\VID_0BDA&PID_9210\012345678976`
(Realtek RTL9210), bays: WDC SN530 512G (`G:`, Disk 3) + PNY CS1030 250GB
(`F:`, Disk 4). Raw reports: `ssk-forensics-21dec.json`,
`ssk-bench-bounded-21dec.json` (bench session logs).

## Results

- Forensics: both bays enumerate Healthy/Online; bridge serial
  `012345678976` shared by both bays (known Dec finding, unchanged);
  link `SuperSpeed (5 Gbps)` operating (V2 flags `0x3` vs `0xb` in Dec —
  port/cable path changed since).
- Integrity: 64 MiB written + SHA-256 verified per bay, `mismatches: 0`,
  `sha256_match: true` both bays; Event Log 0 errors/warnings;
  SMART delta: media errors 0, error-log entries 0, unsafe shutdowns 0,
  temperatures +3 °C (PNY) / +1 °C (WDC).
- Throughput DEGRADED vs Dec baseline: single-bay SEQ1M Q8 ≈ 37 MiB/s
  write / 37 MiB/s read (Dec: ≈446 MiB/s); dual-bay write aggregate
  ≈37 MiB/s with G: p90 latency spikes ≈1.8 s. Link negotiates
  SuperSpeed, so this is not a USB 2.0 fallback. Candidate causes:
  bay SSDs in a filled/steady-state condition, different host port/hub
  path (flags changed), or concurrent host load during the run.
  The Dec controlled baseline remains the valid performance reference;
  do not submit the degraded bounded numbers to SSK without diagnosis.

## Not re-run

Full pro matrix (QD32 random, 300 s thermal stress, Linux usbip BOT
comparison) — Dec suite stands; re-run only after the throughput
degradation is understood (port/cable/drive state check first).
