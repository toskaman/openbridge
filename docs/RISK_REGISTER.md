# Current risks

> 🇫🇷 [Lire en français](RISK_REGISTER.fr.md)

Updated 3 Dec 2026 (row 2: CPace now required by default). Full threat model: [THREAT_MODEL.md](THREAT_MODEL.md). The 27 Oct snapshot is kept below for history.

| # | Risk | Mitigation today | Next step |
|---|---|---|---|
| 1 | **Hardware diversity.** Real-hardware evidence covers a few devices (Xiaomi and Blackview phones, one Android TV, a Galaxy Watch7, a Tuya vacuum, a Freebox, Windows PCs). Other vendors may behave differently. | Adapters fail closed; every action is read back and reported as unverified when it cannot be confirmed. | Partner hardware; real Zigbee / Matter devices through Home Assistant ([procedure](HOME_ASSISTANT.md#test-with-your-real-devices)). |
| 2 | **Old Companions pair with the legacy code derivation**, which a recorded pairing exposes to offline guessing. | CPace pairing since Companion 0.13.0, now **required by default**: legacy pairing is refused unless the owner sets `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1` for one too-old Companion ([relay.py](../src/fabric/relay.py)). Relays paired earlier keep their keys and stay labelled `legacy-v1`. | Reinstall a current Companion on every device and re-pair the remaining `legacy-v1` relays. |
| 3 | **BridgeWindows v4 is authenticated but not encrypted** on the LAN. | PSK of 16+ characters, mutual HMAC, specific LAN bind address, read-only allowlist. | v5 sealed transport (X25519 + XChaCha20-Poly1305): master, Linux and Windows agents and the CrowPanel firmware done; v4 agents refused by default since 6 Dec 2026 (`OPENBRIDGE_ALLOW_PLAIN=1` to accept them, with a warning per connection); Arduino ESP32 agents pending. |
| 4 | **Local models are weak at planning**; the dedicated command model (`openbridge-intent` v4) only turns a sentence into one skill, planning stays on general models. | Safety never depends on the model: typed skills, consent per action, read-back, refusals by policy. | Keep planning on reviewed general models; measure the command model on each new device class ([AI training](AI_TRAINING.md)). |
| 5 | **Large local models compete for one GPU.** | Pinned model registry, STT VRAM admission with CPU fallback, worker isolation. | Idle TTL for the STT worker. |
| 6 | **Loopback isolation does not stop malicious software running as the same local user.** | Out of scope by design; secrets in the OS vault, never logged. | — |
| 7 | **A compromised paired device can report false observations.** | Observations are observe-only and never trigger actions by themselves. | Cross-device corroboration for safety-relevant observations. |

## Snapshot of 27 Oct 2026 (history)

1. Hardware diversity: evidence comes from one phone (Xiaomi, Android 14) and one Android TV (Android 11). Other vendors may differ; adapters fail closed and the UI shows vendor-aware guidance.
2. Physical cable pull during revert is verified on one phone, including quarantine and exact recovery after reconnect. Cable loss during other write phases/devices remains unproven. Five process-kill recovery points are separately recorded in EVIDENCE_LEDGER.md.
3. Muse Glimmer needs ~18 GB; on a 16 GB GPU shared with other models it may need other local models unloaded. The product never substitutes another model silently.
4. Relay security relies on on-screen pairing and the Companion being in the foreground; a compromised paired device could report false observations (they are observe-only and never trigger actions).
5. Loopback isolation does not protect against malicious software running as the same local user.
6. Event-start confirmation was participant-reported; organizer answers to office-hours questions were pending.
