"""A Tuya order must never be answered by another device than the one the owner named."""
import types
import unittest

from src.fabric.contracts import DeviceObservation, Identifier, Link, now
from src.fabric.registry import Registry
from src.runtime.primitives import Executor, PrimitiveError


class Plug:
    device_id = 'plug-1'
    category = 'switch'


def context(**handles):
    reg = Registry()
    key = reg.upsert([Identifier('serial', 'sw-1', True)], category='switch', label='Prise chambre',
                     observations=[DeviceObservation('model', 'S', 'X', 'LAN', now(), True)])
    if handles:
        reg.devices[key]['handles'] = handles
    ctx = types.SimpleNamespace(fabric_registry=reg, fabric_snapshot=reg.snapshot(), fabric_salt=b'x',
                                fabric_adapters=lambda names: {'tuya': {'plug-1': Plug()}})
    ex = Executor.__new__(Executor)
    ex.ctx = ctx
    return ex, reg, key


class TuyaWrongDeviceTest(unittest.TestCase):
    def test_zigbee_switch_does_not_command_the_only_tuya_plug(self):
        ex, _, key = context()
        with self.assertRaises(PrimitiveError) as caught:
            ex._tuya(key)
        self.assertIn('not linked through Tuya', str(caught.exception))

    def test_tuya_handle_reaches_its_own_plug(self):
        ex, _, key = context(TUYA_LOCAL='plug-1')
        self.assertIsInstance(ex._tuya(key), Plug)

    def test_device_linked_over_tuya_without_a_stored_handle_still_works(self):
        ex, reg, key = context()
        reg.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'), 'TUYA_LOCAL'))
        self.assertIsInstance(ex._tuya(key), Plug)


if __name__ == '__main__':
    unittest.main()
