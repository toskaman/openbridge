"""Tests unitaires autonomes pour le pont de synonymes FR<->EN de device_names.quick_intent()."""
from types import SimpleNamespace
import unittest

from src.runtime import device_names as DN


def _fake_server(devices):
    return SimpleNamespace(fabric_registry=SimpleNamespace(devices=devices))


def _base_devices():
    return {
        "switch_salon": {
            "label": "Lumière Salon",
            "category": "switch",
            "handles": {"TUYA_LOCAL": "tuya-01"},
        },
        "tv_lg": {
            "label": "LGE webOS TV OLED55",
            "category": "media_player",
            "ha_entity": "media_player.lge_webos_tv",
        },
    }


class DeviceNamesVocabBridgeTests(unittest.TestCase):
    def test_en_living_room_light_off_and_on(self):
        srv = _fake_server(_base_devices())

        off_doc = DN.quick_intent(srv, "turn off the living room light", "en")
        self.assertIsNotNone(off_doc)
        self.assertEqual(off_doc["status"], "resolved")
        self.assertEqual(off_doc["skill_id"], "tuya.turn_off")
        self.assertEqual(off_doc["targets"], [{"kind": "device", "ref": "switch_salon"}])

        on_doc = DN.quick_intent(srv, "turn on the living room light", "en")
        self.assertIsNotNone(on_doc)
        self.assertEqual(on_doc["status"], "resolved")
        self.assertEqual(on_doc["skill_id"], "tuya.turn_on")
        self.assertEqual(on_doc["targets"], [{"kind": "device", "ref": "switch_salon"}])

    def test_fr_salon_light_non_regression(self):
        srv = _fake_server(_base_devices())

        for phrase, expected_skill in (
            ("éteins la lumière du salon", "tuya.turn_off"),
            ("ETEINS LA LUMIERE DU SALON", "tuya.turn_off"),
            ("allume la lumière du salon", "tuya.turn_on"),
        ):
            with self.subTest(phrase=phrase):
                doc = DN.quick_intent(srv, phrase, "fr")
                self.assertIsNotNone(doc, phrase)
                self.assertEqual(doc["status"], "resolved")
                self.assertEqual(doc["skill_id"], expected_skill)
                self.assertEqual(doc["targets"], [{"kind": "device", "ref": "switch_salon"}])

    def test_tv_fr_and_en_media_player(self):
        cases = [
            ("éteins la télé", "fr", "home.turn_off"),
            ("éteins la télévision", "fr", "home.turn_off"),
            ("allume la télé", "fr", "home.turn_on"),
            ("turn off the tv", "en", "home.turn_off"),
            ("turn on the tv", "en", "home.turn_on"),
        ]
        srv = _fake_server(_base_devices())
        for phrase, lang, expected_skill in cases:
            with self.subTest(phrase=phrase, lang=lang):
                doc = DN.quick_intent(srv, phrase, lang)
                self.assertIsNotNone(doc)
                self.assertEqual(doc["status"], "resolved")
                self.assertEqual(doc["skill_id"], expected_skill)
                self.assertEqual(doc["targets"], [{"kind": "device", "ref": "tv_lg"}])

    def test_tv_direct_category_tv_sleep_and_wake(self):
        srv = _fake_server({
            "tv_direct": {
                "label": "LGE webOS TV",
                "category": "tv",
            },
        })

        off_fr = DN.quick_intent(srv, "éteins la télé", "fr")
        self.assertIsNotNone(off_fr)
        self.assertEqual(off_fr["status"], "resolved")
        self.assertEqual(off_fr["skill_id"], "tv_sleep")
        self.assertEqual(off_fr["targets"], [{"kind": "device", "ref": "tv_direct"}])

        on_en = DN.quick_intent(srv, "turn on the tv", "en")
        self.assertIsNotNone(on_en)
        self.assertEqual(on_en["status"], "resolved")
        self.assertEqual(on_en["skill_id"], "tv_wake")
        self.assertEqual(on_en["targets"], [{"kind": "device", "ref": "tv_direct"}])

    def test_tv_does_not_match_non_tv_media_player(self):
        srv = _fake_server({
            "speaker_salon": {
                "label": "Sonos Salon",
                "category": "media_player",
                "ha_entity": "media_player.sonos_salon",
            },
        })
        self.assertIsNone(DN.quick_intent(srv, "turn off the tv", "en"))
        self.assertIsNone(DN.quick_intent(srv, "éteins la télé", "fr"))

    def test_room_and_object_synonym_pairs(self):
        cases = [
            ("Lumière Chambre", "turn off the bedroom light", "éteins la lumière de la chambre"),
            ("Lumière Cuisine", "turn off the kitchen light", "éteins la lumière de la cuisine"),
            ("Lumière Couloir", "turn off the hallway light", "éteins la lumière du couloir"),
            ("Lumière Couloir", "turn off the corridor lamp", "éteins la lampe du couloir"),
            ("Lumière Salle de Bain", "turn off the bathroom light", "éteins la lumière de la salle de bain"),
            ("Lampe Bureau", "turn off the office lamp", "éteins la lampe du bureau"),
            ("Lumière Toilettes", "turn off the toilet light", "éteins la lumière des wc"),
        ]
        for device_label, en_phrase, fr_phrase in cases:
            srv = _fake_server({
                "dev_1": {
                    "label": device_label,
                    "category": "light",
                    "ha_entity": "light.dev_1",
                },
            })
            for phrase, lang in ((en_phrase, "en"), (fr_phrase, "fr")):
                with self.subTest(device_label=device_label, phrase=phrase, lang=lang):
                    doc = DN.quick_intent(srv, phrase, lang)
                    self.assertIsNotNone(doc, phrase)
                    self.assertEqual(doc["status"], "resolved")
                    self.assertEqual(doc["targets"], [{"kind": "device", "ref": "dev_1"}])

    def test_ambiguous_devices_after_normalization_need_clarification(self):
        # Deux appareils FR distincts qui convergent vers les mêmes tokens canoniques ('lumiere', 'salon')
        srv = _fake_server({
            "dev_lumiere": {
                "label": "Lumière Salon",
                "category": "light",
                "ha_entity": "light.salon_1",
            },
            "dev_lampe": {
                "label": "Lampe Salon",
                "category": "light",
                "ha_entity": "light.salon_2",
            },
        })

        # En EN, aucun ne correspond en brut : la normalisation les rend indistinguables -> clarification
        en_doc = DN.quick_intent(srv, "turn off the living room light", "en", include_candidates=True)
        self.assertIsNotNone(en_doc)
        self.assertEqual(en_doc["status"], "needs_clarification")
        self.assertEqual({c["device_key"] for c in en_doc["candidates"]}, {"dev_lumiere", "dev_lampe"})

        # En FR exact, le match brut existant reste résolu sans créer d'ambiguïté nouvelle
        fr_doc = DN.quick_intent(srv, "éteins la lumière du salon", "fr")
        self.assertIsNotNone(fr_doc)
        self.assertEqual(fr_doc["status"], "resolved")
        self.assertEqual(fr_doc["targets"], [{"kind": "device", "ref": "dev_lumiere"}])

    def test_ambiguous_multiple_tvs_need_clarification(self):
        srv = _fake_server({
            "tv_1": {
                "label": "LGE webOS TV",
                "category": "media_player",
                "ha_entity": "media_player.lg_tv",
            },
            "tv_2": {
                "label": "Samsung TV",
                "category": "media_player",
                "ha_entity": "media_player.samsung_tv",
            },
        })
        doc = DN.quick_intent(srv, "éteins la télé", "fr", include_candidates=True)
        self.assertIsNotNone(doc)
        self.assertEqual(doc["status"], "needs_clarification")
        self.assertEqual({c["device_key"] for c in doc["candidates"]}, {"tv_1", "tv_2"})

    def test_everything_still_escalates(self):
        srv = _fake_server(_base_devices())
        self.assertIsNone(DN.quick_intent(srv, "éteins tout", "fr"))
        self.assertIsNone(DN.quick_intent(srv, "turn off everything", "en"))


if __name__ == "__main__":
    unittest.main()
