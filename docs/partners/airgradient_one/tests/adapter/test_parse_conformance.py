# SPDX-License-Identifier: Apache-2.0
"""Conformance and adversarial tests for the AirGradient ONE parsers.

Covers src/adapters/airgradient_one.py: parse_measures, parse_config, parse_mqtt_payload.
Every assertion pins observed behaviour of the module at the audited commit; defect-pinning
tests name the finding they document in audit/adapter/AUDIT.md.
"""
import json
import unittest

from src.adapters.airgradient_one import (
    MAX_BODY,
    READ,
    AirgradientOneError,
    parse_config,
    parse_measures,
    parse_mqtt_payload,
)


FULL_DEVICE_DOC = {
    'serialno': 'ecda3b1eaaaf',
    'pm01': 6,
    'pm02': 11,
    'pm02Compensated': 9.4,
    'pm10': 14,
    'rco2': 612,
    'tvocIndex': 118,
    'noxIndex': 1,
    'atmp': 22.4,
    'atmpCompensated': 21.6,
    'rhum': 46,
    'rhumCompensated': 48,
    'wifi': -56,
    'boot': 42,
    'firmware': '3.3.9',
    'model': 'I-9PSL',
    'ledMode': 'pm',
}


class ParseMeasuresFieldConformanceTests(unittest.TestCase):
    def test_every_real_device_field_is_accepted(self):
        parsed = parse_measures(dict(FULL_DEVICE_DOC))
        self.assertEqual(set(parsed), set(READ))
        self.assertEqual(parsed['pm02Compensated'], 9.4)
        self.assertEqual(parsed['atmp'], 22.4)
        self.assertEqual(parsed['wifi'], -56)
        self.assertEqual(parsed['boot'], 42)
        self.assertEqual(parsed['firmware'], '3.3.9')
        self.assertEqual(parsed['model'], 'I-9PSL')
        self.assertNotIn('serialno', parsed)

    def test_boot_warmup_sentinels_are_omitted_not_zeroed(self):
        doc = {'pm01': -1, 'pm02': -1, 'pm02Compensated': -3, 'pm10': -1,
               'rco2': -1, 'tvocIndex': -1, 'noxIndex': -1,
               'rhum': -1, 'rhumCompensated': -3}
        self.assertEqual(parse_measures(doc), {})

    def test_negative_wifi_and_temperature_are_preserved(self):
        parsed = parse_measures({'wifi': -63, 'atmp': -20.5, 'atmpCompensated': -50})
        self.assertEqual((parsed['wifi'], parsed['atmp'], parsed['atmpCompensated']),
                         (-63, -20.5, -50))

    def test_missing_keys_nulls_and_extra_unknown_fields(self):
        parsed = parse_measures({'pm02': None, 'rco2': 500, 'pm003Count': 33,
                                 'tvoc': 10, 'nox': 2, 'serialno': 'x', 'unknown': {'a': 1}})
        self.assertEqual(parsed, {'rco2': 500})

    def test_buffer_boundaries(self):
        parsed = parse_measures({
            'rhum': 100, 'rhumCompensated': 0,
            'atmp': 100, 'atmpCompensated': -50,
            'wifi': -120,
            'pm02': 0,
        })
        self.assertEqual(parsed['rhum'], 100)
        self.assertEqual(parsed['rhumCompensated'], 0)
        self.assertEqual(parsed['atmp'], 100)
        self.assertEqual(parsed['atmpCompensated'], -50)
        self.assertEqual(parsed['wifi'], -120)
        self.assertEqual(parsed['pm02'], 0)

    def test_out_of_range_values_are_dropped(self):
        parsed = parse_measures({
            'rhum': 100.1, 'rhumCompensated': -0.1,
            'atmp': 100.1, 'atmpCompensated': -50.1,
            'wifi': -120.1,
            'boot': -1,
        })
        self.assertEqual(parsed, {})
        # wifi = 1 dBm (positive) is impossible and dropped
        self.assertEqual(parse_measures({'wifi': 1}), {})

    def test_strings_where_numbers_expected_are_dropped(self):
        parsed = parse_measures({'pm02': '12', 'rco2': '612', 'boot': '42',
                                 'wifi': '-56', 'atmp': '22'})
        self.assertEqual(parsed, {})

    def test_booleans_are_never_treated_as_numbers(self):
        parsed = parse_measures({'pm02': True, 'rco2': False, 'boot': True,
                                 'wifi': True, 'rhum': True})
        self.assertEqual(parsed, {})

    def test_nan_and_infinity_are_dropped(self):
        parsed = parse_measures({'pm02': float('nan'), 'rco2': float('inf'),
                                 'wifi': float('-inf'), 'atmp': float('nan')})
        self.assertEqual(parsed, {})

    def test_wire_nan_and_infinity_tokens(self):
        self.assertEqual(parse_measures(json.loads(
            '{"pm02": NaN, "rco2": Infinity, "wifi": -Infinity}')), {})
        self.assertEqual(parse_measures(json.loads('{"pm02": 1e400}')), {})

    def test_string_metrics_are_trimmed_and_length_capped(self):
        parsed = parse_measures({'firmware': '  3.3.9  ', 'model': '  I-9PSL ',
                                 'ledMode': 'CO2'})
        self.assertEqual(parsed, {'firmware': '3.3.9', 'model': 'I-9PSL', 'ledMode': 'CO2'})
        long = parse_measures({'model': 'm' * 100})['model']
        self.assertEqual(len(long), 64)

    def test_empty_or_whitespace_strings_are_dropped(self):
        self.assertEqual(parse_measures({'firmware': '', 'model': '   ', 'ledMode': '\t'}), {})

    def test_unicode_strings_are_preserved(self):
        parsed = parse_measures({'model': 'I-9PSL-DE \u00e9\u00e8 \u6e2c\u8a66'})
        self.assertEqual(parsed['model'], 'I-9PSL-DE \u00e9\u00e8 \u6e2c\u8a66')

    def test_non_dict_top_levels_raise(self):
        for bad in ([], 'text', 1, None, True, 3.5):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(AirgradientOneError):
                    parse_measures(bad)

    def test_huge_integer_escapes_as_overflow_error(self):
        # DEFECT AD-01 in AUDIT.md: math.isfinite() overflows on an int this large,
        # so an untrusted payload escapes as OverflowError instead of AirgradientOneError.
        with self.assertRaises(OverflowError):
            parse_measures({'pm02': 10 ** 400})


class ParseConfigConformanceTests(unittest.TestCase):
    def test_real_config_is_normalized(self):
        cfg = parse_config({
            'configurationControl': '  CLOUD ',
            'ledBarMode': ' PM ',
            'ledBarBrightness': 50,
            'displayBrightness': 60,
            'temperatureUnit': 'F',
            'pmStandard': 'US-AQI',
            'postDataToAirGradient': False,
            'mqttBrokerUrl': '',
            'httpDomain': '',
        })
        self.assertEqual(cfg, {
            'configurationControl': 'cloud',
            'ledBarMode': 'pm',
            'ledBarBrightness': 50,
            'displayBrightness': 60,
            'temperatureUnit': 'f',
            'pmStandard': 'us-aqi',
        })

    def test_non_dict_config_raises(self):
        for bad in ([], 'x', 1, None):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(AirgradientOneError):
                    parse_config(bad)

    def test_control_mode_must_be_a_non_empty_string(self):
        self.assertEqual(parse_config({'configurationControl': 123}), {})
        self.assertEqual(parse_config({'configurationControl': '   '}), {})
        self.assertEqual(parse_config({'configurationControl': None}), {})

    def test_boolean_settings_are_ignored(self):
        self.assertEqual(parse_config({'ledBarBrightness': True,
                                       'displayBrightness': False}), {})

    def test_unknown_string_and_int_values_are_ignored(self):
        self.assertEqual(parse_config({'ledBarMode': 'rainbow',
                                       'temperatureUnit': 'k',
                                       'pmStandard': 'eu'}), {})
        self.assertEqual(parse_config({'ledBarBrightness': 101,
                                       'displayBrightness': -1}), {})

    def test_float_settings_are_ignored(self):
        # parse_config accepts only int for numeric settings (see AD-06).
        self.assertEqual(parse_config({'ledBarBrightness': 50.0}), {})

    def test_null_and_missing_settings(self):
        self.assertEqual(parse_config({'ledBarBrightness': None}), {})


class ParseMqttPayloadConformanceTests(unittest.TestCase):
    def test_full_payload_matches_measures_contract_and_strips_serial(self):
        raw = json.dumps(FULL_DEVICE_DOC).encode('utf-8')
        expected = parse_measures(FULL_DEVICE_DOC)
        self.assertEqual(parse_mqtt_payload(raw), expected)
        self.assertNotIn('serialno', parse_mqtt_payload(raw))

    def test_bytes_and_bytearray_and_str_are_accepted(self):
        text = '{"pm02": 7, "wifi": -50}'
        for raw in (text.encode(), bytearray(text.encode()), text):
            with self.subTest(kind=type(raw).__name__):
                self.assertEqual(parse_mqtt_payload(raw), {'pm02': 7, 'wifi': -50})

    def test_duplicate_keys_use_last_value(self):
        self.assertEqual(parse_mqtt_payload(b'{"pm02":10,"pm02":20}'), {'pm02': 20})

    def test_invalid_payloads_raise_adapter_error(self):
        for bad in (b'', b'   ', b'not json', b'[1, 2, 3]', b'"string"', b'null',
                    b'\xff\xfe', 123, 3.5, None, memoryview(b'{}')):
            with self.subTest(bad=repr(bad)[:20]):
                with self.assertRaises(AirgradientOneError):
                    parse_mqtt_payload(bad)

    def test_oversized_bytes_and_str_raise(self):
        with self.assertRaises(AirgradientOneError):
            parse_mqtt_payload(b'x' * (MAX_BODY + 1))
        with self.assertRaises(AirgradientOneError):
            parse_mqtt_payload('x' * (MAX_BODY + 1))

    def test_exactly_max_body_is_not_rejected_for_size(self):
        pad = MAX_BODY - len(b'{"rco2": 5}')
        raw = b'{"rco2": 5, "pad": "' + b'p' * (pad - 16) + b'"}'
        self.assertLessEqual(len(raw), MAX_BODY)
        self.assertEqual(parse_mqtt_payload(raw), {'rco2': 5})

    def test_huge_integer_escapes_as_overflow_error(self):
        # DEFECT AD-01 (same root cause as parse_measures).
        with self.assertRaises(OverflowError):
            parse_mqtt_payload(b'{"pm02": 1' + b'0' * 400 + b'}')

    def test_deeply_nested_json_escapes_as_recursion_error(self):
        # DEFECT AD-02: json.loads hits CPython's recursion limit below MAX_BODY,
        # so the exception escapes as RecursionError rather than AirgradientOneError.
        raw = ('[' * 20000 + ']' * 20000).encode()
        self.assertLessEqual(len(raw), MAX_BODY)
        with self.assertRaises(RecursionError):
            parse_mqtt_payload(raw)

    def test_lone_surrogate_string_escapes_as_unicode_error(self):
        # DEFECT AD-03: the str branch measures len(raw.encode()) outside the
        # UnicodeDecodeError guard, so an unencodable str raises UnicodeEncodeError.
        with self.assertRaises(UnicodeEncodeError):
            parse_mqtt_payload('\ud800')


if __name__ == '__main__':
    unittest.main()
