"""Tests d'inclusion dégradée et retry unique dans ingest_tuya()."""
import unittest
from unittest.mock import patch

from src.adapters.tuya_local import SWITCH_PROFILE, TuyaInvalidKey
from src.fabric.contracts import Capability, Identifier, Link, opaque
from src.fabric.discovery import ingest_tuya
from src.fabric.registry import Registry

SALT = b"\x11" * 32


class _FakeRegistry:
    """Registre minimal enregistrant les appels exacts émis par ingest_tuya()."""

    def __init__(self):
        self.devices = {}
        self.upserts = {}
        self.links = []
        self.capabilities = {}

    def upsert(self, ids, *, category, label, observations, weak):
        key = f"dev-{len(self.devices) + 1}"
        self.devices[key] = {'identifiers': list(ids)}
        self.upserts[key] = {
            'ids': list(ids),
            'category': category,
            'label': label,
            'observations': list(observations),
            'weak': list(weak),
        }
        return key

    def link(self, link):
        self.links.append(link)

    def capability(self, key, cap):
        self.capabilities.setdefault(key, []).append(cap)


class _FakeTuyaDevice:
    def __init__(
        self,
        outcomes,
        *,
        device_id='55745024bcddc2008103',
        ip='192.168.1.42',
        label='Lumière Couloir',
        category='light',
        profile_id=SWITCH_PROFILE,
    ):
        self._outcomes = list(outcomes)
        self.device_id = device_id
        self.ip = ip
        self.label = label
        self.category = category
        self.profile_id = profile_id
        self.facts_calls = 0

    def facts(self):
        self.facts_calls += 1
        outcome = self._outcomes[min(self.facts_calls - 1, len(self._outcomes) - 1)]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def _expected_switch_capabilities():
    return [
        Capability('tuya_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'local protocol 3.4, owner-linked key'),
        Capability('tuya_setting', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'switch_1 / countdown_s, exact Undo'),
        Capability('tuya_switch_control', 'write', 'IMPLEMENTED_UNVERIFIED', 'TUYA_LOCAL', 'turn_on, turn_off: consent per command'),
    ]


class TestIngestTuyaDegraded(unittest.TestCase):
    def test_ingest_tuya_oserror_twice_degraded_inclusion(self):
        reg = _FakeRegistry()
        dev = _FakeTuyaDevice([OSError('timed out'), OSError('timed out')])

        with patch('src.fabric.discovery.time.sleep') as mock_sleep:
            res = ingest_tuya(reg, [dev], SALT)

        assert dev.facts_calls == 2
        mock_sleep.assert_called_once_with(0.8)

        assert res['status'] == 'OK'
        assert res['devices'] >= 1
        expected_err_id = opaque('tuya_device_id', dev.device_id, SALT)[:12]
        assert res['errors'] == [{'device_id': expected_err_id, 'detail': 'OSError'}]

        assert len(reg.upserts) == 1
        key, rec = next(iter(reg.upserts.items()))
        expected_ident = Identifier('tuya_device_id', opaque('tuya_device_id', dev.device_id, SALT), True)
        assert rec['ids'] == [expected_ident]
        assert rec['label'] == 'Lumière Couloir'
        assert rec['category'] == 'light'
        assert rec['weak'] == [], 'its stored address may belong to another device by now'
        assert [(o.key, o.value) for o in rec['observations']] == [('tuya_profile', SWITCH_PROFILE)]
        assert [(link.parent, link.child, link.transport, link.grants, link.source) for link in reg.links] == [
            ('pc', key, 'LAN', ('observe', 'read', 'control'), 'TUYA_LOCAL')]
        assert reg.devices[key]['handles']['TUYA_LOCAL'] == dev.device_id
        assert reg.capabilities[key] == _expected_switch_capabilities()

    def test_ingest_tuya_oserror_once_then_success(self):
        reg = _FakeRegistry()
        nominal_facts = [{'name': 'switch_1', 'value': True}, {'name': 'countdown_s', 'value': 0}]
        dev = _FakeTuyaDevice([OSError('busy'), nominal_facts])

        with patch('src.fabric.discovery.time.sleep') as mock_sleep:
            res = ingest_tuya(reg, [dev], SALT)

        assert dev.facts_calls == 2
        mock_sleep.assert_called_once_with(0.8)

        assert res == {'status': 'OK', 'devices': 1}
        assert 'errors' not in res

        assert len(reg.upserts) == 1
        rec = next(iter(reg.upserts.values()))
        assert rec['label'] == 'Lumière Couloir'
        assert [(o.key, o.value) for o in rec['observations']] == [
            ('switch_1', True),
            ('countdown_s', 0),
            ('tuya_profile', SWITCH_PROFILE),
        ]

    def test_ingest_tuya_invalid_key_no_retry_and_excluded(self):
        reg = _FakeRegistry()
        dev = _FakeTuyaDevice([TuyaInvalidKey('local key rejected')])

        with patch('src.fabric.discovery.time.sleep') as mock_sleep:
            res = ingest_tuya(reg, [dev], SALT)

        assert dev.facts_calls == 1
        mock_sleep.assert_not_called()

        assert res['status'] == 'UNAVAILABLE'
        assert res['devices'] == 0
        assert res['detail'] == 'local key rejected'
        expected_err_id = opaque('tuya_device_id', dev.device_id, SALT)[:12]
        assert res['errors'] == [{'device_id': expected_err_id, 'detail': 'local key rejected'}]

        assert len(reg.upserts) == 0
        assert reg.links == []
        assert reg.capabilities == {}

    def test_ingest_tuya_degraded_with_real_registry(self):
        reg = Registry()
        dev = _FakeTuyaDevice([OSError('timed out'), OSError('timed out')])

        with patch('src.fabric.discovery.time.sleep'):
            res = ingest_tuya(reg, [dev], SALT)

        assert res['status'] == 'OK'
        assert res['devices'] == 1
        assert len(reg.devices) == 1
        stored = next(iter(reg.devices.values()))
        expected_ident = Identifier('tuya_device_id', opaque('tuya_device_id', dev.device_id, SALT), True)
        assert expected_ident in stored['identifiers']
        assert stored['handles']['TUYA_LOCAL'] == dev.device_id
