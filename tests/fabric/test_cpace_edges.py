"""CPace edge cases not covered by test_cpace.py / test_cpace_vectors.py.

Every expectation below is the behaviour actually implemented in
src/fabric/cpace.py (probed, then pinned), including where that behaviour
is surprising. One known surprise is documented here instead of being
called, because no finite assertion can cover it as-is:

- elligator2's ``t == 0`` guard is unreachable for this P: 1 + 2*r*r == 0
  would need -1/2 to be a quadratic residue mod P, and it is not.

leb128(n < 0) used to loop forever; it now raises ValueError (see
Leb128NegativeTests).
"""
import threading
import unittest

from src.fabric import cpace as C

_YA = bytes.fromhex('02' * 32)
_YB = bytes.fromhex('5d' * 32)
_SID = bytes(range(64))


class Leb128NegativeTests(unittest.TestCase):
    def test_negative_length_is_refused_instead_of_looping_forever(self):
        # Pre-fix, leb128(-1) looped forever (-1 >> 7 == -1). The call runs in a daemon
        # thread with a bounded join so the failure is a clean assertion, never a hang.
        outcome = {}

        def call():
            try:
                C.leb128(-1)
            except ValueError as e:
                outcome['error'] = e

        worker = threading.Thread(target=call, daemon=True)
        worker.start()
        worker.join(2.0)
        self.assertFalse(worker.is_alive(), 'leb128(-1) did not return within 2 s')
        self.assertIsInstance(outcome.get('error'), ValueError)


class Leb128LvEdges(unittest.TestCase):
    def test_leb128_exact_boundary_bytes(self):
        self.assertEqual(C.leb128(127), b'\x7f')
        self.assertEqual(C.leb128(128), b'\x80\x01')
        self.assertEqual(C.leb128(16383), b'\xff\x7f')
        self.assertEqual(C.leb128(16384), b'\x80\x80\x01')
        self.assertEqual(C.leb128(2 ** 64).hex(), '80808080808080808002')
        self.assertEqual(C.leb128(2 ** 255 - 1), b'\xff' * 36 + b'\x07')

    def test_lv_empty_and_multibyte_length_prefixes(self):
        self.assertEqual(C.lv(b''), b'\x00')
        self.assertEqual(C.lv(b'x' * 127), b'\x7f' + b'x' * 127)
        self.assertEqual(C.lv(b'x' * 128), b'\x80\x01' + b'x' * 128)
        self.assertEqual(C.lv(b'x' * 300), b'\xac\x02' + b'x' * 300)

    def test_lv_accepts_bytearray_payload(self):
        self.assertEqual(C.lv(bytearray(b'AB')), b'\x02AB')


class DecodeEncodeEdges(unittest.TestCase):
    def test_decode_u_rejects_lengths_around_32(self):
        for bad in (b'', bytes(31), bytes(33)):
            with self.subTest(length=len(bad)), self.assertRaises(C.CPaceError):
                C.decode_u(bad)

    def test_decode_u_masks_only_the_top_bit(self):
        self.assertEqual(C.decode_u(b'\xff' * 32), 2 ** 255 - 1)
        self.assertEqual(C.decode_u(bytes(31) + b'\x80'), 0)
        top_set = bytearray(C.encode_u(9))
        top_set[31] |= 0x80
        self.assertEqual(C.decode_u(bytes(top_set)), 9)

    def test_encode_u_reduces_mod_p(self):
        self.assertEqual(C.encode_u(0), bytes(32))
        self.assertEqual(C.encode_u(C.P), bytes(32))
        self.assertEqual(C.encode_u(C.P + 9), C.encode_u(9))
        # 2**255 - 1 and 2**255 lie above P, so they wrap by reduction mod P.
        self.assertEqual(C.encode_u(2 ** 255 - 1), (18).to_bytes(32, 'little'))
        self.assertEqual(C.encode_u(2 ** 255), (19).to_bytes(32, 'little'))
        self.assertEqual(C.encode_u(-1), (C.P - 1).to_bytes(32, 'little'))

    def test_encode_decode_roundtrip_below_p_and_nonidentity_at_top(self):
        for u in (0, 1, 9, C.P - 1):
            with self.subTest(u=u):
                self.assertEqual(C.decode_u(C.encode_u(u)), u)
        # Real behaviour: decode_u only masks bit 255, encode_u reduces mod P,
        # so values in [P, 2**255 - 1] do not round-trip (2**255 - 1 -> 18).
        self.assertEqual(C.decode_u(C.encode_u(2 ** 255 - 1)), 18)

    def test_cpace_error_is_a_value_error(self):
        self.assertTrue(issubclass(C.CPaceError, ValueError))
        with self.assertRaises(ValueError):
            C.decode_u(b'')


class ClampEdges(unittest.TestCase):
    def test_clamp_rejects_lengths_around_32(self):
        for bad in (b'', bytes(31), bytes(33)):
            with self.subTest(length=len(bad)), self.assertRaises(C.CPaceError):
                C._clamp(bad)

    def test_clamp_of_all_zero_and_all_ones_scalars(self):
        # b[0] &= 248, b[31] &= 127 then |= 64: zero becomes 64 << 248, not 0.
        self.assertEqual(C._clamp(bytes(32)), 64 << 248)
        self.assertEqual(C._clamp(b'\xff' * 32).to_bytes(32, 'little').hex(),
                         'f8' + 'ff' * 30 + '7f')

    def test_clamp_is_idempotent(self):
        for k in (bytes(32), b'\xff' * 32, _YA):
            with self.subTest(k=k[:1]):
                once = C._clamp(k)
                self.assertEqual(C._clamp(once.to_bytes(32, 'little')), once)


class X25519Edges(unittest.TestCase):
    def test_x25519_zero_scalar_is_clamped_not_rejected(self):
        # The all-zero scalar is clamped to 64 << 248, so this is not the
        # zero output and does not raise; only isk() refuses a zero result.
        out = C.x25519(bytes(32), C.encode_u(9))
        self.assertEqual(out.hex(),
                         '2fe57da347cd62431528daac5fbb290730fff684afc4cfc2ed90995f58cb3b74')
        self.assertNotEqual(out, bytes(32))

    def test_x25519_zero_and_low_order_u_return_zero_not_rejected(self):
        # x25519 itself never rejects a low-order u; it returns 32 zero bytes.
        for u in (bytes(32), C.encode_u(1), C.encode_u(C.P - 1)):
            with self.subTest(u=u.hex()[:8]):
                self.assertEqual(C.x25519(_YA, u), bytes(32))

    def test_x25519_rejects_bad_scalar_and_u_lengths(self):
        with self.assertRaises(C.CPaceError):
            C.x25519(bytes(31), C.encode_u(9))
        for bad_u in (b'', bytes(31), bytes(33)):
            with self.subTest(length=len(bad_u)), self.assertRaises(C.CPaceError):
                C.x25519(_YA, bad_u)

    def test_x25519_noncanonical_u_matches_canonical(self):
        scalar = bytes.fromhex('77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ba177fba51db92c2a')
        base = C.x25519(scalar, C.encode_u(9))
        top_set = bytearray(C.encode_u(9))
        top_set[31] |= 0x80
        self.assertEqual(C.x25519(scalar, bytes(top_set)), base)
        self.assertEqual(C.x25519(scalar, (C.P + 9).to_bytes(32, 'little')), base)


class IsSquareElligatorEdges(unittest.TestCase):
    def test_is_square_zero_and_multiples_of_p(self):
        for x in (0, C.P, 2 * C.P):
            with self.subTest(x=x):
                self.assertTrue(C._is_square(x))

    def test_is_square_residues_and_the_nonresidue_2(self):
        # P == 1 (mod 4) so -1 is a square; P == 5 (mod 8) so 2 is not.
        for x in (1, 4, C.P - 1, -1, C.P + 1):
            with self.subTest(x=x):
                self.assertTrue(C._is_square(x))
        self.assertFalse(C._is_square(2))

    def test_elligator2_pinned_small_inputs_both_branches(self):
        # r=1 takes the gx1-is-a-square branch, r=2 the other one.
        self.assertEqual(format(C.elligator2(1), '064x'),
                         '555555555555555555555555555555555555555555555555555555555552db9c')
        self.assertEqual(format(C.elligator2(2), '064x'),
                         '638e38e38e38e38e38e38e38e38e38e38e38e38e38e38e38e38e38e38e3249b3')

    def test_elligator2_zero_maps_to_zero_u(self):
        # Real behaviour: r=0 gives x1=-A, gx1 is a non-square, so the result
        # is -x1-A == 0, the low-order u-coordinate. isk() is what refuses it.
        self.assertEqual(C.elligator2(0), 0)

    def test_elligator2_negative_and_huge_inputs_reduce_mod_p(self):
        self.assertEqual(C.elligator2(-1), C.elligator2(C.P - 1))
        self.assertEqual(C.elligator2(-1), C.elligator2(1))
        self.assertEqual(C.elligator2(2 ** 255), C.elligator2(19))


class GeneratorShareIskEdges(unittest.TestCase):
    def test_generator_empty_ci_sid_and_all_empty_pinned(self):
        self.assertEqual(C.generator(b'', b'', b'').hex(),
                         'd3084e870d7cdc5730767d80cb04a898ca2a542d4e2278421e6c3dc369508026')
        self.assertEqual(C.generator(b'123456', b'', b'sid').hex(),
                         'f853e9b0bca7143abf74accfde7410a43cc5b821978b3e4e54e2851d480ec611')
        self.assertEqual(C.generator(b'123456', b'ci', b'').hex(),
                         'd8cdc1283c1b68b175401848699252b2f8dfc614e72c79ae0809ea1d440d6a1b')

    def test_generator_long_prs_zero_pad_is_clamped_at_zero(self):
        # zpad = max(0, 127 - len(lv(prs)) - len(lv(DSI))): len 117 makes the
        # raw value exactly 0, len 118 would make it -1 (clamped), and longer
        # PRS values (incl. the multibyte lv length at 128) stay at 0.
        pinned = {
            117: 'e5c23fc20b6ed59d5c2e0475798a47d11251fa3a759259be3907b7f468979010',
            118: 'e5151883390ddd2b91cc999f3c211a57a2895a114715eb016f78b49ecb0fe23b',
            128: 'bb83d73fc60709d95c2e684476ca9925055b0baae57160f0fe23e9212a78f137',
            200: '2396d442f1c31e792d9fcd040389d13be20c4caf55a1b4f07fdb289558d6b56c',
        }
        for n, want in pinned.items():
            with self.subTest(prs_len=n):
                self.assertEqual(C.generator(b'A' * n, b'ci', b'sid').hex(), want)

    def test_share_zero_scalar_passes_through_but_is_clamped_by_x25519(self):
        y, share = C.share(C.encode_u(9), scalar=bytes(32))
        self.assertEqual(y, bytes(32))
        self.assertEqual(share, C.x25519(bytes(32), C.encode_u(9)))
        self.assertNotEqual(share, bytes(32))

    def test_share_zero_generator_returns_zero_share_not_rejected(self):
        y, share = C.share(bytes(32), scalar=_YA)
        self.assertEqual(y, _YA)
        self.assertEqual(share, bytes(32))

    def test_share_rejects_bad_scalar_and_generator_lengths(self):
        for bad_scalar in (b'', bytes(31), bytes(33)):
            with self.subTest(scalar_len=len(bad_scalar)), \
                    self.assertRaises(C.CPaceError):
                C.share(C.encode_u(9), scalar=bad_scalar)
        for bad_g in (b'', bytes(31), bytes(33)):
            with self.subTest(g_len=len(bad_g)), self.assertRaises(C.CPaceError):
                C.share(bad_g, scalar=_YA)

    def test_isk_empty_sid_and_empty_share_hash_inputs_pinned(self):
        g = C.generator(b'654321', b'relay-test-01', _SID)
        _, ya_pub = C.share(g, scalar=_YA)
        _, yb_pub = C.share(g, scalar=_YB)
        self.assertEqual(C.isk(_YA, yb_pub, b'', ya_pub, yb_pub).hex(),
                         '3f2586a7a0da556afb895a9ef1bc074fba4183d02b31add9570f95154d0acb'
                         'ba2c93802bc2f23a9e541a8666846289c29e51df951822dcfd62af1ff68d7393ff')
        self.assertNotEqual(C.isk(_YA, yb_pub, b'', ya_pub, yb_pub),
                            C.isk(_YA, yb_pub, _SID, ya_pub, yb_pub))
        # ya/yb/ad are only lv()-hashed by isk(): empty ones are not rejected.
        self.assertEqual(C.isk(_YA, yb_pub, _SID, b'', b'').hex(),
                         'a82b56f79ce0b8ec193dae1e251e00e159cceb82061c1b1c95063ab3f53dbfc'
                         'da8a360e950a41219b514b438a5d5452a0be65fd9c7624cb603813e142681dd00')

    def test_isk_refuses_low_order_peer_shares_1_and_p_minus_1(self):
        g = C.generator(b'654321', b'relay-test-01', _SID)
        _, ya_pub = C.share(g, scalar=_YA)
        _, yb_pub = C.share(g, scalar=_YB)
        for peer in (C.encode_u(1), C.encode_u(C.P - 1)):
            with self.subTest(peer=peer.hex()[:8]), self.assertRaises(C.CPaceError):
                C.isk(_YA, peer, _SID, ya_pub, yb_pub)

    def test_isk_rejects_bad_scalar_and_peer_lengths(self):
        g = C.generator(b'654321', b'relay-test-01', _SID)
        _, ya_pub = C.share(g, scalar=_YA)
        _, yb_pub = C.share(g, scalar=_YB)
        with self.assertRaises(C.CPaceError):
            C.isk(bytes(31), yb_pub, _SID, ya_pub, yb_pub)
        with self.assertRaises(C.CPaceError):
            C.isk(_YA, bytes(31), _SID, ya_pub, yb_pub)


if __name__ == '__main__':
    unittest.main()
