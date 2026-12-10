# Altair Milestone Report & GitHub Profile Draft

---

## 1. Email prêt à envoyer à Altair

* **From:** `toskaman5962@gmail.com`
* **To:** `customer-support@airgradient.com`
* **Subject:** `Re: Ticket #1404 — Order #AG-ENRWY (AirGradient ONE I-9PSL-DE_kit received & OpenBridge integration update)`

~~~text
Hi Altair,

Quick milestone update regarding Order #AG-ENRWY (Ticket #1404):

1. Hardware received, assembled & live-tested
I received the AirGradient ONE kit (`I-9PSL-DE_kit`, PCB v9, firmware `3.3.9`) on December 10, 2026, and completed assembly and Wi-Fi local-only setup (`disableCloudConnection: true`). Note: my `#AG-ENRWY` box included the PCB v9, OLED + LED bar, PMS5003, and Senseair S8/S88 modules, while the small SHT40 (T/RH) and SGP41 (VOC/NOx) daughter boards were not in the parcel — OpenBridge handles their absence cleanly by omitting those fields without error.

2. Native OpenBridge driver & real-hardware proof (`VERIFIED` in `docs/DEVICE_EVIDENCE.json`)
I completed the native local-first OpenBridge integration and verified it end-to-end on the real `I-9PSL-DE` unit:
- Typed local REST adapter (`src/adapters/airgradient_one.py`): reads `GET /measures/current` and `GET /config` over LAN with no cloud dependency, read-only by default (`allow_writes=False`), opt-in reversible writes with read-back verification and Undo, strict policy refusals for sensitive actions (firmware/OTA/reset/broker/cloud overrides), warm-up negative sentinel filtering (`-1` / `-3`) without substituting `0`, and `serialno` strictly excluded from `facts()` (used only for salted pseudonymization on ingest).
- Local discovery & runtime primitives: mDNS `_airgradient._tcp` integration (`discovery.py`) and consent/receipt/Undo hooks (`primitives.py`).
- Live hardware verification (`docs/evidence/airgradient-one-10dec.md`):
  - `387/387` HTTP REST soak requests (`0` errors, p50 `23.7 ms`, p95 `76.3 ms`).
  - Concurrent passive USB-CDC UART log capture (`20` lines, `0` errors, confirming TPL5010 watchdog feed and matching CO₂ / PM2.5 values).
  - Opt-in `led_bar_test`, `ledBarBrightness` (`100 -> 60 -> 100`), and `ledBarMode` (`co2 -> pm -> co2`) verified with exact read-back and Undo.
  - Faithful loopback emulator (`src/adapters/airgradient_one_emulator.py`) + 61+ green unit tests + offline `parse_mqtt_payload(...)`.

3. Next step: multi-hour soak, live MQTT broker & optimization report
I will continue longer-duration reliability soak runs and live offline MQTT broker testing via `scripts/verify/airgradient_bench.py`, and have prepared technical feedback & optimization notes in `PINOUTS_AND_OPTIMIZATIONS.md`.

4. Co-marketing & logo usage confirmation
Could you please send a brief written confirmation that we have AirGradient's permission to:
- Include the official AirGradient logo (`partner-airgradient.svg`) in the OpenBridge repository / partner badge, and
- Publish the OpenBridge × AirGradient partner page (`CO_MARKETING.md`) linking directly to https://www.airgradient.com and the AirGradient ONE (`I-9PSL-DE`)?

Thanks again for the support and for building such an open, developer-friendly monitor!

Best regards,
Toskaman
https://github.com/toskaman
~~~

---

## 2. Snippet Markdown prêt à coller sur `https://github.com/toskaman`

~~~markdown
### Supported Hardware Partners & Local-First Integrations

<p align="left">
  <a href="https://www.airgradient.com" target="_blank" rel="noopener noreferrer">
    <img src="https://img.shields.io/badge/AirGradient-ONE%20(I--9PSL--DE)-1B7F5C?style=for-the-badge&logo=airgradient&logoColor=white" alt="AirGradient ONE (I-9PSL-DE)" />
  </a>
</p>

- **AirGradient ONE (`I-9PSL-DE`)** — Native 100% local HTTP REST & MQTT adapter in **OpenBridge** (mDNS `_airgradient._tcp`, read-only by default, reversible settings with Undo, salted pseudonymization). Learn more at [airgradient.com](https://www.airgradient.com) · [AirGradient ONE (`I-9PSL-DE`)](https://www.airgradient.com/indoor/).
~~~
