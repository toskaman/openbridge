"""Matter TLV codec, phase 1 of a native Matter controller (pure Python, standard library only).

Implements the Tag-Length-Value encoding of the Matter Core Specification (stable since Weave):
anonymous / context-specific / profile / fully-qualified tags, signed and unsigned integers in the
smallest width that fits, booleans, floats, null, UTF-8 and octet strings with minimal length
prefixes, and struct / array / list containers closed by EndOfContainer.

Python mapping: int (non-negative -> unsigned, negative -> signed), bool, None, float (f32 when
exactly representable, else f64; NaN/inf refused), str, bytes, dict (struct; keys are context-tag
ints 0..255) and list/tuple (Matter list of anonymous elements; use `array()` for a Matter array).
Decoding returns containers as ('struct', [(tag, value), ...]) / ('array' | 'list', [values]) with
tags as None, ('context', n) or raw ('common2' | 'common4' | 'implicit2' | 'implicit4', number) /
('qualified6' | 'qualified8', bytes).

Bounds: nesting depth 32, 1 MiB documents, integers within 64 bits. Reserved element types,
truncated values and unbalanced containers raise TlvError (fail closed).

Validation: hand-derived vectors in tests/fabric/test_matter_tlv.py (computed from the encoding
rules, both directions), seed-fixed round-trip fuzz, and the vendored official vectors in
`tests/fabric/matter_tlv_vectors.json` (see tests/fabric/VECTORS_SOURCES.md for provenance).
For the full controller plan (PASE/CASE, commissioning, clusters), see docs/MATTER_PLAN.md.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct

MAX_DEPTH = 32
MAX_BYTES = 1024 * 1024

# Element types (low 5 bits of the control byte).
T_INT8, T_INT16, T_INT32, T_INT64 = 0x00, 0x01, 0x02, 0x03
T_UINT8, T_UINT16, T_UINT32, T_UINT64 = 0x04, 0x05, 0x06, 0x07
T_FALSE, T_TRUE = 0x08, 0x09
T_FLOAT32, T_FLOAT64 = 0x0A, 0x0B
T_UTF8_1, T_UTF8_2, T_UTF8_4, T_UTF8_8 = 0x0C, 0x0D, 0x0E, 0x0F
T_BYTES_1, T_BYTES_2, T_BYTES_4, T_BYTES_8 = 0x10, 0x11, 0x12, 0x13
T_NULL = 0x14
T_STRUCT, T_ARRAY, T_LIST, T_END = 0x15, 0x16, 0x17, 0x18
# 8-byte-length string variants (0x0F / 0x13) are decode-only: the encoder uses the
# minimal length prefix (1/2/4 bytes) and documents are capped at 1 MiB, so a
# length valid here never needs 8 bytes; a peer may still send them.

# Tag forms (high 3 bits).
F_ANON, F_CONTEXT = 0x00, 0x20
F_COMMON2, F_COMMON4 = 0x40, 0x60
F_IMPLICIT2, F_IMPLICIT4 = 0x80, 0xA0
F_QUALIFIED6, F_QUALIFIED8 = 0xC0, 0xE0


class TlvError(ValueError):
    pass


def _tag_bytes(tag):
    if tag is None:
        return F_ANON, b''
    if isinstance(tag, int):
        if not 0 <= tag <= 255:
            raise TlvError('context tag out of range')
        return F_CONTEXT, bytes([tag])
    raise TlvError('encoder tags are None (anonymous) or a context int')


def _encode_int(v):
    if v >= 0:
        if v <= 0xFF:
            return T_UINT8, struct.pack('<B', v)
        if v <= 0xFFFF:
            return T_UINT16, struct.pack('<H', v)
        if v <= 0xFFFFFFFF:
            return T_UINT32, struct.pack('<I', v)
        if v <= 0xFFFFFFFFFFFFFFFF:
            return T_UINT64, struct.pack('<Q', v)
    else:
        if -0x80 <= v:
            return T_INT8, struct.pack('<b', v)
        if -0x8000 <= v:
            return T_INT16, struct.pack('<h', v)
        if -0x80000000 <= v:
            return T_INT32, struct.pack('<i', v)
        if -0x8000000000000000 <= v:
            return T_INT64, struct.pack('<q', v)
    raise TlvError('integer out of 64-bit range')


def _encode_bytes_kind(raw, kinds):
    if len(raw) <= 0xFF:
        return kinds[0], struct.pack('<B', len(raw)) + raw
    if len(raw) <= 0xFFFF:
        return kinds[1], struct.pack('<H', len(raw)) + raw
    if len(raw) <= 0xFFFFFFFF:
        return kinds[2], struct.pack('<I', len(raw)) + raw
    raise TlvError('string too long')


class _Array(list):
    pass


def array(items):
    """Mark a Python list to encode as a Matter array (plain lists encode as Matter lists)."""
    return _Array(items)


class _TaggedList(list):
    pass


def tagged_list(items):
    """Mark a sequence of (tag, value) pairs to encode as a tagged Matter list."""
    return _TaggedList(items)


def encode(value, tag=None, _depth=0):
    """Encode one value with an optional tag. Returns bytes."""
    if _depth > MAX_DEPTH:
        raise TlvError('nesting too deep')
    form, tagb = _tag_bytes(tag)
    if value is True or value is False:
        return bytes([form | (T_TRUE if value else T_FALSE)]) + tagb
    if value is None:
        return bytes([form | T_NULL]) + tagb
    if isinstance(value, int) and not isinstance(value, bool):
        etype, payload = _encode_int(value)
        return bytes([form | etype]) + tagb + payload
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TlvError('non-finite float refused')
        if struct.unpack('<f', struct.pack('<f', value))[0] == value:
            return bytes([form | T_FLOAT32]) + tagb + struct.pack('<f', value)
        return bytes([form | T_FLOAT64]) + tagb + struct.pack('<d', value)
    if isinstance(value, str):
        etype, payload = _encode_bytes_kind(value.encode('utf-8'), (T_UTF8_1, T_UTF8_2, T_UTF8_4))
        return bytes([form | etype]) + tagb + payload
    if isinstance(value, (bytes, bytearray)):
        etype, payload = _encode_bytes_kind(bytes(value), (T_BYTES_1, T_BYTES_2, T_BYTES_4))
        return bytes([form | etype]) + tagb + payload
    if isinstance(value, dict):
        out = bytearray(bytes([form | T_STRUCT]) + tagb)
        for k, v in value.items():
            if not isinstance(k, int) or isinstance(k, bool):
                raise TlvError('struct keys are context-tag ints')
            out += encode(v, tag=k, _depth=_depth + 1)
        return bytes(out) + bytes([T_END])
    if isinstance(value, _TaggedList):
        out = bytearray(bytes([form | T_LIST]) + tagb)
        for item in value:
            if not isinstance(item, tuple) or len(item) != 2:
                raise TlvError('tagged_list items must be (tag, value) pairs')
            k, v = item
            if k is not None and (not isinstance(k, int) or isinstance(k, bool)):
                raise TlvError('tagged_list tags must be None or context-tag ints')
            out += encode(v, tag=k, _depth=_depth + 1)
        return bytes(out) + bytes([T_END])
    if isinstance(value, (list, tuple)):
        out = bytearray(bytes([form | (T_ARRAY if isinstance(value, _Array) else T_LIST)]) + tagb)
        for v in value:
            out += encode(v, tag=None, _depth=_depth + 1)
        return bytes(out) + bytes([T_END])
    raise TlvError('cannot TLV-encode %s' % type(value).__name__)


def _read_tag(buf, pos):
    if pos >= len(buf):
        raise TlvError('truncated control byte')
    control = buf[pos]
    pos += 1
    form, etype = control & 0xE0, control & 0x1F
    sizes = {F_CONTEXT: 1, F_COMMON2: 2, F_COMMON4: 4, F_IMPLICIT2: 2, F_IMPLICIT4: 4,
             F_QUALIFIED6: 6, F_QUALIFIED8: 8}
    if form == F_ANON:
        return None, etype, pos
    if form not in sizes:
        raise TlvError('bad tag form')
    end = pos + sizes[form]
    if end > len(buf):
        raise TlvError('truncated tag')
    raw = bytes(buf[pos:end])
    names = {F_CONTEXT: 'context', F_COMMON2: 'common2', F_COMMON4: 'common4', F_IMPLICIT2: 'implicit2',
             F_IMPLICIT4: 'implicit4', F_QUALIFIED6: 'qualified6', F_QUALIFIED8: 'qualified8'}
    tag = ('context', raw[0]) if form == F_CONTEXT else (names[form], raw)
    return tag, etype, end


def _read_len(buf, pos, size):
    end = pos + size
    if end > len(buf):
        raise TlvError('truncated length')
    return int.from_bytes(bytes(buf[pos:end]), 'little'), end


def decode_one(buf, pos=0, _depth=0, preserve_list_tags=False):
    """Decode one element at pos. Returns (tag, value, next_pos)."""
    if _depth > MAX_DEPTH:
        raise TlvError('nesting too deep')
    if not isinstance(buf, (bytes, bytearray)) or len(buf) > MAX_BYTES:
        raise TlvError('document too large')
    tag, etype, pos = _read_tag(buf, pos)
    if etype == T_END:
        raise TlvError('stray end-of-container')

    def take(n):
        end = pos + n
        if end > len(buf):
            raise TlvError('truncated value')
        return bytes(buf[pos:end]), end

    if etype in (T_INT8, T_INT16, T_INT32, T_INT64):
        raw, pos = take(2 ** (etype - T_INT8))
        return tag, int.from_bytes(raw, 'little', signed=True), pos
    if etype in (T_UINT8, T_UINT16, T_UINT32, T_UINT64):
        raw, pos = take(2 ** (etype - T_UINT8))
        return tag, int.from_bytes(raw, 'little'), pos
    if etype == T_FALSE:
        return tag, False, pos
    if etype == T_TRUE:
        return tag, True, pos
    if etype == T_FLOAT32:
        raw, pos = take(4)
        return tag, struct.unpack('<f', raw)[0], pos
    if etype == T_FLOAT64:
        raw, pos = take(8)
        return tag, struct.unpack('<d', raw)[0], pos
    if etype == T_NULL:
        return tag, None, pos
    if etype in (T_UTF8_1, T_UTF8_2, T_UTF8_4, T_UTF8_8):
        ln, pos = _read_len(buf, pos, 2 ** (etype - T_UTF8_1))
        raw, pos = take(ln)
        try:
            return tag, raw.decode('utf-8'), pos
        except UnicodeDecodeError:
            raise TlvError('invalid UTF-8 string') from None
    if etype in (T_BYTES_1, T_BYTES_2, T_BYTES_4, T_BYTES_8):
        ln, pos = _read_len(buf, pos, 2 ** (etype - T_BYTES_1))
        raw, pos = take(ln)
        return tag, raw, pos
    if etype in (T_STRUCT, T_ARRAY, T_LIST):
        kind = {T_STRUCT: 'struct', T_ARRAY: 'array', T_LIST: 'list'}[etype]
        items = []
        while True:
            if pos >= len(buf):
                raise TlvError('unterminated container')
            if buf[pos] == T_END:
                return tag, (kind, items), pos + 1
            t, v, pos = decode_one(buf, pos, _depth + 1, preserve_list_tags=preserve_list_tags)
            items.append((t, v) if (kind == 'struct' or (kind == 'list' and preserve_list_tags)) else v)
    raise TlvError('reserved element type 0x%02x' % etype)


def decode_all(buf, preserve_list_tags=False):
    """Decode a whole document (exactly one top-level element, no trailing bytes)."""
    tag, value, pos = decode_one(buf, preserve_list_tags=preserve_list_tags)
    if pos != len(buf):
        raise TlvError('trailing bytes after the top-level element')
    return tag, value


# ---------------------------------------------------------------------------
# Phase 1 Framing: Session Parameters, PASE, CASE, NOC & Operational Dataset
# ---------------------------------------------------------------------------

_UINT16_MAX = 0xFFFF
_UINT32_MAX = 0xFFFFFFFF
_UINT64_MAX = 0xFFFFFFFFFFFFFFFF
MAX_OPERATIONAL_NODE_ID = 0xFFFFFFEFFFFFFFFF

# Session Parameter struct tags (Matter Core Spec §4.14.1.2 / §4.14.2.3)
TAG_SESSION_IDLE_INTERVAL = 1
TAG_SESSION_ACTIVE_INTERVAL = 2
TAG_SESSION_ACTIVE_THRESHOLD = 3
TAG_DATA_MODEL_REVISION = 4
TAG_INTERACTION_MODEL_REVISION = 5
TAG_SPECIFICATION_VERSION = 6
TAG_MAX_PATHS_PER_INVOKE = 7

# PASE tags (Matter Core Spec §4.14.1.2)
PASE_PBKDF_REQ_INITIATOR_RANDOM = 1
PASE_PBKDF_REQ_INITIATOR_SESSION_ID = 2
PASE_PBKDF_REQ_PASSCODE_ID = 3
PASE_PBKDF_REQ_HAS_PBKDF_PARAMS = 4
PASE_PBKDF_REQ_INITIATOR_SESSION_PARAMS = 5

PASE_PBKDF_RESP_INITIATOR_RANDOM = 1
PASE_PBKDF_RESP_RESPONDER_RANDOM = 2
PASE_PBKDF_RESP_RESPONDER_SESSION_ID = 3
PASE_PBKDF_RESP_PBKDF_PARAMS = 4
PASE_PBKDF_RESP_RESPONDER_SESSION_PARAMS = 5

PASE_PBKDF_PARAM_ITERATIONS = 1
PASE_PBKDF_PARAM_SALT = 2
PASE_PBKDF_MIN_ITERATIONS = 1000
PASE_PBKDF_MAX_ITERATIONS = 100000
PASE_PBKDF_MIN_SALT = 16
PASE_PBKDF_MAX_SALT = 32

PASE_PAKE1_PA = 1
PASE_PAKE2_PB = 1
PASE_PAKE2_CB = 2
PASE_PAKE3_CA = 1

# CASE tags (Matter Core Spec §4.14.2.3)
CASE_SIGMA1_INITIATOR_RANDOM = 1
CASE_SIGMA1_INITIATOR_SESSION_ID = 2
CASE_SIGMA1_DESTINATION_ID = 3
CASE_SIGMA1_INITIATOR_EPH_PUB_KEY = 4
CASE_SIGMA1_INITIATOR_SESSION_PARAMS = 5
CASE_SIGMA1_RESUMPTION_ID = 6
CASE_SIGMA1_INITIATOR_RESUME_MIC = 7

CASE_SIGMA2_RESPONDER_RANDOM = 1
CASE_SIGMA2_RESPONDER_SESSION_ID = 2
CASE_SIGMA2_RESPONDER_EPH_PUB_KEY = 3
CASE_SIGMA2_ENCRYPTED2 = 4
CASE_SIGMA2_RESPONDER_SESSION_PARAMS = 5

CASE_SIGMA3_ENCRYPTED3 = 1

# Matter TLV Certificate / NOC tags (Matter Core Spec §6.5)
CERT_TAG_SERIAL_NUM = 1
CERT_TAG_SIG_ALGO = 2
CERT_TAG_ISSUER = 3
CERT_TAG_NOT_BEFORE = 4
CERT_TAG_NOT_AFTER = 5
CERT_TAG_SUBJECT = 6
CERT_TAG_PUB_KEY_ALGO = 7
CERT_TAG_EC_CURVE_ID = 8
CERT_TAG_EC_PUB_KEY = 9
CERT_TAG_EXTENSIONS = 10
CERT_TAG_SIGNATURE = 11

DN_TAG_NODE_ID = 17
DN_TAG_ICAC_ID = 19
DN_TAG_RCAC_ID = 20
DN_TAG_FABRIC_ID = 21
DN_TAG_NOC_CAT = 22

CERT_EXT_BASIC_CONSTRAINTS = 1
CERT_EXT_KEY_USAGE = 2
CERT_EXT_EXTENDED_KEY_USAGE = 3
CERT_EXT_SUBJECT_KEY_ID = 4
CERT_EXT_AUTHORITY_KEY_ID = 5

CERT_SIG_ALGO_ECDSA_SHA256 = 1
CERT_PUB_KEY_ALGO_EC = 1
CERT_EC_CURVE_PRIME256V1 = 1

# Operational Dataset / Fabric metadata tags
OPDS_TAG_FABRIC_ID = 1
OPDS_TAG_NODE_ID = 2
OPDS_TAG_ROOT_PUBLIC_KEY = 3
OPDS_TAG_VENDOR_ID = 4
OPDS_TAG_LABEL = 5
OPDS_TAG_IPK = 6
OPDS_TAG_NOC = 7
OPDS_TAG_RCAC = 8
OPDS_TAG_ICAC = 9
OPDS_TAG_CASE_ADMIN_SUBJECT = 10
OPDS_TAG_FABRIC_INDEX = 11


def _require(fields, tag, name):
    if tag not in fields:
        raise TlvError('missing mandatory field %s (tag %d)' % (name, tag))
    return fields[tag]


def _check_uint(val, max_val, name, min_val=0):
    if isinstance(val, bool) or not isinstance(val, int) or not (min_val <= val <= max_val):
        raise TlvError('%s must be an int in %d..%d' % (name, min_val, max_val))
    return val


def _check_bool(val, name):
    if not isinstance(val, bool):
        raise TlvError('%s must be a bool' % name)
    return val


def _check_bytes(val, name, *, exact=None, min_len=0, max_len=None):
    if not isinstance(val, (bytes, bytearray)):
        raise TlvError('%s must be bytes' % name)
    raw = bytes(val)
    if exact is not None and len(raw) != exact:
        raise TlvError('%s must be exactly %d bytes' % (name, exact))
    if len(raw) < min_len or (max_len is not None and len(raw) > max_len):
        raise TlvError('%s length out of range' % name)
    return raw


def _check_str(val, name, *, max_utf8=None):
    if not isinstance(val, str):
        raise TlvError('%s must be a str' % name)
    if max_utf8 is not None and len(val.encode('utf-8')) > max_utf8:
        raise TlvError('%s exceeds %d UTF-8 bytes' % (name, max_utf8))
    return val


def _struct_to_dict(val, name):
    if not (isinstance(val, tuple) and len(val) == 2 and val[0] == 'struct'):
        raise TlvError('%s must be a TLV struct' % name)
    out = {}
    for t, v in val[1]:
        if not (isinstance(t, tuple) and len(t) == 2 and t[0] == 'context'):
            raise TlvError('%s contains non-context tag' % name)
        if t[1] in out:
            raise TlvError('%s contains duplicate context tag %d' % (name, t[1]))
        out[t[1]] = v
    return out


def _decode_struct(buf, name, *, preserve_list_tags=False):
    tag, val = decode_all(buf, preserve_list_tags=preserve_list_tags)
    if tag is not None:
        raise TlvError('%s must be an anonymous top-level struct' % name)
    return _struct_to_dict(val, name)


def _tagged_list_items(val, name):
    if not (isinstance(val, tuple) and len(val) == 2 and val[0] == 'list'):
        raise TlvError('%s must be a TLV list' % name)
    out = []
    for item in val[1]:
        if not (isinstance(item, tuple) and len(item) == 2):
            raise TlvError('%s contains malformed list item' % name)
        t, v = item
        if not (isinstance(t, tuple) and len(t) == 2 and t[0] == 'context'):
            raise TlvError('%s contains non-context list tag' % name)
        out.append((t[1], v))
    return out


@dataclass(frozen=True)
class SessionParams:
    idle_interval: int | None = None
    active_interval: int | None = None
    active_threshold: int | None = None
    data_model_revision: int | None = None
    interaction_model_revision: int | None = None
    specification_version: int | None = None
    max_paths_per_invoke: int | None = None

    def to_tlv_dict(self) -> dict[int, int]:
        out: dict[int, int] = {}
        spec = (
            (TAG_SESSION_IDLE_INTERVAL, self.idle_interval, _UINT32_MAX, 'idle_interval'),
            (TAG_SESSION_ACTIVE_INTERVAL, self.active_interval, _UINT32_MAX, 'active_interval'),
            (TAG_SESSION_ACTIVE_THRESHOLD, self.active_threshold, _UINT16_MAX, 'active_threshold'),
            (TAG_DATA_MODEL_REVISION, self.data_model_revision, _UINT16_MAX, 'data_model_revision'),
            (TAG_INTERACTION_MODEL_REVISION, self.interaction_model_revision, _UINT16_MAX, 'interaction_model_revision'),
            (TAG_SPECIFICATION_VERSION, self.specification_version, _UINT32_MAX, 'specification_version'),
            (TAG_MAX_PATHS_PER_INVOKE, self.max_paths_per_invoke, _UINT16_MAX, 'max_paths_per_invoke'),
        )
        for tag, val, limit, name in spec:
            if val is not None:
                out[tag] = _check_uint(val, limit, name)
        return out

    @classmethod
    def from_tlv_value(cls, val) -> SessionParams:
        fields = _struct_to_dict(val, 'SessionParams')
        return cls(
            idle_interval=_check_uint(fields[TAG_SESSION_IDLE_INTERVAL], _UINT32_MAX, 'idle_interval')
            if TAG_SESSION_IDLE_INTERVAL in fields else None,
            active_interval=_check_uint(fields[TAG_SESSION_ACTIVE_INTERVAL], _UINT32_MAX, 'active_interval')
            if TAG_SESSION_ACTIVE_INTERVAL in fields else None,
            active_threshold=_check_uint(fields[TAG_SESSION_ACTIVE_THRESHOLD], _UINT16_MAX, 'active_threshold')
            if TAG_SESSION_ACTIVE_THRESHOLD in fields else None,
            data_model_revision=_check_uint(fields[TAG_DATA_MODEL_REVISION], _UINT16_MAX, 'data_model_revision')
            if TAG_DATA_MODEL_REVISION in fields else None,
            interaction_model_revision=_check_uint(fields[TAG_INTERACTION_MODEL_REVISION], _UINT16_MAX, 'interaction_model_revision')
            if TAG_INTERACTION_MODEL_REVISION in fields else None,
            specification_version=_check_uint(fields[TAG_SPECIFICATION_VERSION], _UINT32_MAX, 'specification_version')
            if TAG_SPECIFICATION_VERSION in fields else None,
            max_paths_per_invoke=_check_uint(fields[TAG_MAX_PATHS_PER_INVOKE], _UINT16_MAX, 'max_paths_per_invoke')
            if TAG_MAX_PATHS_PER_INVOKE in fields else None,
        )


@dataclass(frozen=True)
class PBKDFParams:
    iterations: int
    salt: bytes

    def to_tlv_dict(self) -> dict[int, object]:
        return {
            PASE_PBKDF_PARAM_ITERATIONS: _check_uint(
                self.iterations, PASE_PBKDF_MAX_ITERATIONS, 'iterations', min_val=PASE_PBKDF_MIN_ITERATIONS
            ),
            PASE_PBKDF_PARAM_SALT: _check_bytes(
                self.salt, 'salt', min_len=PASE_PBKDF_MIN_SALT, max_len=PASE_PBKDF_MAX_SALT
            ),
        }

    @classmethod
    def from_tlv_value(cls, val) -> PBKDFParams:
        fields = _struct_to_dict(val, 'PBKDFParams')
        return cls(
            iterations=_check_uint(
                _require(fields, PASE_PBKDF_PARAM_ITERATIONS, 'iterations'),
                PASE_PBKDF_MAX_ITERATIONS,
                'iterations',
                min_val=PASE_PBKDF_MIN_ITERATIONS,
            ),
            salt=_check_bytes(
                _require(fields, PASE_PBKDF_PARAM_SALT, 'salt'),
                'salt',
                min_len=PASE_PBKDF_MIN_SALT,
                max_len=PASE_PBKDF_MAX_SALT,
            ),
        )


@dataclass(frozen=True)
class PBKDFParamRequest:
    initiator_random: bytes
    initiator_session_id: int
    passcode_id: int = 0
    has_pbkdf_parameters: bool = False
    initiator_session_params: SessionParams | None = None

    def encode(self) -> bytes:
        body: dict[int, object] = {
            PASE_PBKDF_REQ_INITIATOR_RANDOM: _check_bytes(self.initiator_random, 'initiator_random', exact=32),
            PASE_PBKDF_REQ_INITIATOR_SESSION_ID: _check_uint(self.initiator_session_id, _UINT16_MAX, 'initiator_session_id'),
            PASE_PBKDF_REQ_PASSCODE_ID: _check_uint(self.passcode_id, _UINT16_MAX, 'passcode_id'),
            PASE_PBKDF_REQ_HAS_PBKDF_PARAMS: _check_bool(self.has_pbkdf_parameters, 'has_pbkdf_parameters'),
        }
        if self.initiator_session_params is not None:
            if not isinstance(self.initiator_session_params, SessionParams):
                raise TlvError('initiator_session_params must be SessionParams')
            body[PASE_PBKDF_REQ_INITIATOR_SESSION_PARAMS] = self.initiator_session_params.to_tlv_dict()
        return encode(body)

    @classmethod
    def decode(cls, buf: bytes) -> PBKDFParamRequest:
        fields = _decode_struct(buf, 'PBKDFParamRequest')
        params = (
            SessionParams.from_tlv_value(fields[PASE_PBKDF_REQ_INITIATOR_SESSION_PARAMS])
            if PASE_PBKDF_REQ_INITIATOR_SESSION_PARAMS in fields else None
        )
        return cls(
            initiator_random=_check_bytes(_require(fields, PASE_PBKDF_REQ_INITIATOR_RANDOM, 'initiator_random'), 'initiator_random', exact=32),
            initiator_session_id=_check_uint(_require(fields, PASE_PBKDF_REQ_INITIATOR_SESSION_ID, 'initiator_session_id'), _UINT16_MAX, 'initiator_session_id'),
            passcode_id=_check_uint(_require(fields, PASE_PBKDF_REQ_PASSCODE_ID, 'passcode_id'), _UINT16_MAX, 'passcode_id'),
            has_pbkdf_parameters=_check_bool(_require(fields, PASE_PBKDF_REQ_HAS_PBKDF_PARAMS, 'has_pbkdf_parameters'), 'has_pbkdf_parameters'),
            initiator_session_params=params,
        )


@dataclass(frozen=True)
class PBKDFParamResponse:
    initiator_random: bytes
    responder_random: bytes
    responder_session_id: int
    pbkdf_parameters: PBKDFParams | None = None
    responder_session_params: SessionParams | None = None

    def encode(self) -> bytes:
        body: dict[int, object] = {
            PASE_PBKDF_RESP_INITIATOR_RANDOM: _check_bytes(self.initiator_random, 'initiator_random', exact=32),
            PASE_PBKDF_RESP_RESPONDER_RANDOM: _check_bytes(self.responder_random, 'responder_random', exact=32),
            PASE_PBKDF_RESP_RESPONDER_SESSION_ID: _check_uint(self.responder_session_id, _UINT16_MAX, 'responder_session_id'),
        }
        if self.pbkdf_parameters is not None:
            if not isinstance(self.pbkdf_parameters, PBKDFParams):
                raise TlvError('pbkdf_parameters must be PBKDFParams')
            body[PASE_PBKDF_RESP_PBKDF_PARAMS] = self.pbkdf_parameters.to_tlv_dict()
        if self.responder_session_params is not None:
            if not isinstance(self.responder_session_params, SessionParams):
                raise TlvError('responder_session_params must be SessionParams')
            body[PASE_PBKDF_RESP_RESPONDER_SESSION_PARAMS] = self.responder_session_params.to_tlv_dict()
        return encode(body)

    @classmethod
    def decode(cls, buf: bytes) -> PBKDFParamResponse:
        fields = _decode_struct(buf, 'PBKDFParamResponse')
        pbkdf = (
            PBKDFParams.from_tlv_value(fields[PASE_PBKDF_RESP_PBKDF_PARAMS])
            if PASE_PBKDF_RESP_PBKDF_PARAMS in fields else None
        )
        params = (
            SessionParams.from_tlv_value(fields[PASE_PBKDF_RESP_RESPONDER_SESSION_PARAMS])
            if PASE_PBKDF_RESP_RESPONDER_SESSION_PARAMS in fields else None
        )
        return cls(
            initiator_random=_check_bytes(_require(fields, PASE_PBKDF_RESP_INITIATOR_RANDOM, 'initiator_random'), 'initiator_random', exact=32),
            responder_random=_check_bytes(_require(fields, PASE_PBKDF_RESP_RESPONDER_RANDOM, 'responder_random'), 'responder_random', exact=32),
            responder_session_id=_check_uint(_require(fields, PASE_PBKDF_RESP_RESPONDER_SESSION_ID, 'responder_session_id'), _UINT16_MAX, 'responder_session_id'),
            pbkdf_parameters=pbkdf,
            responder_session_params=params,
        )


@dataclass(frozen=True)
class Pake1:
    pA: bytes

    def encode(self) -> bytes:
        return encode({PASE_PAKE1_PA: _check_bytes(self.pA, 'pA', exact=65)})

    @classmethod
    def decode(cls, buf: bytes) -> Pake1:
        fields = _decode_struct(buf, 'Pake1')
        return cls(pA=_check_bytes(_require(fields, PASE_PAKE1_PA, 'pA'), 'pA', exact=65))


@dataclass(frozen=True)
class Pake2:
    pB: bytes
    cB: bytes

    def encode(self) -> bytes:
        return encode({
            PASE_PAKE2_PB: _check_bytes(self.pB, 'pB', exact=65),
            PASE_PAKE2_CB: _check_bytes(self.cB, 'cB', exact=32),
        })

    @classmethod
    def decode(cls, buf: bytes) -> Pake2:
        fields = _decode_struct(buf, 'Pake2')
        return cls(
            pB=_check_bytes(_require(fields, PASE_PAKE2_PB, 'pB'), 'pB', exact=65),
            cB=_check_bytes(_require(fields, PASE_PAKE2_CB, 'cB'), 'cB', exact=32),
        )


@dataclass(frozen=True)
class Pake3:
    cA: bytes

    def encode(self) -> bytes:
        return encode({PASE_PAKE3_CA: _check_bytes(self.cA, 'cA', exact=32)})

    @classmethod
    def decode(cls, buf: bytes) -> Pake3:
        fields = _decode_struct(buf, 'Pake3')
        return cls(cA=_check_bytes(_require(fields, PASE_PAKE3_CA, 'cA'), 'cA', exact=32))


@dataclass(frozen=True)
class Sigma1:
    initiator_random: bytes
    initiator_session_id: int
    destination_id: bytes
    initiator_eph_pub_key: bytes
    initiator_session_params: SessionParams | None = None
    resumption_id: bytes | None = None
    initiator_resume_mic: bytes | None = None

    def encode(self) -> bytes:
        if (self.resumption_id is None) != (self.initiator_resume_mic is None):
            raise TlvError('resumption_id and initiator_resume_mic must appear together')
        body: dict[int, object] = {
            CASE_SIGMA1_INITIATOR_RANDOM: _check_bytes(self.initiator_random, 'initiator_random', exact=32),
            CASE_SIGMA1_INITIATOR_SESSION_ID: _check_uint(self.initiator_session_id, _UINT16_MAX, 'initiator_session_id'),
            CASE_SIGMA1_DESTINATION_ID: _check_bytes(self.destination_id, 'destination_id', exact=32),
            CASE_SIGMA1_INITIATOR_EPH_PUB_KEY: _check_bytes(self.initiator_eph_pub_key, 'initiator_eph_pub_key', exact=65),
        }
        if self.initiator_session_params is not None:
            if not isinstance(self.initiator_session_params, SessionParams):
                raise TlvError('initiator_session_params must be SessionParams')
            body[CASE_SIGMA1_INITIATOR_SESSION_PARAMS] = self.initiator_session_params.to_tlv_dict()
        if self.resumption_id is not None and self.initiator_resume_mic is not None:
            body[CASE_SIGMA1_RESUMPTION_ID] = _check_bytes(self.resumption_id, 'resumption_id', exact=16)
            body[CASE_SIGMA1_INITIATOR_RESUME_MIC] = _check_bytes(self.initiator_resume_mic, 'initiator_resume_mic', exact=16)
        return encode(body)

    @classmethod
    def decode(cls, buf: bytes) -> Sigma1:
        fields = _decode_struct(buf, 'Sigma1')
        has_rid = CASE_SIGMA1_RESUMPTION_ID in fields
        has_mic = CASE_SIGMA1_INITIATOR_RESUME_MIC in fields
        if has_rid != has_mic:
            raise TlvError('resumption_id and initiator_resume_mic must appear together')
        params = (
            SessionParams.from_tlv_value(fields[CASE_SIGMA1_INITIATOR_SESSION_PARAMS])
            if CASE_SIGMA1_INITIATOR_SESSION_PARAMS in fields else None
        )
        return cls(
            initiator_random=_check_bytes(_require(fields, CASE_SIGMA1_INITIATOR_RANDOM, 'initiator_random'), 'initiator_random', exact=32),
            initiator_session_id=_check_uint(_require(fields, CASE_SIGMA1_INITIATOR_SESSION_ID, 'initiator_session_id'), _UINT16_MAX, 'initiator_session_id'),
            destination_id=_check_bytes(_require(fields, CASE_SIGMA1_DESTINATION_ID, 'destination_id'), 'destination_id', exact=32),
            initiator_eph_pub_key=_check_bytes(_require(fields, CASE_SIGMA1_INITIATOR_EPH_PUB_KEY, 'initiator_eph_pub_key'), 'initiator_eph_pub_key', exact=65),
            initiator_session_params=params,
            resumption_id=_check_bytes(fields[CASE_SIGMA1_RESUMPTION_ID], 'resumption_id', exact=16) if has_rid else None,
            initiator_resume_mic=_check_bytes(fields[CASE_SIGMA1_INITIATOR_RESUME_MIC], 'initiator_resume_mic', exact=16) if has_mic else None,
        )


@dataclass(frozen=True)
class Sigma2:
    responder_random: bytes
    responder_session_id: int
    responder_eph_pub_key: bytes
    encrypted2: bytes
    responder_session_params: SessionParams | None = None

    def encode(self) -> bytes:
        body: dict[int, object] = {
            CASE_SIGMA2_RESPONDER_RANDOM: _check_bytes(self.responder_random, 'responder_random', exact=32),
            CASE_SIGMA2_RESPONDER_SESSION_ID: _check_uint(self.responder_session_id, _UINT16_MAX, 'responder_session_id'),
            CASE_SIGMA2_RESPONDER_EPH_PUB_KEY: _check_bytes(self.responder_eph_pub_key, 'responder_eph_pub_key', exact=65),
            CASE_SIGMA2_ENCRYPTED2: _check_bytes(self.encrypted2, 'encrypted2', min_len=1),
        }
        if self.responder_session_params is not None:
            if not isinstance(self.responder_session_params, SessionParams):
                raise TlvError('responder_session_params must be SessionParams')
            body[CASE_SIGMA2_RESPONDER_SESSION_PARAMS] = self.responder_session_params.to_tlv_dict()
        return encode(body)

    @classmethod
    def decode(cls, buf: bytes) -> Sigma2:
        fields = _decode_struct(buf, 'Sigma2')
        params = (
            SessionParams.from_tlv_value(fields[CASE_SIGMA2_RESPONDER_SESSION_PARAMS])
            if CASE_SIGMA2_RESPONDER_SESSION_PARAMS in fields else None
        )
        return cls(
            responder_random=_check_bytes(_require(fields, CASE_SIGMA2_RESPONDER_RANDOM, 'responder_random'), 'responder_random', exact=32),
            responder_session_id=_check_uint(_require(fields, CASE_SIGMA2_RESPONDER_SESSION_ID, 'responder_session_id'), _UINT16_MAX, 'responder_session_id'),
            responder_eph_pub_key=_check_bytes(_require(fields, CASE_SIGMA2_RESPONDER_EPH_PUB_KEY, 'responder_eph_pub_key'), 'responder_eph_pub_key', exact=65),
            encrypted2=_check_bytes(_require(fields, CASE_SIGMA2_ENCRYPTED2, 'encrypted2'), 'encrypted2', min_len=1),
            responder_session_params=params,
        )


@dataclass(frozen=True)
class Sigma3:
    encrypted3: bytes

    def encode(self) -> bytes:
        return encode({CASE_SIGMA3_ENCRYPTED3: _check_bytes(self.encrypted3, 'encrypted3', min_len=1)})

    @classmethod
    def decode(cls, buf: bytes) -> Sigma3:
        fields = _decode_struct(buf, 'Sigma3')
        return cls(encrypted3=_check_bytes(_require(fields, CASE_SIGMA3_ENCRYPTED3, 'encrypted3'), 'encrypted3', min_len=1))


def build_noc_tlv(
    *,
    serial_num: bytes,
    fabric_id: int,
    node_id: int,
    not_before: int,
    not_after: int,
    ec_pub_key: bytes,
    signature: bytes,
    issuer_rcac_id: int | None = None,
    issuer_icac_id: int | None = None,
    noc_cats: list[int] | tuple[int, ...] = (),
    subject_key_id: bytes | None = None,
    authority_key_id: bytes | None = None,
    sig_algo: int = CERT_SIG_ALGO_ECDSA_SHA256,
    pub_key_algo: int = CERT_PUB_KEY_ALGO_EC,
    ec_curve_id: int = CERT_EC_CURVE_PRIME256V1,
) -> bytes:
    """Build a Matter TLV-encoded Node Operational Certificate (NOC)."""
    if (issuer_rcac_id is None) == (issuer_icac_id is None):
        raise TlvError('exactly one of issuer_rcac_id or issuer_icac_id must be set')
    if sig_algo != CERT_SIG_ALGO_ECDSA_SHA256:
        raise TlvError('unsupported sig_algo')
    if pub_key_algo != CERT_PUB_KEY_ALGO_EC:
        raise TlvError('unsupported pub_key_algo')
    if ec_curve_id != CERT_EC_CURVE_PRIME256V1:
        raise TlvError('unsupported ec_curve_id')

    serial_b = _check_bytes(serial_num, 'serial_num', min_len=1, max_len=20)
    fid = _check_uint(fabric_id, _UINT64_MAX, 'fabric_id', min_val=1)
    nid = _check_uint(node_id, MAX_OPERATIONAL_NODE_ID, 'node_id', min_val=1)
    nb = _check_uint(not_before, _UINT32_MAX, 'not_before')
    na = _check_uint(not_after, _UINT32_MAX, 'not_after')
    if na != 0 and na < nb:
        raise TlvError('not_after must be 0 or >= not_before')
    pub_b = _check_bytes(ec_pub_key, 'ec_pub_key', exact=65)
    sig_b = _check_bytes(signature, 'signature', exact=64)

    if not isinstance(noc_cats, (list, tuple)) or len(noc_cats) > 3:
        raise TlvError('noc_cats must be a sequence of at most 3 uint32 values')
    cats = [_check_uint(c, _UINT32_MAX, 'noc_cat', min_val=1) for c in noc_cats]

    issuer_dn = (
        [(DN_TAG_RCAC_ID, _check_uint(issuer_rcac_id, _UINT64_MAX, 'issuer_rcac_id'))]
        if issuer_rcac_id is not None
        else [(DN_TAG_ICAC_ID, _check_uint(issuer_icac_id, _UINT64_MAX, 'issuer_icac_id'))]
    )
    subject_dn: list[tuple[int, int]] = [(DN_TAG_FABRIC_ID, fid), (DN_TAG_NODE_ID, nid)]
    subject_dn.extend((DN_TAG_NOC_CAT, c) for c in cats)

    exts: list[tuple[int, object]] = [
        (CERT_EXT_BASIC_CONSTRAINTS, {1: False}),
        (CERT_EXT_KEY_USAGE, 0x0001),
        (CERT_EXT_EXTENDED_KEY_USAGE, array([2, 1])),
    ]
    if subject_key_id is not None:
        exts.append((CERT_EXT_SUBJECT_KEY_ID, _check_bytes(subject_key_id, 'subject_key_id', exact=20)))
    if authority_key_id is not None:
        exts.append((CERT_EXT_AUTHORITY_KEY_ID, _check_bytes(authority_key_id, 'authority_key_id', exact=20)))

    return encode({
        CERT_TAG_SERIAL_NUM: serial_b,
        CERT_TAG_SIG_ALGO: sig_algo,
        CERT_TAG_ISSUER: tagged_list(issuer_dn),
        CERT_TAG_NOT_BEFORE: nb,
        CERT_TAG_NOT_AFTER: na,
        CERT_TAG_SUBJECT: tagged_list(subject_dn),
        CERT_TAG_PUB_KEY_ALGO: pub_key_algo,
        CERT_TAG_EC_CURVE_ID: ec_curve_id,
        CERT_TAG_EC_PUB_KEY: pub_b,
        CERT_TAG_EXTENSIONS: tagged_list(exts),
        CERT_TAG_SIGNATURE: sig_b,
    })


def parse_noc_tlv(buf: bytes) -> dict[str, object]:
    """Parse and validate a Matter TLV-encoded Node Operational Certificate (NOC)."""
    fields = _decode_struct(buf, 'NOC', preserve_list_tags=True)
    serial_b = _check_bytes(_require(fields, CERT_TAG_SERIAL_NUM, 'serial_num'), 'serial_num', min_len=1, max_len=20)
    sig_algo = _check_uint(_require(fields, CERT_TAG_SIG_ALGO, 'sig_algo'), 0xFF, 'sig_algo')
    if sig_algo != CERT_SIG_ALGO_ECDSA_SHA256:
        raise TlvError('unsupported sig_algo')
    pub_key_algo = _check_uint(_require(fields, CERT_TAG_PUB_KEY_ALGO, 'pub_key_algo'), 0xFF, 'pub_key_algo')
    if pub_key_algo != CERT_PUB_KEY_ALGO_EC:
        raise TlvError('unsupported pub_key_algo')
    ec_curve_id = _check_uint(_require(fields, CERT_TAG_EC_CURVE_ID, 'ec_curve_id'), 0xFF, 'ec_curve_id')
    if ec_curve_id != CERT_EC_CURVE_PRIME256V1:
        raise TlvError('unsupported ec_curve_id')

    nb = _check_uint(_require(fields, CERT_TAG_NOT_BEFORE, 'not_before'), _UINT32_MAX, 'not_before')
    na = _check_uint(_require(fields, CERT_TAG_NOT_AFTER, 'not_after'), _UINT32_MAX, 'not_after')
    if na != 0 and na < nb:
        raise TlvError('not_after must be 0 or >= not_before')
    pub_b = _check_bytes(_require(fields, CERT_TAG_EC_PUB_KEY, 'ec_pub_key'), 'ec_pub_key', exact=65)
    sig_b = _check_bytes(_require(fields, CERT_TAG_SIGNATURE, 'signature'), 'signature', exact=64)

    issuer_rcac_id = None
    issuer_icac_id = None
    for tag, val in _tagged_list_items(_require(fields, CERT_TAG_ISSUER, 'issuer'), 'noc.issuer'):
        if tag == DN_TAG_RCAC_ID:
            if issuer_rcac_id is not None:
                raise TlvError('duplicate issuer_rcac_id')
            issuer_rcac_id = _check_uint(val, _UINT64_MAX, 'issuer_rcac_id')
        elif tag == DN_TAG_ICAC_ID:
            if issuer_icac_id is not None:
                raise TlvError('duplicate issuer_icac_id')
            issuer_icac_id = _check_uint(val, _UINT64_MAX, 'issuer_icac_id')
    if (issuer_rcac_id is None) == (issuer_icac_id is None):
        raise TlvError('NOC issuer must contain exactly one of rcac_id or icac_id')

    fabric_id = None
    node_id = None
    noc_cats: list[int] = []
    for tag, val in _tagged_list_items(_require(fields, CERT_TAG_SUBJECT, 'subject'), 'noc.subject'):
        if tag == DN_TAG_FABRIC_ID:
            if fabric_id is not None:
                raise TlvError('duplicate fabric_id in NOC subject')
            fabric_id = _check_uint(val, _UINT64_MAX, 'fabric_id', min_val=1)
        elif tag == DN_TAG_NODE_ID:
            if node_id is not None:
                raise TlvError('duplicate node_id in NOC subject')
            node_id = _check_uint(val, MAX_OPERATIONAL_NODE_ID, 'node_id', min_val=1)
        elif tag == DN_TAG_NOC_CAT:
            noc_cats.append(_check_uint(val, _UINT32_MAX, 'noc_cat', min_val=1))
    if fabric_id is None or node_id is None:
        raise TlvError('NOC subject must contain fabric_id and node_id')
    if len(noc_cats) > 3:
        raise TlvError('NOC subject cannot contain more than 3 CATs')

    subject_key_id = None
    authority_key_id = None
    seen_ext: set[int] = set()
    for tag, val in _tagged_list_items(_require(fields, CERT_TAG_EXTENSIONS, 'extensions'), 'noc.extensions'):
        if tag in seen_ext:
            raise TlvError('duplicate NOC extension tag %d' % tag)
        seen_ext.add(tag)
        if tag == CERT_EXT_BASIC_CONSTRAINTS:
            bc = _struct_to_dict(val, 'noc.basic_constraints')
            if _check_bool(_require(bc, 1, 'is_ca'), 'is_ca'):
                raise TlvError('NOC basic_constraints.is_ca must be False')
        elif tag == CERT_EXT_SUBJECT_KEY_ID:
            subject_key_id = _check_bytes(val, 'subject_key_id', exact=20)
        elif tag == CERT_EXT_AUTHORITY_KEY_ID:
            authority_key_id = _check_bytes(val, 'authority_key_id', exact=20)

    return {
        'serial_num': serial_b,
        'sig_algo': sig_algo,
        'issuer_rcac_id': issuer_rcac_id,
        'issuer_icac_id': issuer_icac_id,
        'fabric_id': fabric_id,
        'node_id': node_id,
        'noc_cats': noc_cats,
        'not_before': nb,
        'not_after': na,
        'pub_key_algo': pub_key_algo,
        'ec_curve_id': ec_curve_id,
        'ec_pub_key': pub_b,
        'subject_key_id': subject_key_id,
        'authority_key_id': authority_key_id,
        'signature': sig_b,
    }


def build_operational_dataset_tlv(
    *,
    fabric_id: int,
    node_id: int,
    root_public_key: bytes,
    vendor_id: int,
    label: str | None = None,
    ipk: bytes | None = None,
    noc: bytes | None = None,
    rcac: bytes | None = None,
    icac: bytes | None = None,
    case_admin_subject: int | None = None,
    fabric_index: int | None = None,
) -> bytes:
    """Build a Matter Fabric/Operational Dataset TLV struct with credential consistency checks."""
    fid = _check_uint(fabric_id, _UINT64_MAX, 'fabric_id', min_val=1)
    nid = _check_uint(node_id, MAX_OPERATIONAL_NODE_ID, 'node_id', min_val=1)
    body: dict[int, object] = {
        OPDS_TAG_FABRIC_ID: fid,
        OPDS_TAG_NODE_ID: nid,
        OPDS_TAG_ROOT_PUBLIC_KEY: _check_bytes(root_public_key, 'root_public_key', exact=65),
        OPDS_TAG_VENDOR_ID: _check_uint(vendor_id, _UINT16_MAX, 'vendor_id'),
    }
    if label is not None:
        body[OPDS_TAG_LABEL] = _check_str(label, 'label', max_utf8=32)
    if ipk is not None:
        body[OPDS_TAG_IPK] = _check_bytes(ipk, 'ipk', exact=16)
    if noc is not None:
        noc_b = _check_bytes(noc, 'noc', min_len=1)
        parsed_noc = parse_noc_tlv(noc_b)
        if parsed_noc['fabric_id'] != fid or parsed_noc['node_id'] != nid:
            raise TlvError('noc fabric_id/node_id does not match operational dataset')
        body[OPDS_TAG_NOC] = noc_b
    if rcac is not None:
        rcac_b = _check_bytes(rcac, 'rcac', min_len=1)
        _decode_struct(rcac_b, 'rcac', preserve_list_tags=True)
        body[OPDS_TAG_RCAC] = rcac_b
    if icac is not None:
        icac_b = _check_bytes(icac, 'icac', min_len=1)
        _decode_struct(icac_b, 'icac', preserve_list_tags=True)
        body[OPDS_TAG_ICAC] = icac_b
    if case_admin_subject is not None:
        body[OPDS_TAG_CASE_ADMIN_SUBJECT] = _check_uint(case_admin_subject, _UINT64_MAX, 'case_admin_subject', min_val=1)
    if fabric_index is not None:
        body[OPDS_TAG_FABRIC_INDEX] = _check_uint(fabric_index, 254, 'fabric_index', min_val=1)
    return encode(body)


def parse_operational_dataset_tlv(buf: bytes) -> dict[str, object]:
    """Parse and validate a Matter Fabric/Operational Dataset TLV struct."""
    fields = _decode_struct(buf, 'OperationalDataset')
    fid = _check_uint(_require(fields, OPDS_TAG_FABRIC_ID, 'fabric_id'), _UINT64_MAX, 'fabric_id', min_val=1)
    nid = _check_uint(_require(fields, OPDS_TAG_NODE_ID, 'node_id'), MAX_OPERATIONAL_NODE_ID, 'node_id', min_val=1)
    root_pk = _check_bytes(_require(fields, OPDS_TAG_ROOT_PUBLIC_KEY, 'root_public_key'), 'root_public_key', exact=65)
    vid = _check_uint(_require(fields, OPDS_TAG_VENDOR_ID, 'vendor_id'), _UINT16_MAX, 'vendor_id')

    label = _check_str(fields[OPDS_TAG_LABEL], 'label', max_utf8=32) if OPDS_TAG_LABEL in fields else None
    ipk = _check_bytes(fields[OPDS_TAG_IPK], 'ipk', exact=16) if OPDS_TAG_IPK in fields else None
    noc = None
    if OPDS_TAG_NOC in fields:
        noc = _check_bytes(fields[OPDS_TAG_NOC], 'noc', min_len=1)
        parsed_noc = parse_noc_tlv(noc)
        if parsed_noc['fabric_id'] != fid or parsed_noc['node_id'] != nid:
            raise TlvError('noc fabric_id/node_id does not match operational dataset')
    rcac = None
    if OPDS_TAG_RCAC in fields:
        rcac = _check_bytes(fields[OPDS_TAG_RCAC], 'rcac', min_len=1)
        _decode_struct(rcac, 'rcac', preserve_list_tags=True)
    icac = None
    if OPDS_TAG_ICAC in fields:
        icac = _check_bytes(fields[OPDS_TAG_ICAC], 'icac', min_len=1)
        _decode_struct(icac, 'icac', preserve_list_tags=True)
    admin_subj = (
        _check_uint(fields[OPDS_TAG_CASE_ADMIN_SUBJECT], _UINT64_MAX, 'case_admin_subject', min_val=1)
        if OPDS_TAG_CASE_ADMIN_SUBJECT in fields else None
    )
    fidx = (
        _check_uint(fields[OPDS_TAG_FABRIC_INDEX], 254, 'fabric_index', min_val=1)
        if OPDS_TAG_FABRIC_INDEX in fields else None
    )
    return {
        'fabric_id': fid,
        'node_id': nid,
        'root_public_key': root_pk,
        'vendor_id': vid,
        'label': label,
        'ipk': ipk,
        'noc': noc,
        'rcac': rcac,
        'icac': icac,
        'case_admin_subject': admin_subj,
        'fabric_index': fidx,
    }
