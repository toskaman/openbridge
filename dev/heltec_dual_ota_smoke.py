"""Dual-node over-the-air LoRa & Meshtastic RF smoke harness for Heltec WiFi LoRa 32 V4R8.

Verifies two `ob-heltec-0.1` boards over OpenBridge v5-sealed links (`require_sealed=True`)
across two bidirectional OTA phases:
  1. `eu868_default` (868 MHz, SF7, BW125, CR5, preamble 8, private sync word 0x1424)
  2. `meshtastic_eu868_longfast` (869.525 MHz, SF11, BW250, CR5, preamble 16, meshtastic sync word 0x24B4)
"""
import argparse
import collections
import os
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from src.adapters.heltec_lora import (  # noqa: E402
    LORA_PRESETS,
    MAX_PAYLOAD_BYTES,
    MESHTASTIC_HEADER_LEN,
    SX_PWR_MAX_DBM,
    SX_PWR_MIN_DBM,
    SYNC_MODE_WORDS,
    HeltecLoraBridge,
    build_meshtastic_header,
    parse_meshtastic_header,
)
from src.fabric.credential_vault import Vault  # noqa: E402
from src.fabric.mdns import default_scope, lan_interface_ip  # noqa: E402

NODE_A_MESH_ID = 0x4F42000A
NODE_B_MESH_ID = 0x4F42000B
RESTORE_TX_POWER_DBM = 10

_IPV4_RE = re.compile(r'\b(?:\d{1,3}\.){3}\d{1,3}\b')
_SECRET_KEY_PARTS = ('psk', 'pass', 'secret', 'token', 'key')


def _sanitize_text(text: str, allowed_ips: set, secrets_to_mask: tuple) -> str:
    out = text
    for secret in secrets_to_mask:
        if secret:
            out = out.replace(secret, '<redacted>')

    def _mask_ip(match):
        ip = match.group(0)
        return ip if ip in allowed_ips else '<redacted-ip>'

    return _IPV4_RE.sub(_mask_ip, out)


def _sanitize_obj(obj, allowed_ips: set, secrets_to_mask: tuple):
    if isinstance(obj, dict):
        clean = {}
        for k, v in obj.items():
            key_l = str(k).lower()
            if any(part in key_l for part in _SECRET_KEY_PARTS):
                clean[k] = '<redacted>'
            else:
                clean[k] = _sanitize_obj(v, allowed_ips, secrets_to_mask)
        return clean
    if isinstance(obj, list):
        return [_sanitize_obj(item, allowed_ips, secrets_to_mask) for item in obj]
    if isinstance(obj, tuple):
        return tuple(_sanitize_obj(item, allowed_ips, secrets_to_mask) for item in obj)
    if isinstance(obj, str):
        return _sanitize_text(obj, allowed_ips, secrets_to_mask)
    return obj


def _resolve_gateway_script(explicit_path: str | None) -> Path:
    if explicit_path:
        p = Path(explicit_path).expanduser().resolve()
        if not p.is_file():
            raise SystemExit(f'Gateway script not found: {p}')
        return p

    env_path = os.environ.get('OPENBRIDGE_SERIAL_GATEWAY')
    if env_path:
        p = Path(env_path).expanduser().resolve()
        if not p.is_file():
            raise SystemExit(f'OPENBRIDGE_SERIAL_GATEWAY not found: {p}')
        return p

    bw_heltec_dir = _REPO_ROOT.parent / 'BridgeWindows-v4-heltec'
    bw_dir = _REPO_ROOT.parent / 'BridgeWindows-v4'
    candidates = [
        bw_heltec_dir / 'agents' / 'esp32-ob' / 'serial_gateway.py',
        bw_heltec_dir / 'serial_gateway.py',
        bw_heltec_dir / 'tools' / 'serial_gateway.py',
        bw_heltec_dir / 'dev' / 'serial_gateway.py',
        bw_heltec_dir / 'scripts' / 'serial_gateway.py',
        bw_dir / 'agents' / 'esp32-ob' / 'serial_gateway.py',
        bw_dir / 'serial_gateway.py',
        bw_dir / 'tools' / 'serial_gateway.py',
        bw_dir / 'dev' / 'serial_gateway.py',
        bw_dir / 'scripts' / 'serial_gateway.py',
        _REPO_ROOT / 'tools' / 'serial_gateway.py',
        _REPO_ROOT / 'dev' / 'serial_gateway.py',
        _REPO_ROOT / 'serial_gateway.py',
    ]
    for cand in candidates:
        if cand.is_file():
            return cand.resolve()

    for search_dir in (bw_heltec_dir, bw_dir):
        if search_dir.is_dir():
            for match in search_dir.rglob('serial_gateway.py'):
                if match.is_file():
                    return match.resolve()

    raise SystemExit(
        'Could not locate BridgeWindows-v4-heltec/BridgeWindows-v4 serial_gateway.py; '
        'pass --gateway-script /path/to/serial_gateway.py or set OPENBRIDGE_SERIAL_GATEWAY'
    )


def _build_gateway_cmd(script_path: Path, serial_port: str, host: str, tcp_port: int) -> list[str]:
    """Build subprocess argv for BridgeWindows-v4 agents/esp32-ob/serial_gateway.py."""
    target_host = '127.0.0.1' if host == '0.0.0.0' else host
    return [
        sys.executable,
        str(script_path),
        '--serial-port',
        serial_port,
        '-',
        f'{target_host}:{tcp_port}',
    ]


class _GatewayProcess:
    """Manages an optional BridgeWindows-v4 serial_gateway.py child process without pipe deadlocks."""

    def __init__(self, cmd: list[str], cwd: Path):
        self.proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        self._tail = collections.deque(maxlen=40)
        self._reader = threading.Thread(target=self._drain, daemon=True)
        self._reader.start()

    def _drain(self):
        if self.proc.stdout is None:
            return
        try:
            for line in self.proc.stdout:
                self._tail.append(line.rstrip())
        except Exception:
            pass

    def poll(self):
        return self.proc.poll()

    def tail(self) -> str:
        return '\n'.join(self._tail)

    def terminate(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=3.0)
        if self.proc.stdout is not None:
            try:
                self.proc.stdout.close()
            except Exception:
                pass


def _wait_both_connected(
    bridge_a: HeltecLoraBridge,
    bridge_b: HeltecLoraBridge,
    timeout_s: float,
    gateways: list[tuple[str, _GatewayProcess]],
    allowed_ips: set,
    secrets_to_mask: tuple,
):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if bridge_a.connected() and bridge_b.connected():
            return
        for gw_label, gateway in gateways:
            if gateway.poll() is not None:
                tail = _sanitize_text(gateway.tail(), allowed_ips, secrets_to_mask)
                raise SystemExit(
                    f'serial_gateway.py ({gw_label}) exited early (rc={gateway.poll()}):\n{tail}'
                )
        time.sleep(0.1)

    missing = []
    if not bridge_a.connected():
        err_a = _sanitize_text(str(bridge_a.last_error), allowed_ips, secrets_to_mask)
        missing.append(f'Node A (last_error={err_a})')
    if not bridge_b.connected():
        err_b = _sanitize_text(str(bridge_b.last_error), allowed_ips, secrets_to_mask)
        missing.append(f'Node B (last_error={err_b})')
    raise SystemExit(f'Timed out waiting for sealed Heltec connection(s): {", ".join(missing)}')


def _normalize_sync_word(val):
    if isinstance(val, int) and not isinstance(val, bool):
        return val
    if isinstance(val, str):
        try:
            return int(val, 16)
        except ValueError:
            return val
    return val


def _configure_and_verify(
    node_label: str,
    bridge: HeltecLoraBridge,
    preset: str,
    tx_power_dbm: int,
) -> dict:
    spec = LORA_PRESETS[preset]
    bridge.lora_config(
        preset=preset,
        freq_hz=spec['freq_hz'],
        sf=spec['sf'],
        bw_khz=spec['bw_khz'],
        cr=spec['cr'],
        preamble_len=spec['preamble_len'],
        sync_mode=spec['sync_mode'],
        sx_power_dbm=tx_power_dbm,
    )
    st = bridge.lora_status()
    expected = {
        'freq_hz': spec['freq_hz'],
        'sf': spec['sf'],
        'bw_khz': spec['bw_khz'],
        'cr': spec['cr'],
        'preamble_len': spec['preamble_len'],
        'sync_mode': spec['sync_mode'],
        'sx_power_dbm': tx_power_dbm,
    }
    mismatches = {k: (st.get(k), v) for k, v in expected.items() if st.get(k) != v}
    if st.get('sync_word') is not None:
        got_sw = _normalize_sync_word(st.get('sync_word'))
        exp_sw = SYNC_MODE_WORDS[spec['sync_mode']]
        if got_sw != exp_sw:
            mismatches['sync_word'] = (st.get('sync_word'), hex(exp_sw))
    if mismatches:
        raise AssertionError(f'{node_label} preset {preset!r} read-back mismatch: {mismatches}')
    return st


def _drain_rx(bridge: HeltecLoraBridge):
    for _ in range(3):
        if not bridge.lora_poll():
            break
        time.sleep(0.05)


def _assert_rf_metrics(pkt: dict, label: str):
    rssi = pkt.get('rssi_dbm')
    snr_x4 = pkt.get('snr_x4')
    if rssi is None or isinstance(rssi, bool) or not isinstance(rssi, (int, float)):
        raise AssertionError(f'{label}: missing or non-numeric rssi_dbm in packet: {pkt}')
    if snr_x4 is None or isinstance(snr_x4, bool) or not isinstance(snr_x4, (int, float)):
        raise AssertionError(f'{label}: missing or non-numeric snr_x4 in packet: {pkt}')
    return rssi, snr_x4


def _poll_exact_bytes(
    rx_bridge: HeltecLoraBridge,
    expected: bytes,
    timeout_s: float,
    label: str,
) -> dict:
    deadline = time.monotonic() + timeout_s
    mismatched_lens = []
    while time.monotonic() < deadline:
        for pkt in rx_bridge.lora_poll():
            raw = pkt.get('data')
            if raw == expected:
                return pkt
            mismatched_lens.append(len(raw) if isinstance(raw, (bytes, bytearray)) else None)
        time.sleep(0.1)
    raise AssertionError(
        f'{label}: timed out after {timeout_s:.1f}s waiting for exact {len(expected)}-byte OTA frame '
        f'(non-matching frames seen: {len(mismatched_lens)}, lengths={mismatched_lens[:5]})'
    )


def _run_eu868_text_leg(
    direction: str,
    tx_bridge: HeltecLoraBridge,
    rx_bridge: HeltecLoraBridge,
    text: str,
    rx_timeout: float,
):
    _drain_rx(rx_bridge)
    tx_res = tx_bridge.lora_send_text(text)
    pkt = _poll_exact_bytes(rx_bridge, text.encode('utf-8'), rx_timeout, f'eu868_default {direction}')
    rssi, snr_x4 = _assert_rf_metrics(pkt, f'eu868_default {direction}')
    if pkt.get('text') != text:
        raise AssertionError(
            f'eu868_default {direction}: decoded text mismatch: {pkt.get("text")!r} != {text!r}'
        )
    print(
        f'PHASE1_EU868_{direction}: PASS '
        f'(bytes={len(pkt["data"])}, rssi_dbm={rssi}, snr_x4={snr_x4}, tx_ok={tx_res.get("ok", True)})',
        flush=True,
    )


def _run_meshtastic_leg(
    direction: str,
    tx_bridge: HeltecLoraBridge,
    rx_bridge: HeltecLoraBridge,
    dest: int,
    sender: int,
    packet_id: int,
    payload: bytes,
    rx_timeout: float,
):
    hdr_params = {
        'dest': dest,
        'sender': sender,
        'packet_id': packet_id,
        'hop_limit': 3,
        'want_ack': False,
        'via_mqtt': False,
        'hop_start': 3,
        'channel_hash': 0x08,
        'next_hop': 0,
        'relay_node': 0,
    }
    header = build_meshtastic_header(**hdr_params)
    if len(header) != MESHTASTIC_HEADER_LEN:
        raise AssertionError(f'Expected {MESHTASTIC_HEADER_LEN}-byte Meshtastic header, got {len(header)}')
    frame = header + payload
    if len(frame) > MAX_PAYLOAD_BYTES:
        raise AssertionError(f'Meshtastic frame length {len(frame)} exceeds {MAX_PAYLOAD_BYTES}')

    _drain_rx(rx_bridge)
    tx_res = tx_bridge.lora_send_bytes(frame)
    pkt = _poll_exact_bytes(rx_bridge, frame, rx_timeout, f'meshtastic_longfast {direction}')
    rssi, snr_x4 = _assert_rf_metrics(pkt, f'meshtastic_longfast {direction}')

    rx_raw = pkt['data']
    rx_payload = rx_raw[MESHTASTIC_HEADER_LEN:]
    if rx_payload != payload:
        raise AssertionError(
            f'meshtastic_longfast {direction}: payload mismatch: {rx_payload!r} != {payload!r}'
        )

    parsed = parse_meshtastic_header(rx_raw)
    hdr_mismatches = {k: (parsed.get(k), v) for k, v in hdr_params.items() if parsed.get(k) != v}
    if hdr_mismatches:
        raise AssertionError(
            f'meshtastic_longfast {direction}: parsed header mismatch: {hdr_mismatches}'
        )

    print(
        f'PHASE2_MESHTASTIC_{direction}: PASS '
        f'(frame_bytes={len(rx_raw)}, payload_bytes={len(rx_payload)}, '
        f'packet_id=0x{packet_id:08x}, rssi_dbm={rssi}, snr_x4={snr_x4}, tx_ok={tx_res.get("ok", True)})',
        flush=True,
    )


def _restore_eu868_default(node_label: str, bridge: HeltecLoraBridge):
    if not bridge.connected():
        return
    spec = LORA_PRESETS['eu868_default']
    bridge.lora_config(
        preset='eu868_default',
        freq_hz=spec['freq_hz'],
        sf=spec['sf'],
        bw_khz=spec['bw_khz'],
        cr=spec['cr'],
        preamble_len=spec['preamble_len'],
        sync_mode=spec['sync_mode'],
        sx_power_dbm=RESTORE_TX_POWER_DBM,
    )
    st = bridge.lora_status()
    print(
        f'RESTORED_{node_label}: preset=eu868_default '
        f'freq_hz={st.get("freq_hz")} sf={st.get("sf")} bw_khz={st.get("bw_khz")} '
        f'cr={st.get("cr")} preamble_len={st.get("preamble_len")} '
        f'sync_mode={st.get("sync_mode")} sx_power_dbm={st.get("sx_power_dbm")}',
        flush=True,
    )


def _diag_int(diag: dict, key: str, label: str) -> int:
    val = diag.get(key)
    if not isinstance(val, int) or isinstance(val, bool):
        raise AssertionError(f'{label} missing or non-integer {key!r}: {val!r}')
    return val


def _verify_diag(node_label: str, before: dict, after: dict, min_tx: int = 2, min_rx: int = 2):
    dev_err = _diag_int(after, 'device_errors', node_label)
    crc_delta = _diag_int(after, 'crc_err_count', node_label) - _diag_int(before, 'crc_err_count', node_label)
    tx_delta = _diag_int(after, 'tx_count', node_label) - _diag_int(before, 'tx_count', node_label)
    rx_delta = _diag_int(after, 'rx_count', node_label) - _diag_int(before, 'rx_count', node_label)
    print(
        f'DIAG_DELTA_{node_label}: tx=+{tx_delta} rx=+{rx_delta} '
        f'crc_err=+{crc_delta} device_errors={dev_err}',
        flush=True,
    )
    if dev_err != 0 or crc_delta != 0:
        raise AssertionError(
            f'{node_label} diagnostic error(s): device_errors={dev_err!r}, crc_err_delta={crc_delta!r}'
        )
    if tx_delta < min_tx or rx_delta < min_rx:
        raise AssertionError(
            f'{node_label} counter delta mismatch: tx_delta={tx_delta} (expected >= {min_tx}), '
            f'rx_delta={rx_delta} (expected >= {min_rx})'
        )


def parse_args():
    ap = argparse.ArgumentParser(
        description='Dual-node over-the-air LoRa & Meshtastic RF smoke harness for Heltec V4R8.'
    )
    ap.add_argument(
        '--bind-a',
        default=None,
        help='Bind IP for Node A (defaults to auto-detected LAN IP via mdns.lan_interface_ip)',
    )
    ap.add_argument('--port-a', type=int, default=9876, help='TCP port for Node A (default: 9876)')
    ap.add_argument('--bind-b', default='127.0.0.1', help='Bind IP for Node B (default: 127.0.0.1)')
    ap.add_argument('--port-b', type=int, default=9877, help='TCP port for Node B (default: 9877)')
    ap.add_argument(
        '--serial-a',
        default=None,
        help='Optional serial/COM port for Node A (e.g. COM13) to launch serial_gateway.py',
    )
    ap.add_argument(
        '--serial-b',
        default=None,
        help='Optional serial/COM port for Node B (e.g. COM14) to launch serial_gateway.py',
    )
    ap.add_argument(
        '--gateway-script',
        default=None,
        help='Optional explicit path to BridgeWindows-v4 serial_gateway.py',
    )
    ap.add_argument(
        '--tx-power',
        type=int,
        default=2,
        help=f'TX power in dBm for close bench OTA tests (default: 2, range {SX_PWR_MIN_DBM}..{SX_PWR_MAX_DBM})',
    )
    ap.add_argument(
        '--timeout',
        type=float,
        default=25.0,
        help='Connection & overall phase wait timeout in seconds (default: 25.0)',
    )
    args = ap.parse_args()

    if not SX_PWR_MIN_DBM <= args.tx_power <= SX_PWR_MAX_DBM:
        ap.error(f'--tx-power must be between {SX_PWR_MIN_DBM} and {SX_PWR_MAX_DBM} dBm')
    if args.timeout <= 0:
        ap.error('--timeout must be positive')
    return args


def main():
    args = parse_args()

    psk = Vault().get('windows-bridge-psk') or os.environ.get('OPENBRIDGE_WINDOWS_PSK')
    if not psk:
        raise SystemExit('No PSK in Vault("windows-bridge-psk") or OPENBRIDGE_WINDOWS_PSK')

    bind_a_cli = args.bind_a
    if bind_a_cli:
        bind_a = bind_a_cli
        bind_a_display = bind_a_cli
    elif args.serial_a:
        bind_a = '127.0.0.1'
        bind_a_display = '127.0.0.1'
    else:
        bind_a = lan_interface_ip(default_scope())
        if not bind_a:
            raise SystemExit('Unable to auto-detect LAN IP; pass --bind-a explicitly')
        bind_a_display = '<lan-auto>'

    bind_b = args.bind_b
    if bind_a == bind_b and args.port_a == args.port_b:
        raise SystemExit('Node A and Node B cannot listen on the same IP and port')
    if args.serial_a and args.serial_b and args.serial_a == args.serial_b:
        raise SystemExit('--serial-a and --serial-b cannot specify the same serial port')

    allowed_ips = {'127.0.0.1', '0.0.0.0', bind_b}
    if bind_a_cli:
        allowed_ips.add(bind_a_cli)
    secrets_to_mask = (psk,)

    gateway_script = _resolve_gateway_script(args.gateway_script) if (args.serial_a or args.serial_b) else None
    bridge_a = None
    bridge_b = None
    gateways: list[tuple[str, _GatewayProcess]] = []

    try:
        bridge_a = HeltecLoraBridge(psk, bind_a, port=args.port_a, require_sealed=True).start()
        bridge_b = HeltecLoraBridge(psk, bind_b, port=args.port_b, require_sealed=True).start()
        print(
            f'Listening (v5 sealed required): '
            f'Node A on {bind_a_display}:{args.port_a}, Node B on {bind_b}:{args.port_b}',
            flush=True,
        )

        if args.serial_a and gateway_script is not None:
            cmd_a = _build_gateway_cmd(gateway_script, args.serial_a, bind_a, args.port_a)
            disp_a = '127.0.0.1' if bind_a == '0.0.0.0' else bind_a_display
            print(
                f'Launching serial_gateway.py for Node A ({args.serial_a} -> {disp_a}:{args.port_a})...',
                flush=True,
            )
            gateways.append(('NODE_A', _GatewayProcess(cmd_a, cwd=gateway_script.parent)))

        if args.serial_b and gateway_script is not None:
            cmd_b = _build_gateway_cmd(gateway_script, args.serial_b, bind_b, args.port_b)
            disp_b = '127.0.0.1' if bind_b == '0.0.0.0' else bind_b
            print(
                f'Launching serial_gateway.py for Node B ({args.serial_b} -> {disp_b}:{args.port_b})...',
                flush=True,
            )
            gateways.append(('NODE_B', _GatewayProcess(cmd_b, cwd=gateway_script.parent)))

        _wait_both_connected(
            bridge_a, bridge_b, args.timeout, gateways, allowed_ips, secrets_to_mask
        )

        info_a = _sanitize_obj(bridge_a.info(), allowed_ips, secrets_to_mask)
        info_b = _sanitize_obj(bridge_b.info(), allowed_ips, secrets_to_mask)
        print('INFO_A:', info_a, flush=True)
        print('INFO_B:', info_b, flush=True)

        st_a = bridge_a.lora_status()
        st_b = bridge_b.lora_status()
        if not st_a.get('sx1262_ok'):
            raise SystemExit(f'Node A SX1262 not ready: {st_a}')
        if not st_b.get('sx1262_ok'):
            raise SystemExit(f'Node B SX1262 not ready: {st_b}')

        base_diag_a = _sanitize_obj(bridge_a.lora_diag(), allowed_ips, secrets_to_mask)
        base_diag_b = _sanitize_obj(bridge_b.lora_diag(), allowed_ips, secrets_to_mask)
        print('BASE_DIAG_A:', base_diag_a, flush=True)
        print('BASE_DIAG_B:', base_diag_b, flush=True)

        run_tag = secrets.token_hex(4)
        rx_timeout = min(args.timeout, 12.0)

        # Phase 1: eu868_default (868 MHz, SF7, BW125, CR5, preamble 8, private 0x1424)
        _configure_and_verify('NODE_A', bridge_a, 'eu868_default', args.tx_power)
        _configure_and_verify('NODE_B', bridge_b, 'eu868_default', args.tx_power)
        _run_eu868_text_leg('A_TO_B', bridge_a, bridge_b, f'OB-EU868-A2B-{run_tag}', rx_timeout)
        time.sleep(0.15)
        _run_eu868_text_leg('B_TO_A', bridge_b, bridge_a, f'OB-EU868-B2A-{run_tag}', rx_timeout)

        # Phase 2: meshtastic_eu868_longfast (869.525 MHz, SF11, BW250, CR5, preamble 16, meshtastic 0x24B4)
        _configure_and_verify('NODE_A', bridge_a, 'meshtastic_eu868_longfast', args.tx_power)
        _configure_and_verify('NODE_B', bridge_b, 'meshtastic_eu868_longfast', args.tx_power)
        pkt_id_ab = secrets.randbits(32) or 1
        pkt_id_ba = secrets.randbits(32) or 2
        if pkt_id_ba == pkt_id_ab:
            pkt_id_ba = ((pkt_id_ab + 1) & 0xFFFFFFFF) or 1
        _run_meshtastic_leg(
            'A_TO_B',
            bridge_a,
            bridge_b,
            dest=NODE_B_MESH_ID,
            sender=NODE_A_MESH_ID,
            packet_id=pkt_id_ab,
            payload=f'OB-MESH-A2B-{run_tag}'.encode('utf-8'),
            rx_timeout=rx_timeout,
        )
        time.sleep(0.25)
        _run_meshtastic_leg(
            'B_TO_A',
            bridge_b,
            bridge_a,
            dest=NODE_A_MESH_ID,
            sender=NODE_B_MESH_ID,
            packet_id=pkt_id_ba,
            payload=f'OB-MESH-B2A-{run_tag}'.encode('utf-8'),
            rx_timeout=rx_timeout,
        )

        # OLED confirmation & SX1262 diagnostics verification
        bridge_a.set_oled('OPENBRIDGE NODE A', 'OTA RX/TX PASS')
        bridge_b.set_oled('OPENBRIDGE NODE B', 'OTA RX/TX PASS')

        diag_a = _sanitize_obj(bridge_a.lora_diag(), allowed_ips, secrets_to_mask)
        diag_b = _sanitize_obj(bridge_b.lora_diag(), allowed_ips, secrets_to_mask)
        print('DIAG_A:', diag_a, flush=True)
        print('DIAG_B:', diag_b, flush=True)
        _verify_diag('NODE_A', base_diag_a, diag_a)
        _verify_diag('NODE_B', base_diag_b, diag_b)

        print('DUAL_OTA_SMOKE: PASS', flush=True)
    finally:
        for label, br in (('NODE_A', bridge_a), ('NODE_B', bridge_b)):
            if br is not None:
                try:
                    _restore_eu868_default(label, br)
                except Exception as exc:
                    msg = _sanitize_text(str(exc), allowed_ips, secrets_to_mask)
                    print(f'WARN: failed to restore {label} to eu868_default: {msg}', file=sys.stderr, flush=True)
                try:
                    br.close()
                except Exception:
                    pass
        for _, gateway in gateways:
            gateway.terminate()


if __name__ == '__main__':
    main()
