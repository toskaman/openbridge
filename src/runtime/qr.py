"""A small QR code encoder (byte mode, error correction M, versions 1-10), standard library only.

Used to show the pairing link on the PC so the Companion can be paired by pointing the phone's camera at the
screen. Up to 213 bytes fit (version 10). `svg(text)` returns a scalable image with the 4-module quiet zone.
Reference: ISO/IEC 18004 (Reed-Solomon over GF(256) with 0x11d, format and version BCH codes, 8 masks).
"""

# version: (ec codewords per block, [(blocks, data codewords per block), ...]) for error correction level M
_M = {1: (10, [(1, 16)]), 2: (16, [(1, 28)]), 3: (26, [(1, 44)]), 4: (18, [(2, 32)]), 5: (24, [(2, 43)]),
      6: (16, [(4, 27)]), 7: (18, [(4, 31)]), 8: (22, [(2, 38), (2, 39)]), 9: (22, [(3, 36), (2, 37)]),
      10: (26, [(4, 43), (1, 44)])}
_ALIGN = {1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42],
          9: [6, 26, 46], 10: [6, 28, 50]}
_MASKS = (lambda r, c: (r + c) % 2 == 0, lambda r, c: r % 2 == 0, lambda r, c: c % 3 == 0,
          lambda r, c: (r + c) % 3 == 0, lambda r, c: (r // 2 + c // 3) % 2 == 0,
          lambda r, c: (r * c) % 2 + (r * c) % 3 == 0, lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
          lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0)

_EXP, _LOG = [0] * 512, [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11d
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


class QRError(ValueError):
    pass


def _mul(a, b):
    return 0 if a == 0 or b == 0 else _EXP[_LOG[a] + _LOG[b]]


def _ec(data, n):
    """Reed-Solomon remainder: n error correction codewords for data."""
    gen = [1]
    for i in range(n):
        gen = [a ^ b for a, b in zip(gen + [0], [0] + [_mul(g, _EXP[i]) for g in gen])]
    rem = list(data) + [0] * n
    for i in range(len(data)):
        f = rem[i]
        if f:
            for j in range(1, n + 1):
                rem[i + j] ^= _mul(gen[j], f)
    return rem[len(data):]


def _bch(value, poly, bits):
    v = value << bits
    top = poly.bit_length() - 1
    while v.bit_length() > top:
        v ^= poly << (v.bit_length() - poly.bit_length())
    return (value << bits) | v


def _capacity(version):
    return sum(b * d for b, d in _M[version][1])


def _codewords(data, version):
    count_bits = 8 if version < 10 else 16
    bits = [0, 1, 0, 0] + [int(b) for b in format(len(data), f'0{count_bits}b')]
    for byte in data:
        bits += [int(b) for b in format(byte, '08b')]
    cap = _capacity(version) * 8
    bits += [0] * min(4, cap - len(bits))
    bits += [0] * (-len(bits) % 8)
    words = [int(''.join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    words += [pad[i % 2] for i in range(_capacity(version) - len(words))]
    ec_n, groups = _M[version]
    blocks, k = [], 0
    for count, size in groups:
        for _ in range(count):
            blocks.append(words[k:k + size])
            k += size
    ecs = [_ec(b, ec_n) for b in blocks]
    out = []
    for i in range(max(len(b) for b in blocks)):
        out += [b[i] for b in blocks if i < len(b)]
    for i in range(ec_n):
        out += [e[i] for e in ecs]
    return out


def _base(version):
    n = 17 + 4 * version
    m = [[None] * n for _ in range(n)]

    def finder(r, c):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                rr, cc = r + dr, c + dc
                if 0 <= rr < n and 0 <= cc < n:
                    ring = max(abs(dr - 3), abs(dc - 3))
                    m[rr][cc] = ring != 2 and ring != 4
    finder(0, 0)
    finder(0, n - 7)
    finder(n - 7, 0)
    for i in range(8, n - 8):
        m[6][i] = m[i][6] = i % 2 == 0
    pos = _ALIGN[version]
    last = len(pos) - 1
    for i, r in enumerate(pos):
        for j, c in enumerate(pos):
            if (i, j) in ((0, 0), (0, last), (last, 0)):          # these overlap the finder patterns
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    m[r + dr][c + dc] = max(abs(dr), abs(dc)) != 1
    m[n - 8][8] = True                                     # dark module
    for i in range(9):                                     # reserve format areas
        if m[8][i] is None:
            m[8][i] = False
        if m[i][8] is None:
            m[i][8] = False
    for i in range(8):
        if m[8][n - 1 - i] is None:
            m[8][n - 1 - i] = False
        if m[n - 1 - i][8] is None:
            m[n - 1 - i][8] = False
    if version >= 7:
        v = _bch(version, 0x1F25, 12)
        for i in range(18):
            bit = (v >> i) & 1 == 1
            m[n - 11 + i % 3][i // 3] = bit
            m[i // 3][n - 11 + i % 3] = bit
    return m


def _place(m, words):
    n = len(m)
    func = [[v is not None for v in row] for row in m]
    bits = [(w >> (7 - i)) & 1 for w in words for i in range(8)]
    k, up, c = 0, True, n - 1
    while c > 0:
        if c == 6:
            c -= 1
        rows = range(n - 1, -1, -1) if up else range(n)
        for r in rows:
            for cc in (c, c - 1):
                if not func[r][cc]:
                    m[r][cc] = k < len(bits) and bits[k] == 1
                    k += 1
        up = not up
        c -= 2
    return func


def _format(m, mask):
    n = len(m)
    v = _bch((0b00 << 3) | mask, 0x537, 10) ^ 0x5412      # level M = 00
    bits = [(v >> i) & 1 == 1 for i in range(15)]
    for i in range(6):
        m[i][8] = bits[i]
    m[7][8], m[8][8], m[8][7] = bits[6], bits[7], bits[8]
    for i in range(9, 15):
        m[8][14 - i] = bits[i]
    for i in range(8):
        m[8][n - 1 - i] = bits[i]
    for i in range(8, 15):
        m[n - 15 + i][8] = bits[i]
    m[n - 8][8] = True


def _penalty(m):
    n, p = len(m), 0
    for lines in (m, [list(col) for col in zip(*m)]):
        for row in lines:
            run, prev = 0, None
            for v in row:
                if v == prev:
                    run += 1
                else:
                    if run >= 5:
                        p += run - 2
                    run, prev = 1, v
            if run >= 5:
                p += run - 2
            s = ''.join('1' if v else '0' for v in row)
            p += 40 * (s.count('10111010000') + s.count('00001011101'))
    for r in range(n - 1):
        for c in range(n - 1):
            if m[r][c] == m[r + 1][c] == m[r][c + 1] == m[r + 1][c + 1]:
                p += 3
    dark = sum(v for row in m for v in row)
    p += abs(dark * 20 // (n * n) - 10) * 10
    return p


def matrix(text):
    """Module matrix (list of rows of bools, True = dark) for text, smallest version that fits."""
    data = text.encode('utf-8') if isinstance(text, str) else bytes(text)
    for version in range(1, 11):
        if len(data) + (2 if version < 10 else 3) <= _capacity(version):
            break
    else:
        raise QRError(f'too long for a QR code here ({len(data)} bytes, at most 213)')
    words = _codewords(data, version)
    best = None
    for mask in range(8):
        m = _base(version)
        func = _place(m, words)
        for r in range(len(m)):
            for c in range(len(m)):
                if not func[r][c] and _MASKS[mask](r, c):
                    m[r][c] = not m[r][c]
        _format(m, mask)
        score = _penalty(m)
        if best is None or score < best[0]:
            best = (score, m)
    return best[1]


def svg(text, scale=6, label=None):
    """SVG image of the QR code (quiet zone included). label: accessible name."""
    m = matrix(text)
    n = len(m) + 8
    path = ''.join(f'M{c + 4} {r + 4}h1v1h-1z' for r, row in enumerate(m) for c, v in enumerate(row) if v)
    aria = (label or 'QR code').replace('&', '&amp;').replace('<', '&lt;').replace('"', '&quot;')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} {n}" width="{n * scale}" height="{n * scale}" '
            f'role="img" aria-label="{aria}" shape-rendering="crispEdges"><rect width="{n}" height="{n}" fill="#fff"/>'
            f'<path d="{path}" fill="#000"/></svg>')
