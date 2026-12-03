# OpenBridge — Jury start here

**One AI. Many devices. New possibilities.** Meta AI helps different devices
understand, connect, and control one another — through verified capabilities,
explicit authorization, and observable results.

## In 30 seconds

OpenBridge turns disconnected hardware into one permission-aware system. Ask in
plain language; local Meta models (Llama 3.2, Muse Glimmer) propose controls;
deterministic gates validate them; you approve; the devices act; independent
read-back proves it. The breakthrough: **Meta AI composes new cross-device
controls that never existed as integrations** — a TV panel driving a robot
vacuum — while deterministic gates enforce safety. Without Meta inference
there is no plain-language control, no generated panels, and no usable device
explanations — only static device plumbing. 37 verified evidence rows, honest
limits stated inline.

## In 2 minutes: demonstrated on real devices

| # | Demonstration | Proof |
|---|---|---|
| 1 | Glimmer-generated TV panel → vacuum dispatch → revoke → verified deny | [S5](../evidence/s5-tv-panel-31oct.md) · [S5b](../evidence/s5b-safe-seek-31oct.md) |
| 2 | Llama-planned quiet mode: TV vol 22→21 + vacuum dock, read back | [S4](../evidence/s4-quiet-mode-31oct.md) |
| 3 | Phone/TV BLE relays + proven TV-to-phone handover | [handover](../release/COMPLETE_HANDOVER.md) · [row 29](../DEVICE_EVIDENCE.json) |
| 4 | Phone, TV, Watch7 Companions paired; native watch controls | [G04](../evidence/g04-watch-30oct.md) · [matrix](../HARDWARE_TEST_MATRIX.md) |
| 5 | Refusals as first-class outcomes (timeline + receipts) | [report](OVERNIGHT_REPORT_31OCT.md) §B |
| 6 | 2nd PC jobs, Freebox inventory, vacuum reads, legacy VMs, AVD, ESP32-QEMU | [matrix](../HARDWARE_TEST_MATRIX.md) |
| 7 | Owner manual presses START + DOCK → oracle standby→goto_charge | [S5c](../evidence/s5-tv-panel-01nov-manual.md) |
| 8 | TV wake + Companion reveal oracle-verified; sleep owner-confirmed (UNVERIFIED receipt) | [TV-PWR](../evidence/tv-sleep-02nov.md) |

Limits up front: S5/S5b presses were ADB-injected (labeled); the press leg
is since superseded by owner manual presses (S5c), while vacuum motion
stays oracle-proven, never filmed; watch→TV volume is verified via an owner
press on the watch (S6); TV wake needs the remote on the owner set (Wi-Fi
ADB drops in sleep) — see [runbook](DEMO_PHYSICAL_RUNBOOK.md) and
[limits](../KNOWN_LIMITATIONS.md).

## In 5 minutes: run it yourself

```sh
git clone https://github.com/toskaman/openbridge.git
cd openbridge
python -m unittest discover -s tests   # 2378 tests, no hardware needed
python -m src.cli judge demo           # offline demo → DEMO_COMPLETE
python -m src.server                   # → http://127.0.0.1:18765
```

Submitted revision: release tag v0.3.2 (docs-only over v0.3.1: official video re-voiced with Meta MMS-TTS, https://youtu.be/TZaxCcRmrLQ; video-link commit on v0.3.0 `a413829`; content freeze `7d74757`, merge #188; full SHAs in docs/archive/submission/FINAL_SUBMISSION.md; count history: 2115 main-line-era / 2132 jury-final / 2378 absolute-final). See the [compliance checklist](COMPLIANCE_CHECKLIST.md) line-in-sand.

No hardware? The offline demo, fixtures, and browser smokes reproduce the safe
subset. With hardware: [QUICKSTART](../QUICKSTART.md). With models:
`dev.start_local_meta` (Llama 3B, CPU) and `dev.start_glimmer` (Glimmer 30B).

## In 10 minutes: technical evidence

- [Claim ↔ evidence matrix](CLAIM_EVIDENCE_MATRIX.md) — every claim, one status, one source
- [Verified capabilities](VERIFIED_CAPABILITIES.md) — scenario-by-scenario verdicts
- [Hardware matrix](../HARDWARE_TEST_MATRIX.md) + [registry](../DEVICE_EVIDENCE.json) — 37 rows
- [Benchmark status](../benchmark/STATUS.md) + [model usage](../MODEL_USAGE_AND_EVALUATION.md)
- [Release evidence](../archive/RELEASE_EVIDENCE.md) · [release status](../archive/RELEASE_STATUS.md)
- [Compliance checklist](COMPLIANCE_CHECKLIST.md) — portal items marked OPEN stay OPEN
- [Final storyboard](DEMO_STORYBOARD_FINAL.md) · [narration](DEMO_NARRATION.md) · [capture checklist](VIDEO_CAPTURE_CHECKLIST.md)

## Featured evidence (the extraordinary example + 7)

| Feature | Demo | Hardware | Meta contribution | Result | Oracle | Limits | Proof | Source |
|---|---|---|---|---|---|---|---|---|
| TV vacuum panel (S5) | Ask → panel → press → revoke | TV 11 + vacuum, REAL | Glimmer 30B panel synthesis | tx-ab731d7b885b5e1a, revoke→deny | OCR render, Tuya re-read | adb press, docked, n=1 | [S5](../evidence/s5-tv-panel-31oct.md) | row 28 |
| Safe seek (S5b) | T2 FIND → beep → poll → revoke | TV 11 + vacuum, REAL | Glimmer T2 panel | tx-4a96f8f626a1adc5 EXECUTED_UNVERIFIED | 15×2 s polls, fault 0 | adb press, beep unproven | [S5b](../evidence/s5b-safe-seek-31oct.md) | row 30 |
| Quiet pair (S4) | Llama plan → TV + vacuum | TV 11 + vacuum, REAL | Llama 3B 2-step plan | vol 22→21, dock acked | adb dumpsys, Tuya read | docked, n=1 | [S4](../evidence/s4-quiet-mode-31oct.md) | row 27 |
| BLE relay + handover | Phone/TV scans, failover | Phone + TV, REAL | Rules + signed channel | dedup + consent-void | second relay scan | one TV, PC has no BT | [handover](../release/COMPLETE_HANDOVER.md) | rows 25, 29 |
| S6 watch→TV volume | Owner press → TV vol step → revoke | Watch7 + TV 11, REAL | None (companion dispatch) | tx-5b326915aef0f777, MUSIC 23→24 | dumpsys audio + TV volume-event log | no watch shots, denial-by-absence, n=1+R1 | [S6](../evidence/s6-watch-tv-volume-01nov.md) | row 34 |
| Refusal channel | Denied press in timeline | Server + UI | Structured verdicts | TDD 3/3, red render | API + events | shot staged from live UI | [report](OVERNIGHT_REPORT_31OCT.md) | §B |
| Manual press (S5c) | Owner START + DOCK → oracle | TV 11 + vacuum, REAL | Panel reused (fresh blocked) | tx-8abdd1eb, tx-63ee07451c4099ce | Tuya standby→goto_charge | motion unfilmed, n=1 | [S5c](../evidence/s5-tv-panel-01nov-manual.md) | row 36 |
| TV power + reveal | Wake + foreground verified; sleep sent, owner-confirmed | TV 11, REAL | None (PC-driven skills) | wake + foreground verified | mWakefulness, mFocusedApp | sleep receipt UNVERIFIED, remote wakes | [TV-PWR](../evidence/tv-sleep-02nov.md) | row 37 |

Full detail for all 37 rows: [claim ↔ evidence matrix](CLAIM_EVIDENCE_MATRIX.md)
+ [registry](../DEVICE_EVIDENCE.json) + [verified capabilities](VERIFIED_CAPABILITIES.md).
