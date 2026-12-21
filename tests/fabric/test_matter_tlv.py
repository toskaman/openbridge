"""Matter TLV codec: hand-derived vectors, failures, round-trip fuzz, official loader.

The vectors below are derived by hand from the encoding rules (control byte =
tag form | element type, minimal widths); each is checked in both directions.
Round-trip fuzz uses fixed seeds. `tests/fabric/matter_tlv_vectors.json`
holds vendored official vectors as [{"hex": "..."}] (see VECTORS_SOURCES.md
for provenance) that decode and, for context-tagged shapes, re-encode
canonically.
"""
import json
import random
import unittest
from pathlib import Path

from src.fabric import matter_tlv as T

VECTORS = Path(__file__).resolve().parent / 'matter_tlv_vectors.json'

# (python value, tag, expected bytes) — anonymous unless tagged.
CASES = [
    (0x42, None, '0442'),
    (0, None, '0400'),
    (255, None, '04ff'),
    (256, None, '050001'),
    (300, None, '052c01'),
    (2 ** 32 - 1, None, '06ffffffff'),
    (2 ** 32, None, '070000000001000000'),
    (2 ** 64 - 1, None, '07ffffffffffffffff'),
    (-1, None, '00ff'),
    (-128, None, '0080'),
    (-129, None, '017fff'),
    (-2 ** 63, None, '030000000000000080'),
    (True, None, '09'),
    (False, None, '08'),
    (None, None, '14'),
    (True, 1, '2901'),
    (0.0, None, '0a00000000'),
    ('hi', 2, '2c02026869'),
    ('', None, '0c00'),
    (b'', None, '1000'),
    (b'\x01\x02', None, '10020102'),
    ({1: 300}, None, '1525012c0118'),
    ([True, False], None, '17090818'),
    ({1: {2: 7}}, None, '1535012402071818'),
    ({}, None, '1518'),
    ([], None, '1718'),
]


class Vectors(unittest.TestCase):
    def test_encode_vectors(self):
        for value, tag, hx in CASES:
            with self.subTest(value=value):
                self.assertEqual(T.encode(value, tag).hex(), hx)

    def test_decode_vectors(self):
        for value, tag, hx in CASES:
            with self.subTest(hex=hx):
                t, v, pos = T.decode_one(bytes.fromhex(hx))
                self.assertEqual(pos, len(hx) // 2)
                self.assertEqual(t, None if tag is None else ('context', tag))
                self.assertEqual(v, _canon_value(value))

    def test_decode_all_rejects_trailing(self):
        with self.assertRaises(T.TlvError):
            T.decode_all(bytes.fromhex('04010402'))

    def test_profile_and_qualified_tags_decode(self):
        t, v, _ = T.decode_one(bytes.fromhex('44123407'))
        self.assertEqual((t, v), (('common2', b'\x124'), 7))
        t, v, _ = T.decode_one(bytes.fromhex('e4aabbccddeeff112207'))
        self.assertEqual(t, ('qualified8', bytes.fromhex('aabbccddeeff1122')))
        self.assertEqual(v, 7)

    def test_non_minimal_accepted_on_decode(self):
        self.assertEqual(T.decode_one(bytes.fromhex('062a000000'))[1], 42)

    def test_malformed_rejected(self):
        for hx in ('04', '052c', '24', '2d020268', '13', '1c', '18', '150401', '0401ff',
                   '0d01ff', '1718ff', 'ff' * 40):
            with self.subTest(hex=hx):
                with self.assertRaises(T.TlvError):
                    T.decode_all(bytes.fromhex(hx))

    def test_encoder_refusals(self):
        for bad in (2 ** 64, -2 ** 63 - 1, float('nan'), float('inf'), {1, 2}, {'x': 1}, object()):
            with self.assertRaises(T.TlvError):
                T.encode(bad)
        with self.assertRaises(T.TlvError):
            T.encode(1, tag=256)
        deep = 1
        for _ in range(40):
            deep = [deep]
        with self.assertRaises(T.TlvError):
            T.encode(deep)


def _canon_value(v):
    if isinstance(v, dict):
        return ('struct', [(('context', k), _canon_value(x)) for k, x in v.items()])
    if isinstance(v, list):
        return ('list', [_canon_value(x) for x in v])
    return v


class Roundtrip(unittest.TestCase):
    def _gen(self, rng, depth=0):
        r = rng.random()
        if depth > 3 or r < 0.35:
            return rng.choice([0, 1, 42, 255, 256, 70000, 2 ** 40, 2 ** 64 - 1, -1, -129,
                               -2 ** 40, True, False, None, 0.5, -3.25, 100000.125, 0.1,
                               '', 'hi', 'héllo wörld 🌍', 'x' * 300, b'', b'\0\xff' * 40])
        if r < 0.55:
            return {rng.randrange(256): self._gen(rng, depth + 1) for _ in range(rng.randrange(5))}
        return [self._gen(rng, depth + 1) for _ in range(rng.randrange(5))]

    def test_roundtrip_fuzz(self):
        rng = random.Random(0x7A0)
        for i in range(300):
            v = self._gen(rng)
            tag = rng.choice([None, 0, 1, 250])
            # The encoder picks f32 only when bit-exact, so == always holds.
            t, back, pos = T.decode_one(T.encode(v, tag))
            self.assertEqual(back, _canon_value(v))
            self.assertEqual(pos, len(T.encode(v, tag)))
            self.assertEqual(t, None if tag is None else ('context', tag))

    def test_struct_member_order_preserved(self):
        v = {3: 'c', 1: 'a', 2: 'b'}
        _, (kind, items), _ = T.decode_one(T.encode(v))
        self.assertEqual([t for t, _ in items], [('context', 3), ('context', 1), ('context', 2)])


@unittest.skipUnless(VECTORS.exists(), 'official Matter TLV vectors not vendored: save them as %s' % VECTORS.name)
class OfficialVectors(unittest.TestCase):
    def test_official_vectors_roundtrip(self):
        rows = json.loads(VECTORS.read_text(encoding='utf-8'))
        self.assertIsInstance(rows, list)
        self.assertGreater(len(rows), 0)
        for i, row in enumerate(rows):
            with self.subTest(row=i):
                raw = bytes.fromhex(row['hex'])
                tag, value = T.decode_all(raw)
                if _simple(tag, value):       # re-encodable shapes must round-trip byte-identically
                    back = T.encode(_to_python(tag, value), None if tag is None else tag[1])
                    self.assertEqual(back, raw)


def _simple(tag, value):
    if tag is not None and not (isinstance(tag, tuple) and tag[0] == 'context'):
        return False
    if isinstance(value, tuple) and value and value[0] == 'struct':
        return all(_simple(t, v) for t, v in value[1])
    if isinstance(value, tuple) and value and value[0] in ('array', 'list'):
        return all(_simple(None, v) for v in value[1])
    return True


def _to_python(tag, value):
    if isinstance(value, tuple) and value and value[0] == 'struct':
        return {t[1]: _to_python(None, v) for t, v in value[1]}
    if isinstance(value, tuple) and value and value[0] in ('array', 'list'):
        return [_to_python(None, v) for v in value[1]]
    return value


class Phase1PaseTests(unittest.TestCase):
    def setUp(self):
        self.rand_i = bytes(range(32))
        self.rand_r = bytes(range(32, 64))
        self.pub_a = b'\x04' + bytes(range(64))
        self.pub_b = b'\x04' + bytes(range(64, 128))
        self.confirm_a = b'\xaa' * 32
        self.confirm_b = b'\xbb' * 32
        self.session_params = T.SessionParams(
            idle_interval=5000,
            active_interval=300,
            active_threshold=4000,
            data_model_revision=17,
            interaction_model_revision=11,
            specification_version=0x01030000,
            max_paths_per_invoke=10,
        )

    def test_pbkdf_param_request_roundtrip(self):
        for params in (None, self.session_params):
            req = T.PBKDFParamRequest(
                initiator_random=self.rand_i,
                initiator_session_id=0x1234,
                passcode_id=0,
                has_pbkdf_parameters=False,
                initiator_session_params=params,
            )
            raw = req.encode()
            self.assertEqual(T.PBKDFParamRequest.decode(raw), req)

    def test_pbkdf_param_response_roundtrip(self):
        pbkdf = T.PBKDFParams(iterations=2000, salt=b'\x11' * 24)
        for p_set, s_params in ((None, None), (pbkdf, self.session_params)):
            resp = T.PBKDFParamResponse(
                initiator_random=self.rand_i,
                responder_random=self.rand_r,
                responder_session_id=0x5678,
                pbkdf_parameters=p_set,
                responder_session_params=s_params,
            )
            raw = resp.encode()
            self.assertEqual(T.PBKDFParamResponse.decode(raw), resp)

    def test_pake1_pake2_pake3_roundtrip(self):
        p1 = T.Pake1(pA=self.pub_a)
        p2 = T.Pake2(pB=self.pub_b, cB=self.confirm_b)
        p3 = T.Pake3(cA=self.confirm_a)
        self.assertEqual(T.Pake1.decode(p1.encode()), p1)
        self.assertEqual(T.Pake2.decode(p2.encode()), p2)
        self.assertEqual(T.Pake3.decode(p3.encode()), p3)

    def test_pase_malformed_rejected(self):
        # Missing mandatory fields
        with self.assertRaises(T.TlvError):
            T.PBKDFParamRequest.decode(T.encode({1: self.rand_i, 2: 1, 3: 0}))
        with self.assertRaises(T.TlvError):
            T.PBKDFParamResponse.decode(T.encode({1: self.rand_i, 2: self.rand_r}))
        with self.assertRaises(T.TlvError):
            T.Pake1.decode(T.encode({}))
        with self.assertRaises(T.TlvError):
            T.Pake2.decode(T.encode({1: self.pub_b}))
        with self.assertRaises(T.TlvError):
            T.Pake3.decode(T.encode({}))
        # Bad lengths / ranges / types
        with self.assertRaises(T.TlvError):
            T.PBKDFParamRequest(b'\x00' * 31, 1, 0, False).encode()
        with self.assertRaises(T.TlvError):
            T.PBKDFParamRequest(self.rand_i, True, 0, False).encode()
        with self.assertRaises(T.TlvError):
            T.PBKDFParamResponse(self.rand_i, self.rand_r, 1, T.PBKDFParams(999, b'\x00' * 16)).encode()
        with self.assertRaises(T.TlvError):
            T.PBKDFParamResponse(self.rand_i, self.rand_r, 1, T.PBKDFParams(1000, b'\x00' * 15)).encode()
        with self.assertRaises(T.TlvError):
            T.Pake1(b'\x04' + b'\x00' * 63).encode()
        with self.assertRaises(T.TlvError):
            T.Pake2(self.pub_b, b'\x00' * 31).encode()
        # Duplicate tag & non-anonymous top-level struct
        dup = bytes([T.T_STRUCT]) + T.encode(self.pub_a, tag=1) + T.encode(self.pub_a, tag=1) + bytes([T.T_END])
        with self.assertRaises(T.TlvError):
            T.Pake1.decode(dup)
        with self.assertRaises(T.TlvError):
            T.Pake3.decode(T.encode({1: self.confirm_a}, tag=1))


class Phase1CaseTests(unittest.TestCase):
    def setUp(self):
        self.rand_i = bytes(range(32))
        self.rand_r = bytes(range(32, 64))
        self.dest_id = b'\xcc' * 32
        self.eph_i = b'\x04' + bytes(range(64))
        self.eph_r = b'\x04' + bytes(range(64, 128))
        self.enc2 = b'\xde\xad\xbe\xef' * 8
        self.enc3 = b'\xca\xfe\xba\xbe' * 8
        self.session_params = T.SessionParams(idle_interval=2000, active_interval=200)

    def test_sigma1_roundtrip(self):
        s1_base = T.Sigma1(
            initiator_random=self.rand_i,
            initiator_session_id=0x0102,
            destination_id=self.dest_id,
            initiator_eph_pub_key=self.eph_i,
        )
        self.assertEqual(T.Sigma1.decode(s1_base.encode()), s1_base)

        s1_full = T.Sigma1(
            initiator_random=self.rand_i,
            initiator_session_id=0x0102,
            destination_id=self.dest_id,
            initiator_eph_pub_key=self.eph_i,
            initiator_session_params=self.session_params,
            resumption_id=b'\x01' * 16,
            initiator_resume_mic=b'\x02' * 16,
        )
        self.assertEqual(T.Sigma1.decode(s1_full.encode()), s1_full)

    def test_sigma2_and_sigma3_roundtrip(self):
        for params in (None, self.session_params):
            s2 = T.Sigma2(
                responder_random=self.rand_r,
                responder_session_id=0x0304,
                responder_eph_pub_key=self.eph_r,
                encrypted2=self.enc2,
                responder_session_params=params,
            )
            self.assertEqual(T.Sigma2.decode(s2.encode()), s2)
        s3 = T.Sigma3(encrypted3=self.enc3)
        self.assertEqual(T.Sigma3.decode(s3.encode()), s3)

    def test_case_malformed_rejected(self):
        # Missing mandatory fields
        with self.assertRaises(T.TlvError):
            T.Sigma1.decode(T.encode({1: self.rand_i, 2: 1, 3: self.dest_id}))
        with self.assertRaises(T.TlvError):
            T.Sigma2.decode(T.encode({1: self.rand_r, 2: 1, 3: self.eph_r}))
        with self.assertRaises(T.TlvError):
            T.Sigma3.decode(T.encode({}))
        # Unpaired resumption fields (both encode & decode)
        with self.assertRaises(T.TlvError):
            T.Sigma1(self.rand_i, 1, self.dest_id, self.eph_i, resumption_id=b'\x01' * 16).encode()
        with self.assertRaises(T.TlvError):
            T.Sigma1.decode(T.encode({
                1: self.rand_i, 2: 1, 3: self.dest_id, 4: self.eph_i, 7: b'\x02' * 16,
            }))
        # Empty ciphertexts & bad key lengths
        with self.assertRaises(T.TlvError):
            T.Sigma2(self.rand_r, 1, self.eph_r, b'').encode()
        with self.assertRaises(T.TlvError):
            T.Sigma3(b'').encode()
        with self.assertRaises(T.TlvError):
            T.Sigma1(self.rand_i, 1, self.dest_id, b'\x04' * 64).encode()


class Phase1OperationalCredentialsTests(unittest.TestCase):
    def setUp(self):
        self.pub_key = b'\x04' + bytes(range(64))
        self.root_pk = b'\x04' + bytes(range(64, 128))
        self.sig = b'\x55' * 64
        self.ski = b'\x22' * 20
        self.aki = b'\x33' * 20

    def test_noc_tlv_roundtrip_rcac_and_icac(self):
        raw_rcac = T.build_noc_tlv(
            serial_num=b'\x01\x02\x03\x04',
            issuer_rcac_id=0x0000000000000001,
            fabric_id=0x1122334455667788,
            node_id=0x0000000000000042,
            not_before=1000,
            not_after=2000,
            ec_pub_key=self.pub_key,
            signature=self.sig,
            noc_cats=[0x00010001, 0x00020001],
            subject_key_id=self.ski,
            authority_key_id=self.aki,
        )
        parsed = T.parse_noc_tlv(raw_rcac)
        self.assertEqual(parsed['issuer_rcac_id'], 1)
        self.assertIsNone(parsed['issuer_icac_id'])
        self.assertEqual(parsed['fabric_id'], 0x1122334455667788)
        self.assertEqual(parsed['node_id'], 0x42)
        self.assertEqual(parsed['noc_cats'], [0x00010001, 0x00020001])
        self.assertEqual(T.build_noc_tlv(**parsed), raw_rcac)

        raw_icac = T.build_noc_tlv(
            serial_num=b'\x09',
            issuer_icac_id=0xABCDEF01,
            fabric_id=1,
            node_id=1,
            not_before=500,
            not_after=0,
            ec_pub_key=self.pub_key,
            signature=self.sig,
        )
        parsed_icac = T.parse_noc_tlv(raw_icac)
        self.assertEqual(parsed_icac['issuer_icac_id'], 0xABCDEF01)
        self.assertIsNone(parsed_icac['issuer_rcac_id'])
        self.assertEqual(T.build_noc_tlv(**parsed_icac), raw_icac)

    def test_noc_tlv_malformed_rejected(self):
        base = dict(
            serial_num=b'\x01',
            issuer_rcac_id=1,
            fabric_id=1,
            node_id=1,
            not_before=100,
            not_after=200,
            ec_pub_key=self.pub_key,
            signature=self.sig,
        )
        # Missing or dual issuer IDs
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'issuer_rcac_id': None})
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'issuer_icac_id': 2})
        # Invalid fabric/node IDs, validity window, CAT count, key/sig lengths
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'fabric_id': 0})
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'node_id': T.MAX_OPERATIONAL_NODE_ID + 1})
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'not_after': 99})
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'noc_cats': [1, 2, 3, 4]})
        with self.assertRaises(T.TlvError):
            T.build_noc_tlv(**{**base, 'signature': b'\x00' * 63})
        # Reject CA cert parsed as NOC (is_ca=True)
        bad_ca = T.encode({
            T.CERT_TAG_SERIAL_NUM: b'\x01',
            T.CERT_TAG_SIG_ALGO: 1,
            T.CERT_TAG_ISSUER: T.tagged_list([(T.DN_TAG_RCAC_ID, 1)]),
            T.CERT_TAG_NOT_BEFORE: 1,
            T.CERT_TAG_NOT_AFTER: 0,
            T.CERT_TAG_SUBJECT: T.tagged_list([(T.DN_TAG_FABRIC_ID, 1), (T.DN_TAG_NODE_ID, 1)]),
            T.CERT_TAG_PUB_KEY_ALGO: 1,
            T.CERT_TAG_EC_CURVE_ID: 1,
            T.CERT_TAG_EC_PUB_KEY: self.pub_key,
            T.CERT_TAG_EXTENSIONS: T.tagged_list([(T.CERT_EXT_BASIC_CONSTRAINTS, {1: True})]),
            T.CERT_TAG_SIGNATURE: self.sig,
        })
        with self.assertRaises(T.TlvError):
            T.parse_noc_tlv(bad_ca)

    def test_operational_dataset_tlv_roundtrip(self):
        noc = T.build_noc_tlv(
            serial_num=b'\x01\x02',
            issuer_rcac_id=1,
            fabric_id=0x42,
            node_id=0x100,
            not_before=10,
            not_after=0,
            ec_pub_key=self.pub_key,
            signature=self.sig,
        )
        rcac = T.encode({1: b'\x01', 2: 1})
        icac = T.encode({1: b'\x02', 2: 1})
        raw = T.build_operational_dataset_tlv(
            fabric_id=0x42,
            node_id=0x100,
            root_public_key=self.root_pk,
            vendor_id=0xFFF1,
            label='OpenBridge Home',
            ipk=b'\x77' * 16,
            noc=noc,
            rcac=rcac,
            icac=icac,
            case_admin_subject=0x112233,
            fabric_index=1,
        )
        parsed = T.parse_operational_dataset_tlv(raw)
        self.assertEqual(parsed['fabric_id'], 0x42)
        self.assertEqual(parsed['node_id'], 0x100)
        self.assertEqual(parsed['label'], 'OpenBridge Home')
        self.assertEqual(parsed['noc'], noc)
        self.assertEqual(T.build_operational_dataset_tlv(**parsed), raw)

    def test_operational_dataset_malformed_rejected(self):
        base = dict(fabric_id=1, node_id=2, root_public_key=self.root_pk, vendor_id=0xFFF1)
        # Missing mandatory fields
        with self.assertRaises(T.TlvError):
            T.parse_operational_dataset_tlv(T.encode({1: 1, 2: 2, 3: self.root_pk}))
        # Oversized UTF-8 label, bad IPK length, invalid fabric_index
        with self.assertRaises(T.TlvError):
            T.build_operational_dataset_tlv(**base, label='é' * 17)
        with self.assertRaises(T.TlvError):
            T.build_operational_dataset_tlv(**base, ipk=b'\x00' * 15)
        with self.assertRaises(T.TlvError):
            T.build_operational_dataset_tlv(**base, fabric_index=0)
        with self.assertRaises(T.TlvError):
            T.build_operational_dataset_tlv(**base, fabric_index=255)
        # NOC with mismatched fabric_id/node_id rejected
        wrong_noc = T.build_noc_tlv(
            serial_num=b'\x01',
            issuer_rcac_id=1,
            fabric_id=999,
            node_id=2,
            not_before=0,
            not_after=0,
            ec_pub_key=self.pub_key,
            signature=self.sig,
        )
        with self.assertRaises(T.TlvError):
            T.build_operational_dataset_tlv(**base, noc=wrong_noc)


if __name__ == '__main__':
    unittest.main()
