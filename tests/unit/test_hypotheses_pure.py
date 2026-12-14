"""Pure deterministic tests for src.runtime.hypotheses.analyze (no I/O, no clock)."""
import unittest

from src.runtime.hypotheses import analyze


def entry(eid, t, device_key='dev1', category='phone', kind='change', name='link', value='lost'):
    return {'id': eid, 't': t, 'device_key': device_key, 'category': category,
            'kind': kind, 'name': name, 'value': value}


def hyp(result, hid):
    return next(h for h in result['hypotheses'] if h['id'] == hid)


class HypothesesPure(unittest.TestCase):
    def test_no_symptom_is_unknown_not_enough_data(self):
        r = analyze([entry('e1', 0, name='battery', value=80)], 'dev1')
        self.assertEqual(r['verdict'], 'UNKNOWN_NOT_ENOUGH_DATA')
        self.assertEqual(r['symptoms'], [])
        self.assertEqual(r['hypotheses'], [])
        self.assertIsNone(r['probe'])
        self.assertEqual(r['window_s'], 90)
        self.assertEqual(r['trace'][0],
                         {'step': 'symptoms', 'found': 0,
                          'note': 'no link loss, Wi-Fi off or WAN-down entry for this device in the timeline'})

    def test_empty_timeline_is_unknown(self):
        r = analyze([], 'dev1')
        self.assertEqual(r['verdict'], 'UNKNOWN_NOT_ENOUGH_DATA')
        self.assertEqual(r['target'], 'dev1')

    def test_symptom_on_other_device_only_is_unknown_for_target(self):
        r = analyze([entry('e1', 0, device_key='dev2')], 'dev1')
        self.assertEqual(r['verdict'], 'UNKNOWN_NOT_ENOUGH_DATA')

    def test_each_symptom_definition(self):
        positives = [('link', 'lost'), ('link', 'identity_changed'), ('wifi', 'disabled'),
                     ('internet_state', 'down'), ('airplane_mode', True)]
        for name, value in positives:
            with self.subTest(name=name, value=value):
                r = analyze([entry('e1', 0, name=name, value=value)], 'dev1')
                self.assertEqual(r['verdict'], 'HYPOTHESES')
                self.assertEqual(r['symptoms'], ['e1'])
        negatives = [('link', 'up'), ('wifi', 'enabled'), ('internet_state', 'up'),
                     ('internet_state', None), ('airplane_mode', False)]
        for name, value in negatives:
            with self.subTest(name=name, value=value):
                r = analyze([entry('e1', 0, name=name, value=value)], 'dev1')
                self.assertEqual(r['verdict'], 'UNKNOWN_NOT_ENOUGH_DATA')

    def test_router_change_low_confidence_with_spurious_counterexample(self):
        entries = [entry('e1', 100),
                   entry('e2', 110, device_key='router1', category='router', name='wifi_channel_6', value=6),
                   entry('e3', 1000, device_key='router1', category='router', name='wifi_channel_11', value=11)]
        r = analyze(entries, 'dev1')
        h = hyp(r, 'router_radio_change')
        self.assertEqual(h['statement'], 'consistent with a Wi-Fi radio or channel change on the router')
        self.assertEqual(h['confidence'], 'low')
        self.assertEqual(h['support'], 1)
        self.assertEqual(h['counterexamples'], {'symptoms_without_it': 0, 'occurrences_without_symptom': 1})
        self.assertEqual(h['cites'], ['e2', 'e1'])
        self.assertEqual(r['symptoms_explained_by_an_observed_rule'], 1)
        self.assertEqual(r['probe']['params']['device_keys'], ['dev1', 'router1'])

    def test_device_sleep_medium_confidence_and_probe(self):
        entries = [entry('e1', 100),
                   entry('e2', 105, name='power_state', value='asleep')]
        r = analyze(entries, 'dev1')
        h = hyp(r, 'device_sleep')
        self.assertEqual(h['confidence'], 'medium')
        self.assertEqual(h['cites'], ['e2', 'e1'])
        self.assertEqual(h['kind'], 'INFERRED')
        self.assertEqual(h['claim'], 'correlation in time, not proven cause')
        self.assertEqual(r['probe'], {'primitive_id': 'diagnostic_probe',
                                      'params': {'device_keys': ['dev1'], 'samples': 3, 'interval_s': 10},
                                      'why': 'read-only re-measurement of the devices cited above; no setting is changed',
                                      'reversibility': 'NONE'})

    def test_high_confidence_three_supported_symptoms(self):
        entries = [entry('e1', 100), entry('e2', 101), entry('e3', 102),
                   entry('e4', 100, name='power_state', value='asleep'),
                   entry('e5', 101, name='power_state', value='dozing'),
                   entry('e6', 102, name='power_state', value='asleep')]
        r = analyze(entries, 'dev1')
        h = hyp(r, 'device_sleep')
        self.assertEqual(h['confidence'], 'high')
        self.assertEqual(h['support'], 3)
        self.assertEqual(h['cites'], ['e4', 'e5', 'e6', 'e1', 'e2', 'e3'])
        self.assertEqual(r['symptoms_explained_by_an_observed_rule'], 3)

    def test_window_boundary_90_inclusive_91_excluded(self):
        inside = [entry('e1', 100), entry('e2', 190, name='power_state', value='asleep')]
        self.assertEqual(hyp(analyze(inside, 'dev1'), 'device_sleep')['confidence'], 'medium')
        outside = [entry('e1', 100), entry('e2', 191, name='power_state', value='asleep')]
        r = analyze(outside, 'dev1')
        self.assertEqual([h['id'] for h in r['hypotheses']], ['device_local_link', 'unobserved_cause'])
        self.assertEqual(r['symptoms_explained_by_an_observed_rule'], 0)

    def test_custom_window_is_echoed_and_applied(self):
        entries = [entry('e1', 100), entry('e2', 110, name='power_state', value='asleep')]
        narrow = analyze(entries, 'dev1', window_s=5)
        self.assertEqual(narrow['window_s'], 5)
        self.assertNotIn('device_sleep', [h['id'] for h in narrow['hypotheses']])
        wide = analyze(entries, 'dev1', window_s=10)
        self.assertEqual(wide['window_s'], 10)
        self.assertIn('device_sleep', [h['id'] for h in wide['hypotheses']])

    def test_unexplained_symptom_keeps_local_and_unobserved_alternatives(self):
        r = analyze([entry('e1', 100)], 'dev1')
        self.assertEqual([h['id'] for h in r['hypotheses']], ['device_local_link', 'unobserved_cause'])
        self.assertTrue(all(h['confidence'] == 'low' for h in r['hypotheses']))
        self.assertEqual(r['symptoms_explained_by_an_observed_rule'], 0)

    def test_unobserved_cause_always_last_and_wording_rules(self):
        entries = [entry('e1', 100), entry('e2', 105, name='power_state', value='asleep')]
        r = analyze(entries, 'dev1')
        self.assertEqual(r['hypotheses'][-1]['id'], 'unobserved_cause')
        self.assertEqual(r['hypotheses'][-1]['confidence'], 'low')
        for h in r['hypotheses']:
            self.assertTrue(h['statement'].startswith('consistent with'), h)
            self.assertEqual(h['kind'], 'INFERRED')
            self.assertNotIn('caused by', h['statement'])

    def test_malformed_entry_missing_time_raises_keyerror(self):
        bad = entry('e1', 0)
        del bad['t']
        with self.assertRaises(KeyError):
            analyze([bad], 'dev1')


if __name__ == '__main__':
    unittest.main()
