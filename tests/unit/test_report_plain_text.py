"""Pure, deterministic tests for report.build/markdown and plain_text specimen helpers.

No I/O, no clock dependence beyond the generated_at format, stdlib only.
The fake executor reproduces exactly the surface build() consumes:
executor.ctx.fabric_registry.devices, executor.ctx.fabric_snapshot.links,
and executor.execute('read_facts', key, {}) result/state/verified/errors.
"""
import unittest
from datetime import datetime
from types import SimpleNamespace

from src.runtime.plain_text import labelled, lang_of, reason, say
from src.runtime.report import build, markdown


def fact(name, value, unit='', source='src', kind='OBSERVED', basis='', level='info'):
    return {'name': name, 'value': value, 'unit': unit, 'source': source,
            'kind': kind, 'basis': basis, 'level': level}


class FakeExecutor:
    """Minimal deterministic executor. results maps device key to a spec dict
    with optional result/state/verified/errors/facts entries."""

    def __init__(self, devices, snapshot, results=None):
        registry = SimpleNamespace(devices=devices) if devices is not None else None
        self.ctx = SimpleNamespace(fabric_registry=registry, fabric_snapshot=snapshot)
        self._results = results or {}
        self.calls = []

    def execute(self, command, key, params):
        self.calls.append((command, key, params))
        spec = self._results.get(key, {})
        result = spec.get('result')
        if result is None:
            result = {'facts': spec.get('facts', [])}
        return {'result': result, 'state': spec.get('state', 'ok'),
                'verified': spec.get('verified', True), 'errors': spec.get('errors', [])}


def clean_snapshot(grants_by_child):
    """Snapshot whose fabric diagnosis is warning-free: local BLE OK, no devices,
    no duplicates, no blocked capabilities. links carry the read grants build() reads."""
    return {'links': [{'child': child, 'grants': list(grants)}
                      for child, grants in grants_by_child.items()],
            'providers': {'ble': {'status': 'OK'}}, 'devices': []}


def make_executor(devices, grants_by_child, results=None):
    return FakeExecutor(devices, clean_snapshot(grants_by_child), results)


class BuildRedactTests(unittest.TestCase):
    def _two_phones(self, results=None):
        # Insertion order is reversed on purpose: sorting must order by key.
        devices = {'k2': {'category': 'phone', 'label': 'Second Phone'},
                   'k1': {'category': 'phone', 'label': 'First Phone'}}
        grants = {'k1': ['read'], 'k2': ['read']}
        return make_executor(devices, grants, results)

    def test_redact_true_uses_category_and_ordinal_and_hides_label(self):
        ex = self._two_phones()
        rep = build(ex, redact=True)
        self.assertTrue(rep['redacted'])
        self.assertEqual([s['device'] for s in rep['devices']], ['phone 1', 'phone 2'])
        self.assertEqual([s['category'] for s in rep['devices']], ['phone', 'phone'])
        for section in rep['devices']:
            self.assertNotIn('First Phone', section['device'])
            self.assertNotIn('Second Phone', section['device'])
            self.assertNotIn('k1', section['device'])
            self.assertNotIn('k2', section['device'])

    def test_redact_false_uses_labels_in_sorted_order(self):
        ex = self._two_phones()
        rep = build(ex, redact=False)
        self.assertFalse(rep['redacted'])
        self.assertEqual([s['device'] for s in rep['devices']], ['First Phone', 'Second Phone'])

    def test_redact_defaults_to_true(self):
        ex = self._two_phones()
        rep = build(ex)
        self.assertTrue(rep['redacted'])
        self.assertEqual([s['device'] for s in rep['devices']], ['phone 1', 'phone 2'])


class BuildObservedOnlyTests(unittest.TestCase):
    def test_non_readable_category_counts_observed_only_even_with_read_grant(self):
        devices = {'g1': {'category': 'glasses', 'label': 'My Glasses'},
                   'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {'g1': ['read'], 'p1': ['read']})
        rep = build(ex)
        self.assertEqual(rep['summary']['observed_only'], 1)
        self.assertEqual([s['device'] for s in rep['devices']], ['phone 1'])
        self.assertEqual(ex.calls, [('read_facts', 'p1', {})])

    def test_readable_category_without_any_link_counts_observed_only(self):
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {})
        rep = build(ex)
        self.assertEqual(rep['summary']['observed_only'], 1)
        self.assertEqual(rep['devices'], [])
        self.assertEqual(ex.calls, [])
        self.assertEqual(rep['summary']['devices_read'], 0)
        self.assertEqual(rep['summary']['devices_unavailable'], 0)

    def test_readable_category_with_write_only_grant_counts_observed_only(self):
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {'p1': ['write', 'restore']})
        rep = build(ex)
        self.assertEqual(rep['summary']['observed_only'], 1)
        self.assertEqual(rep['devices'], [])
        self.assertEqual(ex.calls, [])

    def test_observed_only_does_not_consume_category_numbering(self):
        # 'a-phone' sorts first within the phone category but has no read grant;
        # the readable phone must still be numbered 'phone 1', not 'phone 2'.
        devices = {'a-phone': {'category': 'phone', 'label': 'Skipped Phone'},
                   'b-phone': {'category': 'phone', 'label': 'Read Phone'}}
        ex = make_executor(devices, {'b-phone': ['read']})
        rep = build(ex, redact=True)
        self.assertEqual(rep['summary']['observed_only'], 1)
        self.assertEqual([s['device'] for s in rep['devices']], ['phone 1'])
        self.assertEqual(ex.calls, [('read_facts', 'b-phone', {})])


class BuildSortingSummaryWarningsTests(unittest.TestCase):
    def test_sorting_by_category_then_key_and_numbering_per_category(self):
        devices = {'k2': {'category': 'phone', 'label': 'Phone B'},
                   'k9': {'category': 'tv', 'label': 'TV A'},
                   'k1': {'category': 'phone', 'label': 'Phone A'},
                   'k0': {'category': 'android', 'label': 'Android A'}}
        grants = {key: ['read'] for key in devices}
        ex = make_executor(devices, grants)
        rep = build(ex, redact=True)
        self.assertEqual([s['device'] for s in rep['devices']],
                         ['android 1', 'phone 1', 'phone 2', 'tv 1'])
        self.assertEqual([s['category'] for s in rep['devices']],
                         ['android', 'phone', 'phone', 'tv'])
        self.assertEqual([call[1] for call in ex.calls], ['k0', 'k1', 'k2', 'k9'])
        self.assertEqual([call[0] for call in ex.calls], ['read_facts'] * 4)
        self.assertEqual([call[2] for call in ex.calls], [{}] * 4)

    def test_section_fields_pass_through_and_warnings_filtered_by_level(self):
        facts = [fact('hot', True, source='thermal', kind='INFERRED', basis='temp', level='warning'),
                 fact('cpu', 4, source='/proc'),
                 fact('low_batt', True, source='battery', kind='INFERRED', basis='level', level='warning')]
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        results = {'p1': {'state': 'degraded', 'verified': False,
                          'errors': ['link down'], 'facts': facts}}
        ex = make_executor(devices, {'p1': ['read']}, results)
        rep = build(ex)
        self.assertEqual(rep['devices'], [
            {'device': 'phone 1', 'category': 'phone', 'state': 'degraded', 'verified': False,
             'errors': ['link down'], 'facts': facts, 'warnings': [facts[0], facts[2]]}])

    def test_verified_counts_in_summary(self):
        devices = {'p1': {'category': 'phone', 'label': 'One'},
                   'p2': {'category': 'phone', 'label': 'Two'},
                   'p3': {'category': 'phone', 'label': 'Three'}}
        grants = {key: ['read'] for key in devices}
        results = {'p1': {'verified': True}, 'p2': {'verified': False, 'errors': ['boom']},
                   'p3': {'verified': True}}
        ex = make_executor(devices, grants, results)
        rep = build(ex)
        self.assertEqual([s['verified'] for s in rep['devices']], [True, False, True])
        self.assertEqual(rep['summary'], {'observed_only': 0, 'devices_read': 2,
                                           'devices_unavailable': 1, 'warnings': 0})

    def test_warnings_sum_device_and_fabric_recovery_warning(self):
        facts = [fact('w1', 1, level='warning'), fact('ok_fact', 2), fact('w2', 3, level='warning')]
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {'p1': ['read']}, {'p1': {'facts': facts}})
        rep = build(ex, recovery={'pending_transactions': ['tx1', 'tx2']})
        self.assertEqual([f['name'] for f in rep['fabric'] if f['level'] == 'warning'],
                         ['unverified_transactions'])
        self.assertEqual(rep['summary']['warnings'], 3)

    def test_info_facts_and_info_fabric_findings_are_not_counted_as_warnings(self):
        facts = [fact('i1', 1), fact('w1', 2, level='warning'), fact('i2', 3)]
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {'p1': ['read']}, {'p1': {'facts': facts}})
        rep = build(ex)
        self.assertEqual(rep['summary']['warnings'], 1)
        self.assertEqual([f['level'] for f in rep['fabric']], ['info', 'info', 'info'])

    def test_clean_fabric_findings_from_diagnose(self):
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {'p1': ['read']})
        rep = build(ex)
        self.assertEqual([(f['name'], f['value'], f['level']) for f in rep['fabric']],
                         [('provider_ble', 'OK', 'info'),
                          ('ble_relay_candidates', 0, 'info'),
                          ('devices_with_verified_reversible_control', 0, 'info')])

    def test_empty_snapshot_yields_graph_warning_and_all_observed_only(self):
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = FakeExecutor(devices, None)
        rep = build(ex)
        self.assertEqual(rep['devices'], [])
        self.assertEqual(ex.calls, [])
        self.assertEqual([(f['name'], f['value'], f['level']) for f in rep['fabric']],
                         [('graph', 'empty', 'warning')])
        self.assertEqual(rep['summary'], {'observed_only': 1, 'devices_read': 0,
                                           'devices_unavailable': 0, 'warnings': 1})

    def test_missing_facts_key_yields_empty_facts_and_warnings(self):
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        results = {'p1': {'result': {}, 'state': 'ok', 'verified': True, 'errors': []}}
        ex = make_executor(devices, {'p1': ['read']}, results)
        rep = build(ex)
        self.assertEqual(rep['devices'][0]['facts'], [])
        self.assertEqual(rep['devices'][0]['warnings'], [])
        self.assertEqual(rep['summary']['devices_read'], 1)

    def test_no_registry_yields_no_sections_and_no_calls(self):
        ex = FakeExecutor(None, clean_snapshot({}))
        rep = build(ex)
        self.assertEqual(rep['devices'], [])
        self.assertEqual(ex.calls, [])
        self.assertEqual(rep['summary'], {'observed_only': 0, 'devices_read': 0,
                                           'devices_unavailable': 0, 'warnings': 0})

    def test_generated_at_is_present_and_utc_iso8601_seconds(self):
        devices = {'p1': {'category': 'phone', 'label': 'My Phone'}}
        ex = make_executor(devices, {'p1': ['read']})
        rep = build(ex)
        self.assertIn('T', rep['generated_at'])
        parsed = datetime.fromisoformat(rep['generated_at'])
        self.assertIsNotNone(parsed.tzinfo)
        self.assertEqual(parsed.utcoffset().total_seconds(), 0)


def make_rep(devices, fabric, summary=None, generated_at='2026-01-02T03:04:05+00:00'):
    return {'generated_at': generated_at, 'redacted': True, 'devices': devices, 'fabric': fabric,
            'summary': summary or {'observed_only': 0, 'devices_read': 0,
                                    'devices_unavailable': 0, 'warnings': 0}}


def make_section(device='phone 1', state='ok', errors=None, facts=None, verified=True):
    return {'device': device, 'category': 'phone', 'state': state, 'verified': verified,
            'errors': errors or [], 'facts': facts or [], 'warnings': []}


TABLE_HEADER = '| Finding | Value | Kind | Basis |'
TABLE_SEPARATOR = '|---|---|---|---|'


class MarkdownTests(unittest.TestCase):
    def test_header_shows_title_generated_at_and_all_summary_counters(self):
        rep = make_rep([], [], summary={'observed_only': 4, 'devices_read': 2,
                                         'devices_unavailable': 1, 'warnings': 3})
        md = markdown(rep)
        lines = md.splitlines()
        self.assertEqual(lines[0], '# OpenBridge diagnostic report')
        self.assertIn("Generated 2026-01-02T03:04:05+00:00 · 2 device(s) read, 1 unavailable, "
                      "3 warning(s), 4 other device(s) seen without a read grant. "
                      "OBSERVED = read from the device; INFERRED = OpenBridge's conclusion.", md)

    def test_not_read_shows_first_error_only(self):
        rep = make_rep([make_section(errors=['first failure', 'second failure'])], [])
        md = markdown(rep)
        self.assertIn('## phone 1 — ok', md)
        self.assertIn('Not read: first failure', md)
        self.assertNotIn('second failure', md)
        self.assertEqual(md.count('Not read:'), 1)

    def test_no_not_read_line_when_section_has_no_errors(self):
        rep = make_rep([make_section(errors=[])], [])
        md = markdown(rep)
        self.assertIn('## phone 1 — ok', md)
        self.assertNotIn('Not read:', md)

    def test_value_with_unit_and_without_unit_and_kind_passthrough(self):
        facts = [fact('battery_level', 42, unit='%', source='dumpsys battery'),
                 fact('wifi', True, unit='', source='cmd wifi status', kind='INFERRED', basis='status')]
        rep = make_rep([make_section(facts=facts)], [])
        md = markdown(rep)
        self.assertIn('| battery_level | 42 % | OBSERVED | dumpsys battery |', md)
        self.assertIn('| wifi | True | INFERRED | status |', md)
        self.assertNotIn('| wifi | True  |', md)

    def test_basis_preferred_over_source_and_empty_basis_falls_back_to_source(self):
        facts = [fact('with_basis', 'on', source='hidden_source', kind='INFERRED', basis='shown_basis'),
                 fact('without_basis', 'off', source='shown_source', basis='')]
        rep = make_rep([make_section(facts=facts)], [fact('fabric_fact', 7, source='fabric_source')])
        md = markdown(rep)
        self.assertIn('| with_basis | on | INFERRED | shown_basis |', md)
        self.assertNotIn('hidden_source', md)
        self.assertIn('| without_basis | off | OBSERVED | shown_source |', md)
        self.assertIn('| fabric_fact | 7 | OBSERVED | fabric_source |', md)

    def test_device_with_facts_renders_table_in_addition_to_fabric_table(self):
        rep = make_rep([make_section(facts=[fact('a', 1)])], [fact('b', 2)])
        md = markdown(rep)
        self.assertEqual(md.count(TABLE_HEADER), 2)
        self.assertEqual(md.count(TABLE_SEPARATOR), 2)
        self.assertIn('## Fabric', md)

    def test_empty_facts_device_has_no_device_table_but_fabric_table_remains(self):
        rep = make_rep([make_section(facts=[], errors=['boom'])],
                       [fact('fabric_fact', 7, source='fabric_source')])
        md = markdown(rep)
        self.assertIn('Not read: boom', md)
        self.assertEqual(md.count(TABLE_HEADER), 1)
        self.assertEqual(md.count(TABLE_SEPARATOR), 1)
        self.assertIn('| fabric_fact | 7 | OBSERVED | fabric_source |', md)

    def test_empty_devices_and_empty_fabric_still_render_fabric_header(self):
        rep = make_rep([], [])
        md = markdown(rep)
        self.assertIn('## Fabric', md)
        self.assertEqual(md.count(TABLE_HEADER), 1)
        self.assertEqual(md.count(TABLE_SEPARATOR), 1)
        self.assertTrue(md.endswith('\n'))
        self.assertFalse(md.endswith('\n\n'))
        self.assertEqual(md.splitlines()[-1], TABLE_SEPARATOR)

    def test_build_then_markdown_integration_carries_generated_at(self):
        facts = [fact('battery_level', 42, unit='%', source='dumpsys battery')]
        devices = {'p1': {'category': 'phone', 'label': 'Secret Phone'}}
        ex = make_executor(devices, {'p1': ['read']}, {'p1': {'facts': facts}})
        rep = build(ex, redact=True)
        md = markdown(rep)
        self.assertIn('Generated ' + rep['generated_at'], md)
        self.assertIn('## phone 1 — ok', md)
        self.assertIn('| battery_level | 42 % | OBSERVED | dumpsys battery |', md)
        self.assertNotIn('Secret Phone', md)


def server_with_relays(relays):
    return SimpleNamespace(relays=SimpleNamespace(relays=relays))


class LangOfTests(unittest.TestCase):
    def test_missing_server_or_relays_structure_defaults_to_en(self):
        self.assertEqual(lang_of(None, 'r1'), 'en')
        self.assertEqual(lang_of(SimpleNamespace(), 'r1'), 'en')
        self.assertEqual(lang_of(SimpleNamespace(relays=None), 'r1'), 'en')
        self.assertEqual(lang_of(server_with_relays(None), 'r1'), 'en')

    def test_unknown_relay_defaults_to_en(self):
        server = server_with_relays({'r1': {'language': 'fr'}})
        self.assertEqual(lang_of(server, 'other-relay'), 'en')
        self.assertEqual(lang_of(server_with_relays({}), 'r1'), 'en')

    def test_relay_without_usable_language_defaults_to_en(self):
        for entry in ({}, {'language': None}, {'language': ''}, None):
            with self.subTest(entry=entry):
                self.assertEqual(lang_of(server_with_relays({'r1': entry}), 'r1'), 'en')

    def test_reported_fr_language_is_returned(self):
        server = server_with_relays({'r1': {'language': 'fr'}})
        self.assertEqual(lang_of(server, 'r1'), 'fr')

    def test_fr_case_and_region_prefix_are_normalised_to_fr(self):
        for reported in ('FR', 'fr-FR', 'Fr-CA'):
            with self.subTest(reported=reported):
                server = server_with_relays({'r1': {'language': reported}})
                self.assertEqual(lang_of(server, 'r1'), 'fr')

    def test_en_case_and_region_prefix_are_en(self):
        for reported in ('en', 'EN', 'en-US'):
            with self.subTest(reported=reported):
                server = server_with_relays({'r1': {'language': reported}})
                self.assertEqual(lang_of(server, 'r1'), 'en')

    def test_unsupported_language_defaults_to_en(self):
        for reported in ('de', 'es-ES', 'f', 'xx'):
            with self.subTest(reported=reported):
                server = server_with_relays({'r1': {'language': reported}})
                self.assertEqual(lang_of(server, 'r1'), 'en')


class SayTests(unittest.TestCase):
    def test_known_keys_in_en_and_fr(self):
        self.assertEqual(say('en', 'done'), 'done')
        self.assertEqual(say('fr', 'done'), 'fait')
        self.assertEqual(say('en', 'done_verified'), 'done, verified')
        self.assertEqual(say('fr', 'already_done'), 'déjà fait')

    def test_unknown_language_falls_back_to_english_table(self):
        self.assertEqual(say('de', 'done'), 'done')
        self.assertEqual(say(None, 'done'), 'done')
        self.assertEqual(say('zz', 'already_done'), 'already done')

    def test_unknown_key_becomes_readable_words_without_underscores(self):
        self.assertEqual(say('en', 'device_busy_now'), 'device busy now')
        self.assertEqual(say('fr', 'device_busy_now'), 'device busy now')

    def test_empty_key_returns_empty_string(self):
        self.assertEqual(say('en', ''), '')
        self.assertEqual(say('fr', ''), '')

    def test_kwargs_fill_placeholders_in_en_and_fr(self):
        self.assertEqual(say('en', 'unavailable', reason='device off'), 'device off')
        self.assertEqual(say('fr', 'unavailable', reason='appareil éteint'), 'appareil éteint')
        self.assertEqual(say('en', 'blocked', why='denied'), 'refused: denied')
        self.assertEqual(say('fr', 'blocked', why='non'), 'refusé : non')
        self.assertEqual(say('en', 'edit_already', label='Volume'), '"Volume" is already on the screen')
        self.assertEqual(say('fr', 'edit_already', label='Volume'), '« Volume » est déjà sur l\'écran')

    def test_missing_format_kwarg_returns_unformatted_template(self):
        self.assertEqual(say('en', 'unavailable'), '{reason}')
        self.assertEqual(say('en', 'blocked'), 'refused: {why}')
        self.assertEqual(say('fr', 'edit_already'), '« {label} » est déjà sur l\'écran')

    def test_extra_kwargs_are_ignored(self):
        self.assertEqual(say('en', 'done', reason='ignored', label='x'), 'done')

    def test_result_is_truncated_to_80_chars(self):
        self.assertEqual(say('en', 'word_' * 30), 'word ' * 16)
        self.assertEqual(len(say('en', 'word_' * 30)), 80)
        self.assertEqual(say('en', 'unavailable', reason='y' * 100), 'y' * 80)


class ReasonTests(unittest.TestCase):
    def test_empty_reasons_default_to_no_route_in_en_and_fr(self):
        self.assertEqual(reason('en', []), 'no way to reach this device right now')
        self.assertEqual(reason('fr', []), "aucun moyen de joindre cet appareil pour l'instant")
        self.assertEqual(reason('en', set()), 'no way to reach this device right now')

    def test_priority_order_wins_regardless_of_input_order(self):
        self.assertEqual(reason('en', ['lease_stale', 'grant_insufficient']),
                         'not allowed on this device yet (Devices page)')
        self.assertEqual(reason('en', ['grant_insufficient', 'lease_stale']),
                         'not allowed on this device yet (Devices page)')
        self.assertEqual(reason('fr', ['link_down', 'policy_blocked']),
                         'désactivé par vos réglages sur le PC')

    def test_single_known_code_in_en_and_fr_with_duplicates(self):
        self.assertEqual(reason('en', ['link_down']), 'device not reachable; is it on and connected?')
        self.assertEqual(reason('fr', ['link_down']), "appareil injoignable ; est-il allumé et connecté ?")
        self.assertEqual(reason('en', ['link_down', 'link_down']),
                         'device not reachable; is it on and connected?')

    def test_unknown_codes_fall_back_to_first_alphabetically_spaced(self):
        self.assertEqual(reason('en', ['zzz_unknown', 'aaa_code']), 'aaa code')
        self.assertEqual(reason('fr', ['zzz_unknown', 'aaa_code']), 'aaa code')

    def test_single_unknown_code_becomes_readable_words(self):
        self.assertEqual(reason('en', ['weird_code']), 'weird code')
        self.assertEqual(reason('fr', ['weird_code']), 'weird code')

    def test_known_priority_code_beats_unknown_code(self):
        self.assertEqual(reason('en', ['aaa_unknown', 'lease_stale']),
                         'device did not answer just now; press again')

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(reason('de', ['link_down']), 'device not reachable; is it on and connected?')
        self.assertEqual(reason('de', []), 'no way to reach this device right now')
        self.assertEqual(reason(None, ['lease_stale']), 'device did not answer just now; press again')


class LabelledTests(unittest.TestCase):
    def test_short_label_prefixes_text(self):
        self.assertEqual(labelled('Volume', 'done'), 'Volume: done')
        self.assertEqual(labelled('Volume', 'fait'), 'Volume: fait')

    def test_empty_label_still_adds_separator(self):
        self.assertEqual(labelled('', 'done'), ': done')

    def test_label_exactly_filling_room_is_kept_whole(self):
        # text 'done' (4) leaves room 80 - 4 - 2 = 74 for the label.
        self.assertEqual(labelled('L' * 74, 'done'), 'L' * 74 + ': done')
        self.assertEqual(len(labelled('L' * 74, 'done')), 80)

    def test_long_label_is_truncated_with_ellipsis(self):
        result = labelled('L' * 100, 'done')
        self.assertEqual(result, 'L' * 73 + '…' + ': done')
        self.assertEqual(len(result), 80)

    def test_room_exactly_six_still_uses_label_path(self):
        # text of 72 chars leaves room 6: a 7-char label is cut to 5 chars + ellipsis.
        self.assertEqual(labelled('ABCDEFG', 'x' * 72), 'ABCDE…' + ': ' + 'x' * 72)
        self.assertEqual(labelled('ABCDEF', 'x' * 72), 'ABCDEF: ' + 'x' * 72)

    def test_room_below_six_drops_label_and_keeps_text(self):
        # text of 73 chars leaves room 5 (< 6): the label is dropped entirely.
        self.assertEqual(labelled('Volume', 'y' * 73), 'y' * 73)
        self.assertEqual(labelled('Volume', 'y' * 74), 'y' * 74)

    def test_long_text_is_truncated_to_80_without_label(self):
        self.assertEqual(labelled('Lab', 'z' * 100), 'z' * 80)


if __name__ == '__main__':
    unittest.main()

