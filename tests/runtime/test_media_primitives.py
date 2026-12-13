"""Cast and DLNA primitives (SIMULATED_VERIFIED: emulators stand in for the devices, no physical claim).

The emulator drives the real adapter code (read-back, pending Undo, momentary commands); the executor
drives the real consent gate. Nothing here talks to a network.
"""
import json
import tempfile
import threading
import unittest
from types import SimpleNamespace

from src.adapters.cast import Cast
from src.adapters.cast_emulator import CastEmulator
from src.adapters.dlna import Dlna
from src.adapters.dlna_emulator import DlnaEmulator
from src.fabric.contracts import Capability, Identifier, Link
from src.fabric.registry import Registry
from src.fabric.session import SessionJournal
from src.runtime.primitives import Executor


def _ctx(tmp, adapter, backing='cast', category='media', with_endpoint=True):
    reg = Registry()
    key = reg.upsert([Identifier('cast_id' if backing == 'cast' else 'upnp_udn', 'media-1', True)],
                     category=category, label='TV du salon')
    if with_endpoint:
        if backing == 'cast':
            reg.devices[key]['cast'] = {'host': '192.168.1.20', 'port': 8009}
        else:
            reg.devices[key]['dlna'] = {'location': 'http://192.168.1.21:8200/desc.xml',
                                        'av_control': 'http://192.168.1.21:8200/av', 'rc_control': 'http://192.168.1.21:8200/rc'}
    reg.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'),
                  'GOOGLE_CAST' if backing == 'cast' else 'DLNA'))
    reg.capability(key, Capability('media_control', 'write', 'IMPLEMENTED_UNVERIFIED',
                                   'GOOGLE_CAST' if backing == 'cast' else 'DLNA', 'unit test'))
    ctx = SimpleNamespace(fabric_registry=reg, fabric_salt=b's', session_journal=SessionJournal(tmp + '/s.json'),
                          fabric_lock=threading.Lock(),
                          fabric_adapters=lambda providers=None: {backing: adapter},
                          fabric_snapshot=reg.snapshot())
    return ctx, key


class CastPrimitives(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.emulator = CastEmulator()
        self.ctx, self.key = _ctx(self.tmp, Cast(self.emulator, settle_s=0))
        self.ex = Executor(self.ctx)

    def run_(self, pid, params=None, consent=True, key=None):
        return self.ex.execute(pid, key or self.key, params or {}, consent)

    def test_volume_set_is_verified_and_undo_is_exact(self):
        r = self.run_('media_set', {'setting': 'volume', 'value': 55})
        self.assertEqual((r['state'], r['before'], r['after'], r['verified']), ('VERIFIED', 40, 55, True))
        u = self.run_('media_undo', {})
        self.assertEqual((u['state'], u['after'], u['verified']), ('REVERTED', 40, True))
        self.assertEqual(self.emulator.state['volume'], 40)

    def test_mute_set_and_undo(self):
        r = self.run_('media_set', {'setting': 'mute', 'value': 1})
        self.assertEqual((r['state'], r['before'], r['after']), ('VERIFIED', 'off', 'on'))
        self.assertEqual(self.run_('media_undo', {'setting': 'mute'})['after'], 'off')

    def test_consent_is_required(self):
        r = self.run_('media_set', {'setting': 'volume', 'value': 20}, consent=False)
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('CONSENT_REQUIRED', ' '.join(r['errors']))

    def test_command_is_executed_not_verified(self):
        r = self.run_('media_command', {'action': 'play'})
        self.assertEqual(r['state'], 'EXECUTED_UNVERIFIED')
        self.assertIsNone(r['after'])
        self.assertEqual(self.emulator.history[-1], ('command', 'play', None))

    def test_dropped_write_is_a_readback_mismatch(self):
        self.emulator.drop_writes = True
        r = self.run_('media_set', {'setting': 'volume', 'value': 55})
        self.assertEqual((r['state'], r['verified'], r['before'], r['after']), ('FAILED', False, 40, 40))
        self.assertFalse(self.ex._media(self.key)._before)

    def test_second_change_while_undo_pending_is_refused(self):
        self.run_('media_set', {'setting': 'volume', 'value': 55})
        r = self.run_('media_set', {'setting': 'volume', 'value': 60})
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('pending Undo', ' '.join(r['errors']))

    def test_undo_without_pending_change_is_refused(self):
        r = self.run_('media_undo', {})
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('NOTHING_TO_UNDO', ' '.join(r['errors']))

    def test_device_without_media_endpoint_is_not_linked(self):
        unused = Registry()
        key = unused.upsert([Identifier('cast_id', 'other', True)], category='media', label='Other TV')
        self.ctx.fabric_registry = unused
        r = self.run_('media_set', {'setting': 'volume', 'value': 10}, key=key)
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('NOT_LINKED', ' '.join(r['errors']))

    def test_read_facts_uses_the_cast_adapter(self):
        r = self.run_('read_facts', {})
        self.assertEqual(r['state'], 'VERIFIED')
        self.assertIn('Google Cast', json.dumps(r['result']))
        self.assertNotIn('192.168.1.20', json.dumps(r['result']))


class DlnaPrimitives(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.emulator = DlnaEmulator()
        self.ctx, self.key = _ctx(self.tmp, Dlna(self.emulator, settle_s=0), backing='dlna')
        self.ex = Executor(self.ctx)

    def test_volume_set_is_verified_and_undo_is_exact(self):
        r = self.ex.execute('media_set', self.key, {'setting': 'volume', 'value': 70}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after']), ('VERIFIED', 30, 70))
        u = self.ex.execute('media_undo', self.key, {}, consent=True)
        self.assertEqual((u['state'], u['after']), ('REVERTED', 30))

    def test_transport_command_reaches_the_renderer(self):
        r = self.ex.execute('media_command', self.key, {'action': 'pause'}, consent=True)
        self.assertEqual(r['state'], 'EXECUTED_UNVERIFIED')
        self.assertEqual(self.emulator.history[-1], ('command', 'pause', None))

    def test_volume_is_refused_without_rendering_control(self):
        self.emulator.no_renderer = True
        r = self.ex.execute('media_set', self.key, {'setting': 'volume', 'value': 20}, consent=True)
        self.assertEqual(r['state'], 'BLOCKED')
        self.assertIn('volume', ' '.join(r['errors']))


class CapabilitySurface(unittest.TestCase):
    def test_media_control_is_readable_controllable_and_reversible(self):
        from src.runtime import capabilities
        tmp = tempfile.mkdtemp()
        ctx, key = _ctx(tmp, Cast(CastEmulator(), settle_s=0))
        desc = next(d for d in capabilities.describe(ctx.fabric_snapshot) if d.name == 'media_control')
        self.assertEqual((desc.readable, desc.controllable, desc.reversible), (True, True, True))
        self.assertIn('media_set', desc.operations)
        self.assertIn('media_undo', desc.operations)
        self.assertEqual(desc.reversibility, 'EXACT')


class BrokenTransport:
    """No permission refusal: a transport error may have reached the device."""

    def set_reversible(self, name, value):
        raise OSError('connection reset during write')

    def undo(self, name=None):
        raise OSError('connection reset during restore')


class InexactUndo:
    def undo(self, name=None):
        return {'setting': 'volume', 'restored': 90, 'exact': False}


class TransportFailures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def test_a_write_transport_error_is_failed_not_blocked(self):
        ctx, key = _ctx(self.tmp, BrokenTransport())
        r = Executor(ctx).execute('media_set', key, {'setting': 'volume', 'value': 30}, consent=True)
        self.assertEqual(r['state'], 'FAILED')
        self.assertIn('OSError', ' '.join(r['errors']))

    def test_an_undo_transport_error_is_failed_not_nothing_to_undo(self):
        ctx, key = _ctx(self.tmp, BrokenTransport())
        r = Executor(ctx).execute('media_undo', key, {}, consent=True)
        self.assertEqual(r['state'], 'FAILED')
        self.assertNotIn('NOTHING_TO_UNDO', ' '.join(r['errors']))

    def test_an_inexact_restore_is_failed_with_the_reason(self):
        ctx, key = _ctx(self.tmp, InexactUndo())
        r = Executor(ctx).execute('media_undo', key, {}, consent=True)
        self.assertEqual((r['state'], r['verified'], r['after']), ('FAILED', False, 90))
        self.assertIn('RESTORE_NOT_EXACT', r['result']['error'])


class RunnersIsolation(unittest.TestCase):
    """Replacing a runner on one Executor must never leak into other instances or the class."""

    def test_instance_runners_are_a_copy_of_the_class_table(self):
        tmp = tempfile.mkdtemp()
        ctx, key = _ctx(tmp, Cast(CastEmulator(), settle_s=0))
        ex = Executor(ctx)
        self.assertIsNot(ex.RUNNERS, Executor.RUNNERS)
        self.assertEqual(set(ex.RUNNERS), set(Executor.RUNNERS))

    def test_mutating_one_executors_runners_leaves_others_intact(self):
        tmp = tempfile.mkdtemp()
        ctx, key = _ctx(tmp, Cast(CastEmulator(), settle_s=0))
        ex = Executor(ctx)
        original = Executor.RUNNERS['media_set']
        ex.RUNNERS['media_set'] = lambda self_, k, p: ('VERIFIED', None, None, True, {})
        self.assertIs(Executor.RUNNERS['media_set'], original)
        fresh = Executor(ctx)
        self.assertIs(fresh.RUNNERS['media_set'], original)
        r = fresh.execute('media_set', key, {'setting': 'volume', 'value': 55}, consent=True)
        self.assertEqual((r['state'], r['before'], r['after']), ('VERIFIED', 40, 55))


if __name__ == '__main__':
    unittest.main()
