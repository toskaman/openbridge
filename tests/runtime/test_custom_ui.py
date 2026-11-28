"""Custom UI files, live reload and "Generate my UI" (SIMULATED_VERIFIED: FakeCompanion, tmp folder)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.fabric import relay as R
from src.runtime import custom_ui as UI
from src.runtime.api_v2 import get, post
from tests.runtime.test_control_layout_v3 import LayoutV3

EXAMPLE = Path(__file__).resolve().parents[2] / 'docs' / 'examples' / 'custom-ui' / 'living-room.obui.json'
VOL = {'label': 'Vol +', 'action': 'tv_volume_step', 'options': {'direction': 'up'}, 'device': 'Android TV'}


class CustomUI(LayoutV3):
    def setUp(self):
        super().setUp()
        self.folder = tempfile.mkdtemp()
        env = mock.patch.dict(os.environ, {'OPENBRIDGE_CUSTOM_UI_DIR': self.folder})
        env.start()
        self.addCleanup(env.stop)

    def write(self, name, doc):
        Path(self.folder, name).write_text(json.dumps(doc), encoding='utf-8')

    def doc(self, **kw):
        return dict({'openbridge_ui': 1, 'name': 'Salon', 'controls': [VOL]}, **kw)

    # ---------- format ----------
    def test_example_file_parses_into_pages_and_sections(self):
        doc = json.loads(EXAMPLE.read_text(encoding='utf-8'))
        doc = json.loads(json.dumps(doc).replace('Robot vacuum (Tuya)', 'Android TV')
                         .replace('"vacuum_command", "options": {"command": "start"}', '"tv_wake", "options": {}')
                         .replace('"vacuum_command", "options": {"command": "pause"}', '"tv_sleep", "options": {}')
                         .replace('"vacuum_command", "options": {"command": "dock"}', '"device_facts", "options": {}'))
        res = UI.validate(self.server, doc)
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['pages'], ['TV', 'Cleaning'])
        self.assertEqual(res['layout'], {'columns': 2, 'theme': {'accent': 'violet', 'background': 'glass', 'radius': 18, 'density': 'normal'}})
        kinds = [b.get('kind', 'button') for b in res['buttons']]
        self.assertEqual(kinds[:2], ['toggle', 'slider'])
        self.assertEqual(res['buttons'][0]['off'], {'skill_id': 'tv_sleep', 'params': {}})
        self.assertEqual(res['buttons'][0]['section'], 'Living room TV')

    def test_round_trip_profile_file_profile(self):
        _, buttons, layout = UI.from_file(json.loads(EXAMPLE.read_text(encoding='utf-8')))
        doc = UI.to_file({'name': 'Living room', 'buttons': buttons, 'layout': layout})
        self.assertEqual(UI.from_file(doc), ('Living room', buttons, layout))

    def test_helpful_errors(self):
        cases = [
            ({'name': 'x', 'controls': [VOL]}, 'openbridge_ui'),
            (self.doc(colour='red'), 'Unknown top-level field'),
            (self.doc(controls=[dict(VOL, action='pc_run')]), 'cannot be put on a button'),
            (self.doc(controls=[dict(VOL, type='knob')]), 'type is one of'),
            (self.doc(controls=[dict(VOL, type='switch')]), 'needs "off"'),
            (self.doc(controls=[dict(VOL, colour='red')]), 'unknown field "colour"'),
            (self.doc(controls=None, pages=[{'sections': [{'controls': [VOL]}]}, {'sections': [{'controls': [VOL]}]}]), 'give each page a name'),
            (self.doc(theme={'accent': 'pink'}), 'theme takes'),
            (self.doc(controls=[dict(VOL, label='B%d' % i) for i in range(33)]), 'at most 32'),
        ]
        for doc, msg in cases:
            doc = {k: v for k, v in doc.items() if v is not None}
            res = UI.validate(self.server, doc)
            self.assertFalse(res['ok'], doc)
            self.assertIn(msg, res['error'])

    # ---------- folder, import, export, live reload ----------
    def test_folder_listing_import_and_export(self):
        self.write('salon.obui.json', self.doc())
        self.write('broken.obui.json', {'openbridge_ui': 1})
        code, st = get(self.server, '/api/v2/custom_ui', '')
        self.assertEqual(code, 200, st)
        rows = {r['file']: r for r in st['files']}
        self.assertTrue(rows['salon.obui.json']['valid'])
        self.assertFalse(rows['broken.obui.json']['valid'])
        code, body = post(self.server, '/api/v2/custom_ui/import', {'relay_id': 'r-phone', 'file': 'salon.obui.json'})
        self.assertEqual(code, 200, body)
        prof = body['profile']
        self.assertEqual((prof['name'], prof['file']), ('Salon', 'salon.obui.json'))
        self.assertEqual(self.companion.ops, [])                      # importing installs nothing
        code, again = post(self.server, '/api/v2/custom_ui/import', {'relay_id': 'r-phone', 'file': 'salon.obui.json'})
        self.assertEqual(again['profile']['id'], prof['id'])          # re-import updates the linked profile
        code, body = post(self.server, '/api/v2/custom_ui/export', {'relay_id': 'r-phone', 'profile_id': prof['id'], 'file': 'copy.obui.json'})
        self.assertEqual(code, 200, body)
        self.assertEqual(UI.from_file(json.loads(Path(self.folder, 'copy.obui.json').read_text(encoding='utf-8')))[0], 'Salon')
        for bad in ('../evil.obui.json', 'x.json', 'a/b.obui.json'):
            code, _ = post(self.server, '/api/v2/custom_ui/import', {'relay_id': 'r-phone', 'file': bad})
            self.assertEqual(code, 400, bad)

    def test_live_reload_needs_consent_and_updates_the_screen(self):
        self.write('salon.obui.json', self.doc())
        _, body = post(self.server, '/api/v2/custom_ui/import', {'relay_id': 'r-phone', 'file': 'salon.obui.json'})
        pid = body['profile']['id']
        code, _ = post(self.server, '/api/v2/control_profiles/live', {'relay_id': 'r-phone', 'profile_id': pid, 'live': True})
        self.assertEqual(code, 400)                                   # consent required
        code, _ = post(self.server, '/api/v2/control_profiles/live', {'relay_id': 'r-phone', 'profile_id': pid, 'live': True, 'consent': True})
        self.assertEqual(code, 200)
        post(self.server, '/api/v2/control_profiles/apply', {'relay_id': 'r-phone', 'profile_id': pid, 'consent': True})
        self.assertEqual([c['label'] for c in self.companion.controls], ['Vol +'])
        self.write('salon.obui.json', self.doc(controls=[VOL, dict(VOL, label='Vol −', options={'direction': 'down'})]))
        os.utime(Path(self.folder, 'salon.obui.json'), ns=(1, 10 ** 18))
        self.assertEqual(UI.reload_tick(self.server, force=True), [pid])
        self.assertEqual([c['label'] for c in self.companion.controls], ['Vol +', 'Vol −'])
        self.write('salon.obui.json', self.doc(controls=[dict(VOL, action='pc_run')]))   # a broken save
        os.utime(Path(self.folder, 'salon.obui.json'), ns=(1, 2 * 10 ** 18))
        self.assertEqual(UI.reload_tick(self.server, force=True), [])
        self.assertEqual([c['label'] for c in self.companion.controls], ['Vol +', 'Vol −'])   # last good version stays
        _, st = get(self.server, '/api/v2/control_profiles', '')
        self.assertIn('cannot be put on a button', st['screens']['r-phone']['profiles'][0]['file_error'])

    def test_files_without_live_reload_never_reach_the_screen(self):
        self.write('salon.obui.json', self.doc())
        _, body = post(self.server, '/api/v2/custom_ui/import', {'relay_id': 'r-phone', 'file': 'salon.obui.json'})
        post(self.server, '/api/v2/control_profiles/apply', {'relay_id': 'r-phone', 'profile_id': body['profile']['id'], 'consent': True})
        self.write('salon.obui.json', self.doc(controls=[dict(VOL, label='Changed')]))
        os.utime(Path(self.folder, 'salon.obui.json'), ns=(1, 10 ** 18))
        self.assertEqual(UI.reload_tick(self.server, force=True), [])
        self.assertEqual([c['label'] for c in self.companion.controls], ['Vol +'])

    # ---------- Generate my UI ----------
    def test_generate_proposes_sections_per_device_without_sending(self):
        code, body = post(self.server, '/api/v2/control_profiles/generate', {'relay_id': 'r-phone', 'form_factor': 'tv'})
        self.assertEqual(code, 200, body)
        self.assertEqual(self.companion.ops, [])
        sections = list(dict.fromkeys(b['section'] for b in body['buttons']))
        self.assertIn('Android TV', sections)
        tv = [b for b in body['buttons'] if b['section'] == 'Android TV']
        self.assertEqual([b.get('kind', 'button') for b in tv[:2]], ['toggle', 'slider'])
        self.assertEqual(body['layout']['columns'], 3)
        code, body = post(self.server, '/api/v2/control_profiles/generate', {'relay_id': 'r-phone', 'save': True, 'name': 'Auto'})
        self.assertEqual((code, body['profile']['name']), (200, 'Auto'))

    def test_generate_for_an_old_companion_keeps_plain_buttons(self):
        self.server.relays.relays['r-phone']['capabilities'] = {'remote_controls'}
        code, body = post(self.server, '/api/v2/control_profiles/generate', {'relay_id': 'r-phone'})
        self.assertEqual(code, 200, body)
        self.assertLessEqual(len(body['buttons']), R.MAX_CONTROLS)
        self.assertFalse(any(b.get('kind') in ('toggle', 'slider') or b.get('section') for b in body['buttons']))
        self.assertIsNone(body['layout'])

    # ---------- editing on the Companion ----------
    def edit(self, **op):
        return UI.handle_command(self.server, 'r-phone', R.LAYOUT_EDIT_TOKEN + json.dumps(op))

    def labels(self):
        return [c['label'] for c in self.companion.controls]

    def sent(self, kind):
        return [m for m in self.companion.sent if m['op'] == kind]

    def test_device_edits_update_the_active_profile(self):
        self.companion.sent = []
        orig = self.companion.__class__.__call__

        def spy(comp, relay, message):
            comp.sent.append({'op': message['op'], 'params': message.get('params')})
            return orig(comp, relay, message)
        self.companion.__class__.__call__ = spy
        self.addCleanup(setattr, self.companion.__class__, '__call__', orig)
        self.write('salon.obui.json', self.doc(controls=[VOL, dict(VOL, label='Vol −', options={'direction': 'down'})]))
        _, body = post(self.server, '/api/v2/custom_ui/import', {'relay_id': 'r-phone', 'file': 'salon.obui.json'})
        pid = body['profile']['id']
        post(self.server, '/api/v2/control_profiles/apply', {'relay_id': 'r-phone', 'profile_id': pid, 'consent': True})
        pal = self.sent('set_palette')[-1]['params']
        self.assertTrue(pal['editable'])
        self.assertTrue(pal['items'])
        self.assertFalse({'skill_id', 'params', 'device'} & set(pal['items'][0]))      # the palette carries no action
        ids = {c['label']: c['control_id'] for c in self.companion.controls}
        self.assertEqual(self.edit(op='move', id=ids['Vol −'], to=0)[0], 'resolved')
        self.assertEqual(self.labels(), ['Vol −', 'Vol +'])
        ids = {c['label']: c['control_id'] for c in self.companion.controls}
        self.assertEqual(self.edit(op='look', id=ids['Vol +'], icon='plus', color='green', section='TV')[0], 'resolved')
        c = next(c for c in self.companion.controls if c['label'] == 'Vol +')
        self.assertEqual((c['icon'], c['color'], c['section']), ('plus', 'green', 'TV'))
        add = next(i for i in pal['items'] if i['label'] not in self.labels())
        from unittest import mock
        with mock.patch.object(UI, 'palette', return_value={}):     # the route went stale since the palette was sent
            self.assertEqual(self.edit(op='add', palette=add['palette_id'], page='Home')[0], 'resolved')
        self.assertIn(add['label'], self.labels())
        self.assertEqual(next(c for c in self.companion.controls if c['label'] == add['label']).get('page'), 'Home')   # the tab shown
        self.assertEqual(self.edit(op='add', palette='pal-000000000000')[0], 'unsupported')   # not offered
        ids = {c['label']: c['control_id'] for c in self.companion.controls}
        self.assertEqual(self.edit(op='remove', id=ids['Vol −'])[0], 'resolved')
        self.assertNotIn('Vol −', self.labels())
        self.assertEqual(self.edit(op='columns', n=3)[0], 'resolved')
        self.assertEqual(self.companion.layout['columns'], 3)
        _, st = get(self.server, '/api/v2/control_profiles', '')
        prof = st['screens']['r-phone']['profiles'][0]
        self.assertEqual((prof['id'], prof['layout']['columns']), (pid, 3))             # saved in the same profile
        self.assertEqual(self.edit(op='generate')[0], 'resolved')
        self.assertIn('Android TV', {c.get('section') for c in self.companion.controls})

    def test_device_edits_are_bounded_and_can_be_turned_off(self):
        self.assertIsNone(UI.handle_command(self.server, 'r-phone', 'turn on the TV'))     # normal commands pass through
        for payload in ('{bad', json.dumps({'op': 'format_disk'}), json.dumps({'op': 'move', 'id': 'ctl-nope', 'to': 0}), 'x' * 600):
            self.assertNotEqual(UI.handle_command(self.server, 'r-phone', R.LAYOUT_EDIT_TOKEN + payload)[0], 'resolved', payload)
        self.assertEqual(self.edit(op='generate')[0], 'resolved')                            # no profile yet: one is created
        _, st = get(self.server, '/api/v2/control_profiles', '')
        self.assertEqual(st['screens']['r-phone']['profiles'][0]['name'], 'My screen')
        code, _ = post(self.server, '/api/v2/control_profiles/device_edit', {'relay_id': 'r-phone', 'allowed': False})
        self.assertEqual(code, 200)
        self.assertEqual(self.edit(op='columns', n=2)[0], 'escalation_required')
        _, st = get(self.server, '/api/v2/control_profiles', '')
        self.assertFalse(st['screens']['r-phone']['device_edit'])
        self.server.relays.relays['r-phone']['capabilities'] = {'remote_controls'}
        post(self.server, '/api/v2/control_profiles/device_edit', {'relay_id': 'r-phone', 'allowed': True})
        self.assertEqual(self.edit(op='columns', n=2)[0], 'unsupported')                    # older Companion

    # ---------- schema ----------
    def test_published_schema_is_current(self):
        self.assertEqual(UI.SCHEMA_PATH.read_text(encoding='utf-8'), UI.render_schema(),
                         'Run: python -m src.runtime.custom_ui')
        code, sch = get(self.server, '/api/v2/custom_ui/schema', '')
        self.assertEqual((code, sch['title']), (200, 'OpenBridge custom UI'))

    def test_example_matches_the_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema not installed')
        jsonschema.validate(json.loads(EXAMPLE.read_text(encoding='utf-8')), UI.schema())
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.validate(self.doc(theme={'accent': 'pink'}), UI.schema())

    test_wire_carries_look_and_ranges_never_actions = None
    test_protocol_refuses_bad_v3_shapes = None
    test_slider_press_sets_the_value_inside_the_owner_range = None
    test_switch_runs_on_or_off_action = None
    test_owner_validation_of_new_kinds = None
    test_thirty_two_controls = None


if __name__ == '__main__':
    unittest.main()
