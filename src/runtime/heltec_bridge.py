"""Heltec WiFi LoRa 32 V4R8 runtime bridge runner.

Hosts the v5-sealed `HeltecLoraBridge` listener as a long-running process: when
the board connects over Wi-Fi STA TCP (or USB), its facts are ingested into a
fabric registry and received LoRa packets are polled and observed continuously.
This is the permanent counterpart of the one-shot `dev/heltec_live_smoke.py`
scripts: same transports, but supervision, health and clean shutdown.

Run: `python -m src.runtime.heltec_bridge --bind-ip 0.0.0.0 --port 9876`
The PSK comes from the credential vault ('windows-bridge-psk') or the
OPENBRIDGE_WINDOWS_PSK environment variable; the runner refuses to start
without one.
"""
import argparse
import json
import math
import os
import signal
import threading
import time

from ..adapters.heltec_lora import HeltecLora, HeltecLoraBridge, HeltecLoraTransport
from ..fabric.contracts import DeviceObservation, now
from ..fabric.heltec_lora_ingest import ingest_heltec_lora
from ..fabric.registry import Registry


def _capability_names(dev):
    names = set()
    for cap in dev.get('capabilities') or ():
        if isinstance(cap, (tuple, list)) and cap:
            names.add(str(cap[0]))
        else:
            names.add(str(getattr(cap, 'name', cap)))
    return names


class HeltecBridgeRunner:
    """Supervised Heltec sealed-link listener with fabric ingest + RX polling."""

    def __init__(self, psk, bind_ip, port=9876, registry=None, salt=None,
                 serial='HELTEC-V4R8', poll_interval_s=5.0, bridge_factory=None):
        if not isinstance(psk, str) or not psk.strip():
            raise ValueError('a non-empty PSK is required (vault windows-bridge-psk or OPENBRIDGE_WINDOWS_PSK)')
        self.psk = psk.strip()
        self.bind_ip = bind_ip
        if isinstance(port, bool):
            raise ValueError('port must be an integer in 1..65535')  # noqa: TRY004 - public contract: ValueError for any invalid port
        try:
            port_int = int(port)
        except (TypeError, ValueError) as error:
            raise ValueError('port must be an integer in 1..65535') from error
        if not 1 <= port_int <= 65535:
            raise ValueError('port must be an integer in 1..65535')
        self.port = port_int
        self.registry = registry if registry is not None else Registry()
        self.salt = salt if salt is not None else os.urandom(32)
        self.serial = serial
        self.poll_interval_s = max(0.01, float(poll_interval_s))
        self._factory = bridge_factory or (
            lambda p, host, port=9876, require_sealed=True: HeltecLoraBridge(
                p, host, port=port, require_sealed=require_sealed))
        self.bridge = None
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._packets_cond = threading.Condition()
        self._ingest_status = None
        self._device_key = None
        self._packets_ingested = 0
        self._packets_dropped = 0
        self._last_error = ''

    # -- lifecycle ---------------------------------------------------------
    def start(self):
        with self._lifecycle_lock:
            if self._thread is not None and self._thread.is_alive():
                return self
            self.bridge = self._factory(self.psk, self.bind_ip, port=self.port, require_sealed=True)
            self.bridge.start()
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name='heltec-bridge', daemon=True)
            self._thread.start()
            return self

    def stop(self):
        with self._lifecycle_lock:
            self._stop.set()
            with self._packets_cond:
                self._packets_cond.notify_all()  # wake wait_for_packets callers
            thread, self._thread = self._thread, None
            bridge, self.bridge = self.bridge, None
            if bridge is not None:
                # Stop the bridge FIRST: a worker blocked in lora_poll only
                # unblocks once the transport closes, so joining before this
                # would stall shutdown for the full join timeout.
                try:
                    bridge.stop()
                except Exception:  # noqa: BLE001, S110 - shutdown must never raise
                    pass
            if thread is not None:
                thread.join(timeout=5.0)

    def listening(self):
        return self.bridge is not None

    def health(self):
        bridge = self.bridge
        connected = False
        if bridge is not None:
            try:
                connected = bool(bridge.connected())
            except Exception as error:  # noqa: BLE001 - health() must never raise
                self._note_error(error)
        thread = self._thread
        with self._lock:
            return {
                'listening': bridge is not None,
                'connected': connected,
                'worker_alive': bool(thread is not None and thread.is_alive()),
                'bind': f'{self.bind_ip}:{self.port}',
                'ingest_status': self._ingest_status,
                'device_key': self._device_key,
                'packets_ingested': self._packets_ingested,
                'packets_dropped': self._packets_dropped,
                'last_error': self._last_error,
            }

    # -- loop ---------------------------------------------------------------
    def _note_error(self, error):
        text = str(error)
        if self.psk:
            text = text.replace(self.psk, '<redacted>')
        with self._lock:
            self._last_error = text[:200]

    def _ingest_once(self):
        bridge = self.bridge
        hello = getattr(bridge, 'hello', None) or {}
        serial = hello.get('agent_id') or self.serial
        device = HeltecLora(HeltecLoraTransport(bridge))
        result = ingest_heltec_lora(self.registry, device, self.salt, serial, emulated=False)
        with self._lock:
            self._ingest_status = result.get('status')
        if result.get('status') == 'OK':
            for key, dev in self.registry.devices.items():
                if 'heltec_lora_status' in _capability_names(dev):
                    with self._lock:
                        self._device_key = key
                    break
        return result.get('status') == 'OK'

    def wait_for_packets(self, count, timeout_s=5.0):
        """Block until at least `count` RX packets were ingested (or timeout).

        stop() also wakes waiters (via _stop in the predicate) so shutdown
        never leaves a caller parked until its timeout; the return value
        stays strict: True only when the count was actually reached.
        """
        with self._packets_cond:
            self._packets_cond.wait_for(
                lambda: self._packets_ingested >= count or self._stop.is_set(),
                timeout=float(timeout_s))
            return self._packets_ingested >= count

    def _observe_packet(self, packet):
        # Validate BEFORE counting: wait_for_packets must never be satisfied
        # by a malformed packet, and rssi/snr are stored only when numeric,
        # finite and in a plausible LoRa range.
        if not isinstance(packet, dict):
            with self._lock:
                self._packets_dropped += 1
            return
        t = now()
        fields = {}
        data = packet.get('data')
        has_payload = isinstance(data, (bytes, bytearray)) and len(data) > 0
        b64 = packet.get('payload_b64')
        if isinstance(b64, str) and b64.strip():
            has_payload = True
        if isinstance(data, (bytes, bytearray)):
            fields['rx_packet_bytes'] = len(data)
        for src, dst, lo, hi in (('rssi', 'last_rssi_dbm', -200, 50), ('rssi_dbm', 'last_rssi_dbm', -200, 50),
                                 ('snr_x4', 'last_snr_x4', -200, 200), ('snr', 'last_snr', -50, 50)):
            if src in packet and dst not in fields:
                value = packet[src]
                if (isinstance(value, (int, float)) and not isinstance(value, bool)
                        and math.isfinite(value) and lo <= value <= hi):
                    fields[dst] = value
        if not has_payload and not fields:
            with self._lock:
                self._packets_dropped += 1
            return
        with self._lock:
            key = self._device_key
            if key is None:
                return
            self._packets_ingested += 1
        with self._packets_cond:
            self._packets_cond.notify_all()
        for name, value in fields.items():
            try:
                self.registry.observe(key, DeviceObservation(name, value, 'heltec_lora', 'LAN', t, True))
            except Exception:  # noqa: BLE001, S112 - one bad packet never kills the loop
                continue

    def _loop(self):
        ingested = False
        while not self._stop.is_set():
            bridge = self.bridge
            connected = False
            if bridge is not None:
                try:
                    connected = bool(bridge.connected())
                except Exception as error:  # noqa: BLE001
                    self._note_error(error)
            if connected:
                if not ingested:
                    try:
                        # Retry until ingest actually lands; a non-raising
                        # UNAVAILABLE must not leave the runner deaf forever.
                        # Polling waits for ingest: RX packets stay queued on
                        # the device instead of being consumed unobserved.
                        ingested = self._ingest_once()
                    except Exception as error:  # noqa: BLE001
                        self._note_error(error)
                if ingested:
                    try:
                        for packet in bridge.lora_poll():
                            self._observe_packet(packet)
                    except Exception as error:  # noqa: BLE001
                        self._note_error(error)
                        ingested = False  # re-ingest facts after a transport hiccup
            self._stop.wait(self.poll_interval_s)


def _load_psk():
    try:
        from ..fabric.credential_vault import Vault

        psk = Vault().get('windows-bridge-psk')
    except Exception:  # noqa: BLE001 - vault unavailable: env fallback below
        psk = None
    return psk or os.environ.get('OPENBRIDGE_WINDOWS_PSK')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Heltec WiFi LoRa 32 V4R8 runtime bridge')
    parser.add_argument('--bind-ip', default='127.0.0.1')
    parser.add_argument('--port', type=int, default=9876)
    parser.add_argument('--poll-interval', type=float, default=5.0)
    parser.add_argument('--serial', default='HELTEC-V4R8')
    args = parser.parse_args(argv)
    psk = _load_psk()
    if not psk:
        print(json.dumps({'status': 'FAIL', 'error': 'no PSK (vault windows-bridge-psk or OPENBRIDGE_WINDOWS_PSK)'}))
        return 2
    runner = HeltecBridgeRunner(psk, args.bind_ip, port=args.port, serial=args.serial,
                                poll_interval_s=args.poll_interval)
    def _shutdown(_signum, _frame):
        runner.stop()

    try:
        signal.signal(signal.SIGINT, _shutdown)
        signal.signal(signal.SIGTERM, _shutdown)
    except ValueError:
        # Not the main thread (embedded use): signals unavailable; the wait
        # loop below still stops cleanly on KeyboardInterrupt / thread death.
        print(json.dumps({'status': 'WARN', 'detail': 'signal handlers unavailable (not main thread)'}), flush=True)
    runner.start()
    print(json.dumps({'status': 'LISTENING', 'bind': f'{args.bind_ip}:{args.port}'}), flush=True)
    worker_died = False
    try:
        while runner.listening():
            time.sleep(0.5)
            thread = runner._thread
            if thread is not None and not thread.is_alive() and not runner._stop.is_set():
                worker_died = True
                break
    except KeyboardInterrupt:
        pass
    finally:
        runner.stop()
    if worker_died:
        print(json.dumps({'status': 'FAIL', 'error': 'worker thread died', 'health': runner.health()}))
        return 3
    print(json.dumps({'status': 'STOPPED', 'health': runner.health()}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
