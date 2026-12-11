"""SONOFF Zigbee2MQTT sensor and ZBDongle-E bridge emulators for loopback testing.

Provides deterministic JSON payloads for:
- ``Snzb02ldEmulator``: SONOFF SNZB-02LD waterproof temperature probe.
- ``Snzb06pEmulator``: SONOFF SNZB-06P mmWave presence sensor (including optional raw radar
  debug and private identifier keys to verify adapter stripping).
- ``ZbdongleEBridgeEmulator``: SONOFF ZBDongle-E (EFR32MG21, channel 25) bridge metadata on
  ``zigbee2mqtt/bridge/*`` to verify bridge-topic exclusion during discovery.
"""
import json
import threading


class Snzb02ldEmulator:
    """Emulator for SONOFF SNZB-02LD waterproof temperature probe over Zigbee2MQTT."""

    def __init__(self, friendly_name='snzb02ld_probe', temperature=21.4, battery=95,
                 voltage=3010, linkquality=142, ieee_address='0x00124b0029a1b2c3',
                 model='SNZB-02LD', vendor='SONOFF'):
        self._lock = threading.Lock()
        self.friendly_name = friendly_name
        self.temperature = temperature
        self.battery = battery
        self.voltage = voltage
        self.linkquality = linkquality
        self.ieee_address = ieee_address
        self.model = model
        self.vendor = vendor

    @property
    def topic(self):
        return 'zigbee2mqtt/%s' % self.friendly_name

    def payload(self, include_private=False):
        with self._lock:
            doc = {
                'temperature': self.temperature,
                'battery': self.battery,
                'voltage': self.voltage,
                'linkquality': self.linkquality,
            }
            if include_private:
                doc['ieee_address'] = self.ieee_address
            return doc

    def mqtt_payloads(self, include_private=False):
        raw = json.dumps(self.payload(include_private=include_private)).encode('utf-8')
        return {self.topic: raw}

    def device_entry(self):
        with self._lock:
            return {
                'friendly_name': self.friendly_name,
                'ieee_address': self.ieee_address,
                'type': 'EndDevice',
                'model_id': self.model,
                'manufacturer': self.vendor,
                'supported': True,
            }


class Snzb06pEmulator:
    """Emulator for SONOFF SNZB-06P presence sensor over Zigbee2MQTT."""

    def __init__(self, friendly_name='snzb06p_presence', occupancy=True, illumination='dim',
                 linkquality=168, radar_distance_cm=145, target_count=1,
                 ieee_address='0x00124b0029d4e5f6', mac='AA:BB:CC:DD:EE:06',
                 ip='192.168.1.96', model='SNZB-06P', vendor='SONOFF',
                 include_radar_debug=False):
        self._lock = threading.Lock()
        self.friendly_name = friendly_name
        self.occupancy = bool(occupancy)
        self.illumination = illumination
        self.linkquality = linkquality
        self.radar_distance_cm = radar_distance_cm
        self.target_count = target_count
        self.ieee_address = ieee_address
        self.mac = mac
        self.ip = ip
        self.model = model
        self.vendor = vendor
        self.include_radar_debug = bool(include_radar_debug)

    @property
    def topic(self):
        return 'zigbee2mqtt/%s' % self.friendly_name

    def payload(self, include_radar_debug=None):
        with self._lock:
            debug = self.include_radar_debug if include_radar_debug is None else bool(include_radar_debug)
            doc = {
                'occupancy': self.occupancy,
                'illumination': self.illumination,
                'linkquality': self.linkquality,
            }
            if debug:
                doc['radar_distance_cm'] = self.radar_distance_cm
                doc['target_count'] = self.target_count
                doc['ieee_address'] = self.ieee_address
                doc['mac'] = self.mac
                doc['ip'] = self.ip
            return doc

    def mqtt_payloads(self, include_radar_debug=None):
        raw = json.dumps(self.payload(include_radar_debug=include_radar_debug)).encode('utf-8')
        return {self.topic: raw}

    def device_entry(self):
        with self._lock:
            return {
                'friendly_name': self.friendly_name,
                'ieee_address': self.ieee_address,
                'type': 'Router',
                'model_id': self.model,
                'manufacturer': self.vendor,
                'supported': True,
            }


class ZbdongleEBridgeEmulator:
    """Emulator for Zigbee2MQTT bridge topics backed by SONOFF ZBDongle-E (EFR32MG21)."""

    def __init__(self, model='ZBDongle-E', chip='EFR32MG21', channel=25, pan_id=0x1A62,
                 coordinator_type='EZSP v13', ieee_address='0x00124b0029000001',
                 devices=None):
        self._lock = threading.Lock()
        self.model = model
        self.chip = chip
        self.channel = int(channel)
        self.pan_id = int(pan_id)
        self.coordinator_type = coordinator_type
        self.ieee_address = ieee_address
        self.devices = list(devices) if devices is not None else []

    def info_payload(self):
        with self._lock:
            return {
                'version': '2.1.0',
                'coordinator': {
                    'type': self.coordinator_type,
                    'ieee_address': self.ieee_address,
                    'meta': {
                        'adapter': self.model,
                        'chip': self.chip,
                        'ezsp': 13,
                    },
                },
                'network': {
                    'channel': self.channel,
                    'pan_id': self.pan_id,
                },
                'permit_join': False,
            }

    def devices_payload(self):
        with self._lock:
            entries = [{
                'friendly_name': 'Coordinator',
                'ieee_address': self.ieee_address,
                'type': 'Coordinator',
                'model_id': self.model,
                'manufacturer': 'SONOFF',
                'supported': True,
            }]
            for dev in self.devices:
                if hasattr(dev, 'device_entry'):
                    entries.append(dev.device_entry())
                elif isinstance(dev, dict):
                    entries.append(dict(dev))
            return entries

    def mqtt_payloads(self):
        return {
            'zigbee2mqtt/bridge/info': json.dumps(self.info_payload()).encode('utf-8'),
            'zigbee2mqtt/bridge/devices': json.dumps(self.devices_payload()).encode('utf-8'),
            'zigbee2mqtt/bridge/state': json.dumps({'state': 'online'}).encode('utf-8'),
        }
