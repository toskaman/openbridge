"""One machine announced several times, and a battery sensor the router calls inactive. SIMULATED (registry only)."""
import time
import unittest

from src.fabric.contracts import DeviceObservation, Identifier, now, opaque
from src.fabric.freebox_ingest import ingest_freebox
from src.fabric.registry import Registry
from src.spatial.gateway import with_clear_names

SALT = b'test-salt'
SHELLY = 'shellyhtg3-80b54e000001'


class Public:
    def discover(self):
        return {'status': 'READY', 'devices': [{'facts': {'api_version': '16.1'}}]}


class Session:
    def __init__(self, *hosts):
        self.hosts = hosts

    def state(self):
        return 'AUTHORIZED'

    def lan_hosts(self):
        return [{'type': 'workstation', 'vendor': 'Espressif Inc.', 'reachable': h['active'], **h} for h in self.hosts]


def host(name, mac, active=True, ip=None, seconds_ago=0):
    return {'name': name, 'mac': mac, 'active': active, 'ipv4': [ip] if ip else [], 'last_activity': time.time() - seconds_ago}


def ingest(*hosts, registry=None):
    registry = registry or Registry()
    return registry, ingest_freebox(registry, {'public': Public(), 'session': Session(*hosts)}, SALT)


class SameAddress(unittest.TestCase):
    def pair(self, *weak, kinds=('upnp_udn', 'hap_id')):
        reg = Registry()
        keys = [reg.upsert([Identifier(kind, f'id-{n}', True)], label=f'LG {n}', weak=weak) for n, kind in enumerate(kinds)]
        rows = {d['key']: d for d in reg.snapshot()['devices']}
        return [rows[k] for k in keys]

    def test_services_at_one_address_are_one_machine_and_the_hint_stays(self):
        a, b = self.pair(('ip', '192.168.1.9'))
        self.assertEqual((a['same_address_as'], b['same_address_as']), ([b['key']], [a['key']]))
        self.assertEqual(a['possibly_same_as'], [b['key']])

    def test_a_shared_name_proves_nothing(self):
        a, _ = self.pair(('name', 'android'))
        self.assertTrue(a['possibly_same_as'])
        self.assertEqual(a['same_address_as'], [])

    def test_two_serial_numbers_are_two_devices(self):
        a, _ = self.pair(('ip', '192.168.1.9'), kinds=('android_serial', 'android_serial'))
        self.assertTrue(a['possibly_same_as'])
        self.assertEqual(a['same_address_as'], [])

    def test_two_hosts_of_the_router_are_two_devices(self):
        reg, _ = ingest(host('a', '00:1a:2b:00:00:01', ip='192.168.1.9'), host('b', '00:1a:2b:00:00:02', ip='192.168.1.9'))
        self.assertTrue(all(not d['same_address_as'] for d in reg.snapshot()['devices']))

    def test_the_headset_receives_it_beside_the_untouched_hint(self):
        a, b = self.pair(('ip', '192.168.1.9'))
        graph = {'devices': [{'key': a['key'], 'label': 'x', 'possibly_same_as': [b['key']]}]}
        row = with_clear_names(graph, {'devices': [a, b]})['devices'][0]
        self.assertEqual((row['possibly_same_as'], row['same_address_as']), ([b['key']], [b['key']]))


class SleepingShelly(unittest.TestCase):
    def shelly(self, reg):
        return [d for d in reg.snapshot()['devices'] if 'shelly_id' in d['identifier_kinds']]

    def test_listed_while_asleep_with_the_time_it_was_heard(self):
        reg, report = ingest(host(SHELLY, '80:B5:4E:00:00:01', active=False, seconds_ago=600))
        row, = self.shelly(reg)
        self.assertEqual((row['label'], row['category'], row['facts']['sleep_state']['value']), ('Shelly H&T Gen3', 'sensor', 'asleep'))
        self.assertLess(row['last_seen'], now()[:17])
        self.assertEqual((report['asleep'], report['inactive_hidden']), (1, 0))
        self.assertNotIn('80b54e000001', str(reg.snapshot()).lower())

    def test_not_after_two_days_nor_under_a_borrowed_name(self):
        for h in (host(SHELLY, '80:b5:4e:00:00:01', active=False, seconds_ago=3 * 86400),
                  host(SHELLY, '00:1a:2b:00:00:09', active=False), host('phone', '00:1a:2b:00:00:09', active=False)):
            reg, report = ingest(h)
            self.assertEqual((self.shelly(reg), report['inactive_hidden']), ([], 1))

    def test_awake_it_is_one_device_with_its_own_announcement(self):
        reg = Registry()
        reg.upsert([Identifier('shelly_id', opaque('shelly_id', SHELLY, SALT), True)], category='sensor', label='Shelly H&T Gen3',
                   observations=[DeviceObservation('mdns_services', ['_shelly._tcp'], 'MDNS', 'LAN', now(), False)], weak=[('ip', '192.168.1.40')])
        ingest(host(SHELLY, '80:b5:4e:00:00:01', ip='192.168.1.40'), registry=reg)
        row, = self.shelly(reg)
        self.assertEqual((row['label'], row['possibly_same_as']), ('Shelly H&T Gen3', []))

    def test_awake_it_is_a_sensor_whatever_the_router_calls_it(self):
        reg = Registry()
        ingest(dict(host(SHELLY, '80:b5:4e:00:00:01', ip='192.168.1.40'), host_type='workstation'), registry=reg)
        row, = self.shelly(reg)
        self.assertEqual((row['category'], row['facts']['host_type']['value']), ('sensor', 'workstation'))


if __name__ == '__main__':
    unittest.main()
