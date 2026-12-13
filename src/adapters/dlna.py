"""DLNA/UPnP AV: control one MediaRenderer on the local network (AVTransport + RenderingControl).

Transport: plain SOAP over HTTP against the control URLs published in the device description XML
(collected by the SSDP ingest). Only two services and a fixed action allowlist exist; there is no
free-form action, no subscription and no retry. Every value is escaped, every answer is bounded
(64 KB, no DTD/entity expansion), and a non-local or credentialed URL is refused before any socket
is opened.

Reads: transport state, position, duration, track title, volume and mute. Writes: exact volume
(0-100) and mute on/off, read back and undoable exactly. Commands: play, pause, stop, next and
previous: momentary, so they report `verified: None`, never a fake success.

Status: verified against the wire emulator (src/adapters/dlna_wire_emulator.py: HTTP SOAP and a
device description on loopback, fed through the real SSDP parser and ingest) and through the
primitives stack; no real renderer run yet. The SOAP shapes follow the UPnP AV specifications and
parsing stays tolerant; a real MediaRenderer must be recorded in docs/DEVICE_EVIDENCE.json before
claiming support.
"""
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from http.client import HTTPException
from xml.sax.saxutils import escape, unescape

AV_SERVICE = 'urn:schemas-upnp-org:service:AVTransport:1'
RC_SERVICE = 'urn:schemas-upnp-org:service:RenderingControl:1'

STATES = ('PLAYING', 'PAUSED_PLAYBACK', 'STOPPED', 'TRANSITIONING', 'NO_MEDIA_PRESENT')
WRITABLE = {'volume': tuple(range(101)), 'mute': ('on', 'off')}
COMMANDS = {'play': ('Play', {'InstanceID': '0', 'Speed': '1'}),
            'pause': ('Pause', {'InstanceID': '0'}),
            'stop': ('Stop', {'InstanceID': '0'}),
            'next': ('Next', {'InstanceID': '0'}),
            'previous': ('Previous', {'InstanceID': '0'})}

TIMEOUT_S = 3
MAX_BODY = 65536
MAX_ARGS = 16
MAX_ELEMENTS = 256
MAX_REDIRECTS = 3
SETTLE_S = 2.0
POLL_INTERVAL_S = 0.1

_NAME = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,63}')
_URN = re.compile(r'urn:[A-Za-z0-9:._-]{1,120}')
_TITLE = re.compile(r'<dc:title[^>]*>(.*?)</dc:title>', re.IGNORECASE | re.DOTALL)
_DURATION = re.compile(r'^(?:(\d+):)?(\d{1,2}):(\d{1,2}(?:\.\d+)?)$')


class DlnaBlocked(PermissionError):
    """Refused before anything was sent."""


class DlnaError(OSError):
    """The renderer could not be reached or answered something unrecognized."""


def _check_url(url, what='control URL'):
    if not isinstance(url, str) or not url or len(url) > 500:
        raise DlnaBlocked('bad %s' % what)
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != 'http' or not parts.hostname or parts.username is not None or parts.password is not None:
        raise DlnaBlocked('refusing non-http or credentialed %s %r' % (what, url))
    try:
        port = parts.port or 80
    except ValueError:
        raise DlnaBlocked('bad port in %s %r' % (what, url)) from None
    if not 1 <= port <= 65535:
        raise DlnaBlocked('bad port in %s %r' % (what, url))
    from src.fabric import netguard
    if not netguard.local_host(parts.hostname, bare_names=True):
        raise DlnaBlocked('refusing non-local %s %r' % (what, parts.hostname))
    return url


def _check_media_url(url):
    """A URL the renderer itself will fetch for load: http/https, bounded, no embedded credentials.
    The host need not be local (media usually comes from a CDN); the owner names the URL."""
    if not isinstance(url, str) or not url or len(url) > 1000:
        raise DlnaBlocked('load needs one media URL (max 1000 characters)')
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password:
        raise DlnaBlocked('refusing load URL %r' % (url[:60],))
    return url


def soap_envelope(service_type, action, args):
    """One SOAP 1.1 request body. Names are validated, values escaped, size bounded."""
    if not isinstance(service_type, str) or not _URN.fullmatch(service_type):
        raise DlnaBlocked('bad SOAP service %r' % (service_type,))
    if not isinstance(action, str) or not _NAME.fullmatch(action):
        raise DlnaBlocked('bad SOAP action %r' % (action,))
    if not isinstance(args, dict) or len(args) > MAX_ARGS:
        raise DlnaBlocked('bad SOAP arguments')
    body = []
    for name, value in args.items():
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise DlnaBlocked('bad SOAP argument name %r' % (name,))
        text = escape(str(value), {'"': '&quot;', "'": '&apos;'})[:200]
        body.append('<%s>%s</%s>' % (name, text, name))
    raw = ('<?xml version="1.0" encoding="utf-8"?>'
           '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
           's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
           '<s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>'
           % (action, service_type, ''.join(body), action)).encode('utf-8')
    if len(raw) > 8192:
        raise DlnaBlocked('SOAP request too large')
    return raw


def parse_soap_response(raw):
    """SOAP body -> {field name: text}. Refuses DTDs, oversized or non-XML answers."""
    if not isinstance(raw, (bytes, bytearray)) or not raw:
        raise DlnaError('empty SOAP response')
    if len(raw) > MAX_BODY:
        raise DlnaError('SOAP response too large')
    head = bytes(raw[:4096]).upper()
    if b'<!DOCTYPE' in head or b'<!ENTITY' in head:
        raise DlnaError('SOAP response has a DTD')
    try:
        root = ET.fromstring(bytes(raw))
    except ET.ParseError:
        raise DlnaError('SOAP response is not XML') from None
    out, seen = {}, 0
    for el in root.iter():
        seen += 1
        if seen > MAX_ELEMENTS:
            raise DlnaError('SOAP response has too many elements')
        if not isinstance(el.tag, str) or el is root:
            continue
        name = el.tag.rsplit('}', 1)[-1]
        text = (el.text or '').strip()
        if text and name not in out:
            out[name] = text[:200]
    if 'errorCode' in out:
        raise DlnaError('UPnP error %s: %s' % (out['errorCode'], out.get('errorDescription', 'unknown')))
    return out


def _seconds(text):
    """'H:MM:SS.mmm', 'MM:SS' or 'HH:MM:SS' -> seconds (float), or None."""
    m = _DURATION.match(str(text or '').strip())
    if not m:
        return None
    return round(int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + float(m.group(3)), 1)


def _title(metadata):
    if not isinstance(metadata, str) or '<' not in metadata:
        return None
    m = _TITLE.search(metadata[:8192])
    return unescape(m.group(1)).strip()[:120] or None if m else None


class _BoundedRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        super().__init__()
        self.count = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.count += 1
        if self.count > MAX_REDIRECTS:
            return None
        _check_url(newurl, 'redirect URL')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_SSL_CONTEXT = None


def _https_context():
    # urllib's default HTTPSHandler eagerly builds a fresh default SSL context per opener,
    # reloading the OS certificate store every time (measured ~0.16 s per build here);
    # DLNA makes many SOAP calls, so create the default context once and share it.
    global _SSL_CONTEXT
    if _SSL_CONTEXT is None:
        _SSL_CONTEXT = ssl._create_default_https_context()
    return _SSL_CONTEXT


def _http_post(url, body, headers, timeout):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _BoundedRedirect(),
                                         urllib.request.HTTPSHandler(context=_https_context()))
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_BODY + 1)
            status = resp.status
    except urllib.error.HTTPError as e:
        raise DlnaError('POST %s: HTTP %s' % (url, e.code)) from None
    except (OSError, HTTPException, ValueError) as e:
        raise DlnaError('POST %s failed: %s' % (url, e)) from None
    if len(raw) > MAX_BODY:
        raise DlnaError('SOAP answer too large')
    if status >= 400:
        raise DlnaError('POST %s: HTTP %s' % (url, status))
    return status, raw


class DlnaTransport:
    """SOAP client for one renderer's AVTransport + RenderingControl endpoints."""

    settle_s = SETTLE_S

    def __init__(self, av_control_url, rc_control_url=None, timeout=TIMEOUT_S, send=None):
        self.av = _check_url(av_control_url, 'AVTransport control URL')
        self.rc = _check_url(rc_control_url, 'RenderingControl control URL') if rc_control_url else None
        self.timeout = max(0.5, min(float(timeout), 10.0))
        self._send = send

    def _soap(self, url, service, action, args):
        body = soap_envelope(service, action, args)
        headers = {'Content-Type': 'text/xml; charset="utf-8"',
                   'SOAPACTION': '"%s#%s"' % (service, action),
                   'Accept': 'text/xml'}
        try:
            if self._send is not None:
                status, raw = self._send(url, body, headers, self.timeout)
            else:
                status, raw = _http_post(url, body, headers, self.timeout)
        except DlnaBlocked:
            raise
        except DlnaError:
            raise
        except Exception as e:
            raise DlnaError('%s failed: %s' % (action, e)) from None
        if not isinstance(status, int) or status < 200 or status >= 400:
            raise DlnaError('%s: HTTP %r' % (action, status))
        return parse_soap_response(raw)

    def _optional(self, url, service, action, args):
        try:
            return self._soap(url, service, action, args)
        except DlnaError:
            return {}

    def read(self):
        info = self._soap(self.av, AV_SERVICE, 'GetTransportInfo', {'InstanceID': '0'})
        state = (info.get('CurrentTransportState') or '').strip().upper()
        if state not in STATES:
            raise DlnaError('unrecognized transport state %r' % (state,))
        out = {'player_state': state}
        pos = self._optional(self.av, AV_SERVICE, 'GetPositionInfo', {'InstanceID': '0'})
        if pos:
            position = _seconds(pos.get('RelTime'))
            duration = _seconds(pos.get('TrackDuration'))
            if position is not None:
                out['position_s'] = position
            if duration is not None:
                out['duration_s'] = duration
            title = _title(pos.get('TrackMetaData'))
            if title:
                out['title'] = title
        if self.rc is not None:
            vol = self._optional(self.rc, RC_SERVICE, 'GetVolume', {'InstanceID': '0', 'Channel': 'Master'})
            muted = self._optional(self.rc, RC_SERVICE, 'GetMute', {'InstanceID': '0', 'Channel': 'Master'})
            try:
                out['volume'] = max(0, min(100, int(vol['CurrentVolume'])))
            except (KeyError, TypeError, ValueError):
                pass
            m = str(muted.get('CurrentMute', '')).strip().lower()
            if m in ('0', 'false', 'off'):
                out['muted'] = 'off'
            elif m in ('1', 'true', 'on'):
                out['muted'] = 'on'
        return out

    def write(self, name, value):
        if name == 'volume':
            if self.rc is None:
                raise DlnaBlocked('this renderer has no RenderingControl service')
            if isinstance(value, bool):
                raise DlnaBlocked('volume must be an integer 0..100, got %r' % (value,))
            try:
                v = int(value)
            except (TypeError, ValueError):
                raise DlnaBlocked('volume must be an integer 0..100, got %r' % (value,)) from None
            if not 0 <= v <= 100:
                raise DlnaBlocked('volume must be an integer 0..100, got %r' % (value,))
            self._soap(self.rc, RC_SERVICE, 'SetVolume',
                       {'InstanceID': '0', 'Channel': 'Master', 'DesiredVolume': str(v)})
        elif name == 'mute':
            if self.rc is None:
                raise DlnaBlocked('this renderer has no RenderingControl service')
            if value not in ('on', 'off'):
                raise DlnaBlocked('mute must be on or off, got %r' % (value,))
            self._soap(self.rc, RC_SERVICE, 'SetMute',
                       {'InstanceID': '0', 'Channel': 'Master', 'DesiredMute': '1' if value == 'on' else '0'})
        else:
            raise DlnaBlocked('%s is not writable on a DLNA renderer' % (name,))

    def command(self, name, value=None):
        if name == 'load':
            url = _check_media_url(value)
            self._soap(self.av, AV_SERVICE, 'SetAVTransportURI',
                       {'InstanceID': '0', 'CurrentURI': url, 'CurrentURIMetaData': ''})
            self._soap(self.av, AV_SERVICE, 'Play', {'InstanceID': '0', 'Speed': '1'})
            return
        if value is not None:
            raise DlnaBlocked('%s takes no value' % (name,))
        if name not in COMMANDS:
            raise DlnaBlocked('%s is not a DLNA command' % (name,))
        action, args = COMMANDS[name]
        self._soap(self.av, AV_SERVICE, action, args)


class Dlna:
    def __init__(self, transport, settle_s=None, poll_interval=POLL_INTERVAL_S):
        self.transport = transport
        self.settle_s = max(0.0, float(getattr(transport, 'settle_s', 0.0) if settle_s is None else settle_s))
        self.poll_interval = max(0.0, float(poll_interval))
        self._before = {}
        self._order = []

    def _read_settled(self, name, target):
        val = self.transport.read().get(name)
        if val == target or self.settle_s <= 0:
            return val
        deadline = time.monotonic() + self.settle_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return val
            sleep_s = min(self.poll_interval, remaining)
            if sleep_s > 0:
                time.sleep(sleep_s)
            val = self.transport.read().get(name)
            if val == target:
                return val

    def facts(self):
        state = self.transport.read()
        out = [{'name': 'player_state', 'value': state['player_state'], 'unit': ''}]
        if 'title' in state:
            out.append({'name': 'title', 'value': state['title'], 'unit': ''})
        for name, unit in (('position_s', 's'), ('duration_s', 's'), ('volume', '%'), ('muted', '')):
            if name in state:
                out.append({'name': name, 'value': state[name], 'unit': unit})
        return out

    def set_reversible(self, name, value):
        if name not in WRITABLE:
            raise DlnaBlocked('%s is not a DLNA setting' % (name,))
        if name == 'volume':
            if isinstance(value, bool):
                raise DlnaBlocked('volume must be an integer 0..100, got %r' % (value,))
            try:
                value = int(value)
            except (TypeError, ValueError):
                raise DlnaBlocked('volume must be an integer 0..100, got %r' % (value,)) from None
            if value not in WRITABLE['volume']:
                raise DlnaBlocked('volume must be 0..100, got %r' % (value,))
        elif value not in WRITABLE['mute']:
            raise DlnaBlocked('mute must be on or off, got %r' % (value,))
        if name in self._before:
            raise DlnaBlocked('this setting has a pending Undo; undo it before changing it again')
        before = self.transport.read()
        field = 'muted' if name == 'mute' else name
        if field not in before:
            raise DlnaBlocked('the renderer does not report %s' % field)
        self.transport.write(name, value)
        after = self._read_settled(field, value)
        verified = after == value
        if verified:
            self._before[name] = before[field]
            self._order.append(name)
        return {'setting': name, 'before': before[field], 'after': after, 'verified': verified, 'reversible': True}

    def undo(self, name=None):
        if name is None:
            if not self._order:
                raise DlnaBlocked('nothing to undo')
            name = self._order[-1]
        if name not in self._before:
            raise DlnaBlocked('nothing to undo for %s' % (name,))
        target = self._before[name]
        self.transport.write(name, target)
        now = self._read_settled('muted' if name == 'mute' else name, target)
        exact = now == target
        if exact:
            self._before.pop(name, None)
            if name in self._order:
                self._order.remove(name)
        return {'setting': name, 'restored': now, 'exact': exact}

    def command(self, name, value=None):
        if name == 'load':
            _check_media_url(value)
            self.transport.command('load', value)
        elif value is not None:
            raise DlnaBlocked('%s takes no value' % (name,))
        elif name not in COMMANDS:
            raise DlnaBlocked('%s is not a DLNA command' % (name,))
        else:
            self.transport.command(name)
        # Momentary commands leave no lasting state to read back: reported as executed, never as verified.
        return {'command': name, 'value': None, 'verified': None, 'reversible': False}
