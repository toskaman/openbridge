"""Cross-form-factor invariants for generated Companion UIs.

The existing custom-UI tests cover files, live reload and one phone/TV
proposal. These tests run the real generator against the whole simulated fleet
for every form factor, and check the structural contract that reaches a
Companion: form-specific layout, bounded unique labels, no action fields in the
palette, and strict device filtering.
"""
import tempfile
import unittest

from src.fabric.session import SessionJournal
from src.runtime import custom_ui as UI
from tests.interop.sim_companion import FleetServer, RID, SimCompanion

FORMS = {'phone': 2, 'tv': 3, 'watch': 1}


class UIGenerationMatrix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fs = FleetServer()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.fs.server.session_journal = SessionJournal(cls.tmp.name + '/s.json')
        cls.companion = SimCompanion(cls.fs.server)

    @classmethod
    def tearDownClass(cls):
        cls.fs.close()
        cls.tmp.cleanup()

    def generate(self, **body):
        return UI.generate(self.fs.server, dict({'relay_id': RID}, **body))

    def test_every_form_factor_generates_a_bounded_valid_screen(self):
        for form, columns in FORMS.items():
            with self.subTest(form=form):
                out = self.generate(form_factor=form)
                self.assertTrue(out['layout_v3'])
                self.assertEqual(out['layout']['columns'], columns)
                self.assertGreaterEqual(len(out['buttons']), 1)
                self.assertLessEqual(len(out['buttons']), 32)
                labels = [b['label'] for b in out['buttons']]
                self.assertEqual(len(labels), len({l.casefold() for l in labels}))
                self.assertTrue(all(0 < len(l) <= 40 for l in labels))
                kinds = {b.get('kind', 'button') for b in out['buttons']}
                self.assertTrue(kinds <= {'button', 'slider', 'toggle'})
                self.assertIn('button', kinds)
                self.assertTrue(kinds & {'slider', 'toggle'})
                for b in out['buttons']:
                    self.assertTrue(b.get('skill_id'))
                    self.assertTrue(b.get('device_key'))
                    self.assertIsInstance(b.get('params'), dict)
                    self.assertIn(b.get('section'), out['devices'])
                self.assertGreaterEqual(len(set(out['devices'])), 2)
                self.assertFalse({'skill_id', 'target', 'params', 'off', 'slider'} & set(out['layout']))
                self.assertEqual(self.companion.layouts, [])       # generation is a dry run

    def test_explicit_device_filter_is_exact(self):
        keys = self.fs.device_keys()[:3]
        out = self.generate(form_factor='phone', devices=keys)
        generated = {b['device_key'] for b in out['buttons']}
        self.assertGreater(len(out['buttons']), 0)
        self.assertTrue(generated <= set(keys))
        expected_sections = {next(d['label'] for d in self.fs.snapshot['devices']
                                  if d['key'] == k) for k in generated}
        self.assertEqual(set(out['devices']), expected_sections)
        with self.assertRaises(UI.UIError):
            self.generate(form_factor='phone', devices=['not-a-device'])

    def test_palette_is_a_dry_run_and_only_offers_generated_controls(self):
        proposal = self.generate(form_factor='phone')
        offered = UI.palette(self.fs.server, RID, 'phone')
        self.assertTrue(offered)
        self.assertLessEqual(len(offered), 32)
        self.assertEqual(len(offered), len(set(offered)))
        for pid, item in offered.items():
            self.assertTrue(pid.startswith('pal-'))
            self.assertIn(item['label'], {b['label'] for b in proposal['buttons']})
            self.assertTrue(item.get('skill_id'))
            self.assertIsInstance(item.get('params'), dict)
        self.assertEqual(self.companion.layouts, [])

    def test_push_palette_strips_actions_before_the_wire(self):
        sent = []
        original = self.companion._send

        def spy(relay, message):
            sent.append(message)
            return original(relay, message)

        relay = self.fs.server.relays.relays[RID]
        relay['send'] = spy
        try:
            self.assertTrue(UI.push_palette(self.fs.server, RID))
        finally:
            relay['send'] = original
        message = next(m for m in sent if m['op'] == 'set_palette')
        items = message['params']['items']
        self.assertTrue(items)
        for item in items:
            self.assertTrue({'palette_id', 'label'} <= set(item))
            self.assertFalse({'skill_id', 'target', 'params', 'off', 'slider', 'device_key'} & set(item))
            self.assertTrue(set(item) <= {'palette_id', 'label', 'section', 'icon', 'kind'})
        self.assertEqual(self.companion.layouts, [])       # palette push is not a layout mutation

    def test_bad_form_factor_and_shape_are_rejected(self):
        for body in ({'form_factor': 'toaster'},
                     {'form_factor': 'phone', 'devices': 'living-room-tv'},
                     {'form_factor': 'phone', 'unexpected': True}):
            with self.subTest(body=body), self.assertRaises(UI.UIError):
                self.generate(**body)
