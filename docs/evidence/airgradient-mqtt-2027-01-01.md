# Evidence: AirGradient ONE MQTT Soak and Live Bench (2027-01-01)

## Device Identity

- **Model**: `I-9PSL`
- **Firmware**: `3.3.9`
- **Serial Port**: `COM15` (via Kalea VL822 hub)
- **Run Date (UTC)**: `2027-01-01`

## W6 MQTT Soak Log Verification

| Metric | Verified Value |
| --- | --- |
| Source Host | `W6` |
| SHA-256 | `2990863e81a60c56b2514756d878c77c545d5797592646b5a5fa61a48af03825` |
| Log Size / Lines | `217938` bytes / `580` total lines |
| Parsed Messages | `574` / `574` (`0` bad JSON, `0` sequence breaks) |
| Soak Start (UTC) | `2026-12-22T16:08:07Z` |
| Message Window (UTC) | `2026-12-22T16:09:03Z` to `2026-12-23T02:07:18Z` (`9.97` h) |
| Inter-Message `dt` | min `59.0` s / avg `62.64` s / max `1570.0` s |
| Gaps > `75` s | `1` gap: msg `#43` (`2026-12-22T16:51:03Z`) to `#44` (`2026-12-22T17:17:13Z`), `1570.0` s |
| Wi-Fi RSSI | min `-46` dBm / max `-33` dBm / avg `-36.5` dBm |
| CO2 (`rco2`) | min `612.33` ppm / max `2624.33` ppm |
| Boot Values | `0` / `0` (`[[0, 0]]`) |

### Soak Log Notes

- **Broker Reconnects**: `2` reconnect events recorded on `2026-12-24` (`12:09:16Z` and `18:52:16Z`, `EOFError` broker closed connection) with `total=574` unchanged.
- **No Message After The Window**: nothing more arrived after `2026-12-23T02:07:18Z`, although the listener ran until at least `2026-12-24T18:52:17Z`. The log does not show why, so this run proves about 10 h, not two days.
- **Absent Sensors**: SHT40/SGP41 fields (`atmp`, `rhum`, `tvoc`, `nox`) are absent on this unit.

## Live Bench Checks (2027-01-01)

- **Local REST API**: HTTP `200` confirmed (`model`: `I-9PSL`, `firmware`: `3.3.9`, `pm01`: `184.17`, `pm01Standard`: `277.33`, `pm003Count`: `65535`, `rco2`: `1603.33`, `wifi`: `-43`, `boot`: `0`, `bootCount`: `0`).
- **UART via Kalea (`COM15`)**: `767` bytes read with `0` read errors.
- **Live W6 MQTT (`mosquitto_sub`)**: Received live message on `2027-01-01` confirming broker authentication and publishing remain operational (broker endpoint, credentials and device serial redacted):
  - `topic`: `airgradient/readings/[REDACTED]`
  - `model`: `I-9PSL`, `firmware`: `3.3.9`, `pm01`: `180`, `rco2`: `1542.67`, `wifi`: `-42`, `boot`: `0`

## Related LAN Sensor Note

- **Shelly H&T Gen3 (`2027-01-01`)**: Unreachable on LAN (`mdns_reachable`: `false`, `lan_http_rpc_found`: `false`; likely sleeping on battery, unplugged, or on another subnet). The `60`-minute USB-C cadence test was not run.
