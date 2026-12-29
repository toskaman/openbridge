"""DLNA/UPnP MediaRenderer: wire emulator. A real peer on loopback: an HTTP server that serves the
device description XML (AVTransport + RenderingControl service list with control URLs) and answers
SOAP actions on those URLs with UPnP-shaped responses and faults, including HTTP 500 with a SOAP
Fault for invalid actions, exactly as renderers on the LAN do. The in-process DlnaEmulator keeps
mirroring the transport surface for unit tests; this emulator exercises DlnaTransport over real
HTTP, and its description feeds src.fabric.ssdp.parse_description and the DLNA ingest unchanged.

State mirrors a renderer: transport state, a clock-advancing position while playing, volume and
mute, and the current URI/title set by SetAVTransportURI. Fault injection flags mirror the
in-process emulator: drop_writes acknowledges writes without applying them, no_media reports
NO_MEDIA_PRESENT and faults transport commands, no_renderer omits RenderingControl from the
description and 404s its endpoint, slow_s delays every answer.
"""
import threading
import time
import urllib.parse
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

AV_SERVICE = 'urn:schemas-upnp-org:service:AVTransport:1'
RC_SERVICE = 'urn:schemas-upnp-org:service:RenderingControl:1'
AV_PATH = '/upnp/control/AVTransport1'
RC_PATH = '/upnp/control/RenderingControl1'
DESCRIPTION_PATH = '/description.xml'


def _hms(seconds):
    seconds = max(0.0, float(seconds or 0))
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    secs_text = ('%06.3f' % secs) if secs % 1 else ('%02d' % int(secs))
    return '%d:%02d:%s' % (hours, minutes, secs_text)


class DlnaWireEmulator:
    def __init__(self, host='127.0.0.1', port=0, friendly_name='Emulated MediaRenderer',
                 title='Emulated track', duration_s=180.0, volume=30, muted=False):
        self.host = host
        self._requested_port = int(port)
        self.port = None
        self.friendly_name = friendly_name
        self.state = 'PLAYING'
        self.title = title
        self.uri = ''
        self.duration_s = float(duration_s)
        self.volume = int(volume)
        self.muted = bool(muted)
        self.drop_writes = False
        self.no_media = False
        self.no_renderer = False
        self.slow_s = 0.0
        self.history = []            # (action, args dict) per SOAP call
        self._position_base = 12.0
        self._position_since = time.monotonic()
        self._lock = threading.Lock()
        self._server = None
        self._thread = None

    # -- lifecycle ---------------------------------------------------------
    def start(self):
        emulator = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                emulator._handle_get(self)

            def do_POST(self):
                emulator._handle_post(self)

        self._server = ThreadingHTTPServer((self.host, self._requested_port), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    @property
    def location(self):
        return 'http://%s:%d%s' % (self.host, self.port, DESCRIPTION_PATH)

    @property
    def av_control(self):
        return 'http://%s:%d%s' % (self.host, self.port, AV_PATH)

    @property
    def rc_control(self):
        return 'http://%s:%d%s' % (self.host, self.port, RC_PATH)

    # -- state -------------------------------------------------------------
    def _position(self):
        pos = self._position_base
        if self.state == 'PLAYING':
            pos += time.monotonic() - self._position_since
        if self.duration_s > 0 and pos >= self.duration_s >= 0 and self.state == 'PLAYING' \
                and self.duration_s > 0:
            pos = self.duration_s
            self.state = 'STOPPED'
        return pos

    def _freeze(self):
        self._position_base = self._position()
        self._position_since = time.monotonic()

    # -- HTTP handling -------------------------------------------------------
    def _send(self, handler, code, body, content_type='text/xml; charset="utf-8"'):
        raw = body.encode('utf-8') if isinstance(body, str) else body
        handler.send_response(code)
        handler.send_header('Content-Type', content_type)
        handler.send_header('Content-Length', str(len(raw)))
        handler.end_headers()
        handler.wfile.write(raw)

    def description_xml(self):
        rc_service = ''
        if not self.no_renderer:
            rc_service = ('<service><serviceType>%s</serviceType><serviceId>urn:upnp-org:serviceId:RenderingControl</serviceId>'
                          '<controlURL>%s</controlURL><eventSubURL>/upnp/event/RenderingControl1</eventSubURL>'
                          '<SCPDURL>/upnp/RenderingControl1.xml</SCPDURL></service>' % (RC_SERVICE, RC_PATH))
        return ('<?xml version="1.0" encoding="utf-8"?>'
                '<root xmlns="urn:schemas-upnp-org:device-1-0"><specVersion><major>1</major><minor>0</minor></specVersion>'
                '<device><deviceType>urn:schemas-upnp-org:device:MediaRenderer:1</deviceType>'
                '<friendlyName>%s</friendlyName><manufacturer>OpenBridge emulator</manufacturer>'
                '<modelName>WireEmulator</modelName><UDN>uuid:00000000-0000-0000-0000-00000000c0de</UDN>'
                '<serviceList>'
                '<service><serviceType>%s</serviceType><serviceId>urn:upnp-org:serviceId:AVTransport</serviceId>'
                '<controlURL>%s</controlURL><eventSubURL>/upnp/event/AVTransport1</eventSubURL>'
                '<SCPDURL>/upnp/AVTransport1.xml</SCPDURL></service>%s'
                '</serviceList></device></root>'
                % (escape(self.friendly_name), AV_SERVICE, AV_PATH, rc_service))

    def _handle_get(self, handler):
        if urllib.parse.urlsplit(handler.path).path == DESCRIPTION_PATH:
            self._send(handler, 200, self.description_xml())
        else:
            self._send(handler, 404, 'not found', 'text/plain')

    def _soap_ok(self, handler, service, action, fields):
        inner = ''.join('<%s>%s</%s>' % (k, escape(str(v)), k) for k, v in fields.items())
        body = ('<?xml version="1.0" encoding="utf-8"?>'
                '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
                '<s:Body><u:%sResponse xmlns:u="%s">%s</u:%sResponse></s:Body></s:Envelope>'
                % (action, service, inner, action))
        self._send(handler, 200, body)

    def _soap_fault(self, handler, code, description):
        body = ('<?xml version="1.0" encoding="utf-8"?>'
                '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
                's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
                '<s:Body><s:Fault><faultcode>s:Client</faultcode><faultstring>UPnPError</faultstring>'
                '<detail><UPnPError xmlns="urn:schemas-upnp-org:control-1-0">'
                '<errorCode>%s</errorCode><errorDescription>%s</errorDescription>'
                '</UPnPError></detail></s:Fault></s:Body></s:Envelope>'
                % (code, escape(description)))
        self._send(handler, 500, body)

    def _handle_post(self, handler):
        if self.slow_s > 0:
            time.sleep(self.slow_s)
        path = urllib.parse.urlsplit(handler.path).path
        length = int(handler.headers.get('Content-Length') or 0)
        raw = handler.rfile.read(min(length, 65536)) if length else b''
        head = raw.upper()
        if b'<!DOCTYPE' in head or b'<!ENTITY' in head:
            self._soap_fault(handler, 501, 'bad SOAP body')
            return
        try:
            # Body capped at 64 KiB above and DOCTYPE/ENTITY rejected before this parse,
            # mirroring DlnaTransport.parse_soap_response.
            # codeql[py/xml-bomb]
            root = ET.fromstring(raw)
        except ET.ParseError:
            self._soap_fault(handler, 501, 'bad SOAP body')
            return
        action_el = None
        for el in root.iter():
            if isinstance(el.tag, str) and el.tag.rsplit('}', 1)[-1] not in ('Envelope', 'Body'):
                action_el = el
                break
        if action_el is None:
            self._soap_fault(handler, 501, 'no action')
            return
        action = action_el.tag.rsplit('}', 1)[-1]
        args = {}
        for child in action_el:
            if isinstance(child.tag, str):
                args[child.tag.rsplit('}', 1)[-1]] = (child.text or '').strip()
        with self._lock:
            self.history.append((action, dict(args)))
            self._dispatch(handler, path, action, args)

    def _dispatch(self, handler, path, action, args):
        if path == RC_PATH and self.no_renderer:
            self._send(handler, 404, 'no RenderingControl service', 'text/plain')
            return
        if path not in (AV_PATH, RC_PATH):
            self._send(handler, 404, 'unknown control URL', 'text/plain')
            return
        service = RC_SERVICE if path == RC_PATH else AV_SERVICE
        if action == 'GetTransportInfo':
            state = 'NO_MEDIA_PRESENT' if self.no_media else self._position_state()
            self._soap_ok(handler, service, action,
                          {'CurrentTransportState': state, 'CurrentTransportStatus': 'OK', 'CurrentSpeed': '1'})
        elif action == 'GetPositionInfo':
            metadata = ('<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
                        'xmlns:dc="http://purl.org/dc/elements/1.1/"><item id="1" parentID="0">'
                        '<dc:title>%s</dc:title></item></DIDL-Lite>' % escape(self.title))
            self._soap_ok(handler, service, action,
                          {'Track': '1', 'TrackDuration': _hms(self.duration_s),
                           'TrackMetaData': metadata, 'TrackURI': self.uri,
                           'RelTime': _hms(self._position()), 'AbsTime': _hms(self._position()),
                           'RelCount': '2147483647', 'AbsCount': '2147483647'})
        elif action == 'SetAVTransportURI':
            if not self.drop_writes:
                self.uri = args.get('CurrentURI', '')[:1000]
                base = urllib.parse.urlsplit(self.uri).path.rsplit('/', 1)[-1]
                self.title = urllib.parse.unquote(base).rsplit('.', 1)[0][:120] or 'Loaded media'
                self._position_base = 0.0
                self._position_since = time.monotonic()
                self.state = 'STOPPED'
            self._soap_ok(handler, service, action, {})
        elif action in ('Play', 'Pause', 'Stop', 'Next', 'Previous'):
            if self.no_media:
                self._soap_fault(handler, 701, 'Transition not available')
                return
            if not self.drop_writes:
                self._freeze()
                self.state = {'Play': 'PLAYING', 'Pause': 'PAUSED_PLAYBACK',
                              'Stop': 'STOPPED'}.get(action, self.state)
                if action == 'Stop':
                    self._position_base = 0.0
                if action in ('Next', 'Previous'):
                    self._position_base = 0.0
            self._soap_ok(handler, service, action, {})
        elif action == 'GetVolume':
            self._soap_ok(handler, service, action, {'CurrentVolume': self.volume})
        elif action == 'SetVolume':
            try:
                value = int(args.get('DesiredVolume', ''))
            except ValueError:
                self._soap_fault(handler, 402, 'Invalid Args')
                return
            if not 0 <= value <= 100:
                self._soap_fault(handler, 402, 'Invalid Args')
                return
            if not self.drop_writes:
                self.volume = value
            self._soap_ok(handler, service, action, {})
        elif action == 'GetMute':
            self._soap_ok(handler, service, action, {'CurrentMute': '1' if self.muted else '0'})
        elif action == 'SetMute':
            if not self.drop_writes:
                self.muted = args.get('DesiredMute', '0') == '1'
            self._soap_ok(handler, service, action, {})
        else:
            self._soap_fault(handler, 401, 'Invalid Action')

    def _position_state(self):
        self._position()
        return self.state
