"""Batterie hostile : découverte de fonctions (manifestes de capacités).

Chaque cas hostile vise un point d'entrée public réel, exige un refus
propre (exception métier du dépôt, jamais de traceback nu type KeyError,
AttributeError ou JSONDecodeError) et prouve l'absence d'effet partiel :
octets du registre / du fichier / de la liste des services inchangés.
Un manifeste valide minimal reste accepté après la salve.
"""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import src.cli as cli
from src.fabric import capability_explorer as explorer
from src.fabric.contracts import Capability, Identifier
from src.fabric.registry import Registry
from src.forge.compiler import ForgeError
from src.forge.fixtures import manifest as forge_fixture
from src.forge.service import ForgeService, MemoryProvider

NOW = 1800000000


def _snapshot_bytes(registry):
    return json.dumps(registry.snapshot(), sort_keys=True, default=str).encode()


class CliHostile(unittest.TestCase):
    """src/cli.py : capabilities publish/inspect/list sur documents JSON."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {'LOCALAPPDATA': self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.caps = cli.capabilities_dir()

    def _write(self, cid, text):
        path = self.caps / (cid + '.json')
        path.write_text(text, encoding='utf-8')
        return path

    @staticmethod
    def _args(cid, candidate=None, **kw):
        data = {'capability_id': cid, 'consent': cli.preview_hash(candidate or {}),
                'yes': False}
        data.update(kw)
        return SimpleNamespace(**data)

    @staticmethod
    def _candidate(**over):
        cand = {'schema_version': 1, 'candidate_id': 'cand-1',
                'origin': 'meta_generated', 'intent': 'read caps',
                'target_opaque_id': 'opaque:abc123',
                'primitive_chain': [{'primitive_id': 'device_capabilities',
                                     'input': {}}],
                'preconditions': [], 'postconditions': [],
                'required_grants': ['read'],
                'evidence_refs': ['opaque:ev1'],
                'model_run_id': 'mr-1'}
        cand.update(over)
        return cand

    def _doc(self, cand):
        return json.dumps({'state': 'candidate', 'candidate': cand,
                           'target_category': 'tv', 'model_id': 'm1'})

    def _assert_publish_refused_clean(self, cid, candidate):
        path = self.caps / (cid + '.json')
        before = path.read_bytes()
        with self.assertRaises(cli.CliError):
            cli.cmd_capabilities_publish(self._args(cid, candidate))
        self.assertEqual(before, path.read_bytes(),
                         'aucun effet partiel : fichier octet pour octet')

    def test_invalid_json_and_non_object_refused_clean(self):
        self._write('cap-bad', '{not json')
        before = (self.caps / 'cap-bad.json').read_bytes()
        with self.assertRaises(cli.CliError):
            cli.cmd_capabilities_publish(self._args('cap-bad'))
        with self.assertRaises(cli.CliError):
            cli.cmd_capabilities_inspect(self._args('cap-bad'))
        self.assertEqual(before, (self.caps / 'cap-bad.json').read_bytes())
        for text in ('[1, 2]', '"just a string"', '42', 'null', 'true'):
            with self.subTest(text=text):
                self._write('cap-nonobj', text)
                before = (self.caps / 'cap-nonobj.json').read_bytes()
                with self.assertRaises(cli.CliError):
                    cli.cmd_capabilities_publish(self._args('cap-nonobj'))
                with self.assertRaises(cli.CliError):
                    cli.cmd_capabilities_inspect(self._args('cap-nonobj'))
                self.assertEqual(before, (self.caps / 'cap-nonobj.json').read_bytes())

    def test_list_skips_invalid_and_non_object_docs(self):
        cand = self._candidate()
        self._write('cap-good', self._doc(cand))
        self._write('cap-bad', '{broken')
        self._write('cap-list', '[1, 2, 3]')
        out = cli.cmd_capabilities_list(SimpleNamespace())
        self.assertEqual([c['id'] for c in out['capabilities']], ['cap-good'])

    def test_missing_candidate_fields_refused_one_by_one(self):
        for field in ('schema_version', 'candidate_id', 'primitive_chain',
                      'evidence_refs', 'required_grants', 'target_opaque_id',
                      'model_run_id'):
            with self.subTest(field=field):
                cand = self._candidate()
                del cand[field]
                self._write('cap-miss', self._doc(cand))
                self._assert_publish_refused_clean('cap-miss', cand)
        # candidate absent ou non-objet
        self._write('cap-nocand', json.dumps({'state': 'candidate'}))
        self._assert_publish_refused_clean('cap-nocand', {})
        cand = ['not', 'an', 'object']
        self._write('cap-listcand', self._doc(cand))
        self._assert_publish_refused_clean('cap-listcand', cand)

    def test_bad_types_and_schema_versions_refused(self):
        cases = [
            ('schema_version 0', self._candidate(schema_version=0)),
            ('schema_version 999', self._candidate(schema_version=999)),
            ('schema_version bool', self._candidate(schema_version=True)),
            ('schema_version str', self._candidate(schema_version='1')),
            ('candidate_id int', self._candidate(candidate_id=42)),
            ('candidate_id empty', self._candidate(candidate_id='')),
            ('candidate_id blank', self._candidate(candidate_id='   ')),
            ('target int', self._candidate(target_opaque_id=7)),
            ('grants str', self._candidate(required_grants='read')),
            ('grants unknown', self._candidate(required_grants=['root'])),
            ('grants bool', self._candidate(required_grants=[True])),
            ('evidence str', self._candidate(evidence_refs='opaque:ev1')),
            ('evidence int item', self._candidate(evidence_refs=[3])),
            ('evidence empty', self._candidate(evidence_refs=[])),
        ]
        for label, cand in cases:
            with self.subTest(label=label):
                self._write('cap-badtype', self._doc(cand))
                self._assert_publish_refused_clean('cap-badtype', cand)

    def test_duplicates_unknown_primitive_and_hard_limits_refused(self):
        cases = [
            ('evidence dup', self._candidate(
                evidence_refs=['opaque:ev1', 'opaque:ev1'])),
            ('grants dup', self._candidate(required_grants=['read', 'read'])),
            ('unknown primitive', self._candidate(
                primitive_chain=[{'primitive_id': 'shell.exec',
                                  'input': {'cmd': 'id'}}])),
            ('primitive int', self._candidate(
                primitive_chain=[{'primitive_id': 123, 'input': {}}])),
            ('step missing input', self._candidate(
                primitive_chain=[{'primitive_id': 'device_capabilities'}])),
            ('step input not dict', self._candidate(
                primitive_chain=[{'primitive_id': 'device_capabilities',
                                  'input': 'x'}])),
            ('empty chain', self._candidate(primitive_chain=[])),
            ('chain not list', self._candidate(
                primitive_chain={'primitive_id': 'device_capabilities'})),
        ]
        for label, cand in cases:
            with self.subTest(label=label):
                self._write('cap-hard', self._doc(cand))
                self._assert_publish_refused_clean('cap-hard', cand)
        # limite dure : un capability révoqué ne publie jamais
        cand = self._candidate()
        self._write('cap-revoked', json.dumps(
            {'state': 'revoked', 'candidate': cand, 'target_category': 'tv'}))
        self._assert_publish_refused_clean('cap-revoked', cand)

    def test_control_chars_giant_doc_and_blank_id_refused(self):
        cases = [
            ('NUL in candidate_id', self._candidate(candidate_id='a\x00b')),
            ('control in target', self._candidate(target_opaque_id='op\x1fa')),
            ('DEL in evidence', self._candidate(evidence_refs=['op\x7fa'])),
            ('giant candidate_id', self._candidate(candidate_id='c' * 5000)),
            ('giant chain', self._candidate(primitive_chain=[
                {'primitive_id': 'device_capabilities', 'input': {}}
                for _ in range(100)])),
            ('giant evidence list', self._candidate(
                evidence_refs=['opaque:ev%d' % i for i in range(500)])),
        ]
        for label, cand in cases:
            with self.subTest(label=label):
                self._write('cap-giant', self._doc(cand))
                self._assert_publish_refused_clean('cap-giant', cand)
        # document JSON géant (> 1 Mo)
        cand = self._candidate(candidate_id='c' * 1_100_000)
        path = self._write('cap-huge', self._doc(cand))
        self.assertGreater(path.stat().st_size, 1_000_000)
        self._assert_publish_refused_clean('cap-huge', cand)
        # identifiant vide / blanc / traversant : jamais de publication
        for cid in ('', '   ', '../outside', 'a/b'):
            with self.subTest(cid=cid):
                with self.assertRaises(cli.CliError):
                    cli.cmd_capabilities_publish(self._args(cid))
        self.assertEqual(sorted(p.name for p in self.caps.glob('*.json')),
                         ['cap-giant.json', 'cap-huge.json'])

    def test_valid_minimal_accepted_after_salvo(self):
        cand = self._candidate()
        self._write('cap-bad', '{broken')
        with self.assertRaises(cli.CliError):
            cli.cmd_capabilities_publish(self._args('cap-bad'))
        self._write('cap-ok', self._doc(cand))
        out = cli.cmd_capabilities_publish(self._args('cap-ok', cand))
        self.assertEqual(out['state'], 'published-pending-kernel')
        doc = json.loads((self.caps / 'cap-ok.json').read_text(encoding='utf-8'))
        self.assertEqual(doc['state'], 'published-pending-kernel')
        inspected = cli.cmd_capabilities_inspect(self._args('cap-ok'))
        self.assertEqual(inspected['capability']['state'],
                         'published-pending-kernel')
        listed = cli.cmd_capabilities_list(SimpleNamespace())
        self.assertEqual([c['id'] for c in listed['capabilities']], ['cap-ok'])
        # la révocation reste possible et refuse ensuite toute publication
        cli.cmd_capabilities_revoke(self._args('cap-ok'))
        self._assert_publish_refused_clean('cap-ok', cand)


class ForgeHostile(unittest.TestCase):
    """src/forge : publish() du manifeste de capacité strictement versionné."""

    def setUp(self):
        self.good = forge_fixture(NOW)

    def _service(self, provider_manifest=None):
        provider = MemoryProvider(copy.deepcopy(
            self.good if provider_manifest is None else provider_manifest))
        return ForgeService(provider, clock=lambda: NOW)

    def _assert_publish_refused(self, service, manifest):
        before = copy.deepcopy(service.list_services())
        with self.assertRaises(ForgeError):
            service.publish(copy.deepcopy(manifest), consent=True)
        self.assertEqual(before, service.list_services(),
                         'aucun service publié en plus après refus')

    def test_missing_fields_refused_one_by_one(self):
        service = self._service()
        for field in sorted(self.good):
            with self.subTest(field=field):
                m = copy.deepcopy(self.good)
                del m[field]
                self._assert_publish_refused(service, m)
        for value in ([1, 2], 'text', 42, None):
            with self.subTest(value=value):
                self._assert_publish_refused(service, value)

    def test_bad_types_bool_as_int_and_versions_refused(self):
        service = self._service()
        cases = [
            ('version 0', lambda m: m.update(version=0)),
            ('version 999', lambda m: m.update(version=999)),
            ('version bool', lambda m: m.update(version=True)),
            ('version str', lambda m: m.update(version='1')),
            ('observed_at str', lambda m: m.update(observed_at='now')),
            ('observed_at bool', lambda m: m.update(observed_at=True)),
            ('max_age bool', lambda m: m.update(max_age_seconds=True)),
            ('max_age str', lambda m: m.update(max_age_seconds='120')),
            ('max_age float', lambda m: m.update(max_age_seconds=120.0)),
            ('rssi bool', lambda m: m['observations'][0].update(rssi_dbm=True)),
            ('rssi str', lambda m: m['observations'][0].update(rssi_dbm='-62')),
            ('verified int', lambda m: m.update(verified=1)),
            ('simulation int', lambda m: m.update(simulation=1)),
            ('available str', lambda m: m.update(available='yes')),
        ]
        for label, mutate in cases:
            with self.subTest(label=label):
                m = copy.deepcopy(self.good)
                mutate(m)
                self._assert_publish_refused(service, m)

    def test_duplicates_empty_ids_controls_and_giant_refused(self):
        service = self._service()
        cases = [
            ('evidence dup', lambda m: m.update(
                evidence_refs=['evidence-relay', 'evidence-relay'])),
            ('permissions dup', lambda m: m.update(
                permissions=['observe', 'read', 'read'])),
            ('observation dup', lambda m: m['observations'].append(
                dict(m['observations'][0]))),
            ('service_id empty', lambda m: m.update(service_id='')),
            ('service_id blank', lambda m: m.update(service_id='   ')),
            ('capability_id traversal', lambda m: m.update(
                capability_id='../shell')),
            ('device_id int', lambda m: m.update(device_id=9)),
            ('NUL in name', lambda m: m['observations'][0].update(
                name='a\x00b')),
            ('control in name', lambda m: m['observations'][0].update(
                name='a\x1fb')),
            ('DEL in name', lambda m: m['observations'][0].update(
                name='a\x7fb')),
            ('giant observations', lambda m: m.update(observations=[
                {'observation_id': 'o%d' % i, 'rssi_dbm': -1}
                for i in range(5000)])),
            ('giant evidence', lambda m: m.update(
                evidence_refs=['ev-%d' % i for i in range(500)])),
            ('giant name', lambda m: m['observations'][0].update(
                name='n' * 5000)),
        ]
        for label, mutate in cases:
            with self.subTest(label=label):
                m = copy.deepcopy(self.good)
                mutate(m)
                self._assert_publish_refused(service, m)

    def test_hard_limits_refused_on_provider_side(self):
        # le manifeste demandeur est sain ; la source de vérité refuse
        for label, mutate in [
                ('available False', lambda m: m.update(available=False)),
                ('device absent', lambda m: m.update(device_present=False)),
                ('identity conflict', lambda m: m.update(identity_conflict=True)),
                ('permissions revoked', lambda m: m.update(permissions=[])),
                ('expired', lambda m: m.update(observed_at=NOW - 301)),
                ('write operation', lambda m: m.update(operation='shell'))]:
            with self.subTest(label=label):
                provider_view = copy.deepcopy(self.good)
                mutate(provider_view)
                if label == 'write operation':
                    # la validation du demandeur refuse avant le provider
                    service = self._service()
                    self._assert_publish_refused(service, provider_view)
                else:
                    service = self._service(provider_view)
                    self._assert_publish_refused(service, self.good)
        # consentement absent ou approximatif : porte dure
        service = self._service()
        for consent in (False, 'true', 1, None):
            with self.subTest(consent=consent):
                with self.assertRaises(ForgeError):
                    service.publish(copy.deepcopy(self.good), consent=consent)
                self.assertEqual([], service.list_services())

    def test_service_limit_and_duplicate_service_refused(self):
        class MultiProvider:
            def __init__(self, base):
                self.base = base

            def snapshot(self, capability_id):
                return copy.deepcopy(self.manifests[capability_id])

        provider = MultiProvider(self.good)
        provider.manifests = {}
        service = ForgeService(provider, clock=lambda: NOW)
        for i in range(32):
            m = copy.deepcopy(self.good)
            m.update(service_id='svc-%d' % i, capability_id='cap.%d' % i,
                     device_id='dev-%d' % i, relay_id='relay-%d' % i,
                     source='RELAY:relay-%d' % i)
            provider.manifests[m['capability_id']] = copy.deepcopy(m)
            service.publish(m, consent=True)
        self.assertEqual(32, len(service.list_services()))
        extra = copy.deepcopy(self.good)
        extra.update(service_id='svc-32', capability_id='cap.32',
                     device_id='dev-32', relay_id='relay-32',
                     source='RELAY:relay-32')
        provider.manifests[extra['capability_id']] = copy.deepcopy(extra)
        self._assert_publish_refused(service, extra)
        # doublon vérifié : publish_verified refuse le même service_id
        with self.assertRaises(ForgeError):
            service.publish_verified(
                copy.deepcopy(provider.manifests['cap.0']), consent=True)
        self.assertEqual(32, len(service.list_services()))

    def test_valid_minimal_accepted_after_salvo(self):
        service = self._service()
        bad = copy.deepcopy(self.good)
        bad['version'] = 999
        self._assert_publish_refused(service, bad)
        out = service.publish(copy.deepcopy(self.good), consent=True)
        self.assertEqual(out['state'], 'published')
        self.assertEqual([s['service_id'] for s in service.list_services()],
                         ['ble-observations'])
        read = service.read('ble-observations')
        self.assertEqual(read['observations'][0]['rssi_dbm'], -62)


class FabricHostile(unittest.TestCase):
    """src/fabric : Capability/Registry et validate_layout de l'explorer."""

    def setUp(self):
        self.registry = Registry()
        self.key = self.registry.upsert(
            [Identifier('ble_address', 'opaque:seed', True)],
            category='iot', label='Seed sensor')
        self.registry.capability(self.key, Capability(
            'seed_status', 'read', 'IMPLEMENTED_UNVERIFIED', 'BLE', 'seed'))
        self.before = _snapshot_bytes(self.registry)

    def _assert_registry_unchanged(self):
        self.assertEqual(self.before, _snapshot_bytes(self.registry),
                         'registre identique octet pour octet après refus')

    def test_capability_bad_fields_refused_atomically(self):
        cases = [
            ('empty name', lambda: Capability(
                '', 'read', 'BLOCKED', 'BLE', '')),
            ('blank name', lambda: Capability(
                '   ', 'read', 'BLOCKED', 'BLE', '')),
            ('name int', lambda: Capability(
                42, 'read', 'BLOCKED', 'BLE', '')),
            ('name bool', lambda: Capability(
                True, 'read', 'BLOCKED', 'BLE', '')),
            ('NUL in name', lambda: Capability(
                'a\x00b', 'read', 'BLOCKED', 'BLE', '')),
            ('control in name', lambda: Capability(
                'a\x1fb', 'read', 'BLOCKED', 'BLE', '')),
            ('unknown level', lambda: Capability(
                'x_cmd', 'delete', 'BLOCKED', 'BLE', '')),
            ('level int', lambda: Capability(
                'x_cmd', 3, 'BLOCKED', 'BLE', '')),
            ('unknown status', lambda: Capability(
                'x_cmd', 'read', 'WHATEVER', 'BLE', '')),
            ('status bool', lambda: Capability(
                'x_cmd', 'read', True, 'BLE', '')),
            ('via empty', lambda: Capability(
                'x_cmd', 'read', 'BLOCKED', '', '')),
            ('via blank', lambda: Capability(
                'x_cmd', 'read', 'BLOCKED', '  ', '')),
            ('via int', lambda: Capability(
                'x_cmd', 'read', 'BLOCKED', 9, '')),
            ('evidence int', lambda: Capability(
                'x_cmd', 'read', 'BLOCKED', 'BLE', 9)),
            ('giant name', lambda: Capability(
                'g' * 100000, 'read', 'BLOCKED', 'BLE', '')),
        ]
        for label, build in cases:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    self.registry.capability(self.key, build())
                self._assert_registry_unchanged()

    def test_capability_unknown_device_refused_atomically(self):
        with self.assertRaises(ValueError):
            self.registry.capability('dev-missing', Capability(
                'x_cmd', 'read', 'BLOCKED', 'BLE', ''))
        self._assert_registry_unchanged()

    def test_valid_capability_accepted_after_salvo(self):
        with self.assertRaises(ValueError):
            Capability('', 'read', 'BLOCKED', 'BLE', '')
        self._assert_registry_unchanged()
        self.registry.capability(self.key, Capability(
            'seed_command', 'write', 'BLOCKED', 'BLE', 'consent per command'))
        snap = self.registry.snapshot()
        self.assertEqual(1, len(snap['devices']))
        names = {c['name'] for c in snap['devices'][0]['capabilities']}
        self.assertEqual(names, {'seed_status', 'seed_command'})

    @staticmethod
    def _layout(**over):
        layout = {'schema_version': 1, 'name': 'TV', 'version': 1,
                  'origin': 'rules',
                  'widgets': [{'widget_id': 'w1', 'kind': 'button',
                               'label': 'Mute',
                               'capability_id': 'fp:device_action:key:mute',
                               'device_fingerprint': 'fp',
                               'primitive_id': 'device_action',
                               'action': 'key', 'args': {'key': 'mute'}}]}
        layout.update(over)
        return layout

    def _assert_layout_refused(self, layout):
        before = copy.deepcopy(layout)
        with self.assertRaises(explorer.ExplorerError):
            explorer.validate_layout(layout)
        self.assertEqual(before, layout)

    def test_layout_bad_versions_and_types_refused(self):
        cases = [
            ('schema 0', self._layout(schema_version=0)),
            ('schema 999', self._layout(schema_version=999)),
            ('schema bool', self._layout(schema_version=True)),
            ('schema float', self._layout(schema_version=1.0)),
            ('schema str', self._layout(schema_version='1')),
            ('version bool', self._layout(version=True)),
            ('version str', self._layout(version='1')),
            ('version float', self._layout(version=1.0)),
            ('version 0', self._layout(version=0)),
            ('origin unknown', self._layout(origin='shell')),
            ('extra key', self._layout(evil='x')),
            ('widgets missing', {k: v for k, v in self._layout().items()
                                 if k != 'widgets'}),
            ('widgets not list', self._layout(widgets={})),
            ('non-object list', [1, 2]),
            ('non-object str', 'layout'),
        ]
        for label, layout in cases:
            with self.subTest(label=label):
                self._assert_layout_refused(layout)

    def test_layout_duplicates_controls_and_blank_ids_refused(self):
        def mutated(**widget_over):
            layout = self._layout()
            layout['widgets'][0].update(widget_over)
            return layout

        dup = self._layout()
        dup['widgets'].append(dict(dup['widgets'][0]))
        cases = [
            ('duplicate widget_id', dup),
            ('blank widget_id', mutated(widget_id=' ')),
            ('empty widget_id', mutated(widget_id='')),
            ('blank capability_id', mutated(capability_id=' ')),
            ('int capability_id', mutated(capability_id=7)),
            ('blank primitive', mutated(primitive_id='')),
            ('blank action', mutated(action='  ')),
            ('NUL label', mutated(label='a\x00b')),
            ('control label', mutated(label='a\x1fb')),
            ('DEL label', mutated(label='a\x7fb')),
            ('blank label', mutated(label=' ')),
            ('giant label', mutated(label='L' * 5000)),
            ('NUL layout name', self._layout(name='a\x00b')),
            ('blank layout name', self._layout(name=' ')),
            ('giant layout name', self._layout(name='N' * 5000)),
        ]
        for label, layout in cases:
            with self.subTest(label=label):
                self._assert_layout_refused(layout)

    def test_valid_layout_accepted_after_salvo(self):
        self._assert_layout_refused(self._layout(schema_version=True))
        layout = self._layout()
        explorer.validate_layout(copy.deepcopy(layout))
        follow = explorer.followup(layout, 'keep_only', {'match': 'mute'},
                                   expected_version=1)
        self.assertEqual(follow['version'], 2)


if __name__ == '__main__':
    unittest.main()



