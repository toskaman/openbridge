"""Adapter/emulator surface contract: every in-process emulator used with a typed adapter exposes
exactly the transport surface (read/write/command) the adapter's transport exposes, instantiates
with no arguments, and answers read() with a dict. A mismatch here is drift between the emulator
and the transport it stands in for, and it fails the suite instead of a later demo."""
import importlib
import unittest

PAIRS = (
    ('src.adapters.cast', 'CastTransport', 'src.adapters.cast_emulator', 'CastEmulator'),
    ('src.adapters.dlna', 'DlnaTransport', 'src.adapters.dlna_emulator', 'DlnaEmulator'),
    ('src.adapters.esphome_light', 'EsphomeLightTransport', 'src.adapters.esphome_light_emulator', 'EsphomeLightEmulator'),
    ('src.adapters.fritzbox_router', 'FritzboxRouterTransport', 'src.adapters.fritzbox_router_emulator', 'FritzboxRouterEmulator'),
    ('src.adapters.openwrt_router', 'OpenwrtRouterTransport', 'src.adapters.openwrt_router_emulator', 'OpenwrtRouterEmulator'),
    ('src.adapters.heltec_lora', 'HeltecLoraTransport', 'src.adapters.heltec_lora_emulator', 'HeltecLoraEmulator'),
    ('src.adapters.airgradient_one', 'AirgradientOneTransport', 'src.adapters.airgradient_one_emulator', 'AirgradientOneEmulator'),
    ('src.adapters.shelly_ht_g3', 'ShellyHtG3HttpTransport', 'src.adapters.shelly_ht_g3_emulator', 'ShellyHtG3Emulator'),
)
SURFACE = ('read', 'write', 'command')


def _surface(cls):
    return [name for name in SURFACE if callable(getattr(cls, name, None))]


class EmulatorContractTests(unittest.TestCase):
    def test_emulator_surfaces_match_their_transports(self):
        for t_mod, t_cls, e_mod, e_cls in PAIRS:
            with self.subTest(emulator=e_cls):
                transport = getattr(importlib.import_module(t_mod), t_cls)
                emulator = getattr(importlib.import_module(e_mod), e_cls)
                self.assertEqual(_surface(emulator), _surface(transport),
                                 '%s must expose the same read/write/command surface as %s' % (e_cls, t_cls))

    def test_emulators_instantiate_and_read_a_dict(self):
        for _, _, e_mod, e_cls in PAIRS:
            with self.subTest(emulator=e_cls):
                emulator = getattr(importlib.import_module(e_mod), e_cls)
                instance = emulator()
                self.assertIsInstance(instance.read(), dict)


if __name__ == '__main__':
    unittest.main()
