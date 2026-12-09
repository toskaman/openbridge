"""Live hardware smoke test for Heltec WiFi LoRa 32 V4R8 over OpenBridge v5 sealed link."""
import argparse
import os
import sys
import time

from src.adapters.heltec_lora import HeltecLora, HeltecLoraBridge, HeltecLoraTransport
from src.fabric.credential_vault import Vault
from src.fabric.mdns import default_scope, lan_interface_ip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--bind-ip', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=9876)
    ap.add_argument('--timeout', type=float, default=25.0)
    ap.add_argument('--wifi-ssid', default=None)
    ap.add_argument('--wifi-pass', default=None)
    ap.add_argument('--wifi-host', default=None)
    ap.add_argument('--send-text', default='OpenBridge-868-Hello')
    ap.add_argument('--meshtastic-test', action='store_true',
                    help='Verify Meshtastic EU868 LongFast preset, send tagged packet, and restore EU868 defaults')
    args = ap.parse_args()

    psk = Vault().get('windows-bridge-psk') or os.environ.get('OPENBRIDGE_WINDOWS_PSK')
    if not psk:
        raise SystemExit('No PSK in Vault("windows-bridge-psk") or OPENBRIDGE_WINDOWS_PSK')

    bridge = HeltecLoraBridge(psk, args.bind_ip, port=args.port, require_sealed=True).start()
    print(f'Listening on {args.bind_ip}:{args.port} (v5 sealed required)...', flush=True)
    try:
        deadline = time.monotonic() + args.timeout
        while not bridge.connected() and time.monotonic() < deadline:
            time.sleep(0.1)
        if not bridge.connected():
            raise SystemExit(f'Timed out waiting for Heltec agent (last_error={bridge.last_error})')

        print('CONNECTED:', {'channel': bridge.channel, 'hello': bridge.hello}, flush=True)
        pings_ms = []
        for _ in range(10):
            t0 = time.perf_counter()
            pong = bridge.call('sys.ping')
            pings_ms.append((time.perf_counter() - t0) * 1000.0)
        pings_ms.sort()
        print('PING:', {'n': len(pings_ms), 'p50_ms': round(pings_ms[len(pings_ms) // 2], 2),
                       'max_ms': round(pings_ms[-1], 2), 'uptime_ms': pong.get('uptime_ms')}, flush=True)
        print('DIAG:', bridge.call('sys.diag'), flush=True)

        info = bridge.info()
        print('INFO:', info, flush=True)
        st = bridge.lora_status()
        print('LORA_STATUS:', st, flush=True)

        dev = HeltecLora(HeltecLoraTransport(bridge))
        led_r = dev.set_reversible('led', 'on')
        print('LED_ON:', led_r, flush=True)
        time.sleep(0.4)
        undo_led = dev.undo('led')
        print('LED_UNDO:', undo_led, flush=True)

        oled_r = bridge.set_oled('OPENBRIDGE LIVE', f'v5 {info.get("transport", "")} 868MHz')
        print('OLED:', oled_r, flush=True)

        cfg_r = dev.set_reversible('sf', 10)
        print('LORA_SF10:', cfg_r, flush=True)
        undo_sf = dev.undo('sf')
        print('LORA_SF_UNDO:', undo_sf, flush=True)

        if args.send_text and st.get('sx1262_ok'):
            tx_r = dev.command('send_text', args.send_text)
            print('LORA_TX:', tx_r, flush=True)

        if args.meshtastic_test:
            if not st.get('sx1262_ok'):
                raise SystemExit('Cannot run --meshtastic-test: sx1262_ok is False')
            try:
                mesh_cfg = bridge.lora_config(preset='meshtastic_eu868_longfast')
                print('MESHTASTIC_CONFIG:', mesh_cfg, flush=True)
                mesh_st = bridge.lora_status()
                print('MESHTASTIC_STATUS:', mesh_st, flush=True)
                expected = {
                    'freq_hz': 869_525_000,
                    'sf': 11,
                    'bw_khz': 250,
                    'cr': 5,
                    'sync_mode': 'meshtastic',
                }
                mismatches = {
                    k: (mesh_st.get(k), v) for k, v in expected.items() if mesh_st.get(k) != v
                }
                if mismatches:
                    raise AssertionError(f'Meshtastic preset read-back mismatch: {mismatches}')
                mesh_tx = bridge.lora_send_text('Meshtastic-EU868-LongFast-Test')
                print('MESHTASTIC_TX:', mesh_tx, flush=True)
            finally:
                restore_cfg = bridge.lora_config(
                    preset='eu868_default',
                    freq_hz=868_000_000,
                    sf=7,
                    bw_khz=125,
                    cr=5,
                    sync_mode='private',
                )
                restore_st = bridge.lora_status()
                print('EU868_RESTORED:', {'config': restore_cfg, 'status': restore_st}, flush=True)

        print('LORA_POLL:', bridge.lora_poll(), flush=True)
        try:
            bridge.call('exec.run', {'command': 'whoami'})
            raise AssertionError('exec.run should have been refused')
        except Exception as exc:
            print('DISALLOWED_REFUSED:', type(exc).__name__, str(exc), flush=True)

        if args.wifi_ssid:
            host = args.wifi_host or lan_interface_ip(default_scope())
            w_r = bridge.set_wifi(args.wifi_ssid, args.wifi_pass or '', host=host, port=args.port)
            print('WIFI_PROV:', w_r, flush=True)
    finally:
        bridge.close()


if __name__ == '__main__':
    main()
