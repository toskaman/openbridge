# SPDX-License-Identifier: AGPL-3.0-only
"""Air quality alerts from an AirGradient ONE, in French and English.

The AirGradient ONE is read **locally** over its own HTTP API (`GET /measures/current`, no cloud, no account,
read-only). Three thresholds matter to the owner:

* **PM2.5 above 500 µg/m³** — someone is vaping or smoking, the room must be aired.
* **CO2 above 1500 ppm** — a lot of CO2 and not enough fresh air, the room must be aired.
* **CO2 at 1800 ppm or more** — dangerous: open everything at once, headaches and confusion can follow.

`evaluate()` is pure: give it the last measurements and the alerts still held from the previous evaluation, and
it returns the alerts with their bilingual sentences plus the keys to hold for the next round (hysteresis, so a
value sitting on a threshold does not flap and repeat itself every few seconds).

`AirQualityMonitor` polls the device on a background thread, keeps the last reading and the alerts, and calls
`on_alert()` when a sentence must be spoken (new alert, worse level, or the repeat delay elapsed). It never
writes to the device.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

THRESHOLDS = {'pm25': 500.0, 'co2': 1500.0, 'co2_danger': 1800.0}
# One fixed example per threshold. The page table and the Test buttons both read these, so a spoken test can
# never use a different number from the example it is compared with. They are samples, never a measurement.
SAMPLES = {
    'pm25': {'pm02': 721.0},
    'co2': {'rco2': 1683.0},
    'co2_danger': {'rco2': 1925.0},
}
RELEASE_RATIO = 0.95              # an alert is released only 5 % below its threshold
DEFAULT_CONFIG = {
    'host': '',                   # empty: mDNS discovery of `_airgradient._tcp`
    'enabled': True,              # poll the device while OpenBridge runs
    'poll_s': 15,                 # one local read every 15 s
    'repeat_s': 300,              # anti-spam: a persisting alert is said again after five minutes
    'phone_alerts': True,         # also speak on paired Companions
}
LIMITS = {'poll_s': (5, 120), 'repeat_s': (300, 3600)}


def _config_path() -> Path:
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CONFIG_HOME') or str(Path.home() / '.config')
    return Path(base) / 'OpenBridge' / 'airquality.json'


def load_config(path=None) -> dict:
    """Stored settings, completed with defaults; an unreadable file never stops the alerts."""
    config = dict(DEFAULT_CONFIG)
    target = Path(path) if path else _config_path()
    try:
        stored = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return config
    if not isinstance(stored, dict):
        return config
    if isinstance(stored.get('host'), str):
        config['host'] = stored['host'].strip()[:80]
    if isinstance(stored.get('enabled'), bool):
        config['enabled'] = stored['enabled']
    if isinstance(stored.get('phone_alerts'), bool):
        config['phone_alerts'] = stored['phone_alerts']
    for key, (low, high) in LIMITS.items():
        value = stored.get(key)
        if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high:
            config[key] = value
    return config


def save_config(config: dict, path=None) -> dict:
    """Validate and store the settings atomically. Returns what was stored."""
    clean = dict(DEFAULT_CONFIG)
    if isinstance(config.get('host'), str):
        host = config['host'].strip()
        if host and not all(c.isalnum() or c in '.-:[]' for c in host):
            raise ValueError('host must be an IP address or a local name')
        clean['host'] = host[:80]
    for key in ('enabled', 'phone_alerts'):
        if isinstance(config.get(key), bool):
            clean[key] = config[key]
    for key, (low, high) in LIMITS.items():
        value = config.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            clean[key] = max(low, min(high, value))
    target = Path(path) if path else _config_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix('.json.part')
    tmp.write_text(json.dumps(clean, indent=1) + '\n', encoding='utf-8')
    tmp.replace(target)
    return clean


def number(value) -> str:
    """Spoken form: no thousands separator, so a speech engine reads one number, not digits."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return '0'
    return str(int(round(value)))


def display(value, lang: str) -> str:
    """Shown form: 1 706 in French, 1,706 in English."""
    text = '%d' % int(round(float(value)))
    if len(text) <= 3:
        return text
    grouped = '{:,}'.format(int(text)).replace(',', '\u202f' if lang == 'fr' else ',')
    return grouped


def _pm25_sentence(value, lang: str, spoken: bool) -> str:
    # 500.1 must not be said as "500, above 500": below 501 the sentence says "more than 500" only.
    rounded = int(round(float(value)))
    if lang == 'fr':
        v = number(value) if spoken else display(value, 'fr')
        if spoken:
            if rounded <= 500:
                return ("Attention. Quelqu'un vape ou fume. Les particules fines sont à plus de 500 microgrammes "
                        "par mètre cube. Il faut aérer.")
            return ("Attention. Quelqu'un vape ou fume. Les particules fines atteignent %s microgrammes par mètre cube, "
                    "au-dessus du seuil de 500. Il faut aérer." % v)
        if rounded <= 500:
            return "Quelqu'un vape ou fume : les particules fines sont à plus de 500 µg/m³. Il faut aérer."
        return ("Quelqu'un vape ou fume : les particules fines dépassent 500 µg/m³ (%s µg/m³ mesurés). "
                "Il faut aérer." % v)
    v = number(value) if spoken else display(value, 'en')
    if spoken:
        if rounded <= 500:
            return ('Warning. Someone is vaping or smoking. Fine particles are above 500 micrograms per cubic metre. '
                    'Open the windows.')
        return ('Warning. Someone is vaping or smoking. Fine particles reached %s micrograms per cubic metre, '
                'above the limit of 500. Open the windows.' % v)
    if rounded <= 500:
        return 'Someone is vaping or smoking: fine particles are above 500 µg/m³. Open the windows.'
    return ('Someone is vaping or smoking: fine particles are above 500 µg/m³ (%s µg/m³ measured). '
            'Open the windows.' % v)


def _co2_warning_sentence(value, lang: str, spoken: bool) -> str:
    if lang == 'fr':
        v = number(value) if spoken else display(value, 'fr')
        if spoken:
            return ("Beaucoup de CO2 dans la pièce et pas assez d'aération. Le CO2 atteint %s parties par million, "
                    "au-dessus du seuil de 1500. Il faut aérer." % v)
        return ("Beaucoup de CO2 dans la pièce et pas assez d'aération (%s ppm, seuil 1500). "
                "Il faut aérer." % v)
    v = number(value) if spoken else display(value, 'en')
    if spoken:
        return ('There is a lot of CO2 in the room and not enough fresh air. Carbon dioxide reached %s parts per '
                'million, above the limit of 1500. Open the windows.' % v)
    return ('A lot of CO2 in the room and not enough fresh air (%s ppm, limit 1500). '
            'Open the windows.' % v)


def _co2_danger_sentence(value, lang: str, spoken: bool) -> str:
    if lang == 'fr':
        v = number(value) if spoken else display(value, 'fr')
        if spoken:
            return ("C'est dangereux. Il y a beaucoup trop de CO2 dans la pièce. Le CO2 atteint %s parties par million. "
                    "Ouvrez tout de suite. Des maux de tête et des confusions peuvent survenir." % v)
        return ("Danger : beaucoup trop de CO2 dans la pièce (%s ppm). Ouvrez tout de suite. "
                "Maux de tête et confusion possibles." % v)
    v = number(value) if spoken else display(value, 'en')
    if spoken:
        return ('This is dangerous. There is far too much CO2 in the room. Carbon dioxide reached %s parts per '
                'million. Open everything right now. Headaches and confusion can follow.' % v)
    return ('Danger: far too much CO2 in the room (%s ppm). Open everything now. '
            'Headaches and confusion are possible.' % v)


def _alert(key, level, metric, value, threshold) -> dict:
    titles = {
        ('pm25', 'warning'): ('Alerte PM2.5', 'PM2.5 alert'),
        ('co2', 'warning'): ('Alerte CO2', 'CO2 alert'),
        ('co2', 'danger'): ('Danger CO2', 'CO2 danger'),
    }
    builders = {
        ('pm25', 'warning'): _pm25_sentence,
        ('co2', 'warning'): _co2_warning_sentence,
        ('co2', 'danger'): _co2_danger_sentence,
    }
    title_fr, title_en = titles[(key, level)]
    build = builders[(key, level)]
    return {
        'key': key,
        'metric': metric,
        'level': level,
        'value': round(float(value), 1),
        'threshold': threshold,
        'title': {'fr': title_fr, 'en': title_en},
        'text': {'fr': build(value, 'fr', False), 'en': build(value, 'en', False)},
        'say': {'fr': build(value, 'fr', True), 'en': build(value, 'en', True)},
    }


TEST_PREFIX = 'Test. '


def test_alert(scenario):
    """One fixed sample alert, labelled in both the spoken and the written form.

    The page speaks `say`; other clients may read `text`. Both start with "Test", so a sample can never be
    mistaken for a live reading, whichever field a client uses. Returns None when the sample raises no alert.
    """
    if scenario not in SAMPLES:
        raise ValueError('unknown scenario')
    alerts, _ = evaluate(SAMPLES[scenario], set())
    if not alerts:
        return None
    alert = dict(alerts[0])
    for field in ('say', 'text'):
        alert[field] = {code: TEST_PREFIX + sentence for code, sentence in alert[field].items()}
    return alert


def threshold_examples() -> list:
    """The three example sentences shown by the page, built by the same code as a live alert.

    One owner for the wording: the page, the API and the tests read these instead of copying sentences. The
    values are fixed samples, labelled as examples, never a reading.
    """
    labels = {
        'pm25': {'fr': 'PM2.5 · au-dessus de %s µg/m³' % number(THRESHOLDS['pm25']),
                 'en': 'PM2.5 · above %s µg/m³' % number(THRESHOLDS['pm25'])},
        'co2': {'fr': 'CO2 · au-dessus de %s ppm' % number(THRESHOLDS['co2']),
                'en': 'CO2 · above %s ppm' % number(THRESHOLDS['co2'])},
        'co2_danger': {'fr': 'CO2 · à partir de %s ppm' % number(THRESHOLDS['co2_danger']),
                       'en': 'CO2 · from %s ppm' % number(THRESHOLDS['co2_danger'])},
    }
    examples = []
    for scenario, metrics in SAMPLES.items():
        alerts, _ = evaluate(metrics, set())
        if not alerts:
            continue
        example = dict(alerts[0])
        example['label'] = labels[scenario]
        example['example'] = True
        examples.append(example)
    return examples


def evaluate(metrics, held=None):
    """Alerts for these measurements, plus the levels to hold for the next evaluation.

    `held` is what the previous evaluation returned: a mapping of alert key to level ({'co2': 'danger'}). A
    held alert stays active until the value falls below 95 % of its threshold, so a value hovering on 1500 ppm
    does not switch on and off every few seconds. A held danger keeps the danger level until 1800 ppm drops by
    5 % (1710 ppm), and it never escalates back to danger while the value decreases.
    """
    held_levels = dict(held) if isinstance(held, dict) else {k: 'warning' for k in (held or ())}
    pm = metrics.get('pm02') if isinstance(metrics, dict) else None
    co2 = metrics.get('rco2') if isinstance(metrics, dict) else None
    alerts, still_held = [], {}

    if isinstance(pm, (int, float)) and not isinstance(pm, bool):
        if pm > THRESHOLDS['pm25'] or ('pm25' in held_levels and pm > THRESHOLDS['pm25'] * RELEASE_RATIO):
            alerts.append(_alert('pm25', 'warning', 'pm02', pm, THRESHOLDS['pm25']))
            still_held['pm25'] = 'warning'

    if isinstance(co2, (int, float)) and not isinstance(co2, bool):
        level = None
        # Danger is said only from 1800 ppm. A held episode stays active below it, but as a warning:
        # the sentence always matches the current value.
        if co2 >= THRESHOLDS['co2_danger']:
            level = 'danger'
        elif co2 > THRESHOLDS['co2']:
            level = 'warning'
        elif 'co2' in held_levels and co2 > THRESHOLDS['co2'] * RELEASE_RATIO:
            level = 'warning'
        if level:
            threshold = THRESHOLDS['co2_danger'] if level == 'danger' else THRESHOLDS['co2']
            alerts.append(_alert('co2', level, 'rco2', co2, threshold))
            still_held['co2'] = level

    alerts.sort(key=lambda a: -{'warning': 1, 'danger': 2}[a['level']])
    return alerts, still_held


def overall_state(alerts) -> str:
    levels = {a['level'] for a in alerts or ()}
    return 'danger' if 'danger' in levels else 'warning' if 'warning' in levels else 'ok'


def state_for_metrics(metrics) -> str:
    """Current air state from measurements: ok, warning, danger, or unknown when neither value exists.

    One owner for the state and the thresholds: the sensor screen and the Studio preview call this instead of
    copying the numbers. An offline snapshot has no measurements, so it is unknown, never a false all-clear.
    """
    metrics = metrics if isinstance(metrics, dict) else {}

    def _valid(key):
        value = metrics.get(key)
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    if not (_valid('pm02') or _valid('rco2')):
        return 'unknown'
    alerts, _ = evaluate(metrics)
    return overall_state(alerts)


class AirQualityMonitor:
    """Polls one AirGradient ONE locally and turns its readings into spoken alerts."""

    def __init__(self, config_path=None, reader=None, discover=None, on_alert=None, clock=time.time):
        self.config_path = config_path or _config_path()
        self.config = load_config(self.config_path)
        self._reader = reader or self._device_read
        self._discover = discover or discover_host
        self._on_alert = on_alert
        self._clock = clock
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self.metrics = {}
        self.alerts = []
        self.held = {}
        self.host = self.config.get('host') or ''
        self.error = None
        self.read_at = 0.0
        self._spoken = {}
        self._discovered_at = 0.0
        self._discover_failed_at = 0.0

    # ---- device ----
    def _resolve_host(self, force=False) -> str:
        if self.config.get('host'):
            return self.config['host']
        now = self._clock()
        if self.host and not force and now - self._discovered_at < 300:
            return self.host
        if not force and self._discover_failed_at and now - self._discover_failed_at < 60:
            return self.host      # no monitor answered: retry the mDNS search once a minute, not every poll
        found = self._discover()
        if found:
            self.host, self._discovered_at = found, now
        else:
            self._discover_failed_at = now
        return self.host

    @staticmethod
    def _device_read(host):
        from src.adapters.airgradient_one import AirgradientOneTransport
        return AirgradientOneTransport(host).read()

    def read(self, force=False) -> dict:
        """One local read (blocking, bounded by the adapter timeout). Never writes to the device."""
        host = self._resolve_host(force=force)
        if not host:
            with self._lock:
                self.error = 'AirGradient ONE not found on this network'
            return {'ok': False, 'error': self.error}
        try:
            metrics = self._reader(host)
        except Exception as error:  # noqa: BLE001 - an unreachable device is a normal state, not a crash
            with self._lock:
                self.error = '%s' % (error,)
            return {'ok': False, 'error': self.error, 'host': host}
        with self._lock:
            self.metrics = dict(metrics)
            self.error = None
            self.read_at = self._clock()
            alerts, self.held = evaluate(self.metrics, self.held)
            self.alerts = alerts
        return {'ok': True, 'host': host, 'metrics': dict(metrics), 'alerts': alerts}

    def poll(self, force=False) -> dict:
        """One read and the due alerts. A failed read never repeats a sentence from an older reading."""
        result = self.read(force=force)
        if result.get('ok'):
            self._speak_due()
        return result

    # ---- alerts that must be spoken ----
    def due_alerts(self):
        """Alerts to say now: new, worse, or still active after the repeat delay. Marks them as said."""
        now = self._clock()
        due = []
        with self._lock:
            for alert in self.alerts:
                last = self._spoken.get(alert['key'])
                if last is None or alert['level'] == 'danger' and last[0] != 'danger' \
                        or now - last[1] >= self.config['repeat_s']:
                    due.append(alert)
                    self._spoken[alert['key']] = (alert['level'], now)
                elif last[0] != alert['level']:
                    # The level moved without a repeat (danger -> warning): remember it, keep the clock,
                    # so danger coming back speaks at once instead of waiting for the five-minute window.
                    self._spoken[alert['key']] = (alert['level'], last[1])
            active = {a['key'] for a in self.alerts}
            for key in list(self._spoken):
                if key not in active:
                    self._spoken.pop(key, None)      # released: the next episode speaks at once
        return due

    def _speak_due(self):
        due = self.due_alerts()
        if due and callable(self._on_alert):
            try:
                self._on_alert(due)
            except Exception:  # noqa: BLE001 - a failed phone push never stops the PC alerts
                pass

    # ---- polling ----
    def _run(self):
        while not self._stop.is_set():
            try:
                if self.config.get('enabled', True):
                    self.poll()
            except Exception:  # noqa: BLE001 - one bad poll must never silence every later alert
                pass
            self._stop.wait(max(5, int(self.config.get('poll_s', 15))))

    def start(self):
        if self._thread and self._thread.is_alive():
            return self
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name='openbridge-airquality', daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()

    # ---- settings ----
    def update_config(self, patch) -> dict:
        if not isinstance(patch, dict):
            raise ValueError('settings must be an object')
        merged = dict(self.config)
        merged.update({k: v for k, v in patch.items() if k in DEFAULT_CONFIG})
        self.config = save_config(merged, self.config_path)
        self.host = self.config.get('host') or ''
        self._discovered_at = 0.0
        return self.config

    # ---- view for the page ----
    def snapshot(self, refresh=False) -> dict:
        if refresh:
            self.read(force=True)
        from src import tts
        with self._lock:
            now = self._clock()
            metrics = dict(self.metrics)
            return {
                'ok': True,
                'online': bool(metrics) and self.error is None,
                'host': self.host or None,
                'device': 'AirGradient ONE' if metrics else None,
                'model': metrics.get('model'),
                'firmware': metrics.get('firmware'),
                'read_at': self.read_at or None,
                'age_s': round(now - self.read_at, 1) if self.read_at else None,
                'error': self.error,
                'metrics': metrics,
                'thresholds': dict(THRESHOLDS),
                'state': overall_state(self.alerts),
                'alerts': [dict(a) for a in self.alerts],
                'examples': threshold_examples(),
                'config': dict(self.config),
                'tts': tts.status(),
            }


def discover_host(timeout=3.0):
    """Find an AirGradient ONE on the local network through mDNS. Read-only, bounded."""
    try:
        from src.fabric import mdns
        found = mdns.discover(timeout=timeout) or {}
    except OSError:
        return None
    for instance in found.get('instances', []):
        if instance.get('service') == '_airgradient._tcp':
            for address in instance.get('addresses') or ():
                if isinstance(address, str) and address:
                    return address
    return None
