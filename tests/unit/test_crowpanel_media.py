"""CrowPanel media buttons: a Cast/DLNA device offers Play/Pause/Stop/Undo, not Facts-only."""
import unittest

from src.runtime.crowpanel_bridge import _device_actions, _device_matches_family


def _device(category='media', **extra):
    dev = {'key': 'dev-media', 'category': category, 'label': 'TV du salon',
           'capabilities': [{'name': 'media_control', 'level': 'write'}],
           'links': {'control': True}}
    dev.update(extra)
    return dev


class CrowPanelMediaButtons(unittest.TestCase):
    def test_media_control_device_gets_transport_buttons(self):
        actions = _device_actions(_device())
        self.assertEqual(len(actions), 4)
        self.assertEqual([a['primitive_id'] for a in actions], ['media_command'] * 3 + ['media_undo'])
        self.assertEqual([a['params'].get('action') for a in actions[:3]], ['play', 'pause', 'stop'])
        self.assertEqual(actions[3]['params'], {})

    def test_dlna_tv_does_not_fall_back_to_wake_sleep(self):
        ids = [a['primitive_id'] for a in _device_actions(_device(category='tv'))]
        self.assertNotIn('tv_wake', ids)
        self.assertNotIn('tv_sleep', ids)

    def test_media_device_without_control_still_shows_facts(self):
        dev = _device()
        dev['capabilities'] = []
        actions = _device_actions(dev)
        self.assertEqual([a['primitive_id'] for a in actions], ['read_facts'])

    def test_cast_and_dlna_devices_join_the_tv_family(self):
        self.assertTrue(_device_matches_family(_device(category='media'), 'tv'))
        self.assertTrue(_device_matches_family(_device(category='tv'), 'tv'))

    def test_home_assistant_media_player_keeps_its_own_buttons(self):
        dev = {'key': 'dev-ha', 'category': 'media_player', 'label': 'Speaker',
               'capabilities': [{'name': 'ha_control', 'level': 'write', 'via': 'HOME_ASSISTANT',
                                 'evidence': 'allowed: turn_on, turn_off, play, pause'}]}
        ids = [a['primitive_id'] for a in _device_actions(dev)]
        self.assertIn('ha_set', ids)
        self.assertNotIn('media_command', ids)


if __name__ == '__main__':
    unittest.main()
