"""Names and kinds shown in the headset list, checked on the entries a real home network produced (2026-12-30)."""
import unittest

from src.fabric.clear_names import clear_identity, is_virtual


def device(label, category, maker=None, **extra):
    facts = {'manufacturer': {'value': maker}} if maker else {}
    return {'key': 'k', 'label': label, 'category': category, 'facts': facts, **extra}


class ClearNames(unittest.TestCase):
    def test_real_entries_become_recognisable(self):
        esp = 'Espressif Inc.'
        for dev, expected in (
            (device('ESP_1FB00F', 'computer', esp), ('ESP board (ESP_1FB00F)', 'iot')),
            (device('espressif', 'computer', esp), ('ESP board', 'iot')),
            (device('crowpanel-43', 'computer', esp), ('Elecrow CrowPanel (crowpanel-43)', 'iot')),
            (device('f053a5fa-e99b-23cf-40b0-2d0946a6ebd7', 'phone', 'Vestel Elektronik San ve Tic. A.S.'), ('Unnamed device (Vestel)', 'phone')),
            (device('MR1500X', 'computer', 'Mercusys Technologies Co., Ltd.'), ('Mercusys MR1500X', 'network')),
            (device('shellyhtg3-80b54e000001', 'computer', esp), ('Shelly temperature sensor (shellyhtg3-80b54e000001)', 'sensor')),
            (device('Quest 3', 'phone', 'Oculus'), ('Quest 3', 'glasses')),
            (device('Redmi-A3', 'computer'), ('Redmi A3', 'phone')),
            (device('Xiaomi-11T-Pro', 'phone'), ('Xiaomi 11T Pro', 'phone')),
            (device('SM-T585', 'phone', 'Samsung Electronics Co.,Ltd'), ('Samsung tablet (SM-T585)', 'tablet')),
            (device('Android-2', 'phone'), ('Unidentified Android device (Android-2)', 'phone')),
            (device('WIN-EEIP61A9AP8', 'computer'), ('Windows PC (WIN-EEIP61A9AP8)', 'computer')),
            (device('android tv', 'tv', 'My'), ('Android TV', 'tv')),
            (device('Lumière Salon', 'switch'), ('Lumière Salon', 'switch')),
            (device('', 'unknown'), ('Unnamed device', 'unknown')),
        ):
            with self.subTest(dev['label']):
                self.assertEqual(clear_identity(dev), expected)

    def test_owner_name_always_wins(self):
        self.assertEqual(clear_identity(device('PC2', 'computer', original_label='DESKTOP-8VNCLHU')), ('PC2', 'computer'))
        self.assertEqual(clear_identity(device('Desk lamp', 'computer', original_label='ESP_1FB00F')), ('Desk lamp', 'iot'))

    def test_a_kind_that_was_measured_is_not_overruled(self):
        self.assertEqual(clear_identity(device('AirGradient ONE (I-9PSL)', 'sensor', 'Espressif Inc.')), ('AirGradient ONE (I-9PSL)', 'sensor'))

    def test_emulator_is_virtual(self):
        self.assertTrue(is_virtual(device('Android emulator (offline)', 'android', handles={'EMULATOR': 'x'})))
        self.assertFalse(is_virtual(device('Quest 3', 'phone', handles={'WIFI': 'x'})))


if __name__ == '__main__':
    unittest.main()
