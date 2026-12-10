#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""AirGradient ONE (I-9PSL-DE) local verification & stress-test bench.

Supports:
  - Local HTTP REST stress-testing (`GET /measures/current` + `GET /config`) on real hardware
    (`--host`) or loopback emulator (`--emulated`).
  - Passive UART / USB-CDC serial capture (`--serial COM15`) with `dtr=False` and `rts=False`
    so the ESP32-C3 is never reset.
  - Offline MQTT payload validation via `parse_mqtt_payload(...)` (`--mqtt-payload`).
  - Long-duration soak runs (`--soak-seconds`, `--iterations`, `--interval`) with JSON summary
    output and optional JSONL trace export (`--out`).
"""
import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.adapters.airgradient_one import (
    AirgradientOne,
    AirgradientOneBlocked,
    AirgradientOneError,
    AirgradientOneTransport,
    parse_mqtt_payload,
)

_SENTINEL_KEYS = (
    'pm01',
    'pm02',
    'pm02Compensated',
    'pm10',
    'rco2',
    'tvocIndex',
    'noxIndex',
    'rhum',
    'rhumCompensated',
)


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def _percentile(sorted_vals, pct):
    if not sorted_vals:
        return None
    if len(sorted_vals) == 1:
        return round(sorted_vals[0], 3)
    rank = (pct / 100.0) * (len(sorted_vals) - 1)
    lo = int(math.floor(rank))
    hi = int(math.ceil(rank))
    if lo == hi:
        return round(sorted_vals[lo], 3)
    frac = rank - lo
    val = sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * frac
    return round(val, 3)


def _latency_summary(samples_ms):
    if not samples_ms:
        return {'count': 0, 'min': None, 'p50': None, 'p95': None, 'max': None}
    ordered = sorted(samples_ms)
    return {
        'count': len(ordered),
        'min': round(ordered[0], 3),
        'p50': _percentile(ordered, 50.0),
        'p95': _percentile(ordered, 95.0),
        'max': round(ordered[-1], 3),
    }


def _detect_sentinels(raw_doc):
    found = {}
    if not isinstance(raw_doc, dict):
        return found
    for key in _SENTINEL_KEYS:
        val = raw_doc.get(key)
        if not isinstance(val, bool) and isinstance(val, (int, float)) and val < 0:
            found[key] = val
    return found


def _write_jsonl(fp, record):
    if fp is not None:
        fp.write(json.dumps(record, ensure_ascii=False) + '\n')
        fp.flush()


def run_rest_bench(host, port, timeout, iterations, soak_seconds, interval, jsonl_fp=None):
    transport = AirgradientOneTransport(host, port=port, timeout=timeout)
    adapter = AirgradientOne(transport, allow_writes=False)

    measures_ms = []
    config_ms = []
    overall_ms = []
    errors = 0
    error_samples = []
    sentinel_hits = 0
    sentinel_keys = {}
    serialno_exposed = False
    negative_fact_leaks = 0
    total_requests = 0
    completed = 0
    last_firmware = None
    last_model = None
    last_config_control = None

    start_mono = time.monotonic()
    deadline = start_mono + soak_seconds if soak_seconds > 0 else None
    target_iters = iterations if iterations > 0 else (1 if soak_seconds <= 0 else 0)

    while True:
        if deadline is not None:
            if completed >= target_iters and time.monotonic() >= deadline:
                break
        elif completed >= target_iters:
            break

        iter_idx = completed + 1
        iter_record = {
            'ts': _utc_now(),
            'type': 'rest_iteration',
            'iteration': iter_idx,
            'host': host,
            'port': port,
        }

        try:
            total_requests += 1
            t0 = time.perf_counter()
            raw_measures = transport._request('GET', '/measures/current')
            dt_measures = (time.perf_counter() - t0) * 1000.0
            measures_ms.append(dt_measures)
            overall_ms.append(dt_measures)

            sentinels = _detect_sentinels(raw_measures)
            if sentinels:
                sentinel_hits += 1
                for k, v in sentinels.items():
                    sentinel_keys[k] = sorted(set(sentinel_keys.get(k, []) + [v]))

            total_requests += 1
            t1 = time.perf_counter()
            facts = adapter.facts()
            dt_facts = (time.perf_counter() - t1) * 1000.0
            overall_ms.append(dt_facts)

            fact_map = {item['name']: item['value'] for item in facts}
            if 'serialno' in fact_map:
                serialno_exposed = True
                errors += 1
                error_samples.append('serialno leaked in adapter.facts()')

            for key in _SENTINEL_KEYS:
                if key in fact_map and isinstance(fact_map[key], (int, float)) and fact_map[key] < 0:
                    negative_fact_leaks += 1
                    errors += 1
                    error_samples.append(f'negative sentinel leaked for {key}={fact_map[key]}')

            last_firmware = fact_map.get('firmware', last_firmware)
            last_model = fact_map.get('model', last_model)

            total_requests += 1
            t2 = time.perf_counter()
            cfg = transport.read_config()
            dt_cfg = (time.perf_counter() - t2) * 1000.0
            config_ms.append(dt_cfg)
            overall_ms.append(dt_cfg)
            last_config_control = cfg.get('configurationControl', last_config_control)

            iter_record.update({
                'ok': True,
                'measures_ms': round(dt_measures, 3),
                'facts_ms': round(dt_facts, 3),
                'config_ms': round(dt_cfg, 3),
                'sentinels': sentinels,
                'facts_count': len(facts),
                'configurationControl': last_config_control,
            })
        except (AirgradientOneError, AirgradientOneBlocked, OSError, ValueError) as exc:
            errors += 1
            msg = str(exc)
            if len(error_samples) < 20:
                error_samples.append(msg)
            iter_record.update({'ok': False, 'error': msg})

        _write_jsonl(jsonl_fp, iter_record)
        completed += 1

        if interval > 0:
            still_going = (
                (deadline is not None and time.monotonic() < deadline)
                or completed < target_iters
            )
            if still_going:
                time.sleep(interval)

    elapsed_s = round(time.monotonic() - start_mono, 3)
    error_rate = round(errors / total_requests, 6) if total_requests else 0.0
    return {
        'host': host,
        'port': port,
        'elapsed_s': elapsed_s,
        'iterations': completed,
        'total_requests': total_requests,
        'errors': errors,
        'error_rate': error_rate,
        'error_samples': error_samples,
        'serialno_exposed': serialno_exposed,
        'negative_fact_leaks': negative_fact_leaks,
        'sentinels_detected_iterations': sentinel_hits,
        'sentinel_values_seen': sentinel_keys,
        'device': {
            'model': last_model,
            'firmware': last_firmware,
            'configurationControl': last_config_control,
        },
        'latency_ms': {
            'overall': _latency_summary(overall_ms),
            'measures_current': _latency_summary(measures_ms),
            'config': _latency_summary(config_ms),
        },
    }


def run_serial_capture(port, baud, duration_s, jsonl_fp=None):
    try:
        import serial  # type: ignore
    except ImportError:
        msg = 'pyserial is not installed; install it with `pip install pyserial` to capture UART/USB-CDC.'
        print(f'[airgradient_bench] {msg}', file=sys.stderr)
        return {
            'status': 'skipped_missing_pyserial',
            'port': port,
            'baud': baud,
            'dtr': False,
            'rts': False,
            'errors': 0,
            'message': msg,
        }

    lines_read = 0
    bytes_read = 0
    decode_warnings = 0
    sample_lines = []
    errors = 0
    error_msg = None
    start_mono = time.monotonic()
    deadline = start_mono + max(0.5, float(duration_s))

    ser = serial.Serial()
    ser.port = port
    ser.baudrate = int(baud)
    ser.timeout = 0.25
    # Explicitly disable DTR and RTS before open() so ESP32-C3 USB-Serial/JTAG never resets.
    ser.dtr = False
    ser.rts = False

    try:
        ser.open()
        while time.monotonic() < deadline:
            raw_line = ser.readline()
            if not raw_line:
                continue
            bytes_read += len(raw_line)
            lines_read += 1
            text = raw_line.decode('utf-8', errors='replace').rstrip('\r\n')
            if '\ufffd' in text:
                decode_warnings += 1
            if len(sample_lines) < 10:
                sample_lines.append(text[:200])
            _write_jsonl(jsonl_fp, {
                'ts': _utc_now(),
                'type': 'serial_line',
                'port': port,
                'bytes': len(raw_line),
                'line': text[:512],
            })
    except OSError as exc:
        errors += 1
        error_msg = str(exc)
    finally:
        if ser.is_open:
            ser.close()

    return {
        'status': 'ok' if errors == 0 else 'error',
        'port': port,
        'baud': int(baud),
        'dtr': False,
        'rts': False,
        'elapsed_s': round(time.monotonic() - start_mono, 3),
        'lines_read': lines_read,
        'bytes_read': bytes_read,
        'decode_warnings': decode_warnings,
        'sample_lines': sample_lines,
        'errors': errors,
        'error': error_msg,
    }


def run_mqtt_bench(payload_arg, jsonl_fp=None):
    path = Path(payload_arg)
    if path.is_file():
        raw_bytes = path.read_bytes()
        source = str(path)
    else:
        raw_bytes = payload_arg.encode('utf-8')
        source = '<inline>'

    raw_sentinels = {}
    raw_had_serialno = False
    try:
        raw_doc = json.loads(raw_bytes.decode('utf-8'))
        if isinstance(raw_doc, dict):
            raw_sentinels = _detect_sentinels(raw_doc)
            raw_had_serialno = 'serialno' in raw_doc
    except (ValueError, UnicodeDecodeError):
        pass

    t0 = time.perf_counter()
    try:
        parsed = parse_mqtt_payload(raw_bytes)
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        serialno_exposed = 'serialno' in parsed
        result = {
            'status': 'ok' if not serialno_exposed else 'error',
            'source': source,
            'bytes': len(raw_bytes),
            'parse_ms': dt_ms,
            'raw_had_serialno': raw_had_serialno,
            'serialno_exposed': serialno_exposed,
            'raw_sentinels_filtered': raw_sentinels,
            'parsed_keys': sorted(parsed.keys()),
            'parsed_metrics': parsed,
            'errors': 1 if serialno_exposed else 0,
        }
    except AirgradientOneError as exc:
        dt_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        result = {
            'status': 'error',
            'source': source,
            'bytes': len(raw_bytes),
            'parse_ms': dt_ms,
            'errors': 1,
            'error': str(exc),
        }

    _write_jsonl(jsonl_fp, {'ts': _utc_now(), 'type': 'mqtt_offline', **result})
    return result


def build_parser():
    parser = argparse.ArgumentParser(
        description='AirGradient ONE (I-9PSL-DE) local REST / UART / MQTT verification bench.'
    )
    parser.add_argument('--host', help='Device IP or .local hostname (e.g. airgradient_ecda3b1eaaaf.local).')
    parser.add_argument('--port', type=int, default=80, help='HTTP port (default: 80).')
    parser.add_argument('--timeout', type=float, default=5.0, help='HTTP timeout in seconds (default: 5.0).')
    parser.add_argument(
        '--emulated',
        action='store_true',
        help='Start AirgradientOneEmulator().serve_http() on loopback and validate the bench end-to-end.',
    )
    parser.add_argument(
        '--emulated-warmup',
        action='store_true',
        help='Start the emulator in warm-up mode (-1/-3 sentinels active) for all iterations.',
    )
    parser.add_argument('--iterations', type=int, default=10, help='Number of REST iterations (default: 10).')
    parser.add_argument(
        '--soak-seconds',
        type=float,
        default=0.0,
        help='Run REST stress-test for at least N seconds (default: 0, disabled).',
    )
    parser.add_argument(
        '--interval',
        type=float,
        default=0.0,
        help='Delay in seconds between REST iterations (default: 0.0).',
    )
    parser.add_argument(
        '--serial',
        dest='serial_port',
        help='Passive UART/USB-CDC port (e.g. COM15 or /dev/ttyACM0; opens with dtr=False, rts=False).',
    )
    parser.add_argument('--baud', type=int, default=115200, help='Serial baud rate (default: 115200).')
    parser.add_argument(
        '--serial-seconds',
        type=float,
        default=5.0,
        help='Passive serial capture duration in seconds (default: 5.0).',
    )
    parser.add_argument(
        '--mqtt-payload',
        help='Path to a JSON file or inline JSON payload to validate offline with parse_mqtt_payload().',
    )
    parser.add_argument('--out', help='Optional path to export JSONL event trace + summary.')
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if not any((args.host, args.emulated, args.serial_port, args.mqtt_payload)):
        parser.print_help(sys.stderr)
        return 2

    summary = {
        'ts': _utc_now(),
        'mode': 'emulated' if args.emulated else 'hardware_or_offline',
        'results': {},
        'total_errors': 0,
    }

    jsonl_fp = None
    try:
        if args.out:
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            jsonl_fp = out_path.open('w', encoding='utf-8')

        if args.emulated:
            from src.adapters.airgradient_one_emulator import AirgradientOneEmulator

            emu = AirgradientOneEmulator(warmup=args.emulated_warmup)
            srv = emu.serve_http(host='127.0.0.1', port=0)
            try:
                emu_host, emu_port = srv.server_address
                rest_res = run_rest_bench(
                    host=emu_host,
                    port=emu_port,
                    timeout=args.timeout,
                    iterations=args.iterations,
                    soak_seconds=args.soak_seconds,
                    interval=args.interval,
                    jsonl_fp=jsonl_fp,
                )
                # Always run a 1-shot warm-up sentinel check when not already in warmup mode.
                if not args.emulated_warmup:
                    emu.warmup = True
                    warmup_res = run_rest_bench(
                        host=emu_host,
                        port=emu_port,
                        timeout=args.timeout,
                        iterations=1,
                        soak_seconds=0.0,
                        interval=0.0,
                        jsonl_fp=jsonl_fp,
                    )
                    emu.warmup = False
                    rest_res['warmup_sentinel_check'] = {
                        'sentinels_detected_iterations': warmup_res['sentinels_detected_iterations'],
                        'sentinel_values_seen': warmup_res['sentinel_values_seen'],
                        'negative_fact_leaks': warmup_res['negative_fact_leaks'],
                        'serialno_exposed': warmup_res['serialno_exposed'],
                        'errors': warmup_res['errors'],
                    }
                    rest_res['errors'] += warmup_res['errors']
                    if warmup_res['sentinels_detected_iterations'] == 0:
                        rest_res['errors'] += 1
                summary['results']['rest_emulated'] = rest_res
                summary['total_errors'] += rest_res['errors']
            finally:
                srv.shutdown()
                srv.server_close()

        if args.host:
            rest_res = run_rest_bench(
                host=args.host,
                port=args.port,
                timeout=args.timeout,
                iterations=args.iterations,
                soak_seconds=args.soak_seconds,
                interval=args.interval,
                jsonl_fp=jsonl_fp,
            )
            summary['results']['rest_hardware'] = rest_res
            summary['total_errors'] += rest_res['errors']

        if args.serial_port:
            serial_dur = args.soak_seconds if (args.soak_seconds > 0 and args.serial_seconds == 5.0) else args.serial_seconds
            serial_res = run_serial_capture(
                port=args.serial_port,
                baud=args.baud,
                duration_s=serial_dur,
                jsonl_fp=jsonl_fp,
            )
            summary['results']['serial'] = serial_res
            summary['total_errors'] += serial_res['errors']

        if args.mqtt_payload:
            mqtt_res = run_mqtt_bench(args.mqtt_payload, jsonl_fp=jsonl_fp)
            summary['results']['mqtt_offline'] = mqtt_res
            summary['total_errors'] += mqtt_res['errors']

        _write_jsonl(jsonl_fp, {'ts': _utc_now(), 'type': 'summary', **summary})
    finally:
        if jsonl_fp is not None:
            jsonl_fp.close()

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary['total_errors'] == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
