"""OpenBridge relay protocol v1 (PC side) and relay manager.

A relay (Android phone/TV companion, ESPHome proxy, ...) is enrolled once with a short pairing code shown on the relay;
both sides derive a per-relay key. Since 23 Nov 2026 the key comes from CPace (src/fabric/cpace.py), a
password-authenticated key exchange: the recorded pairing exchange no longer lets anyone test the 6-digit code
offline. Companions that predate it are refused by default (pair with CPace instead); only an explicit
OPENBRIDGE_PAIRING_ALLOW_LEGACY=1 still pairs them with the legacy PBKDF2 derivation (pairing then
reports 'legacy-v1'). Every command is HMAC-SHA256 signed, carries a nonce and an expiry, and names one
operation from a closed set. Scans are bounded (<= 15 s, <= 200 observations). Installing a companion grants nothing
by itself: the relay must report the Android permission as granted and the owner must have enabled the capability."""
import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time

PROTOCOL = 'openbridge-relay/1'
OPERATIONS = ('discover_capabilities', 'start_discovery', 'stop_discovery', 'report_observations', 'get_status',
              'get_permissions', 'revoke_access', 'set_controls', 'get_requests', 'report_result',
              'get_commands', 'report_command', 'update_status', 'get_notifications',
              'glasses_connect', 'glasses_write', 'glasses_events', 'glasses_info', 'glasses_disconnect', 'set_modules',
              'set_cards', 'get_sensors', 'get_sessions', 'set_palette', 'say',
              'bt_audio_status', 'bt_audio_scan', 'bt_audio_connect', 'audio_stream_start', 'audio_stream_stop',
              'update_info')
# Optional Companion modules (0.15: all six; 0.14 knows only the Oracle and refuses the others).
COMPANION_MODULES = ('oracle', 'messages', 'sport', 'tv', 'vacuum', 'sensors')
MAX_CARDS, CARD_FIELD = 16, 80
CARD_TONES = ('', 'ok', 'warn', 'alert', 'muted')
# Glasses link: the phone holds the Bluetooth link to ActiveLook / ENGO glasses for a PC without Bluetooth.
GLASSES_MAX_CHUNKS, GLASSES_MAX_BATCH, GLASSES_MAX_CHUNK = 64, 8192, 512
BT_ADDRESS = re.compile(r'^[0-9A-F]{2}(:[0-9A-F]{2}){5}$')
NAME_HINT = re.compile(r'^[A-Za-z0-9 _-]{1,20}$')
MAX_CONTROLS, MAX_REQUESTS = 12, 16
CONTROL_KINDS = ('button', 'confirm', 'status', 'label')   # layout v2; a missing kind means 'button' (v1 devices)
MAX_STATUS_TEXT, MAX_LAYOUT_REVISION = 40, 100000
# Layout v3 (Companions that report the 'controls_v3' capability): sections, look, toggles and sliders, up to 32
# entries. Presentation fields never carry an action; the PC still maps every press to the owner's grant.
CONTROLS_V3 = 'controls_v3'
MAX_CONTROLS_V3 = 32
CONTROL_KINDS_V3 = CONTROL_KINDS + ('toggle', 'slider')
CONTROL_ICONS = ('power', 'play', 'pause', 'stop', 'home', 'back', 'up', 'down', 'left', 'right', 'plus', 'minus',
                 'volume', 'mute', 'light', 'fan', 'clean', 'dock', 'search', 'tv', 'app', 'star', 'bolt', 'glasses',
                 'info', 'moon', 'sun', 'lock', 'bell', 'web')
CONTROL_COLORS = ('cyan', 'violet', 'green', 'amber', 'red', 'blue', 'grey')
CONTROL_SIZES = ('normal', 'wide')
MAX_SECTION, MAX_COLUMNS, SLIDER_RANGE = 24, 3, (-1000, 100000)
MAX_PAGES = 8
CONTROL_FIELDS = {'control_id', 'label', 'kind', 'value', 'page', 'section', 'icon', 'color', 'size', 'min', 'max', 'step',
                  'state'}
# Theme of a v3 screen: accent color, background style, corner radius (dp) and density. Presentation only.
THEME_BACKGROUNDS = ('dark', 'glass', 'plain', 'light')
THEME_DENSITIES = ('compact', 'normal', 'large')
THEME_RADIUS = (0, 28)
# Palette (layout v3): controls the owner lets the Companion add by itself in its on-device editor. An entry is only
# a palette id and how it looks; the PC maps the id back to an action it computed. Edits come back as a typed
# command '__layout_edit__:{json}' over get_commands (src/runtime/custom_ui.py device_edit).
MAX_PALETTE = 48
PALETTE_FIELDS = {'palette_id', 'label', 'section', 'icon', 'kind'}
LAYOUT_EDIT_TOKEN = '__layout_edit__:'
MAX_COMMANDS, MAX_COMMAND_TEXT, MAX_COMMAND_REPORT = 8, 500, 160
CONTROL_ID = re.compile(r'^[a-z0-9-]{4,40}$')
# Enroll-time relay id shape. Real Companions send relay-<12 hex>, but the manager also tracks
# test/simulated relays; what enroll MUST guarantee is that the id round-trips through the
# durable store and the OS vault on the revoke path ('relay-key-' + id[6:] must stay a valid
# secret name, <= 64 chars, letters/digits/dash/underscore). Anything else fails closed here,
# at pair time, instead of raising an uncaught ValueError when the pairing is later revoked.
RELAY_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,59}$')
REQUEST_ID = re.compile(r'^[0-9a-f]{32}$')
DIRECT_TOKEN = re.compile(r'^[0-9a-fA-F]{32}$')
CLIP_ID = re.compile(r'^[a-z0-9-]{1,32}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')
VOICE_MAX_BYTES = 512 * 1024   # 15 s of 16 kHz PCM16 mono is 480 000 bytes; margin, hard cap
VOICE_URL_SKEW = 120           # seconds of clock skew tolerated on a voice download URL
MAX_SCAN_SECONDS = 15
MAX_OBSERVATIONS = 200
COMMAND_TTL = 30
MAX_REPLY_BYTES = 300_000   # hard cap on an http_transport reply body; oversize replies are refused, never truncated-then-parsed


class RelayError(RuntimeError):
    pass


PAKE = 'cpace1'
HEX64 = re.compile(r'^[0-9a-f]{64}$')


def require_pake():
    """True unless the owner explicitly allows legacy pairing. Legacy PBKDF2 pairing is refused
    by default (it allows offline guessing of a recorded 6-digit code); set
    OPENBRIDGE_PAIRING_ALLOW_LEGACY=1 only to pair a Companion too old for CPace during the
    transition. OPENBRIDGE_PAIRING_REQUIRE_PAKE=1 keeps working (same effect). Already-paired
    relays are unaffected either way (their keys are already derived)."""
    if os.environ.get('OPENBRIDGE_PAIRING_ALLOW_LEGACY', '') == '1':
        return False
    return True


def pake_offered(hello):
    """The relay's CPace share (hex) when its pairing hello offers CPace, else None (legacy relay)."""
    if isinstance(hello, dict) and hello.get('pake') == PAKE and isinstance(hello.get('pake_share'), str) \
            and HEX64.match(hello['pake_share']):
        return hello['pake_share']
    return None


def pake_key(pairing_code, relay_id, relay_nonce, pc_nonce, relay_share):
    """CPace initiator side: (32-byte relay key, our share in hex). The code never leaves this PC."""
    from ..fabric import cpace
    # 6 digits typed from the Companion screen, 8-12 digits chosen by this PC for a QR pairing (pairing_qr.py),
    # or a 32-hex direct pairing token (pair_direct)
    if not (isinstance(pairing_code, str) and (
            (pairing_code.isdigit() and (len(pairing_code) == 6 or 8 <= len(pairing_code) <= 12))
            or DIRECT_TOKEN.fullmatch(pairing_code))):
        raise RelayError('Pairing code must be the 6 digits shown on the relay')
    sid = (relay_nonce + pc_nonce).encode('ascii')
    g = cpace.generator(pairing_code.encode('ascii'), relay_id.encode('ascii'), sid)
    y, ya = cpace.share(g)
    yb = bytes.fromhex(relay_share)
    try:
        isk = cpace.isk(y, yb, sid, ya, yb)
    except cpace.CPaceError as e:
        raise RelayError('Pairing refused: %s' % e) from None
    return isk[:32], ya.hex()


def derive_key(pairing_code, relay_nonce, pc_nonce):
    if not (isinstance(pairing_code, str) and pairing_code.isdigit() and len(pairing_code) == 6):
        raise RelayError('Pairing code must be the 6 digits shown on the relay')
    return hashlib.pbkdf2_hmac('sha256', pairing_code.encode(), (relay_nonce + pc_nonce).encode(), 200_000)


def sign(key, message):
    body = json.dumps(message, sort_keys=True, separators=(',', ':')).encode()
    return hmac.new(key, body, hashlib.sha256).hexdigest()


def command(key, relay_id, op, params=None, now=None, extra=None):
    """Signed command. extra: additional signed envelope fields (only 'pake_share', on the first pairing command)."""
    if op not in OPERATIONS:
        raise RelayError('Unknown relay operation')
    params = dict(params or {})
    if op == 'start_discovery':
        seconds = params.get('seconds', 8)
        if params.get('radio') != 'ble' or not isinstance(seconds, (int, float)) or not 1 <= seconds <= MAX_SCAN_SECONDS:
            raise RelayError('Only bounded BLE discovery (1-15 s) is allowed')
    if op == 'set_controls':
        cs = params.get('controls')
        # A 'layout' object marks a v3 message; only Companions reporting 'controls_v3' are sent one.
        if set(params) - {'controls', 'revision', 'layout'} or not isinstance(cs, list):
            raise RelayError('Controls must be at most 12 {control_id, label[, kind, value]} entries')
        if 'layout' in params:
            check_layout_v3(params)
        elif len(cs) > MAX_CONTROLS or not all(
                isinstance(c, dict) and {'control_id', 'label'} <= set(c) <= {'control_id', 'label', 'kind', 'value'}
                and CONTROL_ID.match(str(c['control_id'])) and isinstance(c['label'], str) and 0 < len(c['label']) <= 40
                and c.get('kind', 'button') in CONTROL_KINDS
                and (c.get('value') is None or (isinstance(c['value'], str) and len(c['value']) <= MAX_STATUS_TEXT))
                for c in cs):
            raise RelayError('Controls must be at most 12 {control_id, label[, kind, value]} entries')
        rev = params.get('revision')
        if rev is not None and (not isinstance(rev, int) or isinstance(rev, bool) or not 1 <= rev <= MAX_LAYOUT_REVISION):
            raise RelayError('Layout revision must be an integer 1-100000')
    if op == 'update_status':
        vals = params.get('values')
        if set(params) != {'values'} or not isinstance(vals, dict) or not 0 < len(vals) <= MAX_CONTROLS or not all(
                CONTROL_ID.match(str(k)) and isinstance(v, str) and len(v) <= MAX_STATUS_TEXT for k, v in vals.items()):
            raise RelayError('Status update must map at most 12 control ids to short text')
    if op == 'report_result':
        if set(params) - {'request_id', 'state', 'text'} or not REQUEST_ID.match(str(params.get('request_id', ''))) or len(str(params.get('text', ''))) > 80:
            raise RelayError('Malformed result report')
    if op == 'report_command':
        if set(params) - {'request_id', 'status', 'text'} or not REQUEST_ID.match(str(params.get('request_id', ''))) \
                or params.get('status') not in ('resolved', 'needs_clarification', 'unsupported', 'escalation_required') \
                or not isinstance(params.get('text'), str) or len(params['text']) > MAX_COMMAND_REPORT:
            raise RelayError('Malformed command report')
    if op.startswith('glasses_'):
        _check_glasses(op, params)
    if op in ('bt_audio_status', 'bt_audio_scan', 'bt_audio_connect', 'audio_stream_start', 'audio_stream_stop'):
        _check_audio(op, params)
    if op == 'set_modules' and (not params or set(params) - set(COMPANION_MODULES)
                                or not all(isinstance(v, bool) for v in params.values())):
        raise RelayError('set_modules takes {module: true|false} for known modules')
    if op == 'set_cards':
        cards = params.get('cards')
        if set(params) != {'cards'} or not isinstance(cards, list) or len(cards) > MAX_CARDS or not all(
                isinstance(c, dict) and not set(c) - {'id', 'title', 'kind', 'state', 'detail', 'tone'}
                and all(isinstance(v, str) and len(v) <= CARD_FIELD for v in c.values())
                and c.get('tone', '') in CARD_TONES for c in cards):
            raise RelayError('set_cards takes up to 16 cards of short strings (id, title, kind, state, detail, tone)')
    if op == 'set_palette':
        items = params.get('items')
        if set(params) - {'items', 'editable'} or not isinstance(items, list) or len(items) > MAX_PALETTE \
                or ('editable' in params and not isinstance(params['editable'], bool)) or not all(
                isinstance(i, dict) and {'palette_id', 'label'} <= set(i) <= PALETTE_FIELDS
                and CONTROL_ID.match(str(i['palette_id'])) and isinstance(i['label'], str) and 0 < len(i['label']) <= 40
                and (i.get('section') is None or (isinstance(i['section'], str) and 0 < len(i['section']) <= MAX_SECTION))
                and i.get('icon', 'power') in CONTROL_ICONS and i.get('kind', 'button') in CONTROL_KINDS_V3
                for i in items):
            raise RelayError('set_palette takes up to %d {palette_id, label[, section, icon, kind]} and editable' % MAX_PALETTE)
    if op in ('get_sensors', 'get_sessions') and params:
        raise RelayError('%s takes no parameters' % op)
    now = int(now if now is not None else time.time())
    msg = {'protocol': PROTOCOL, 'relay_id': relay_id, 'op': op, 'params': params, 'nonce': secrets.token_hex(12),
           'issued_at': now, 'expires_at': now + COMMAND_TTL}
    for k, v in (extra or {}).items():
        if k != 'pake_share' or not isinstance(v, str) or not HEX64.match(v):
            raise RelayError('Unknown envelope field')
        msg[k] = v
    return {**msg, 'mac': sign(key, msg)}


def _int(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def check_theme(theme):
    """{accent?, background?, radius?, density?}; raises RelayError."""
    if not isinstance(theme, dict) or set(theme) - {'accent', 'background', 'radius', 'density'} \
            or theme.get('accent', 'cyan') not in CONTROL_COLORS or theme.get('background', 'dark') not in THEME_BACKGROUNDS \
            or theme.get('density', 'normal') not in THEME_DENSITIES or ('radius' in theme and not _int(theme['radius'], *THEME_RADIUS)):
        raise RelayError('theme takes accent (a control color), background (%s), radius 0-28, density (%s)'
                         % ('/'.join(THEME_BACKGROUNDS), '/'.join(THEME_DENSITIES)))


def check_layout_v3(params):
    """Layout v3 set_controls params: {controls: [...], revision?, layout?: {columns: 1-3, theme?}}. Raises RelayError."""
    cs, lay = params.get('controls'), params.get('layout')
    if lay is not None and (not isinstance(lay, dict) or set(lay) - {'columns', 'theme'}
                            or ('columns' in lay and not _int(lay['columns'], 1, MAX_COLUMNS))):
        raise RelayError('layout takes {columns: 1-3, theme}')
    if lay is not None and 'theme' in lay:
        check_theme(lay['theme'])
    if not isinstance(cs, list) or len(cs) > MAX_CONTROLS_V3:
        raise RelayError('Controls must be at most %d entries' % MAX_CONTROLS_V3)
    if len({c.get('page') for c in cs if isinstance(c, dict)}) > MAX_PAGES:
        raise RelayError('At most %d pages' % MAX_PAGES)
    for c in cs:
        if not isinstance(c, dict) or not {'control_id', 'label'} <= set(c) <= CONTROL_FIELDS:
            raise RelayError('Malformed control entry')
        kind = c.get('kind', 'button')
        if not CONTROL_ID.match(str(c['control_id'])) or not isinstance(c['label'], str) or not 0 < len(c['label']) <= 40 \
                or kind not in CONTROL_KINDS_V3:
            raise RelayError('Malformed control entry')
        if c.get('value') is not None and not (isinstance(c['value'], str) and len(c['value']) <= MAX_STATUS_TEXT):
            raise RelayError('Control value must be short text')
        for k in ('page', 'section'):
            if k in c and not (isinstance(c[k], str) and 0 < len(c[k]) <= MAX_SECTION):
                raise RelayError('Page and section names are 1-%d characters' % MAX_SECTION)
        if c.get('icon', 'power') not in CONTROL_ICONS or c.get('color', 'cyan') not in CONTROL_COLORS \
                or c.get('size', 'normal') not in CONTROL_SIZES:
            raise RelayError('Unknown icon, color or size')
        if kind == 'slider':
            lo, hi, step = c.get('min'), c.get('max'), c.get('step', 1)
            if not (_int(lo, *SLIDER_RANGE) and _int(hi, *SLIDER_RANGE) and lo < hi and _int(step, 1, hi - lo)):
                raise RelayError('A slider needs integer min < max and a step')
            if 'state' in c and not _int(c['state'], lo, hi):
                raise RelayError('Slider state out of range')
        elif {'min', 'max', 'step'} & set(c):
            raise RelayError('Only sliders take min, max and step')
        if kind == 'toggle':
            if 'state' in c and not isinstance(c['state'], bool):
                raise RelayError('Toggle state is true or false')
        elif kind != 'slider' and 'state' in c:
            raise RelayError('Only toggles and sliders take a state')


def _check_glasses(op, params):
    import base64
    import binascii
    if op == 'glasses_connect':
        sec = params.get('seconds', 8)
        if set(params) - {'address', 'name_hint', 'seconds'} or isinstance(sec, bool) or not isinstance(sec, int) \
                or not 1 <= sec <= MAX_SCAN_SECONDS or not NAME_HINT.match(str(params.get('name_hint', 'ENGO'))) \
                or ('address' in params and not BT_ADDRESS.match(str(params['address']))):
            raise RelayError('glasses_connect takes address (AA:BB:..), name_hint and 1-15 s')
    elif op == 'glasses_write':
        cs = params.get('chunks')
        if set(params) != {'chunks'} or not isinstance(cs, list) or not 0 < len(cs) <= GLASSES_MAX_CHUNKS:
            raise RelayError('glasses_write takes 1-64 chunks')
        total = 0
        for c in cs:
            try:
                n = len(base64.b64decode(str(c), validate=True))
            except (binascii.Error, ValueError):
                raise RelayError('glasses_write chunks are base64') from None
            total += n
            if not 0 < n <= GLASSES_MAX_CHUNK or total > GLASSES_MAX_BATCH:
                raise RelayError('glasses_write chunk or batch too large')
    elif op == 'glasses_events':
        w = params.get('wait_ms', 0)
        if set(params) - {'wait_ms'} or isinstance(w, bool) or not isinstance(w, int) or not 0 <= w <= 1500:
            raise RelayError('glasses_events takes wait_ms 0-1500')
    elif op == 'glasses_info':
        if params:
            raise RelayError('glasses_info takes no parameters')
    elif params:
        raise RelayError('glasses_disconnect takes no parameters')


def _check_audio(op, params):
    if op in ('bt_audio_status', 'audio_stream_stop'):
        if params:
            raise RelayError('%s takes no parameters' % op)
        return
    if op == 'bt_audio_scan':
        sec = params.get('seconds', 8)
        if set(params) - {'seconds'} or isinstance(sec, bool) or not isinstance(sec, int) or not 1 <= sec <= MAX_SCAN_SECONDS:
            raise RelayError('bt_audio_scan takes seconds 1-%d' % MAX_SCAN_SECONDS)
        return
    if op == 'bt_audio_connect':
        if set(params) - {'address', 'name_hint', 'open_settings', 'use_cdm'}:
            raise RelayError('bt_audio_connect takes address, name_hint, open_settings, use_cdm')
        if 'address' in params and not BT_ADDRESS.match(str(params['address']).upper()):
            raise RelayError('bt_audio_connect address must be AA:BB:CC:DD:EE:FF')
        if 'name_hint' in params and not NAME_HINT.match(str(params['name_hint'])):
            raise RelayError('bt_audio_connect name_hint must be 1-20 safe characters')
        for flag in ('open_settings', 'use_cdm'):
            if flag in params and not isinstance(params[flag], bool):
                raise RelayError('bt_audio_connect %s must be boolean' % flag)
        return
    if op == 'audio_stream_start':
        if set(params) - {'rate', 'channels', 'require_bt'}:
            raise RelayError('audio_stream_start takes rate, channels, require_bt')
        rate = params.get('rate', 48000)
        ch = params.get('channels', 2)
        req_bt = params.get('require_bt', True)
        if rate not in (44100, 48000) or ch not in (1, 2) or not isinstance(req_bt, bool):
            raise RelayError('audio_stream_start takes rate in {44100, 48000}, channels in {1, 2}, require_bt bool')


MAX_NONCES = 512   # mirrors the Companion nonce-cache prune; bounds long-lived relay replay windows


def verify(key, message, seen_nonces, now=None):
    """Used by relays (and by the PC on relay replies). Rejects malformed envelopes, bad MAC, expiry, replay
    and unknown ops.

    seen_nonces is either a long-lived dict (nonce -> expires_at) that gives replay protection: a nonce is only
    forgotten after its message expired, and when the cache is full of live nonces new messages are refused, never
    admitted by evicting a live one; or None for a one-shot check of a single message (no replay tracking, e.g. a
    pairing reply). Other container types are rejected so no caller can rely on a count-evicting cache."""
    if seen_nonces is not None and not isinstance(seen_nonces, dict):
        raise TypeError('seen_nonces must be a dict nonce cache (nonce -> expires_at) or None for a one-shot check')
    if not isinstance(message, dict):
        raise RelayError('Malformed message: not an object')
    now = time.time() if now is None else now
    msg = {k: v for k, v in message.items() if k != 'mac'}
    if not hmac.compare_digest(sign(key, msg), str(message.get('mac', ''))):
        raise RelayError('Bad signature')
    if msg.get('protocol') != PROTOCOL or msg.get('op') not in OPERATIONS + ('reply',):
        raise RelayError('Unknown protocol or operation')
    issued, expires = msg.get('issued_at'), msg.get('expires_at')
    if isinstance(issued, bool) or isinstance(expires, bool) \
            or not isinstance(issued, (int, float)) or not isinstance(expires, (int, float)):
        raise RelayError('Malformed message: bad timestamps')
    if not issued - 5 <= now <= expires:
        raise RelayError('Expired command')
    if seen_nonces is None:             # one-shot check of a single message: nothing to remember
        return msg
    if 'nonce' not in msg:
        raise RelayError('Malformed message: missing nonce')
    if msg['nonce'] in seen_nonces:
        raise RelayError('Replay')
    for n in [n for n, exp in seen_nonces.items() if not (isinstance(exp, (int, float)) and exp >= now)]:
        del seen_nonces[n]              # forget a nonce only once its message has expired
    if len(seen_nonces) >= MAX_NONCES:
        raise RelayError('Too many live commands; retry after they expire')   # never evict a live nonce
    seen_nonces[msg['nonce']] = msg.get('expires_at', now)
    return msg


def validate_report(report):
    """Relay replies are untrusted data: strict shape, bounded size, no free text beyond short names."""
    obs = report.get('observations')
    if not isinstance(obs, list) or len(obs) > MAX_OBSERVATIONS:
        raise RelayError('Malformed observation list')
    clean = []
    for o in obs:
        if not isinstance(o, dict) or not isinstance(o.get('address'), str) or len(o['address']) > 40:
            raise RelayError('Malformed observation')
        rssi = o.get('rssi')
        clean.append({'address': o['address'], 'name': str(o.get('name') or '')[:60],
                      'rssi': rssi if isinstance(rssi, int) and -127 <= rssi <= 20 else None,
                      'company_ids': [c for c in (o.get('company_ids') or []) if isinstance(c, int) and 0 <= c < 65536][:8],
                      'service_uuids': [str(u)[:40] for u in (o.get('service_uuids') or [])][:12],
                      'service_data_uuids': [], 'address_kind': str(o.get('address_kind') or 'unknown')[:24]})
    return clean


def applied_revision(report):
    """Layout revision the device says it rendered (device ACK), or None when absent/malformed."""
    v = report.get('applied_revision') if isinstance(report, dict) else None
    return v if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= MAX_LAYOUT_REVISION else None


def reported_full_control(report):
    """Standing owner consent the device reports (explicit on-device toggle). Strict bool, default False."""
    v = report.get('full_control') if isinstance(report, dict) else None
    return v if isinstance(v, bool) else False


def validate_requests(report, known_controls, rejected=None):
    """Requests from a relay are untrusted: only an id and the id of a control the owner authorized. The relay never
    supplies a skill, target or parameter; the PC takes those from the owner's grant.

    Unknown or revoked controls are never executed. When ``rejected`` is a list, they are also returned there (id and
    control only) so the caller can send an explicit refusal instead of draining the press without an answer."""
    reqs = report.get('requests')
    if not isinstance(reqs, list) or len(reqs) > MAX_REQUESTS:
        raise RelayError('Malformed request list')
    out = []
    for r in reqs:
        if not isinstance(r, dict) or not REQUEST_ID.match(str(r.get('request_id', ''))):
            continue                                # malformed: dropped, nothing safe to acknowledge
        if r.get('control_id') not in known_controls:
            if rejected is not None and isinstance(r.get('control_id'), str) and 0 < len(r['control_id']) <= 128:
                rej = {'request_id': r['request_id'], 'control_id': r['control_id']}
                if isinstance(r.get('pressed_at'), int) and not isinstance(r.get('pressed_at'), bool) and 0 < r['pressed_at'] < 10 ** 14:
                    rej['pressed_at'] = r['pressed_at']
                if isinstance(r.get('seq'), int) and not isinstance(r.get('seq'), bool) and 0 <= r['seq'] < 2 ** 53:
                    rej['seq'] = r['seq']
                rejected.append(rej)
            continue                                # unknown or revoked control: never executed
        clean = {'request_id': r['request_id'], 'control_id': r['control_id']}
        if isinstance(r.get('pressed_at'), int) and not isinstance(r.get('pressed_at'), bool) and 0 < r['pressed_at'] < 10 ** 14:
            clean['pressed_at'] = r['pressed_at']                    # device time, milliseconds
        if isinstance(r.get('seq'), int) and not isinstance(r.get('seq'), bool) and 0 <= r['seq'] < 2 ** 53:
            clean['seq'] = r['seq']
        if r.get('gesture') in ('long_press', 'click', 'key', 'confirm'):
            clean['gesture'] = r['gesture']
        if _int(r.get('value'), *SLIDER_RANGE):                  # toggle (0/1) or slider position; checked against the grant
            clean['value'] = r['value']
        t = r.get('touch')
        if isinstance(t, dict):
            num = lambda v, hi: v if isinstance(v, (int, float)) and not isinstance(v, bool) and 0 <= v <= hi else None
            clean['touch'] = {'tool': num(t.get('tool'), 9), 'pressure': num(t.get('pressure'), 10), 'size': num(t.get('size'), 10),
                              'down_ms': num(t.get('down_ms'), 600000)}
        out.append(clean)
    return out


def validate_commands(report):
    """Typed NL commands from a relay are untrusted: bounded id, text, lang and quality only.
    Malformed entries are dropped; an oversize list is refused outright. The PC parses
    locally and never auto-approves or executes from this channel."""
    cmds = report.get('commands')
    if not isinstance(cmds, list) or len(cmds) > MAX_COMMANDS:
        raise RelayError('Malformed command list')
    out = []
    for c in cmds:
        if not isinstance(c, dict) or not REQUEST_ID.match(str(c.get('request_id', ''))):
            continue
        if c.get('lang') not in ('en', 'fr'):
            continue
        if c.get('quality') not in ('low', 'medium', 'high', 'auto'):
            continue
        if c.get('kind', 'text') == 'voice':
            # Voice clip announced by the relay; the PC downloads the raw PCM16 bytes over a
            # one-shot HMAC URL, checks size+sha256, transcribes locally, then parses as text.
            nbytes = c.get('bytes')
            if not CLIP_ID.match(str(c.get('clip_id', ''))) or not SHA256.match(str(c.get('sha256', ''))):
                continue
            if not isinstance(nbytes, int) or nbytes <= 0 or nbytes > VOICE_MAX_BYTES or nbytes % 2:
                continue
            item = {'request_id': c['request_id'], 'kind': 'voice', 'clip_id': c['clip_id'],
                    'bytes': nbytes, 'sha256': c['sha256'], 'lang': c['lang'], 'quality': c['quality']}
            if c.get('mode') == 'oracle':
                item['mode'] = 'oracle'          # transcribe here, then answer with the Oracle (no speech service on the phone)
            out.append(item)
            continue
        if c.get('kind') == 'vision':
            # Visual Oracle: a JPEG photo held on the phone like a voice clip, plus the owner's question.
            nbytes, q = c.get('bytes'), c.get('text', '')
            if not CLIP_ID.match(str(c.get('clip_id', ''))) or not SHA256.match(str(c.get('sha256', ''))):
                continue
            if not isinstance(nbytes, int) or not 0 < nbytes <= VOICE_MAX_BYTES or not isinstance(q, str) \
                    or len(q) > MAX_COMMAND_TEXT:
                continue
            out.append({'request_id': c['request_id'], 'kind': 'vision', 'clip_id': c['clip_id'], 'bytes': nbytes,
                        'sha256': c['sha256'], 'text': q.strip(), 'lang': c['lang'], 'quality': c['quality']})
            continue
        if c.get('kind', 'text') not in ('text', 'oracle'):
            continue
        text = c.get('text')
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_COMMAND_TEXT:
            continue
        entry = {'request_id': c['request_id'], 'kind': c.get('kind', 'text'),
                 'text': text.strip(), 'lang': c['lang'], 'quality': c['quality']}
        if entry['kind'] == 'oracle' and isinstance(c.get('mic_source'), str):
            entry['mic_source'] = c['mic_source'][:32]
        out.append(entry)
    return out


# Per-capability permission gates: relay permission keys that must be True
# for a relay to serve a capability. Owner consent ('owner_enabled') gates
# every capability on top. Capabilities without an entry yield no routes
# (fail-closed, as before for anything but ble_scan).
CAPABILITY_PERMISSIONS = {
    'ble_scan': ('BLUETOOTH_SCAN',),
    'remote_controls': (),
    'command_submit': (),
    'bt_audio': ('BLUETOOTH_CONNECT',),
    'audio_sink': (),
}


class RelayManager:
    """Tracks enrolled relays and picks one per request strictly by granted capability."""
    def __init__(self, transport):
        self.transport = transport            # callable(relay, message) -> reply dict, may raise OSError/TimeoutError
        self.relays = {}                      # relay_id -> {'key', 'device_key', 'capabilities', 'permissions', 'online', 'failures', 'busy'}
        self._lock = threading.RLock()        # guards enroll/eligible/revoke/scan-admission; scan calls eligible() while holding it

    def enroll(self, relay_id, key, device_key, declared):
        # `declared` arrives from the relay over the wire: every malformed shape is refused as RelayError with a
        # structured reason, and every check runs before the assignment below so a refused enroll leaves no
        # partial state (including preserving any entry already stored under relay_id).
        if not isinstance(relay_id, str) or not RELAY_ID.match(relay_id):
            raise RelayError('Invalid relay id (1-60 letters, digits, dash or underscore)')
        if not isinstance(declared, dict):
            raise RelayError('Enroll refused: declared pairing data must be an object')
        raw_caps = declared.get('capabilities', [])
        if isinstance(raw_caps, (list, tuple, set, frozenset)):
            caps = {c for c in raw_caps if c in ('ble_scan', 'remote_controls', 'command_submit', CONTROLS_V3, 'bt_audio', 'audio_sink')}
        elif isinstance(raw_caps, (str, dict)):
            caps = set()   # malformed shape: grant nothing (junk keys can never enable a capability)
        else:
            raise RelayError('Enroll refused: declared capabilities must be a list')
        if 'permissions' in declared and not isinstance(declared['permissions'], dict):
            raise RelayError('Enroll refused: declared permissions must be an object')
        entry = {'key': key, 'device_key': device_key, 'capabilities': caps,
                 'permissions': dict(declared.get('permissions', {})), 'online': True, 'failures': 0,
                 'busy': False, 'battery_powered': bool(declared.get('battery_powered')), 'seen': {}}
        with self._lock:
            self.relays[relay_id] = entry

    def eligible(self, capability):
        with self._lock:
            required = CAPABILITY_PERMISSIONS.get(capability)
            if required is None:
                return []  # unknown capability: no route, never a guess
            out = []
            for rid, r in self.relays.items():
                permitted = all(r['permissions'].get(p) is True for p in required) \
                    and r['permissions'].get('owner_enabled') is True
                if capability in r['capabilities'] and permitted and r['online'] and not r['busy']:
                    out.append(rid)
            # Prefer mains-powered relays, then fewer recent failures.
            return sorted(out, key=lambda rid: (self.relays[rid]['battery_powered'], self.relays[rid]['failures'], rid))

    def scan(self, seconds=8, relay_id=None):
        with self._lock:  # admission is atomic: no revoke/enroll can slip between the check and the busy claim
            candidates = [relay_id] if relay_id else self.eligible('ble_scan')
            if relay_id and relay_id not in self.eligible('ble_scan'):
                raise RelayError('Relay lacks permission, is offline or busy')
            if not candidates:
                raise RelayError('No authorized relay can scan BLE')
            rid = candidates[0]
            try:
                relay = self.relays[rid]
            except KeyError:
                raise RelayError('Relay revoked during scan') from None
            if relay['busy']:
                raise RelayError('Relay busy')
            relay['busy'] = True
        try:
            dur = min(seconds, MAX_SCAN_SECONDS)
            start = command(relay['key'], rid, 'start_discovery', {'radio': 'ble', 'seconds': dur})
            reply = send_with_timeout(self.transport, relay, start, float(dur) + SCAN_TIMEOUT_MARGIN)
            msg = verify(relay['key'], reply, relay['seen'])
            with self._lock:  # a revoke or permission loss mid-flight voids the result (no revoked observations)
                current = self.relays.get(rid)
                if current is not relay or not (current['permissions'].get('BLUETOOTH_SCAN') is True
                                                and current['permissions'].get('owner_enabled') is True):
                    raise RelayError('Relay revoked during scan')
            observations = validate_report(msg.get('params', {}))
            relay['failures'] = 0
            return rid, observations
        except (OSError, TimeoutError) as error:
            relay['failures'] += 1
            if relay['failures'] >= 3:
                relay['online'] = False
            raise RelayError(f'Relay unreachable: {type(error).__name__}') from None
        finally:
            try:
                self.transport(relay, command(relay['key'], rid, 'stop_discovery'))
            except Exception:
                pass
            relay['busy'] = False

    def revoke(self, relay_id):
        with self._lock:
            relay = self.relays.pop(relay_id, None)
        if relay:
            try:
                self.transport(relay, command(relay['key'], relay_id, 'revoke_access'))
            except Exception:
                pass        # local key is gone regardless: relay can no longer be commanded


def _check_scope(base_url):
    import ipaddress
    from urllib.parse import urlsplit
    host = urlsplit(base_url).hostname
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        raise RelayError('Relay address must be an IP literal') from None
    if not (ip.is_loopback or ip.is_private) or ip.is_multicast:
        raise RelayError('Relay address outside the approved local scope')


def _opener(connect_timeout=None):
    # No proxy, no redirects: the scope check guards the original URL, and a 302 must
    # never silently carry a signed message or a voice download off-scope (Sol audit).
    # `connect_timeout` caps the TCP connection alone; reading keeps the request's own timeout.
    from http.client import HTTPConnection
    from urllib.request import HTTPHandler, HTTPRedirectHandler, HTTPSHandler, ProxyHandler, build_opener

    from ..fabric.netguard import shared_tls_context

    class _NoRedirect(HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            raise RelayError('Relay redirected (refused, cross-origin not followed)')

    class _CappedConnection(HTTPConnection):
        def connect(self):
            read_timeout, self.timeout = self.timeout, min(connect_timeout, self.timeout)
            try:
                super().connect()
            finally:
                self.timeout = read_timeout
            self.sock.settimeout(read_timeout)

    class _CappedHandler(HTTPHandler):
        def http_open(self, req):
            return self.do_open(_CappedConnection, req)

    handlers = [ProxyHandler({}), _NoRedirect, HTTPSHandler(context=shared_tls_context())]
    if connect_timeout is not None:
        handlers.append(_CappedHandler)
    return build_opener(*handlers)


def http_transport(base_url, timeout=25, connect_timeout=None):
    """POST JSON to a relay. base_url must be loopback (adb forward) or a private LAN address in the approved scope.

    The reply body is capped at MAX_REPLY_BYTES (one bounded read, never the whole body); an oversize or
    malformed reply is refused as RelayError with a structured reason, never a phantom success.
    `connect_timeout` (http only) gives up sooner on an absent device than on a slow answer."""
    from urllib.request import Request
    _check_scope(base_url)

    def send(_relay, message):
        data = json.dumps(message).encode()
        req = Request(base_url.rstrip('/') + '/ob', data=data, headers={'Content-Type': 'application/json'}, method='POST')
        from urllib.error import HTTPError
        try:
            with _opener(connect_timeout).open(req, timeout=timeout) as r:
                raw = r.read(MAX_REPLY_BYTES + 1)
        except HTTPError as error:
            raise RelayError('Relay refused: ' + error.read(200).decode('utf-8', 'replace')) from None
        if len(raw) > MAX_REPLY_BYTES:
            raise RelayError('Relay reply too large (over %d bytes)' % MAX_REPLY_BYTES)
        try:
            reply = json.loads(raw)
        except (ValueError, RecursionError):
            # ValueError covers JSONDecodeError and bad encodings; RecursionError covers hostile nesting depth
            # in an otherwise bounded body. Both mean the bytes are not a usable reply, never a caller bug.
            raise RelayError('Relay reply is not valid JSON') from None
        if not isinstance(reply, dict):
            raise RelayError('Relay reply must be a JSON object')
        if 'error' in reply:
            raise RelayError('Relay refused: ' + str(reply['error'])[:80])
        return reply
    return send


SCAN_TIMEOUT_MARGIN = 10.0


def failover_transport(urls, lan_timeout=3, timeout=25, transport_factory=None):
    """POST JSON trying each relay URL in order. Transport errors (refused,
    reset, timeout) move to the next URL; protocol refusals (RelayError)
    propagate at once: a wrong key or a stale forward answering from another
    device must never silently reroute. LAN URLs fail fast (`lan_timeout`)
    so blackholed subnets (client isolation) fall back quickly; loopback
    (adb forward) keeps the full `timeout`. Malformed replies (HTTPException,
    or bad JSON surfaced as RelayError) propagate at once: fail-closed,
    never rerouted. `transport_factory` (tests only) builds the per-URL
    senders; the returned sender also carries `.urls` and
    `.send_with_timeout(relay, message, op_timeout)` for long ops: it waits
    longer for the answer only, an absent device still fails over as fast."""
    from urllib.parse import urlsplit
    import ipaddress
    factory = transport_factory or http_transport
    urls = list(urls or [])
    if not urls:
        raise RelayError('No relay URL')
    for u in urls:
        _check_scope(u)

    def build(op_timeout=None):
        sends = []
        for u in urls:
            ip = ipaddress.ip_address(urlsplit(u).hostname)
            base = timeout if ip.is_loopback else lan_timeout
            if not op_timeout:
                sends.append(factory(u, timeout=base))
            elif transport_factory:
                sends.append(factory(u, timeout=max(op_timeout, base)))
            else:
                sends.append(factory(u, timeout=max(op_timeout, base), connect_timeout=base))
        return sends

    def run(sends, _relay, message):
        last = None
        for s in sends:
            try:
                return s(_relay, message)
            except RelayError:
                raise
            except (OSError, TimeoutError) as e:
                last = e
        raise last

    default_sends = build()

    def send(_relay, message):
        return run(default_sends, _relay, message)

    def send_with_timeout(_relay, message, op_timeout):
        return run(build(float(op_timeout)), _relay, message)

    send.urls = tuple(urls)
    send.send_with_timeout = send_with_timeout
    return send


def send_with_timeout(transport, relay, message, timeout):
    """Invoke a per-call timeout override when backed by failover_transport; fall back cleanly for mocks."""
    relay_send = relay.get('send') if isinstance(relay, dict) else None
    override = getattr(relay_send, 'send_with_timeout', None)
    if callable(override):
        return override(relay, message, timeout)
    transport_override = getattr(transport, 'send_with_timeout', None)
    if callable(transport_override):
        return transport_override(relay, message, timeout)
    if relay_send is None and isinstance(relay, dict) and relay.get('urls'):
        return failover_transport(relay['urls'], timeout=timeout, lan_timeout=timeout)(relay, message)
    return transport(relay, message)


def voice_sig(key, clip_id, ts, nonce):
    """HMAC for a one-shot voice download URL. Mirrors the Companion's /voice check byte for byte."""
    return hmac.new(key, f'voice-v1|{clip_id}|{ts}|{nonce}'.encode(), hashlib.sha256).hexdigest()


def voice_url(base_url, key, clip_id, now=None):
    """Build a signed one-shot download URL for a voice clip announced via get_commands."""
    if not CLIP_ID.match(clip_id):
        raise RelayError('Bad clip id')
    ts = int(now if now is not None else time.time())
    nonce = secrets.token_hex(8)
    return '%s/voice?clip=%s&ts=%d&nonce=%s&sig=%s' % (
        base_url.rstrip('/'), clip_id, ts, nonce, voice_sig(key, clip_id, ts, nonce))


def fetch_voice(base_url, key, clip_id, expected_bytes, expected_sha256, timeout=25, relay_id=None, aead_version=None):
    """Download raw PCM16 mono 16 kHz bytes from a paired relay. Same local scope as http_transport.
    With aead1 negotiated the body must come back sealed (X-OB-Enc: aead1) and is authenticated before use."""
    _check_scope(base_url)
    if not isinstance(expected_bytes, int) or expected_bytes <= 0 or expected_bytes > VOICE_MAX_BYTES:
        raise RelayError('Bad voice size')
    if not SHA256.match(expected_sha256 or ''):
        raise RelayError('Bad voice hash')
    from urllib.request import Request
    from urllib.error import HTTPError
    try:
        req = Request(voice_url(base_url, key, clip_id), method='GET')
        with _opener().open(req, timeout=timeout) as r:
            sealed = r.headers.get('X-OB-Enc')
            raw = r.read(expected_bytes + 1 + (48 if aead_version else 0))
    except HTTPError as error:
        try:
            detail = error.read(200).decode('utf-8', 'replace')
        finally:
            error.close()
        raise RelayError('Relay refused voice: ' + detail) from None
    if aead_version:
        if sealed != aead_version:
            raise RelayError('Voice clip arrived unencrypted after aead1 was negotiated (refused)')
        from ..fabric import aead
        try:
            raw = aead.open_voice(key, relay_id, clip_id, raw)
        except aead.AeadError as e:
            raise RelayError('Voice clip rejected: %s' % e) from None
    if len(raw) != expected_bytes:
        raise RelayError('Voice clip size mismatch')
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise RelayError('Voice clip hash mismatch')
    return raw


def fetch_voice_urls(urls, key, clip_id, expected_bytes, expected_sha256, timeout=25, relay_id=None, aead_version=None, lan_timeout=3):
    """`fetch_voice` over ordered candidates: same failover rule as
    `failover_transport` (transport errors move on, refusals propagate)."""
    from urllib.parse import urlsplit
    import ipaddress
    urls = list(urls or [])
    if not urls:
        raise RelayError('No relay URL')
    last = None
    for u in urls:
        try:
            ip = ipaddress.ip_address(urlsplit(u).hostname or '')
            t = timeout if ip.is_loopback else min(timeout, lan_timeout)
        except ValueError:
            t = timeout  # fetch_voice reports the scope violation as RelayError
        try:
            return fetch_voice(u, key, clip_id, expected_bytes, expected_sha256, timeout=t, relay_id=relay_id, aead_version=aead_version)
        except RelayError:
            raise
        except (OSError, TimeoutError) as e:
            last = e
    raise last


def _validate_pair_hello(hello):
    if not isinstance(hello, dict):
        raise RelayError('Not an OpenBridge relay (pairing hello is not an object)')
    if hello.get('protocol') != PROTOCOL or not isinstance(hello.get('relay_nonce'), str):
        raise RelayError('Not an OpenBridge relay')
    rid = hello.get('relay_id')
    if not isinstance(rid, str) or not RELAY_ID.match(rid):
        raise RelayError('Relay omitted a valid relay id')
    return rid


def _finish_pair(send, hello, rid, pc_nonce, secret, *, allow_legacy=True):
    share = pake_offered(hello)
    if share is None and (not allow_legacy or require_pake()):
        raise RelayError('This Companion is too old for secure pairing; update it, then pair again')
    if share is not None:
        key, mine = pake_key(secret, rid, hello['relay_nonce'], pc_nonce, share)
        first = command(key, rid, 'discover_capabilities', extra={'pake_share': mine})
    else:
        key = derive_key(secret, hello['relay_nonce'], pc_nonce)
        first = command(key, rid, 'discover_capabilities')
    reply = send(None, first)
    declared = verify(key, reply, None).get('params', {})
    return rid, key, declared


def pair(send, code_reader):
    """Pairing: ask the relay to show a code, obtain it from the owner (code_reader), derive the key and prove it.

    The hello and the pairing reply arrive from the device over the wire: malformed shapes are refused as
    RelayError with a structured reason. Transport errors (OSError/TimeoutError) propagate untouched so the
    caller can tell a dead link from a refusing device. Pairing holds no manager state itself; the caller
    enrolls the returned (relay_id, key, declared) triple, and enroll is atomic (see RelayManager.enroll)."""
    pc_nonce = secrets.token_hex(16)
    hello = send(None, {'op': 'pair_request', 'pc_nonce': pc_nonce, 'pake': [PAKE]})
    rid = _validate_pair_hello(hello)
    if pake_offered(hello) is None and require_pake():
        raise RelayError('This Companion is too old for secure pairing; update it, then pair again')
    return _finish_pair(send, hello, rid, pc_nonce, code_reader(), allow_legacy=True)


def pair_direct(send):
    """Direct pairing: request a one-shot CPace token from a Companion with Direct Sync enabled.

    Requires CPace (never falls back to legacy-v1 PBKDF2), direct_sync=True, and a 32-hex direct_token.
    Returns the same (relay_id, key, declared) triple as pair()."""
    pc_nonce = secrets.token_hex(16)
    hello = send(None, {'op': 'pair_request', 'pc_nonce': pc_nonce, 'pake': [PAKE], 'direct': True})
    rid = _validate_pair_hello(hello)
    if pake_offered(hello) is None:
        raise RelayError('Direct pairing requires CPace; update the Companion and pair again')
    if hello.get('direct_sync') is not True:
        raise RelayError('Companion does not offer Direct Sync; pair with a code or QR instead')
    token = hello.get('direct_token')
    if not isinstance(token, str) or not DIRECT_TOKEN.fullmatch(token):
        raise RelayError('Companion omitted a valid direct pairing token')
    return _finish_pair(send, hello, rid, pc_nonce, token, allow_legacy=False)
