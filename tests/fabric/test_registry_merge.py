"""A paired Companion is one device, not two (adb entry + its own mDNS announcement). SIMULATED (registry only)."""
import unittest

from src.fabric import discovery as D
from src.fabric.contracts import DeviceObservation, Identifier, Link, now, opaque
from src.fabric.registry import Registry

SALT = b'test-salt'


def world():
    reg = Registry()
    adb = reg.upsert([Identifier('android_serial', 'op-serial', True)], category='phone', label='BV9300 Pro',
                     observations=[DeviceObservation('manufacturer', 'Blackview', 'ADB', 'USB', now(), True)])
    reg.devices[adb]['handles'] = {'USB': 'android-h1'}
    reg.link(Link('pc', adb, 'USB', ('observe', 'read', 'control'), 'ADB:device'))
    rid = 'relay-f46bb37d5c74'
    mdns = reg.upsert([Identifier('companion_relay', opaque('companion_relay', rid, SALT), True)], category='phone', label='BV9300 Pro',
                      observations=[DeviceObservation('mdns_services', ['_openbridge-relay._tcp'], 'MDNS', 'LAN', now(), False, 0.8)])
    reg.link(Link('pc', mdns, 'LAN', ('observe',), 'MDNS'))
    other = reg.upsert([Identifier('mac_global', 'op-mac', True)], category='tv', label='Android TV')
    reg.hints.add(frozenset((mdns, other)))
    return reg, adb, mdns, other, rid


class PairedCompanionIsOneDevice(unittest.TestCase):
    def test_mdns_entry_folds_into_the_adb_entry(self):
        reg, adb, mdns, other, rid = world()
        self.assertEqual(D.merge_paired(reg, [(rid, 'android-h1')], SALT), 1)
        self.assertNotIn(mdns, reg.devices)
        dev = reg.devices[adb]                                             # the adb key survives (profiles use it)
        self.assertEqual({i.kind for i in dev['identifiers']}, {'android_serial', 'companion_relay'})
        self.assertIn('mdns_services', dev['observations'])
        self.assertEqual(dev['handles'], {'USB': 'android-h1'})
        self.assertEqual({(l.parent, l.child, l.transport) for l in reg.links.values()},
                         {('pc', adb, 'USB'), ('pc', adb, 'LAN')})
        self.assertIn(frozenset((adb, other)), reg.hints)                  # hints follow the surviving key
        snap = reg.snapshot()
        self.assertEqual([d['label'] for d in snap['devices']].count('BV9300 Pro'), 1)

    def test_nothing_is_merged_without_a_pairing_or_an_adb_entry(self):
        reg, adb, mdns, other, rid = world()
        self.assertEqual(D.merge_paired(reg, [('relay-000000000000', 'android-h1')], SALT), 0)   # another relay id
        self.assertEqual(D.merge_paired(reg, [(rid, 'android-unknown')], SALT), 0)               # not attached over adb
        self.assertEqual(D.merge_paired(reg, [(rid, None)], SALT), 0)
        self.assertEqual(len(reg.devices), 3)
        self.assertFalse(reg.merge(adb, adb))


if __name__ == '__main__':
    unittest.main()
