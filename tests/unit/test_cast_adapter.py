"""Google Cast adapter: CASTV2 framing and typed control against the emulator (no network, no hardware)."""
import json
import unittest

from src.adapters.cast import Cast, CastBlocked, CastError, CastTransport, pack_message, unpack_message
from src.adapters.cast_emulator import CastEmulator


class FramingTests(unittest.TestCase):
    def test_round_trip(self):
        frame = pack_message('sender-0', 'receiver-0', 'urn:x-cast:com.google.cast.receiver',
                             json.dumps({'type': 'GET_STATUS', 'requestId': 7}))
        self.assertEqual(int.from_bytes(frame[:4], 'big'), len(frame) - 4)
        msg = unpack_message(frame)
        self.assertEqual(msg['source_id'], 'sender-0')
        self.assertEqual(msg['destination_id'], 'receiver-0')
        self.assertEqual(msg['namespace'], 'urn:x-cast:com.google.cast.receiver')
        self.assertEqual(json.loads(msg['payload_utf8']), {'type': 'GET_STATUS', 'requestId': 7})

    def test_payload_without_length_prefix_is_accepted(self):
        frame = pack_message('a', 'b', 'urn:x-cast:com.google.cast.media', '{"type":"STOP"}')
        self.assertEqual(unpack_message(frame[4:])['payload_utf8'], '{"type":"STOP"}')

    def test_malformed_frames_fail_closed(self):
        bad = (b'', b'\x00\x00\x00\x05\x00\x01\x02\x03\x04', b'\x12\x05', b'\x0b',
               b'\xff' * 70000)
        for frame in bad:
            with self.subTest(frame=frame[:8]):
                with self.assertRaises(CastError):
                    unpack_message(frame)

    def test_pack_refuses_empty_namespace_and_oversized_payload(self):
        for args in (('', 'b', 'urn:x', '{}'), ('a', 'b', '', '{}'), ('a', 'b', 'urn:x', 'x' * 70000)):
            with self.subTest(args=args[:3]):
                with self.assertRaises(CastError):
                    pack_message(*args)

    def test_non_local_host_is_refused_before_connecting(self):
        with self.assertRaises(CastBlocked):
            CastTransport('8.8.8.8')
        with self.assertRaises(CastBlocked):
            CastTransport('192.168.1.10', port=0)


class CastTests(unittest.TestCase):
    def make(self, **kwargs):
        self.emu = CastEmulator(**kwargs)
        return Cast(self.emu, settle_s=0.5, poll_interval=0.01)

    def test_facts_come_from_one_read(self):
        cast = self.make()
        facts = {f['name']: f for f in cast.facts()}
        self.assertEqual(facts['volume']['value'], 40)
        self.assertEqual(facts['volume']['unit'], '%')
        self.assertEqual(facts['muted']['value'], 'off')
        self.assertEqual(facts['player_state']['value'], 'PLAYING')
        self.assertEqual(facts['title']['value'], 'Song one')
        self.assertEqual(facts['position_s']['unit'], 's')
        self.assertEqual(self.emu.history, [])       # a read never writes

    def test_volume_is_verified_and_undo_is_exact(self):
        cast = self.make()
        r = cast.set_reversible('volume', 55)
        self.assertEqual((r['setting'], r['before'], r['after'], r['verified'], r['reversible']),
                         ('volume', 40, 55, True, True))
        self.assertEqual(self.emu.state['volume'], 55)
        u = cast.undo('volume')
        self.assertEqual((u['setting'], u['restored'], u['exact']), ('volume', 40, True))
        self.assertEqual(self.emu.state['volume'], 40)
        self.assertEqual(self.emu.history, [('write', 'volume', 55), ('write', 'volume', 40)])

    def test_undo_without_name_restores_the_most_recent_setting(self):
        cast = self.make()
        cast.set_reversible('mute', 'on')
        cast.set_reversible('volume', 25)
        u = cast.undo()
        self.assertEqual((u['setting'], u['restored']), ('volume', 40))
        self.assertEqual(cast.undo()['setting'], 'mute')
        self.assertEqual(self.emu.state['muted'], 'off')

    def test_dropped_write_is_not_reported_as_verified_and_cannot_be_undone(self):
        cast = self.make()
        self.emu.drop_writes = True
        r = cast.set_reversible('volume', 80)
        self.assertFalse(r['verified'])
        self.assertEqual(r['after'], 40)
        with self.assertRaises(CastBlocked):
            cast.undo('volume')

    def test_pending_undo_blocks_a_second_change(self):
        cast = self.make()
        cast.set_reversible('volume', 60)
        with self.assertRaises(CastBlocked):
            cast.set_reversible('volume', 70)
        self.assertEqual(self.emu.state['volume'], 60)

    def test_slow_read_back_still_verifies(self):
        cast = self.make()
        self.emu.defer_reads = 2
        self.assertTrue(cast.set_reversible('volume', 65)['verified'])
        self.assertEqual(self.emu.state['volume'], 65)

    def test_mute_round_trip(self):
        cast = self.make()
        self.assertTrue(cast.set_reversible('mute', 'on')['verified'])
        self.assertEqual(self.emu.state['muted'], 'on')
        self.assertTrue(cast.undo('mute')['exact'])
        self.assertEqual(self.emu.state['muted'], 'off')

    def test_commands_are_executed_but_never_verified(self):
        cast = self.make()
        self.emu.state['player_state'] = 'PAUSED'
        r = cast.command('play')
        self.assertEqual((r['command'], r['verified'], r['reversible']), ('play', None, False))
        self.assertEqual(self.emu.state['player_state'], 'PLAYING')
        cast.command('next')
        self.assertEqual(self.emu.state['title'], 'Song two')

    def test_load_opens_a_url_and_reads_back_its_title(self):
        cast = self.make(playlist=())
        r = cast.command('load', 'https://cdn.example.net/clips/breaking-news.mp4')
        self.assertEqual((r['command'], r['verified'], r['reversible']), ('load', None, False))
        facts = {f['name']: f['value'] for f in cast.facts()}
        self.assertEqual((facts['title'], facts['player_state']), ('breaking-news', 'PLAYING'))
        self.assertIn(('command', 'load', 'https://cdn.example.net/clips/breaking-news.mp4'), self.emu.history)

    def test_load_refuses_bad_urls(self):
        cast = self.make()
        for bad in ('file:///etc/passwd', 'ftp://x/y.mp3', '', None):
            with self.subTest(url=bad), self.assertRaises(CastBlocked):
                cast.command('load', bad)

    def test_nothing_playing_refuses_media_commands(self):
        cast = self.make(playlist=())
        with self.assertRaises(CastError):
            cast.command('play')

    def test_unknown_settings_and_commands_are_refused(self):
        cast = self.make()
        for name, value in (('power', 'on'), ('volume', 101), ('volume', True), ('mute', 'maybe')):
            with self.subTest(name=name, value=value):
                with self.assertRaises(CastBlocked):
                    cast.set_reversible(name, value)
        with self.assertRaises(CastBlocked):
            cast.command('reboot')
        with self.assertRaises(CastBlocked):
            cast.command('play', 1)

    def test_emulator_returns_a_copy(self):
        emu = CastEmulator()
        emu.read()['volume'] = 99
        self.assertEqual(emu.state['volume'], 40)


class CastHostGuardTests(unittest.TestCase):
    def test_empty_host_is_refused_at_construction(self):
        with self.assertRaises(CastBlocked):
            CastTransport('')

    def test_lan_host_constructs_without_connecting(self):
        transport = CastTransport('192.168.1.20', port=8009)   # __init__ never dials
        transport.close()


if __name__ == '__main__':
    unittest.main()
