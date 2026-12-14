"""Bounded, read-only SSDP/UPnP discovery: one M-SEARCH to 239.255.255.250:1900 (TTL 1), parse replies, and optionally
fetch each device description XML once (GET only, private-scope LOCATION, size and time capped). Never calls SOAP actions."""
import socket
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler, ProxyHandler
from src.fabric.mdns import default_scope, in_scope, lan_interface_ip
from src.fabric.netguard import shared_tls_context


class _NoRedirect(HTTPRedirectHandler):
    """Refuse redirects like every other adapter opener: the scope check guards the original
    LOCATION URL, and a 302 must not silently carry the fetch off-scope."""

    def redirect_request(self, *args, **kwargs):
        return None

GROUP = ('239.255.255.250', 1900)
MAX_REPLIES = 200
MAX_SERVICES = 8
SERVICE_FIELD_MAX = 200
NS = '{urn:schemas-upnp-org:device-1-0}'


def search_message(st='ssdp:all', mx=2):
    return ('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\n'
            f'MX: {mx}\r\nST: {st}\r\n\r\n').encode()


def parse_reply(data):
    lines = data.decode('utf-8', 'replace').split('\r\n')
    if not lines or not lines[0].startswith('HTTP/1.1 200'):
        raise ValueError('Not an SSDP response')
    headers = {}
    for line in lines[1:]:
        k, sep, v = line.partition(':')
        if sep and len(headers) < 30:
            headers[k.strip().lower()] = v.strip()[:300]
    if 'usn' not in headers or 'location' not in headers:
        raise ValueError('Incomplete SSDP response')
    return headers


def parse_description(raw):
    """Parse one already-fetched UPnP device description. Returns None when unusable.

    The service list is bounded (count and field length) because it feeds the DLNA control
    endpoint: an embedded sub-device may advertise many services, and control URLs are
    untrusted strings from the LAN.
    """
    if not isinstance(raw, (bytes, bytearray)) or len(raw) > 65536 or b'<!DOCTYPE' in raw or b'<!ENTITY' in raw:
        return None                                  # no DTD/entity expansion
    try:
        root = ET.fromstring(raw)
    except (ET.ParseError, LookupError):
        return None                                  # malformed XML is unusable, not an exception
    dev = root.find(f'{NS}device')
    if dev is None:
        return None
    get = lambda tag: (dev.findtext(f'{NS}{tag}') or '').strip()[:80]
    def field(service, tag):
        return (service.findtext(f'{NS}{tag}') or '').strip()[:SERVICE_FIELD_MAX]

    services = []
    for service in dev.findall(f'{NS}serviceList/{NS}service')[:MAX_SERVICES]:
        services.append({'service_type': field(service, 'serviceType'),
                         'control_url': field(service, 'controlURL')})
    return {'friendly_name': get('friendlyName'), 'manufacturer': get('manufacturer'), 'model': get('modelName'),
            'device_type': get('deviceType'), 'udn': get('UDN'), 'services': services}


def fetch_description(location, scope, timeout=2.0):
    try:
        parts = urlsplit(location)
        scheme, hostname = parts.scheme, parts.hostname
    except (ValueError, TypeError):
        return None                                  # untrusted LOCATION: malformed URL is unusable, not an exception
    if scheme != 'http' or not hostname or not in_scope(hostname, scope):
        return None
    req = Request(location, headers={'Accept': 'text/xml'}, method='GET')
    try:
        with build_opener(ProxyHandler({}), _NoRedirect(), HTTPSHandler(context=shared_tls_context())).open(req, timeout=timeout) as r:
            raw = r.read(65537)
    except (OSError, ValueError):
        return None
    return parse_description(raw)


def discover(timeout=3.0, scope=None, sock_factory=None, describe=True, fetch=fetch_description):
    scope = scope or default_scope()
    timeout = min(max(timeout, 0.5), 6.0)
    sock = sock_factory() if sock_factory else socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    replies, ignored, packets = {}, 0, 0
    try:
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        iface = None if sock_factory else lan_interface_ip(scope)
        if iface:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(iface))
        # codeql[py/bind-socket-all-network-interfaces] SSDP receive socket: every reply is
        # filtered by in_scope() and USN dedup before it can be used.
        sock.bind((iface or '0.0.0.0', 0))
        sock.sendto(search_message(), GROUP)
        deadline = time.monotonic() + timeout
        resend_at = time.monotonic() + 0.6        # UDP may drop: one repeat, as commonly done for M-SEARCH
        while packets < MAX_REPLIES:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if resend_at and time.monotonic() >= resend_at:
                sock.sendto(search_message(), GROUP); resend_at = None
            sock.settimeout(min(remaining, 0.6) if resend_at else remaining)
            try:
                data, (ip, _) = sock.recvfrom(4096)
            except socket.timeout:
                if resend_at:
                    continue
                break
            packets += 1
            if not in_scope(ip, scope):
                ignored += 1; continue
            try:
                h = parse_reply(data)
            except (ValueError, UnicodeError):
                continue
            uuid = h['usn'].split('::')[0][:80]
            # Embedded UPnP sub-devices share one description document: group by LOCATION (one physical device).
            entry = replies.setdefault(h['location'], {'uuid': uuid, 'ip': ip, 'location': h['location'], 'server': h.get('server', ''), 'types': set()})
            entry['types'].add(h.get('st', '')[:120])
    except OSError:
        return {'status': 'SSDP_UNAVAILABLE', 'devices': [], 'packets': packets, 'ignored_out_of_scope': ignored}
    finally:
        sock.close()
    devices = []
    for e in replies.values():
        e['types'] = sorted(t for t in e['types'] if t)
        if describe:
            try:
                e['description'] = fetch(e['location'], scope)
            except Exception:
                e['description'] = None
        devices.append(e)
    return {'status': 'OK', 'devices': devices, 'packets': packets, 'ignored_out_of_scope': ignored}
