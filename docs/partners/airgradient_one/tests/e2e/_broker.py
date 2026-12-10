"""Minimal MQTT 3.1.1 loopback broker for the audit pipelines (SIMULATED).

Speaks just enough of the protocol to carry one PUBLISH from a device-side client to an OpenBridge
`src.adapters.mqtt.Client` subscriber: CONNECT/CONNACK, SUBSCRIBE/SUBACK, PUBLISH (QoS 0/1 with
PUBACK), PINGREQ/PINGRESP and DISCONNECT. It keeps every received (topic, payload, qos) so a test can
assert what crossed the wire. Not a production broker: no retained store, no QoS 2, no persistence.
"""
from __future__ import annotations

import socket
import threading

from src.adapters import mqtt as M


class LoopbackBroker:
    def __init__(self):
        self.received = []        # [(topic, payload bytes, qos)]
        self.subs = []            # [(send_fn, filter)]
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(('127.0.0.1', 0))
        self.sock.listen(5)
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, name='audit-broker', daemon=True).start()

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
            threading.Thread(target=self._handle, args=(conn,), name='audit-broker-conn', daemon=True).start()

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
        def send(data):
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
                    pos = 2
                    while pos < len(body):
                        size = int.from_bytes(body[pos:pos + 2], 'big')
                        filt = body[pos + 2:pos + 2 + size].decode('utf-8', 'replace')
                        qos = body[pos + 2 + size]
                        pos += 2 + size + 1
                        with self._lock:
                            self.subs.append((send, filt))
                        send(M._packet(9, 0, body[:2] + bytes([min(qos, 1)])))   # SUBACK
                elif ptype == 3:                            # PUBLISH
                    topic, payload, qos, pktid = M.decode_publish(body, flags)
                    with self._lock:
                        self.received.append((topic, payload, qos))
                    if qos:
                        send(M.encode_puback(pktid))
                    self._fanout(topic, payload, qos, pktid)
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
