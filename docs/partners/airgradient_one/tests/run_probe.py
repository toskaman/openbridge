"""AirGradient ONE x OpenBridge - reproduction probe for every headline finding.

Run from the repository root:
    cd E:\\Hackatons\\OpenBridge\\OpenBridge
    python C:/Users/TheBox/.capy/work/ag-primary/airgradient_probe.py

Prints one JSON object per finding and exits 0 when every finding still reproduces.
SIMULATED: the device is the in-repo emulator or a loopback socket; no physical unit is touched.
"""
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
RESULTS = []

print('# AirGradient ONE x OpenBridge - reproduction probe')
print('# commit: %s' % subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip())
print('# python: %s' % sys.version.split()[0])


def record(fid, title, reproduced, detail):
    RESULTS.append({'id': fid, 'title': title, 'reproduced': reproduced, 'detail': detail})
    print(json.dumps(RESULTS[-1], ensure_ascii=False))


def probe(fid, title):
    def wrap(fn):
        try:
            detail, ok = fn()
        except Exception as error:  # noqa: BLE001 - a probe failure is itself a result
            detail, ok = 'probe raised %s: %s' % (type(error).__name__, error), False
        record(fid, title, ok, detail)
        return fn
    return wrap


class Counting:
    settle_s = 0.0

    def __init__(self, inner):
        self.inner = inner
        self.config_reads = 0

    def read(self):
        return self.inner.read()

    def read_config(self):
        self.config_reads += 1
        return self.inner.read_config()

    def read_serial(self):
        return self.inner.read_serial()

    def write(self, n, v):
        return self.inner.write(n, v)

    def command(self, n, v=None):
        return self.inner.command(n, v)


@probe('OB-02', 'settle loop request rate')
def _():
    from src.adapters.airgradient_one import AirgradientOne
    from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
    t = Counting(AirgradientOneEmulator(ignore_writes=True))
    dev = AirgradientOne(t, allow_writes=True, settle_s=0.8, poll_interval=0.05)
    start = time.monotonic()
    dev.set_reversible('ledBarBrightness', 42)
    elapsed = time.monotonic() - start
    return ('%d GET /config in %.3f s = %.1f req/s' % (t.config_reads, elapsed, t.config_reads / elapsed),
            t.config_reads / elapsed > 15)


@probe('OB-01', 'irreversible write window')
def _():
    from src.adapters.airgradient_one import AirgradientOne
    from src.adapters.airgradient_one_emulator import AirgradientOneEmulator

    class FlakyAfterWrite:
        settle_s = 0.0

        def __init__(self, inner):
            self.inner = inner
            self.fail = False

        def read(self):
            return self.inner.read()

        def read_config(self):
            if self.fail:
                raise OSError('simulated read-back failure')
            return self.inner.read_config()

        def read_serial(self):
            return self.inner.read_serial()

        def write(self, n, v):
            out = self.inner.write(n, v)
            self.fail = True
            return out

        def command(self, n, v=None):
            return self.inner.command(n, v)

    emu = AirgradientOneEmulator()
    dev = AirgradientOne(FlakyAfterWrite(emu), allow_writes=True, settle_s=0.0)
    before = emu.read_config()['ledBarBrightness']
    try:
        dev.set_reversible('ledBarBrightness', 42)
    except OSError:
        pass
    after = emu.read_config()['ledBarBrightness']
    try:
        dev.undo('ledBarBrightness')
        undo = 'undo accepted'
    except Exception as error:  # noqa: BLE001
        undo = '%s: %s' % (type(error).__name__, error)
    return ('device %s -> %s, undo record %r, %s' % (before, after, dev._before, undo),
            after != before and not dev._before)


@probe('OB-05', 'OverflowError escapes the payload parser')
def _():
    from src.adapters.airgradient_one import AirgradientOneError, parse_mqtt_payload
    try:
        parse_mqtt_payload(b'{"pm02": 1' + b'0' * 400 + b'}')
        return 'no error', False
    except AirgradientOneError:
        return 'AirgradientOneError (contract respected)', False
    except Exception as error:  # noqa: BLE001
        return '%s: %s' % (type(error).__name__, error), True


@probe('OB-06', 'RecursionError escapes the payload parser')
def _():
    from src.adapters.airgradient_one import AirgradientOneError, parse_mqtt_payload
    payload = b'{"a":' + b'[' * 20000 + b'1' + b']' * 20000 + b'}'
    try:
        parse_mqtt_payload(payload)
        return 'no error', False
    except AirgradientOneError:
        return 'AirgradientOneError (contract respected)', False
    except Exception as error:  # noqa: BLE001
        return '%s on a %d byte payload (MAX_BODY 65536)' % (type(error).__name__, len(payload)), True


@probe('OB-04', 'host guard accepts non-LAN addresses')
def _():
    from src.fabric import netguard
    hosts = ('0.0.0.0', '255.255.255.255', '169.254.169.254', '8.8.8.8')
    verdicts = {h: netguard.local_host(h, bare_names=True) for h in hosts}
    bad = [h for h in ('0.0.0.0', '255.255.255.255', '169.254.169.254') if verdicts[h]]
    return json.dumps(verdicts), bool(bad) and verdicts['8.8.8.8'] is False


@probe('OB-03', 'MQTT payload parser has no runtime consumer')
def _():
    hits = []
    for path in list(ROOT.glob('src/**/*.py')):
        text = path.read_text(encoding='utf-8', errors='ignore')
        if 'parse_mqtt_payload' in text:
            hits.append(str(path.relative_to(ROOT)).replace('\\', '/'))
    patterns = re.search(r'^PATTERNS = (.+)$',
                         (ROOT / 'src/adapters/mqtt.py').read_text(encoding='utf-8'), re.M).group(1)
    return ('callers: %s | PATTERNS: %s' % (hits, patterns),
            len([h for h in hits if not h.endswith('airgradient_one.py')]) == 0
            and 'airgradient' not in patterns)


@probe('OB-09', 'serial normalisation differs between ingest and discovery')
def _():
    ingest = (ROOT / 'src/fabric/airgradient_one_ingest.py').read_text(encoding='utf-8')
    discovery = (ROOT / 'src/fabric/discovery.py').read_text(encoding='utf-8')
    lower = "txt['serialno'].lower()" in discovery
    no_lower = "opaque('airgradient_serial', serial, salt)" in ingest
    return ('discovery lowercases: %s | ingest passes verbatim: %s' % (lower, no_lower), lower and no_lower)


@probe('OB-10', 'snapshot keeps a stale alert state after a failed read')
def _():
    from src.airquality import AirQualityMonitor
    mon = AirQualityMonitor(reader=lambda h: {'rco2': 1900, 'pm02': 5}, discover=lambda: '10.0.0.5')
    mon.read()
    first = mon.snapshot()['state']
    mon._reader = lambda h: (_ for _ in ()).throw(OSError('device down'))
    mon.read()
    snap = mon.snapshot()
    return ('state %r -> %r, online=%s, error=%r' % (first, snap['state'], snap['online'], snap['error']),
            snap['state'] == 'danger' and snap['online'] is False)


@probe('OB-07', 'airquality.js reads snap.config before the no-reading branch')
def _():
    text = (ROOT / 'src/ui/airquality.js').read_text(encoding='utf-8')
    guard = re.search(r'if \(!snap\) return;', text)
    poll = re.search(r'snap\.config\.poll_s', text)
    server = (ROOT / 'src/server.py').read_text(encoding='utf-8')
    no_config_503 = "'Air quality monitor is not running'" in server
    return ('guard only covers a null snapshot: %s | reads snap.config.poll_s unguarded: %s | 503 body has no config: %s'
            % (bool(guard), bool(poll), no_config_503),
            bool(guard) and bool(poll) and no_config_503)


@probe('OB-13', 'documented device fields never leave the adapter')
def _():
    from src.adapters.airgradient_one import READ
    documented = {
        'pm01', 'pm02', 'pm10', 'pm02Compensated', 'pm01Standard', 'pm02Standard', 'pm10Standard',
        'rco2', 'pm003Count', 'pm005Count', 'pm01Count', 'pm02Count', 'pm50Count', 'pm10Count',
        'atmp', 'atmpCompensated', 'rhum', 'rhumCompensated', 'tvocIndex', 'tvocRaw', 'noxIndex',
        'noxRaw', 'boot', 'bootCount', 'ledMode', 'firmware', 'model',
    }
    dropped = sorted(documented - set(READ))
    return ('%d documented, %d exposed, dropped: %s' % (len(documented), len(READ), dropped), bool(dropped))


@probe('AG-01', 'emulator reports sensors the reference kit does not have')
def _():
    from src.adapters.airgradient_one_emulator import AirgradientOneEmulator
    payload = AirgradientOneEmulator().get_measures_payload()
    extra = sorted({'atmp', 'atmpCompensated', 'rhum', 'rhumCompensated', 'tvocIndex', 'noxIndex',
                    'pm02Compensated'} & set(payload))
    return ('emulator firmware=%r model=%r, sensor fields present: %s'
            % (payload.get('firmware'), payload.get('model'), extra), bool(extra))


def main():
    reproduced = [r for r in RESULTS if r['reproduced']]
    print('# %d/%d findings reproduced' % (len(reproduced), len(RESULTS)))
    return 0 if len(reproduced) == len(RESULTS) else 1


if __name__ == '__main__':
    sys.exit(main())
