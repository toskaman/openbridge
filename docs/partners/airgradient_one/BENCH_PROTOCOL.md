# Physical reliability & soak bench protocol - AirGradient ONE (I-9PSL-DE_kit)

**STATUS: NOT YET EXECUTED ON HARDWARE.** This is the procedure the AirGradient lab runs on the
physical unit. It was written from the emulator and loopback results in `AUDIT.md`; none of the
thresholds below has been checked against a real monitor. Fill the result columns and paste the raw
JSONL back.

Unit under test: AirGradient ONE Indoor Monitor, `I-9PSL-DE_kit`, PCB v9, ESP32-C3-MINI,
firmware `3.3.9`. Record what your kit actually contains: the reference unit shipped without the
SHT40 and SGP41 daughter boards, so `atmp`, `rhum`, `tvocIndex`, `noxIndex` and `pm02Compensated`
never appear in `/measures/current` (evidence: `docs/evidence/airgradient-one-10dec.md:29`).

Host: one laptop, wired Ethernet preferred, on the same L2 network as the monitor. Record the host
hardware in field F-01. The bench is stdlib-only Python 3.14: `python scripts/verify/airgradient_bench.py`.

---

## 0. Pre-flight (10 min)

- [ ] P-01 Power the unit from a verified **5 V / 2 A** USB-C supply (kit supply is not included; a
      weak supply causes TPL5010 watchdog resets and brown-outs, `PINOUTS_AND_OPTIMIZATIONS.md:31`).
- [ ] P-02 Confirm the unit is local-only: no cloud account bound, `disableCloudConnection=true`
      visible in its mDNS TXT record.
- [ ] P-03 Resolve the unit: `ping airgradient_<serialno>.local` and record the address in F-02.
- [ ] P-04 Capture the raw payload once and archive it:
      `curl -s http://<ip>/measures/current > logs/<date>_measures_raw.json`
      `curl -s http://<ip>/config > logs/<date>_config_raw.json`
- [ ] P-05 List the metric keys present in the raw payload (F-03). A key missing here must stay
      missing in every later phase; if `atmp`/`rhum`/`tvocIndex`/`noxIndex` appear, the kit differs
      from the reference unit and the SHT40/SGP41 rows of the report must be re-opened.
- [ ] P-06 Record `boot`, `firmware`, `model`, `wifi` from the payload (F-04). `boot` is the run
      counter: any later change means the unit restarted.
- [ ] P-07 Let the unit warm up 10 min before phase 1. During warm-up PM/CO2/gas metrics are
      negative (`-1`, `-3`) and are filtered by the adapter; a negative value must never reach
      `facts()`.

Pass P-01..P-07: proceed. Any failure: stop and record it as a bench blocker.

---

## 1. Latency baseline, 600 REST iterations (15 min)

```sh
python scripts/verify/airgradient_bench.py --host <ip> --iterations 600 --interval 0.5 \
  --out logs/ag_p1_latency.jsonl > logs/ag_p1_summary.json
```

- [ ] B-01 Exit code `0` and `total_errors == 0`.
- [ ] B-02 `serialno_exposed == false` and `negative_fact_leaks == 0`.
- [ ] B-03 `latency_ms.measures_current.p50 <= 60 ms` and `p95 <= 250 ms` on wired Ethernet.
      Reference point: the 2026-12-10 run on this unit measured p50 23.7 ms / p95 76.3 ms over
      12 s (`docs/evidence/airgradient-one-10dec.md:16`).
- [ ] B-04 `latency_ms.measures_current.max <= 1500 ms`. The per-request timeout is 5 s
      (`src/adapters/airgradient_one.py:71`); a request above 1.5 s is a Wi-Fi retransmit and must be
      counted, not ignored.
- [ ] B-05 `device.model` and `device.firmware` equal the pre-flight values.
- [ ] B-06 `sentinels_detected_iterations == 0` after warm-up.

Fill F-05 with min/p50/p95/max per endpoint from `latency_ms`.

---

## 2. Sustained poll soak, 1 h at 30 s (1 h 5 min)

```sh
python scripts/verify/airgradient_bench.py --host <ip> --soak-seconds 3600 --interval 30 \
  --out logs/ag_p2_soak1h.jsonl > logs/ag_p2_summary.json
```

- [ ] S-01 `iterations >= 115` and `total_errors == 0` (`error_rate == 0.0`).
- [ ] S-02 `boot` unchanged from P-06 for the whole run: no `++` in the trace, no restart of
      mDNS advertisement (check `ping` continuity or a second `discovery` run at the end).
- [ ] S-03 p95 in this phase `<= 1.5 x` the phase-1 p95.
- [ ] S-04 `wifi` never below `-85` dBm for more than 5 consecutive samples (F-06). RSSI is read
      once per iteration from `/measures/current`; a sustained drop is a placement or antenna fault.
- [ ] S-05 Host RSS (`Get-Process python | Select WorkingSet` or `ps -o rss`) grows by less than
      25 MB over the hour. Compressed equivalent on the emulator: 1800 cycles, 0 MB growth,
      `logs/soak_1800.json`.

---

## 3. Long soak, 8 h at 30 s with passive USB-C capture (8 h)

```sh
python scripts/verify/airgradient_bench.py --host <ip> --soak-seconds 28800 --interval 30 \
  --serial <COMx or /dev/ttyACM0> --baud 115200 --out logs/ag_p3_soak8h.jsonl \
  > logs/ag_p3_summary.json
```

The capture opens the CDC port with `dtr=False, rts=False` (`scripts/verify/airgradient_bench.py:262`)
so the ESP32-C3 is not reset by the act of measuring.

- [ ] L-01 `iterations >= 950`, `total_errors == 0`.
- [ ] L-02 `boot` unchanged for 8 h.
- [ ] L-03 `serial.decode_warnings == 0`.
- [ ] L-04 UART log contains no `ESP_RST_BROWNOUT`, no `rst:0x`, no repeated
      `External watchdog feed!` gap longer than 30 s (F-07). Grep the captured JSONL for those
      strings and count them; the expected count is 0.
- [ ] L-05 CO2 and PM2.5 values printed on UART agree with the HTTP values of the same minute
      within 2 % (cross-transport oracle: two independent read paths must not disagree).
- [ ] L-06 Adapter-level `boot` in the JSONL summary equals P-06.

---

## 4. Fault injection on the physical link (45 min, 4 runs of 60 s)

Each run is the same bench call, 120 iterations at 0.5 s, while one fault is applied for 60 s in the
middle:

```sh
python scripts/verify/airgradient_bench.py --host <ip> --iterations 120 --interval 0.5 \
  --out logs/ag_p4_fault_<name>.jsonl > logs/ag_p4_<name>_summary.json
```

Faults, one per run:

- [ ] F-P4a **AP block** - block the monitor's MAC on the access point for 60 s, then restore.
- [ ] F-P4b **Host blackhole** - on the host: `netsh advfirewall firewall add rule name=ag-block
      dir=out action=block remoteip=<ip>` (Windows) or `sudo iptables -I OUTPUT -d <ip> -j DROP`,
      then remove it.
- [ ] F-P4c **Packet loss** - 20 % loss on the host's LAN interface for 60 s (`clumsy` on Windows,
      `tc qdisc` on Linux).
- [ ] F-P4d **Wi-Fi re-association** - administer a BSSID deauth of the monitor for 60 s.

Acceptance for every fault run:

- [ ] F-01 Failed iterations occur only **inside** the injection window; no failure is recorded more
      than one poll interval after the fault is removed.
- [ ] F-02 Exactly one request attempt per failed iteration (`total_requests` grows by 3 per
      iteration, never by 6). The adapter performs one attempt with no internal retry; the emulator
      run of 1000 fault cycles recorded `handle_delta 0`, `thread_delta 0`
      (`logs/fault_injection_leak.json`).
- [ ] F-03 The error text stays inside the adapter contract - `GET /measures/current failed: ...`,
      `... HTTP 503 ...` or `... not JSON` - and never a raw traceback name such as
      `IncompleteRead`, `RemoteDisconnected` or `ConnectionResetError` (F-08, count them).
- [ ] F-04 After the fault, the first good iteration returns all keys from P-05 exactly once, with
      no stale or duplicated values.
- [ ] F-05 No watchdog reset in the unit's UART log caused by the fault window.

---

## 5. Write and Undo on hardware (20 min)

```sh
python - <<'PY'
import json, urllib.request
ip = '<ip>'
def get(p):
    return json.load(urllib.request.urlopen('http://%s%s' % (ip, p), timeout=5))
def put(doc):
    req = urllib.request.Request('http://%s/config' % ip, data=json.dumps(doc).encode(),
                                 headers={'Content-Type': 'application/json'}, method='PUT')
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status, r.read()[:120]
print('before', get('/config'))
print('put', put({'ledBarBrightness': 100}))
print('after', get('/config'))
print('restore', put({'ledBarBrightness': 60}))
PY
```

- [ ] W-01 The `PUT /config` response body is recorded verbatim in F-09. The emulator answers
      `200 text/plain Success`; that answer is **unverified** against firmware 3.3.9 and the adapter
      accepts either a JSON object or `Success`/`OK` text (`src/adapters/airgradient_one.py:256-267`).
- [ ] W-02 `GET /config` after the write reports `ledBarBrightness: 100`, and the panel visibly
      changes.
- [ ] W-03 10 consecutive `brightness -> value -> restore` cycles all read back exactly; no cycle
      needs a second write.
- [ ] W-04 With `configurationControl: cloud` set on the unit (if the firmware exposes it), local
      writes are refused by the adapter before any request is sent.
- [ ] W-05 `led_bar_test` command produces the LED sweep exactly once per call.

---

## 6. Brown-out sensitivity (30 min, destructive-tier, requires the lab's consent)

- [ ] V-01 Repeat phase 1 with a 5 V / 1 A supply. Expect brown-outs, TPL5010 resets or `boot`
      increments. Record how many iterations fail and with which error text (F-10).
- [ ] V-02 Restore the 5 V / 2 A supply and confirm `boot` stabilises again.
- [ ] V-03 No OpenBridge state (undo record, last config) survives a reboot in a corrupt form: after
      the reset, `GET /config` must report the unit's own stored values, not the ones OpenBridge
      believed it had set.

---

## Fields to fill and paste back

| Field | Meaning | Value |
|---|---|---|
| F-01 | Host CPU / OS / Python | |
| F-02 | Monitor IP, serialno, PCB revision, PSU | |
| F-03 | Metric keys present in `/measures/current` | |
| F-04 | Pre-flight `boot` / `firmware` / `model` / `wifi` | |
| F-05 | Phase 1 min / p50 / p95 / max per endpoint (ms) | |
| F-06 | Phase 2 lowest `wifi` reading and duration | |
| F-07 | UART: lines, bytes, watchdog feeds, resets | |
| F-08 | Raw exception text seen per fault (if any) | |
| F-09 | Verbatim `PUT /config` status and body | |
| F-10 | Phase 6 failures and error text | |
| F-11 | Anything that failed a checkbox, with the log line | |

Return: the six `logs/ag_p*.jsonl` files, the six summary JSONs, the raw `measures`/`config`
captures, and this table. A phase counts as passed only when every checkbox in it is ticked.
