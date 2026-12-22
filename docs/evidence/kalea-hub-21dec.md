# Kalea Informatique VL822 hub — Real Hardware Verification, Day 2 (2026-12-21)

- **Public Device ID:** `kalea-vl822-hub-01`
- **Product:** Kalea Informatique USB DATA3.2 GEN2 HUB 7 Data Ports (VIA Labs VL822)
- **Timestamp (UTC):** `2026-12-21T17:47:25Z` (bench run, mode `all`)
- **Base commit SHA:** `8147c41205a735c5762d50eb3adadf3da507ecd1`
- **Suite:** `dev/kalea_hub_bench.py --mode all` (exit code 0)

## Why this session exists

The 2026-12-12 Day-1 evidence recorded 2 qualifying runs on a single UTC day;
`docs/partners/VERIFIED.md` needs at least 2 different UTC days. This
2026-12-21 run is Day 2 on the same bench host (Windows 10, PC1).

## Observed results

| Check | Result |
|---|---|
| VL822 hub detected | yes — `hub_detected: true`, cascade detected, negotiated **SS_5G** (no HS-only fallback) |
| VL822 nodes | **4** total (2× USB3 PID 0822 + 2× USB2 PID 2822) |
| Serial retention (5 s) | 4 ports before and after (COM15, COM16, COM17, COM20) — `retention_ok: true`, none missing |
| Downstream correlation | 9 devices correlated, **6 via the Kalea hub** (incl. AirGradient ONE on COM15 and CrowPanel-43 on COM20) |
| CrowPanel-43 v5 sealed via hub | ok — `CROWPANEL-43` on COM20 (CH340 1A86:7522), tier-2, USB2 hub bus, authenticated session |
| USB event log (15 min window) | 1 event total, **0 errors, 0 warnings, 0 resets/re-enumerations** |
| OpenBridge live mode | doctor/discovery executed (rc 0) |

Full machine-readable report: `E:\VMTests\logs\kalea-day2-21dec.json`
(bench artifact of the 2026-12-21 session; text summary above).

## Independent oracle

Win32 USB topology enumeration (`IOCTL_USB_GET_NODE_CONNECTION_INFORMATION_EX_V2`
on the root hub) and the Windows Kernel-PnP event log — both independent of
OpenBridge. Serial retention is observed by re-enumerating COM ports before
and after the capture window.

## Limitations

- Same bench host and same hub as Day 1 (2026-12-12) — this run proves
  repeatability across UTC days, not a second physical unit.
- Bare-metal Linux (`uhubctl`), macOS and 10 Gbps storage throughput remain
  unmeasured (no such bench attached); they are still open in
  `docs/partners/KALEA.md`.
