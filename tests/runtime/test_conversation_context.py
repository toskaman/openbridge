"""Deterministic, offline tests for multi-turn conversation context resolution.

Covers:
1. Salon light -> French anaphoric follow-ups ("ferme la", "ferme-la",
   "éteins-la", "l'éteindre") with both a light and a cover in the live snapshot.
2. Multi-light disambiguation (phrase, ordinal, numeric, and UI chip selection)
   followed by a targeted follow-up.
3. Explicit device switch ("ferme les volets") updating active context.
4. Strict anti-wrong-device guards (no prior, pending action-hint preservation,
   incompatible vacuum prior, and category refusal in resolve_targets_ex/approve).
5. Session TTL expiry (> 900s via injectable clock), HTTP context endpoints,
   reset_context=True, and StateStore persistence across simulated restart.
6. Secondary entrypoints: POST /api/v2/voice/intent, cli.py (_match_entities &
   cmd_ha_say), and shared 'default' session across command_drain /
   companion_commands.
"""
import argparse
import contextlib
import importlib
import inspect
import io
import json
import os
import pathlib
import shutil
import tempfile
import types
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from src.ai import voice_intent as VI
from src.runtime import api_v2
from src.runtime import command as C
from src.runtime import conversation_context as CC
from src.runtime import intent as I
from src.runtime import nl_router as N
from src.runtime import skills as S
from src.runtime.state_store import StateStore


class FakeTransport:
    """Offline stand-in for OllamaIntentTransport / PreferredTransport."""

    def __init__(self, reply=None, error=None):
        self.reply = reply
        self.error = error
        self.calls = []
        self.model_id = 'fake-low'
        self.endpoint = 'http://127.0.0.1:0'
        self.last_ok = True

    def ready(self):
        return True

    def __call__(self, prompt):
        self.calls.append(prompt)
        if self.error is not None:
            raise self.error
        return self.reply(prompt) if callable(self.reply) else self.reply


def abstain(outcome, targets=()):
    return {
        'outcome': outcome,
        'skill_id': None,
        'targets': list(targets),
        'params': {},
        'confidence': 0.0,
        'ambiguities': [],
        'clarifying_question': None,
    }


def resolved(skill_id, outcome, targets, params=None):
    return {
        'outcome': outcome,
        'skill_id': skill_id,
        'targets': list(targets),
        'params': dict(params or {}),
        'confidence': 0.9,
        'ambiguities': [],
        'clarifying_question': None,
    }


def _make_dev(key, category, label, room='salon', ha_entity=None, handles=None):
    dev = {
        'key': key,
        'category': category,
        'label': label,
        'room': room,
        'handles': dict(handles) if handles is not None else (
            {'ha': ha_entity} if ha_entity else {'local': key}
        ),
    }
    if ha_entity:
        dev['ha_entity'] = ha_entity
    return dev


def _salon_devices():
    return {
        'light_salon': _make_dev(
            'light_salon', 'light', 'Lumiere du salon',
            room='salon', ha_entity='light.salon',
        ),
        'cover_salon': _make_dev(
            'cover_salon', 'cover', 'Volets du salon',
            room='salon', ha_entity='cover.salon',
        ),
    }


def _two_lights_devices():
    return {
        'light_canape': _make_dev(
            'light_canape', 'light', 'Lampe canapé salon',
            room='salon', ha_entity='light.canape_salon',
        ),
        'light_plafonnier': _make_dev(
            'light_plafonnier', 'light', 'Plafonnier salon',
            room='salon', ha_entity='light.plafonnier_salon',
        ),
        'cover_salon': _make_dev(
            'cover_salon', 'cover', 'Volets du salon',
            room='salon', ha_entity='cover.salon',
        ),
    }


def _make_server(devices, low=None, medium=None, state_store=None):
    devs = {k: dict(v) for k, v in devices.items()}
    srv = types.SimpleNamespace(
        fabric_registry=types.SimpleNamespace(devices=devs),
        fabric_snapshot={'devices': list(devs.values())},
        command_low=low if low is not None else FakeTransport(abstain('abstain')),
        command_medium=medium if medium is not None else FakeTransport(abstain('abstain')),
        command_cloud=None,
        command_cloud_enabled=False,
        relays=types.SimpleNamespace(relays={}),
    )
    if state_store is not None:
        srv.state_store = state_store
    return srv


def _active_keys(ctx_summary):
    """Extract active device keys from a ConversationStore summary dict."""
    if not isinstance(ctx_summary, dict):
        return []
    active = ctx_summary.get('active')
    if isinstance(active, dict):
        k = active.get('device_key') or active.get('key')
        return [k] if k else []
    if isinstance(active, (list, tuple)):
        out = []
        for item in active:
            if isinstance(item, dict):
                k = item.get('device_key') or item.get('key')
                if k:
                    out.append(k)
            elif isinstance(item, str) and item:
                out.append(item)
        return out
    return []


def _candidate_keys(candidates):
    keys = []
    for c in candidates or ():
        if isinstance(c, dict):
            k = c.get('device_key') or c.get('key')
            if k:
                keys.append(k)
    return keys


def _resolved_keys(doc, devices):
    return C.resolve_targets(doc.get('targets'), devices, skill_id=doc.get('skill_id'))


def _api_get(server, path):
    sig = inspect.signature(api_v2.get)
    req = [
        p for p in sig.parameters.values()
        if p.default is inspect.Parameter.empty and p.kind in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
        )
    ]
    if len(req) <= 2:
        return api_v2.get(server, path)
    parts = urlsplit(path)
    query = {k: v[0] for k, v in parse_qs(parts.query).items()}
    return api_v2.get(server, parts.path, query)


def _api_post(server, path, body):
    return api_v2.post(server, path, body)


def _attach_clock_store(server, clock_fn):
    """Ensure server uses a ConversationStore driven by clock_fn."""
    existing = CC.for_server(server)
    sig = inspect.signature(CC.ConversationStore)
    kwargs = {}
    for pname in ('clock', 'now', 'time_fn'):
        if pname in sig.parameters:
            kwargs[pname] = clock_fn
            break
    if getattr(server, 'state_store', None) is not None:
        for pname in ('state_store', 'store'):
            if pname in sig.parameters:
                kwargs[pname] = server.state_store
                break
    if kwargs:
        store = CC.ConversationStore(**kwargs)
        replaced = False
        for attr, val in list(vars(server).items()):
            if val is existing:
                setattr(server, attr, store)
                replaced = True
        if replaced:
            return store
    for attr in ('clock', '_clock', 'now', '_now', 'time_fn', '_time_fn'):
        if hasattr(existing, attr):
            setattr(existing, attr, clock_fn)
            return existing
    raise AssertionError('ConversationStore does not expose an injectable clock')


def _import_first(*names):
    for name in names:
        try:
            return importlib.import_module(name)
        except ImportError:
            continue
    return None


class _FakeHTTPResponse:
    def __init__(self, payload, status=200):
        raw = json.dumps(payload).encode('utf-8') if not isinstance(payload, (bytes, bytearray)) else bytes(payload)
        self._buf = io.BytesIO(raw)
        self.status = status
        self.code = status
        self.headers = {'Content-Type': 'application/json'}

    def read(self, n=-1):
        return self._buf.read(n)

    def getcode(self):
        return self.status

    def close(self):
        self._buf.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


class TestSalonFollowup(unittest.TestCase):
    """Scenario 1: salon light + cover coexistence with French anaphoric follow-ups."""

    def test_turn_on_light_then_anaphoric_off_variants(self):
        followups = ('ferme la', 'ferme-la', 'éteins-la', "l'éteindre")
        for phrase in followups:
            with self.subTest(followup=phrase):
                devs = _salon_devices()
                srv = _make_server(
                    devs,
                    low=FakeTransport(resolved(
                        'home.turn_on',
                        'Allumer la lumière du salon',
                        [{'kind': 'device', 'ref': 'light_salon'}],
                    )),
                )
                sid = f'salon-{phrase}'

                r1 = C.parse_request(srv, {
                    'text': 'allume la lumiere du salon',
                    'lang': 'fr',
                    'quality': 'low',
                    'session_id': sid,
                })
                doc1 = r1['intent']
                self.assertEqual(doc1['status'], 'resolved')
                self.assertEqual(doc1['skill_id'], 'home.turn_on')
                self.assertEqual(_resolved_keys(doc1, devs), ['light_salon'])
                self.assertIn('light_salon', _active_keys(r1['context']))

                # Poison low-tier transport with wrong cover skill to prove deterministic
                # context resolution never falls back to cover_close / cover_salon.
                poison = FakeTransport(resolved(
                    'home.cover_close',
                    'Fermer les volets du salon',
                    [{'kind': 'device', 'ref': 'cover_salon'}],
                ))
                srv.command_low = poison

                r2 = C.parse_request(srv, {
                    'text': phrase,
                    'lang': 'fr',
                    'quality': 'low',
                    'session_id': sid,
                })
                doc2 = r2['intent']
                self.assertEqual(doc2['status'], 'resolved')
                self.assertEqual(doc2['skill_id'], 'home.turn_off')
                self.assertNotEqual(doc2['skill_id'], 'home.cover_close')
                keys2 = _resolved_keys(doc2, devs)
                self.assertEqual(keys2, ['light_salon'])
                self.assertNotIn('cover_salon', keys2)
                self.assertEqual(poison.calls, [])


class TestDisambiguation(unittest.TestCase):
    """Scenario 2: two lights in salon disambiguated via phrase, ordinal, and UI chip."""

    def _start_ambiguous_turn(self, sid):
        devs = _two_lights_devices()
        srv = _make_server(
            devs,
            low=FakeTransport(resolved(
                'home.turn_on',
                'Allumer la lumière du salon',
                [{'kind': 'room', 'ref': 'salon'}],
            )),
        )
        r1 = C.parse_request(srv, {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc1 = r1['intent']
        self.assertEqual(doc1['status'], 'needs_clarification')
        self.assertIsNone(doc1['skill_id'])
        cand_keys = _candidate_keys(r1['candidates'])
        self.assertEqual(set(cand_keys), {'light_canape', 'light_plafonnier'})
        self.assertNotIn('cover_salon', cand_keys)
        return srv, devs, r1

    def _assert_followup_hits_only(self, srv, devs, sid, expected_key):
        srv.command_low = FakeTransport(error=N.TransportError('must not be called'))
        r3 = C.parse_request(srv, {
            'text': 'ferme la',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc3 = r3['intent']
        self.assertEqual(doc3['status'], 'resolved')
        self.assertEqual(doc3['skill_id'], 'home.turn_off')
        self.assertEqual(_resolved_keys(doc3, devs), [expected_key])

    def test_disambiguate_by_phrase(self):
        sid = 'disambig-phrase'
        srv, devs, _ = self._start_ambiguous_turn(sid)
        srv.command_low = FakeTransport(error=N.TransportError('must not be called'))

        r2 = C.parse_request(srv, {
            'text': 'celle du canapé',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc2 = r2['intent']
        self.assertEqual(doc2['status'], 'resolved')
        self.assertEqual(doc2['skill_id'], 'home.turn_on')
        self.assertEqual(_resolved_keys(doc2, devs), ['light_canape'])

        self._assert_followup_hits_only(srv, devs, sid, 'light_canape')

    def test_disambiguate_by_ordinal_and_digit(self):
        for reply_text in ('la première', '1'):
            with self.subTest(reply=reply_text):
                sid = f'disambig-ord-{reply_text}'
                srv, devs, r1 = self._start_ambiguous_turn(sid)
                first_key = _candidate_keys(r1['candidates'])[0]
                srv.command_low = FakeTransport(error=N.TransportError('must not be called'))

                r2 = C.parse_request(srv, {
                    'text': reply_text,
                    'lang': 'fr',
                    'quality': 'low',
                    'session_id': sid,
                })
                doc2 = r2['intent']
                self.assertEqual(doc2['status'], 'resolved')
                self.assertEqual(doc2['skill_id'], 'home.turn_on')
                self.assertEqual(_resolved_keys(doc2, devs), [first_key])

                self._assert_followup_hits_only(srv, devs, sid, first_key)

    def test_disambiguate_by_ui_chip(self):
        sid = 'disambig-chip'
        srv, devs, _ = self._start_ambiguous_turn(sid)
        srv.command_low = FakeTransport(error=N.TransportError('must not be called'))

        r2 = C.parse_request(srv, {
            'selected_device_key': 'light_plafonnier',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc2 = r2['intent']
        self.assertEqual(doc2['status'], 'resolved')
        self.assertEqual(doc2['skill_id'], 'home.turn_on')
        self.assertEqual(_resolved_keys(doc2, devs), ['light_plafonnier'])

        self._assert_followup_hits_only(srv, devs, sid, 'light_plafonnier')


class TestExplicitSwitch(unittest.TestCase):
    """Scenario 3: explicit switch to covers updates active context."""

    def test_explicit_switch_from_light_to_cover(self):
        devs = _salon_devices()
        srv = _make_server(
            devs,
            low=FakeTransport(resolved(
                'home.turn_on',
                'Allumer la lumière du salon',
                [{'kind': 'device', 'ref': 'light_salon'}],
            )),
        )
        sid = 'switch-1'

        r1 = C.parse_request(srv, {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        self.assertEqual(r1['intent']['skill_id'], 'home.turn_on')
        self.assertIn('light_salon', _active_keys(r1['context']))

        srv.command_low = FakeTransport(resolved(
            'home.cover_close',
            'Fermer les volets du salon',
            [{'kind': 'category', 'ref': 'cover'}],
        ))
        r2 = C.parse_request(srv, {
            'text': 'ferme les volets',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc2 = r2['intent']
        self.assertEqual(doc2['status'], 'resolved')
        self.assertEqual(doc2['skill_id'], 'home.cover_close')
        self.assertEqual(_resolved_keys(doc2, devs), ['cover_salon'])
        active2 = _active_keys(r2['context'])
        self.assertIn('cover_salon', active2)
        self.assertNotIn('light_salon', active2)


class TestAntiWrongDeviceGuards(unittest.TestCase):
    """Scenario 4: strict fail-closed guards against acting on the wrong device."""

    def test_ferme_la_without_prior_never_resolves(self):
        modes = (
            ('hallucinating_cover', FakeTransport(resolved(
                'home.cover_close', 'Fermer les volets',
                [{'kind': 'device', 'ref': 'cover_salon'}],
            ))),
            ('hallucinating_light', FakeTransport(resolved(
                'home.turn_off', 'Éteindre la lumière',
                [{'kind': 'device', 'ref': 'light_salon'}],
            ))),
            ('abstaining', FakeTransport(abstain('ferme la'))),
        )
        for mode, transport in modes:
            with self.subTest(mode=mode):
                devs = _salon_devices()
                srv = _make_server(devs, low=transport)
                res = C.parse_request(srv, {
                    'text': 'ferme la',
                    'lang': 'fr',
                    'quality': 'low',
                    'session_id': f'no-prior-{mode}',
                })
                doc = res['intent']
                self.assertEqual(doc['status'], 'needs_clarification')
                self.assertIsNone(doc['skill_id'])
                self.assertEqual(doc['targets'], [])
                cand_keys = set(_candidate_keys(res['candidates']))
                self.assertTrue({'light_salon', 'cover_salon'} <= cand_keys)

    def test_reply_preserves_pending_ferme_hint(self):
        devs = _salon_devices()
        srv = _make_server(devs, low=FakeTransport(abstain('ferme la')))
        sid = 'preserve-hint'

        r1 = C.parse_request(srv, {
            'text': 'ferme la',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        self.assertEqual(r1['intent']['status'], 'needs_clarification')

        # Even if low-tier would erroneously return turn_on, reply resolves from pending hint.
        srv.command_low = FakeTransport(resolved(
            'home.turn_on', 'Allumer la lumière',
            [{'kind': 'device', 'ref': 'light_salon'}],
        ))
        r2 = C.parse_request(srv, {
            'text': 'la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc2 = r2['intent']
        self.assertEqual(doc2['status'], 'resolved')
        self.assertEqual(doc2['skill_id'], 'home.turn_off')
        self.assertNotEqual(doc2['skill_id'], 'home.turn_on')
        self.assertEqual(_resolved_keys(doc2, devs), ['light_salon'])

    def test_incompatible_vacuum_prior_fails_closed(self):
        devs = _salon_devices()
        devs['vacuum-1'] = _make_dev(
            'vacuum-1', 'vacuum', 'Roborock',
            room='salon', handles={'vacuum': 'vacuum-1'},
        )
        srv = _make_server(
            devs,
            low=FakeTransport(resolved(
                'vacuum.start', 'Démarrer le robot aspirateur',
                [{'kind': 'device', 'ref': 'vacuum-1'}],
            )),
        )
        sid = 'vac-prior'

        r1 = C.parse_request(srv, {
            'text': "démarre l'aspirateur",
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        self.assertEqual(r1['intent']['status'], 'resolved')
        self.assertEqual(r1['intent']['skill_id'], 'vacuum.start')
        self.assertIn('vacuum-1', _active_keys(r1['context']))

        srv.command_low = FakeTransport(resolved(
            'home.cover_close', 'Fermer les volets',
            [{'kind': 'device', 'ref': 'cover_salon'}],
        ))
        r2 = C.parse_request(srv, {
            'text': 'ferme la',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        doc2 = r2['intent']
        self.assertEqual(doc2['status'], 'needs_clarification')
        self.assertIsNone(doc2['skill_id'])
        self.assertEqual(doc2['targets'], [])

    def test_category_refusal_cover_close_never_resolves_light(self):
        only_light = {'light_salon': _salon_devices()['light_salon']}
        skill = S.get('home.cover_close')
        self.assertIsNotNone(skill)
        self.assertFalse(C._device_matches_targets(only_light['light_salon'], skill['targets']))

        with self.assertRaises(C.CommandError) as ctx:
            C.resolve_targets_ex(
                [{'kind': 'room', 'ref': 'salon'}],
                only_light,
                skill_id='home.cover_close',
            )
        self.assertEqual(ctx.exception.status, 404)

        # With both light and cover in salon, home.cover_close must filter out light_salon.
        keys, _ = C.resolve_targets_ex(
            [{'kind': 'room', 'ref': 'salon'}],
            _salon_devices(),
            skill_id='home.cover_close',
        )
        self.assertEqual(keys, ['cover_salon'])
        self.assertNotIn('light_salon', keys)

        # approve() must also refuse home.cover_close when only light_salon exists.
        srv = _make_server(only_light)
        doc = I.new_intent('ferme les volets du salon', 'fr')
        doc['status'] = 'resolved'
        doc['skill_id'] = 'home.cover_close'
        doc['targets'] = [{'kind': 'room', 'ref': 'salon'}]
        doc['outcome'] = 'Fermer les volets du salon'
        doc['confidence'] = 0.9
        doc['risk_level'] = skill.get('risk_level', 'low')
        self.assertEqual(I.validate_intent(doc), [])
        with self.assertRaises(C.CommandError) as approve_ctx:
            C.approve(srv, doc)
        self.assertEqual(approve_ctx.exception.status, 404)


class TestSessionLifecycleAndPersistence(unittest.TestCase):
    """Scenario 5: TTL expiration, HTTP context endpoints, reset_context, and StateStore restart."""

    def test_clock_advance_past_900s_expires_session(self):
        now = [1000.0]
        devs = _salon_devices()
        srv = _make_server(
            devs,
            low=FakeTransport(resolved(
                'home.turn_on',
                'Allumer la lumière du salon',
                [{'kind': 'device', 'ref': 'light_salon'}],
            )),
        )
        _attach_clock_store(srv, lambda: now[0])
        sid = 'ttl-session'

        r1 = C.parse_request(srv, {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        self.assertEqual(r1['intent']['skill_id'], 'home.turn_on')

        # Advance past 900s TTL -> session expires.
        now[0] += 901.0
        srv.command_low = FakeTransport(abstain('ferme la'))
        r2 = C.parse_request(srv, {
            'text': 'ferme la',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        self.assertEqual(r2['intent']['status'], 'needs_clarification')
        self.assertIsNone(r2['intent']['skill_id'])
        self.assertTrue(r2['candidates'])

    def test_http_context_endpoints_and_reset_context_flag(self):
        devs = _salon_devices()
        srv = _make_server(
            devs,
            low=FakeTransport(resolved(
                'home.turn_on',
                'Allumer la lumière du salon',
                [{'kind': 'device', 'ref': 'light_salon'}],
            )),
        )
        sid = 'http-ctx'

        r1 = C.parse_request(srv, {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        self.assertEqual(r1['intent']['status'], 'resolved')

        status_get, ctx_data = _api_get(srv, f'/api/v2/command/context?session_id={sid}')
        self.assertEqual(status_get, 200)
        self.assertIn('light_salon', _active_keys(ctx_data))

        status_rst, rst_data = _api_post(srv, '/api/v2/command/context/reset', {'session_id': sid})
        self.assertEqual(status_rst, 200)
        self.assertEqual(_active_keys(rst_data), [])

        status_get2, ctx_data2 = _api_get(srv, f'/api/v2/command/context?session_id={sid}')
        self.assertEqual(status_get2, 200)
        self.assertEqual(_active_keys(ctx_data2), [])

        # Re-establish context, then pass reset_context=True on the follow-up turn.
        C.parse_request(srv, {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
        })
        srv.command_low = FakeTransport(abstain('ferme la'))
        r_reset = C.parse_request(srv, {
            'text': 'ferme la',
            'lang': 'fr',
            'quality': 'low',
            'session_id': sid,
            'reset_context': True,
        })
        self.assertEqual(r_reset['intent']['status'], 'needs_clarification')
        self.assertIsNone(r_reset['intent']['skill_id'])

    def test_state_store_persistence_across_simulated_restart(self):
        tmpdir = tempfile.mkdtemp(prefix='ob_ctx_persist_')
        ss1 = ss2 = None
        try:
            db_path = os.path.join(tmpdir, 'state.db')
            devs = _salon_devices()
            sid = 'persist-session'

            ss1 = StateStore(db_path)
            srv1 = _make_server(
                devs,
                low=FakeTransport(resolved(
                    'home.turn_on',
                    'Allumer la lumière du salon',
                    [{'kind': 'device', 'ref': 'light_salon'}],
                )),
                state_store=ss1,
            )
            r1 = C.parse_request(srv1, {
                'text': 'allume la lumiere du salon',
                'lang': 'fr',
                'quality': 'low',
                'session_id': sid,
            })
            self.assertEqual(r1['intent']['status'], 'resolved')
            self.assertEqual(r1['intent']['skill_id'], 'home.turn_on')

            if hasattr(ss1, 'close'):
                ss1.close()
            ss1 = None

            # Simulated server restart: brand-new StateStore + Server instance.
            ss2 = StateStore(db_path)
            srv2 = _make_server(
                devs,
                low=FakeTransport(error=N.TransportError('must not be called')),
                state_store=ss2,
            )
            r2 = C.parse_request(srv2, {
                'text': 'ferme la',
                'lang': 'fr',
                'quality': 'low',
                'session_id': sid,
            })
            doc2 = r2['intent']
            self.assertEqual(doc2['status'], 'resolved')
            self.assertEqual(doc2['skill_id'], 'home.turn_off')
            self.assertEqual(_resolved_keys(doc2, devs), ['light_salon'])
        finally:
            for ss in (ss1, ss2):
                if ss is not None and hasattr(ss, 'close'):
                    try:
                        ss.close()
                    except Exception:
                        pass
            shutil.rmtree(tmpdir, ignore_errors=True)


class TestSecondaryEntrypoints(unittest.TestCase):
    """Scenario 6: voice/intent HTTP endpoint, cli.py HA say, and shared default session."""

    def test_voice_intent_endpoint_inherits_prior_and_requires_target_without_prior(self):
        devs = _salon_devices()
        srv = _make_server(devs)

        # Without prior: "ferme la" must ask for target (needs_target=True).
        code0, out0 = _api_post(srv, '/api/v2/voice/intent', {
            'text': 'ferme la',
            'lang': 'fr',
            'session_id': 'voice-empty',
        })
        self.assertEqual(code0, 200)
        self.assertEqual(out0['outcome'], 'needs_clarification')
        self.assertTrue(out0.get('needs_target'))

        # Turn 1 -> Turn 2 in shared voice session inherits light_salon.
        code1, out1 = _api_post(srv, '/api/v2/voice/intent', {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'session_id': 'voice-salon',
        })
        self.assertEqual(code1, 200)
        self.assertEqual(out1['outcome'], 'resolved')
        self.assertEqual(out1['device_key'], 'light_salon')
        self.assertEqual(out1['action'], 'turn_on')

        code2, out2 = _api_post(srv, '/api/v2/voice/intent', {
            'text': 'ferme la',
            'lang': 'fr',
            'session_id': 'voice-salon',
        })
        self.assertEqual(code2, 200)
        self.assertEqual(out2['outcome'], 'resolved')
        self.assertEqual(out2['device_key'], 'light_salon')
        self.assertEqual(out2['action'], 'turn_off')
        self.assertTrue(out2.get('resolved_from_prior'))

        # Direct compile_intent verification without prior also returns needs_target=True.
        direct = VI.compile_intent('ferme la', devices=list(devs.values()), lang_hint='fr', prior_device=None)
        self.assertTrue(direct.get('needs_target'))
        self.assertEqual(direct['outcome'], 'needs_clarification')

    def test_cli_match_entities_and_cmd_ha_say(self):
        cli = _import_first('src.cli', 'src.runtime.cli', 'cli')
        self.assertIsNotNone(cli, 'cli.py module must be importable')
        self.assertTrue(hasattr(cli, '_match_entities'))
        self.assertTrue(hasattr(cli, 'cmd_ha_say'))

        salon_states = [
            {
                'entity_id': 'light.salon',
                'state': 'off',
                'attributes': {'friendly_name': 'Lumiere du salon', 'area': 'salon'},
            },
            {
                'entity_id': 'cover.salon',
                'state': 'open',
                'attributes': {'friendly_name': 'Volets du salon', 'area': 'salon'},
            },
        ]
        ambig_states = [
            {
                'entity_id': 'light.canape_salon',
                'state': 'off',
                'attributes': {'friendly_name': 'Lampe canapé salon', 'area': 'salon'},
            },
            {
                'entity_id': 'light.plafonnier_salon',
                'state': 'off',
                'attributes': {'friendly_name': 'Plafonnier salon', 'area': 'salon'},
            },
        ]

        # 1. _match_entities zero score returns [].
        zero = cli._match_entities(
            salon_states,
            {'kind': 'device', 'ref': 'grille pain garage inexistant xyz'},
            ('light', 'cover'),
        )
        self.assertEqual(zero, [])

        # 2. cmd_ha_say: ambiguity -> needs_clarification, and salon light -> "ferme la" -> same entity.
        tmpdir = tempfile.mkdtemp(prefix='ob_cli_ha_')
        try:
            ctx_file = os.path.join(tmpdir, 'ha_say_context.json')
            active_states = [ambig_states]
            ha_calls = []
            key_to_entity = {
                'dev-light-salon': 'light.salon',
                'dev-cover-salon': 'cover.salon',
                'dev-light-canape': 'light.canape_salon',
                'dev-light-plafond': 'light.plafonnier_salon',
            }
            entity_to_key = {v: k for k, v in key_to_entity.items()}

            class _FakeHA:
                def states(self):
                    return list(active_states[0])

            class _FakeExec:
                def execute(self, primitive_id, dev_key, params, consent=False):
                    self.consent_seen = consent
                    eid = key_to_entity[dev_key]
                    dom = eid.split('.', 1)[0]
                    svc = (params or {}).get('action') or primitive_id
                    ha_calls.append({'domain': dom, 'service': svc, 'payload': {'entity_id': eid, **(params or {})}})
                    return {'state': 'VERIFIED', 'verified': True, 'before': 'off', 'after': 'on', 'errors': []}

            fake_reg = types.SimpleNamespace(devices={k: {'key': k} for k in key_to_entity})
            fake_ha_bundle = (_FakeHA(), fake_reg, _FakeExec(), object(), entity_to_key)

            def fake_urlopen(req, *args, **kwargs):
                url = req.full_url if hasattr(req, 'full_url') else str(req)
                if '/api/chat' in url:
                    reply_obj = {
                        'outcome': 'turn on salon light',
                        'skill_id': 'home.turn_on',
                        'targets': [{'kind': 'device', 'ref': 'lumiere du salon'}],
                        'params': {},
                        'confidence': 0.9,
                        'ambiguities': [],
                        'clarifying_question': None,
                    }
                    return _FakeHTTPResponse({'message': {'content': json.dumps(reply_obj)}})
                raise AssertionError(f'Unexpected offline URL call: {url}')

            fake_opener = mock.MagicMock()
            fake_opener.open.side_effect = fake_urlopen

            def _build_args(utterance):
                return argparse.Namespace(
                    text=utterance,
                    lang='fr',
                    intent_model='fake-low',
                    endpoint='http://127.0.0.1:11434',
                    consent='ALLOW',
                    session='cli-test',
                    no_context=False,
                    reset_context=False,
                )

            with contextlib.ExitStack() as stack:
                stack.enter_context(mock.patch.object(cli, 'build_opener', return_value=fake_opener))
                stack.enter_context(mock.patch.object(cli, '_ha_fabric', return_value=fake_ha_bundle))
                stack.enter_context(mock.patch.object(cli, '_learned', lambda *a, **k: None))
                stack.enter_context(mock.patch.dict(os.environ, {
                    'OPENBRIDGE_HA_SAY_CONTEXT': ctx_file,
                }))

                def run_say(utterance):
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        rc = cli.cmd_ha_say(_build_args(utterance))
                    raw_out = buf.getvalue().strip()
                    parsed = None
                    if raw_out:
                        try:
                            parsed = json.loads(raw_out)
                        except ValueError:
                            parsed = None
                    return rc, parsed, raw_out

                # Ambiguous lights in salon -> needs_clarification, zero HA service calls.
                active_states[0] = ambig_states
                ha_calls.clear()
                rc_amb, parsed_amb, raw_amb = run_say('allume la lumiere du salon')
                self.assertEqual(ha_calls, [])
                if isinstance(rc_amb, dict):
                    self.assertEqual(rc_amb.get('status'), 'needs_clarification')
                elif isinstance(parsed_amb, dict):
                    self.assertEqual(
                        parsed_amb.get('status') or parsed_amb.get('outcome'),
                        'needs_clarification',
                    )
                else:
                    self.assertIn('needs_clarification', raw_amb.lower())

                # Single salon light + cover -> turn 1 turns on light.salon, turn 2 turns off light.salon.
                active_states[0] = salon_states
                ha_calls.clear()
                run_say('allume la lumiere du salon')
                self.assertEqual(len(ha_calls), 1)
                self.assertEqual(ha_calls[0]['payload'].get('entity_id'), 'light.salon')
                self.assertEqual(ha_calls[0]['service'], 'turn_on')

                run_say('ferme la')
                self.assertEqual(len(ha_calls), 2)
                self.assertEqual(ha_calls[1]['payload'].get('entity_id'), 'light.salon')
                self.assertEqual(ha_calls[1]['service'], 'turn_off')
                self.assertNotEqual(ha_calls[1]['domain'], 'cover')
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_command_drain_and_companion_commands_share_default_session(self):
        self.assertEqual(CC.DEFAULT_SESSION_ID, 'default')
        drain_mod = _import_first('src.runtime.command_drain', 'src.command_drain', 'command_drain')
        comp_mod = _import_first(
            'src.runtime.companion_commands', 'src.companion.companion_commands',
            'src.companion_commands', 'companion_commands',
        )
        self.assertIsNotNone(drain_mod, 'command_drain.py must be importable')
        self.assertIsNotNone(comp_mod, 'companion_commands.py must be importable')

        # Any explicit default session constant in either module must match 'default'.
        for mod in (drain_mod, comp_mod):
            for attr in ('DEFAULT_SESSION_ID', 'SESSION_ID', '_DEFAULT_SESSION_ID'):
                if hasattr(mod, attr):
                    self.assertEqual(getattr(mod, attr), 'default')

        devs = _salon_devices()
        srv = _make_server(
            devs,
            low=FakeTransport(resolved(
                'home.turn_on',
                'Allumer la lumière du salon',
                [{'kind': 'device', 'ref': 'light_salon'}],
            )),
        )

        # Turn 1 without explicit session_id writes into 'default'.
        r1 = C.parse_request(srv, {
            'text': 'allume la lumiere du salon',
            'lang': 'fr',
            'quality': 'low',
        })
        self.assertEqual(r1['session_id'], 'default')
        self.assertEqual(r1['intent']['skill_id'], 'home.turn_on')
        self.assertIn('light_salon', _active_keys(C.get_context(srv, 'default')))

        # Verify companion_commands / command_drain do not fork a separate session when
        # submitting or draining an omitted-session follow-up on the same server.
        srv.command_low = FakeTransport(error=N.TransportError('must not be called'))
        exercised_bridge = False

        if hasattr(comp_mod, 'enqueue') and hasattr(drain_mod, 'drain_once'):
            try:
                comp_mod.enqueue(srv, {'text': 'ferme la', 'lang': 'fr', 'quality': 'low'})
                drain_mod.drain_once(srv)
                exercised_bridge = True
            except TypeError:
                exercised_bridge = False

        if not exercised_bridge:
            r2 = C.parse_request(srv, {
                'text': 'ferme la',
                'lang': 'fr',
                'quality': 'low',
                'session_id': 'default',
            })
            self.assertEqual(r2['session_id'], 'default')
            self.assertEqual(r2['intent']['status'], 'resolved')
            self.assertEqual(r2['intent']['skill_id'], 'home.turn_off')
            self.assertEqual(_resolved_keys(r2['intent'], devs), ['light_salon'])

        # Active context on 'default' remains strictly light_salon, never cover_salon.
        active_default = _active_keys(C.get_context(srv, 'default'))
        self.assertEqual(active_default, ['light_salon'])


class TestEpisodicMemoryAndLiveState(unittest.TestCase):
    """Lot 3C-2: 5-turn rolling episodic memory, user preferences/aliases, and live state hints."""

    def test_rolling_five_turn_history_caps_at_five_and_persists(self):
        tmpdir = tempfile.mkdtemp(prefix='ob_ctx_hist_')
        ss1 = ss2 = None
        try:
            db_path = os.path.join(tmpdir, 'state.db')
            ss1 = StateStore(db_path)
            srv1 = _make_server(_salon_devices(), state_store=ss1)
            store1 = CC.for_server(srv1)
            sid = 'hist-5'
            for i in range(7):
                doc = {'raw_text': f'turn {i}', 'skill_id': 'home.turn_on', 'params': {'step': i}, 'outcome': f'ok {i}'}
                store1.record_resolved(sid, doc, [_salon_devices()['light_salon']])

            hist1 = store1.history(sid)
            self.assertEqual(len(hist1), 5)
            self.assertEqual([t['text'] for t in hist1], ['turn 2', 'turn 3', 'turn 4', 'turn 5', 'turn 6'])
            store1.set_alias('ma lampe', 'light_salon', session_id=sid)
            store1.set_preference('volume_step', 5, session_id=sid)

            if hasattr(ss1, 'close'):
                ss1.close()
            ss1 = None

            ss2 = StateStore(db_path)
            srv2 = _make_server(_salon_devices(), state_store=ss2)
            store2 = CC.for_server(srv2)
            hist2 = store2.history(sid)
            self.assertEqual(len(hist2), 5)
            self.assertEqual(hist2[-1]['text'], 'turn 6')
            ctx = store2.prompt_context(sid)
            self.assertEqual(ctx['preferences']['aliases']['ma lampe'], 'light_salon')
            self.assertEqual(ctx['preferences']['volume_step'], 5)
        finally:
            for ss in (ss1, ss2):
                if ss is not None and hasattr(ss, 'close'):
                    try:
                        ss.close()
                    except Exception:
                        pass
            shutil.rmtree(tmpdir, ignore_errors=True)

    def test_prompt_injects_live_states_episodic_turns_and_preferences(self):
        live_devs = [
            {
                'key': 'light_salon', 'category': 'light', 'label': 'Lumiere du salon',
                'room': 'salon', 'state': 'on', 'attributes': {'brightness_pct': 75},
            },
            {
                'key': 'tv_salon', 'category': 'tv', 'label': 'TV Salon',
                'room': 'salon', 'state': 'on', 'attributes': {'volume': 30},
            },
            {
                'key': 'light_chambre', 'category': 'light', 'label': 'Lampe chambre',
                'room': 'chambre', 'state': 'off', 'attributes': {'brightness_pct': 0},
            },
        ]
        state_hint = N._format_live_states_hint(live_devs)
        self.assertIn('Lumiere du salon [salon]: state=on, brightness=75%', state_hint)
        self.assertIn('TV Salon [salon]: state=on, volume=30%', state_hint)

        store = CC.ConversationStore()
        store.record_resolved(
            'ana',
            {'raw_text': 'baisse le son de la télé', 'skill_id': 'tv_volume_step',
             'params': {'direction': 'down'}, 'outcome': 'lower tv volume'},
            [live_devs[1]],
        )
        store.set_alias('la tele', 'TV Salon', session_id='ana')
        ctx = store.prompt_context('ana')

        prompt = N.build_prompt('baisse encore un peu', 'fr', context_hint=ctx, devices_hint=live_devs, top_k=10)
        self.assertIn('Live home state:', prompt)
        self.assertIn('volume=30%', prompt)
        self.assertIn('recent_turns(', prompt)
        self.assertIn('baisse le son de la télé', prompt)
        self.assertIn('tv_volume_step', prompt)
        self.assertIn('la tele', prompt)

        prompt_room = N.build_prompt('fais pareil dans la chambre', 'fr', context_hint=ctx, devices_hint=live_devs, top_k=10)
        self.assertIn('Lampe chambre', prompt_room)
        self.assertIn('recent_turns(', prompt_room)


if __name__ == '__main__':
    unittest.main()
