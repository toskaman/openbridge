"""Device profiles as JSON: built-ins, your own files, most specific wins (SIMULATED: files only, no device)."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.runtime import device_profiles as DP


def dev(category, model='', manufacturer='', label='x'):
    facts = {}
    if model:
        facts['model'] = {'value': model}
    if manufacturer:
        facts['manufacturer'] = {'value': manufacturer}
    return {'key': 'dev-1', 'category': category, 'label': label, 'facts': facts}


class Profiles(unittest.TestCase):
    def test_builtins_cover_tv_phone_watch_and_vacuum(self):
        profiles, errors = DP.load()
        self.assertEqual(errors, [])
        tv = [r[0] for r in DP.recipes(dev('tv'), profiles)]
        self.assertEqual(tv, ['Screen', 'Volume', 'Vol +', 'Vol −', 'YouTube', 'Netflix'])
        rows = {r[0]: r for r in DP.recipes(dev('watch'), profiles)}
        self.assertEqual(rows['Volume'][3]['slider'], {'param': 'value', 'min': 0, 'max': 15, 'step': 1})
        screen = DP.recipes(dev('tv'), profiles)[0]
        self.assertEqual((screen[1], screen[3]['kind'], screen[3]['off']), ('tv_wake', 'toggle', {'skill_id': 'tv_sleep', 'params': {}}))
        self.assertEqual([r[0] for r in DP.recipes(dev('vacuum'), profiles)], ['Start', 'Pause', 'Dock', 'Find'])
        self.assertEqual(DP.recipes(dev('router'), profiles), [])

    def test_your_file_for_a_model_wins_and_bad_files_are_reported(self):
        folder = tempfile.mkdtemp()
        doc = {'openbridge_device': 1, 'name': 'Shield', 'match': {'category': ['tv'], 'model': 'shield'},
               'controls': [{'label': 'Plex', 'action': 'app_launch', 'options': {'package': 'com.plexapp.android'}, 'icon': 'app'}]}
        Path(folder, 'shield.obdev.json').write_text(json.dumps(doc), encoding='utf-8')
        Path(folder, 'broken.obdev.json').write_text('{"openbridge_device": 1, "name": "x", "match": {"category": ["toaster"]}, "controls": []}', encoding='utf-8')
        with mock.patch.dict(os.environ, {'OPENBRIDGE_DEVICE_PROFILES_DIR': folder}):
            profiles, errors = DP.load()
        self.assertEqual([e['file'] for e in errors], ['broken.obdev.json'])
        self.assertIn('match.category', errors[0]['error'])
        self.assertEqual([r[0] for r in DP.recipes(dev('tv', model='SHIELD Android TV'), profiles)], ['Plex'])
        self.assertEqual(DP.recipes(dev('tv', model='Bravia'), profiles)[0][0], 'Screen')         # other TVs: built-in

    def test_files_are_checked_like_custom_ui_controls(self):
        base = {'openbridge_device': 1, 'name': 'x', 'match': {'category': ['tv']},
                'controls': [{'label': 'A', 'action': 'tv_wake'}]}
        DP.check(base)
        for bad in ({'extra': 1}, {'match': {'category': ['tv'], 'model': '('}}, {'controls': [{'label': 'A'}]},
                    {'controls': [{'label': 'A', 'action': 'tv_wake', 'type': 'switch'}]}, {'openbridge_device': 2}):
            with self.assertRaises(DP.ProfileFileError, msg=bad):
                DP.check(dict(base, **bad))

    def test_published_schema_is_current(self):
        self.assertEqual(DP.SCHEMA_PATH.read_text(encoding='utf-8'), DP.render_schema(), 'Run: python -m src.runtime.device_profiles')


if __name__ == '__main__':
    unittest.main()
