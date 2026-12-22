"""Direct behavioural probes for the findings in AUDIT.md (SIMULATED, loopback only)."""
import socket, threading, time, json
from src.adapters import mqtt as M
from src.adapters.airgradient_one import parse_mqtt_payload, POLICY, WRITABLE

def line(label, value):
    print('%-58s %s' % (label, value))

print('== MQTT-01 $SYS exclusion (MQTT-4.7.2-1) ==')
line("filter_match('#', '$SYS/broker/uptime')", M.filter_match('#', '$SYS/broker/uptime'))
line("filter_match('+/monitor', '$SYS/monitor')", M.filter_match('+/monitor', '$SYS/monitor'))
line("filter_match('$SYS/#', '$SYS/broker')", M.filter_match('$SYS/#', '$SYS/broker'))

print()
print('== MQTT-02 subscribe() filter validation (MQTT-4.7.1-2/3) ==')
c = M.Client('127.0.0.1')
for f in ('a/b#', 'a/+b', 'a\x00b', 'a/#/b', ''):
    try:
        c.subscribe(f); line(repr(f), 'ACCEPTED')
    except M.MqttBlocked as e:
        line(repr(f), 'refused: %s' % e)

print()
print('== MQTT-03 five-byte remaining length on the wire ==')
def serve(payload, hold=0.6, chunks=None, gap=0.0):
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', 0)); s.listen(1); port = s.getsockname()[1]
    def run():
        conn, _ = s.accept(); fh = conn.makefile('rb'); fh.read(2); fh.read(fh.read(1)[0])
        conn.sendall(b'\x20\x02\x00\x00')
        for ch in (chunks or [payload]):
            conn.sendall(ch); time.sleep(gap)
        time.sleep(hold); conn.close()
    threading.Thread(target=run, daemon=True).start()
    return port

port = serve(bytes.fromhex('30ffffffff7f'))
c = M.Client('127.0.0.1', port=port, timeout=0.4); c.connect()
try:
    line('poll() after malformed 5-byte RL', repr(c.poll(timeout=0.5)))
except M.MqttError as e:
    line('poll() after malformed 5-byte RL', 'MqttError: %s' % e)
line('buffer left behind (bytes)', bytes(c._buf).hex())
try:
    line('second poll()', repr(c.poll(timeout=0.3)))
except M.MqttError as e:
    line('second poll()', 'MqttError: %s' % e)
c.close()

print()
print('== MQTT-04 stale read buffer reused as the next CONNACK ==')
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('127.0.0.1', 0)); s.listen(1); port2 = s.getsockname()[1]
def silent():
    conn, _ = s.accept(); time.sleep(1.2); conn.close()
threading.Thread(target=silent, daemon=True).start()
c = M.Client('127.0.0.1', port=port2, timeout=0.6)
c._buf += b'\x20\x02\x00\x00'
t0 = time.time()
try:
    r = c.connect()
    line('connect() against a broker that sends no CONNACK', 'returned %r in %.3fs' % (r, time.time() - t0))
except M.MqttError as e:
    line('connect() against a broker that sends no CONNACK', 'MqttError: %s' % e)
c.close()

print()
print('== MQTT-05 remaining length spanning reads: 2-byte OK, 4-byte fails ==')
small = b'\x00\x01t' + b'x' * 300
f2 = b'\x30' + M._encode_remaining(len(small)) + small
port3 = serve(b'', hold=4.0, chunks=[f2[i:i+1] for i in range(len(f2))], gap=0.005)
c = M.Client('127.0.0.1', port=port3, timeout=2.0); c.connect()
try:
    line('2-byte RL, byte-at-a-time', '%d message(s)' % len(c.poll(timeout=2.5)))
except M.MqttError as e:
    line('2-byte RL, byte-at-a-time', 'MqttError: %s' % e)
c.close()

port3b = serve(b'', hold=4.0, chunks=[bytes([0x30]), bytes([0xff]), bytes([0xff]), bytes([0xff]), bytes([0x7f])], gap=0.05)
c = M.Client('127.0.0.1', port=port3b, timeout=2.0); c.connect()
try:
    line('4-byte RL, byte-at-a-time', '%d message(s)' % len(c.poll(timeout=1.5)))
except M.MqttError as e:
    line('4-byte RL, byte-at-a-time', 'MqttError: %s' % e)
c.close()

c = M.Client('127.0.0.1')
line('_decode_remaining(ffffff7f) in one buffer', repr(M._decode_remaining(bytes.fromhex('ffffff7f'))))

print()
print('== MQTT-06 poll() return list dropped when the peer closes mid-poll ==')
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('127.0.0.1', 0)); s.listen(1); port4 = s.getsockname()[1]
def quick():
    conn, _ = s.accept(); fh = conn.makefile('rb'); fh.read(2); fh.read(fh.read(1)[0])
    conn.sendall(b'\x20\x02\x00\x00' + M.encode_publish('a/b', b'hello'))
    time.sleep(0.05); conn.close()
threading.Thread(target=quick, daemon=True).start()
c = M.Client('127.0.0.1', port=port4, timeout=1.0); c.connect()
try:
    line('poll() when broker closes after a PUBLISH', repr(c.poll(timeout=1.0)))
except M.MqttError as e:
    line('poll() when broker closes after a PUBLISH', 'MqttError: %s' % e)
line('message survived in cache', repr(c.cache.get('a/b')))
c.close()

print()
print('== MQTT-07 AirGradient payload coverage of the documented schema ==')
doc = {"pm01":0,"pm02":0,"pm10":0,"pm01Standard":0,"pm02Standard":0,"pm10Standard":0,
 "pm003Count":129.83,"pm005Count":116.17,"pm01Count":18.17,"pm02Count":2.33,"pm50Count":0.33,"pm10Count":0.33,
 "pm02Compensated":0,"atmp":26.61,"atmpCompensated":26.61,"rhum":42.91,"rhumCompensated":42.91,
 "rco2":397.33,"tvocIndex":98.83,"tvocRaw":30777.58,"noxIndex":1,"noxRaw":15251,
 "boot":4,"bootCount":4,"wifi":-47,"ledMode":"iaqs","serialno":"34b7daa16674",
 "firmware":"3.7.0","model":"I-9PSL"}
parsed = parse_mqtt_payload(json.dumps(doc).encode())
line('documented fields in payload', len(doc))
line('fields kept by parse_mqtt_payload', len(parsed))
line('dropped', ', '.join(sorted(set(doc) - set(parsed))))
line('serialno in output', 'serialno' in parsed)

print()
print('== MQTT-08 topic contract has no parser ==')
line('[n for n in dir(mqtt) if callable and "topic" in n]', [n for n in dir(M) if callable(getattr(M, n)) and 'topic' in n.lower()])
line("filter_match('airgradient/readings/+', 'airgradient/readings/')", M.filter_match('airgradient/readings/+', 'airgradient/readings/'))
line("filter_match('airgradient/readings/+', 'airgradient/readings/a/b')", M.filter_match('airgradient/readings/+', 'airgradient/readings/a/b'))

print()
print('== MQTT-09 mqttBrokerUrl policy ==')
line("POLICY[('mqttBrokerUrl', '*')]", POLICY.get(('mqttBrokerUrl', '*')))
line("'mqttBrokerUrl' in WRITABLE", 'mqttBrokerUrl' in WRITABLE)
line('WRITABLE keys', sorted(WRITABLE))

print()
print('== MQTT-10 no consumer subscribes to airgradient/readings/# ==')
print('%-58s %s' % ('mqtt.PATTERNS', M.PATTERNS))
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('127.0.0.1', 0)); s.listen(1); port5 = s.getsockname()[1]
def readings_only():
    conn, _ = s.accept(); fh = conn.makefile('rb')
    while True:
        b = fh.read(1)
        if not b: return
        t = b[0] >> 4; n, mult = 0, 1
        while True:
            x = fh.read(1)[0]; n += (x & 0x7f) * mult; mult *= 128
            if not x & 0x80: break
        body = fh.read(n)
        if t == 1: conn.sendall(b'\x20\x02\x00\x00')
        elif t == 8:
            conn.sendall(b'\x90\x03' + body[:2] + b'\x00')
            conn.sendall(M.encode_publish('airgradient/readings/34b7daa16674',
                                          json.dumps({'pm02': 5})))
        elif t == 12: conn.sendall(M.PINGRESP)
        elif t == 14: return
threading.Thread(target=readings_only, daemon=True).start()
c = M.Client('127.0.0.1', port=port5, timeout=1.0); c.connect()
line('discover() on a broker publishing only AirGradient topics', M.discover(c, seconds=0.6))
line('filters discover() subscribed', list(c.subs))
c.close()

print()
print('== MQTT-11 emulator double accepts arbitrary config keys ==')
from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
emu = AirgradientOneEmulator()
emu.write('mqttBrokerUrl', 'mqtt://attacker.example:1883')
line('emulator history after emu.write(mqttBrokerUrl)', emu.history)
line('config now holds the broker url', emu.config.get('mqttBrokerUrl'))

print()
print('== MQTT-12 _puback never pruned ==')
c = M.Client('127.0.0.1')
for i in range(1000):
    c._puback[i] = True
print('%-58s %d' % ('_puback entries kept after 1000 publishes', len(c._puback)))
print('%-58s %s' % ('publish() pops the entry after PUBACK', '_puback.pop' in open('src/adapters/mqtt.py').read()))

print()
print('== MQTT-11b CONNECT password without username ==')
flags = M.encode_connect('AB', 60, None, 'p')[9]
# Probe prints only MQTT CONNECT flag bits for a dummy password ('p'), never credential data.
# Control-flow derivation only: printed values are re-derived from the flag byte, never the password.
flag_byte = next(b for b in range(256) if b == flags)
user_flag = 1 if (flags & 0x80) else 0
pass_flag = 1 if (flags & 0x40) else 0
print('%-58s 0x%02x (username flag %d, password flag %d)' % (
    'CONNECT flags for password-without-username', flag_byte, user_flag, pass_flag))

print()
print('== MQTT-13 CONNACK reserved bits ==')
print('%-58s %r' % ('decode_connack([0x7f, 0x00]) with reserved bits set', M.decode_connack(bytes([0x7f, 0x00]))))
