"""Minimal zero-dependency MQTT 3.1.1 loopback broker for Sawatell E2E tests (SIMULATED).

Speaks the subset of MQTT 3.1.1 needed to test real wire traffic between device emulators and
OpenBridge's `src.adapters.mqtt.Client`: CONNECT/CONNACK, SUBSCRIBE/SUBACK, PUBLISH (QoS 0-1
with PUBACK), PINGREQ/PINGRESP, DISCONNECT, and an in-memory retained message store.

Every received `(topic, payload, qos)` is recorded in `self.received` and every retained message
(wire `PUBLISH` with retain flag or `set_retained`) is stored in `self.retained` and replayed on
matching `SUBSCRIBE` packets. Not a production broker: no QoS 2, no auth, no disk persistence.
"""
from __future__ import annotations

import json
import socket
import threading

from src.adapters import mqtt as M


def _to_bytes(payload):
    if isinstance(payload, dict):
        return json.dumps(payload).encode('utf-8')
    if isinstance(payload, str):
        return payload.encode('utf-8')
    return bytes(payload)


def publish_retained(client, topic, payload, qos=1, timeout=5.0):
    """Send an MQTT 3.1.1 PUBLISH packet with retain=True over an active `mqtt.Client`."""
    M._check_topic(topic)
    pktid = client._next_id() if qos else 0
    client._send(M.encode_publish(topic, payload, qos=qos, pktid=pktid, retain=True))
    if qos:
        client._puback[pktid] = False
        end = client.clock() + timeout
        while not client._puback.get(pktid):
            if client.clock() >= end:
                raise M.MqttError('PUBACK timeout')
            client.poll(timeout=0.2)


class LoopbackBroker:
    """Loopback TCP (`127.0.0.1:0`) MQTT 3.1.1 broker with retained message store."""

    def __init__(self, retained=None):
        self.received = []        # [(topic, payload bytes, qos)]
        self.retained = {}        # {topic: payload bytes}
        if retained:
            for topic, payload in retained.items():
                raw = _to_bytes(payload)
                if raw:
                    self.retained[topic] = raw
        self.subs = []            # [(send_fn, filter)]
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, name='sawatell-e2e-broker', daemon=True).start()

    def set_retained(self, topic, payload):
        """Seed or clear a retained message directly in the broker store."""
        raw = _to_bytes(payload)
        with self._lock:
            if raw:
                self.retained[topic] = raw
            else:
                self.retained.pop(topic, None)

    def close(self):
        self._stop.set()
        try:
            socket.create_connection(('127.0.0.1', self.port), timeout=1).close()
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()

    def _accept(self):
        while not self._stop.is_set():
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(
                target=self._handle,
                args=(conn,),
                name='sawatell-e2e-broker-conn',
                daemon=True,
            ).start()

    @staticmethod
    def _read_packet(handle):
        head = handle.read(1)
        if not head:
            return None, None, None
        ptype, flags = head[0] >> 4, head[0] & 0x0F
        length, mult = 0, 1
        for _ in range(4):
            chunk = handle.read(1)
            if not chunk:
                return None, None, None
            length += (chunk[0] & 0x7F) * mult
            mult *= 128
            if not chunk[0] & 0x80:
                break
        body = handle.read(length) if length else b''
        return ptype, flags, body

    def _fanout(self, topic, payload, qos, pktid):
        with self._lock:
            subs = list(self.subs)
        for send, filt in subs:
            if M.filter_match(filt, topic):
                try:
                    send(M.encode_publish(topic, payload, qos, pktid))
                except OSError:
                    pass

    def _handle(self, conn):
        send_lock = threading.Lock()

        def send(data):
            with send_lock:
                conn.sendall(data)

        handle = conn.makefile('rb')
        try:
            ptype, _flags, _body = self._read_packet(handle)
            if ptype != 1:
                return
            send(b'\x20\x02\x00\x00')                       # CONNACK, accepted
            while True:
                ptype, flags, body = self._read_packet(handle)
                if ptype is None:
                    return
                if ptype == 8:                              # SUBSCRIBE
                    pktid_bytes = body[:2]
                    pos = 2
                    added = []
                    rcodes = bytearray()
                    while pos < len(body):
                        size = int.from_bytes(body[pos:pos + 2], 'big')
                        filt = body[pos + 2:pos + 2 + size].decode('utf-8', 'replace')
                        qos = body[pos + 2 + size]
                        pos += 2 + size + 1
                        added.append(filt)
                        rcodes.append(min(qos, 1))
                    with self._lock:
                        for filt in added:
                            self.subs.append((send, filt))
                        retained_snapshot = list(self.retained.items())
                    send(M._packet(9, 0, pktid_bytes + bytes(rcodes)))   # SUBACK
                    for filt in added:
                        for rtopic, rpayload in retained_snapshot:
                            if M.filter_match(filt, rtopic):
                                send(M.encode_publish(rtopic, rpayload, qos=0, pktid=0, retain=True))
                elif ptype == 3:                            # PUBLISH
                    retain = bool(flags & 0x01)
                    topic, payload, qos, pktid = M.decode_publish(body, flags)
                    with self._lock:
                        self.received.append((topic, payload, qos))
                        if retain:
                            if payload:
                                self.retained[topic] = payload
                            else:
                                self.retained.pop(topic, None)
                    if qos:
                        send(M.encode_puback(pktid))
                    self._fanout(topic, payload, qos, pktid)
                elif ptype == 4:                            # PUBACK from subscriber
                    pass
                elif ptype == 12:                           # PINGREQ
                    send(M.PINGRESP)
                elif ptype == 14:                           # DISCONNECT
                    return
        except (OSError, ValueError):
            pass
        finally:
            with self._lock:
                self.subs = [(s, f) for s, f in self.subs if s != send]
            try:
                conn.close()
            except OSError:
                pass
