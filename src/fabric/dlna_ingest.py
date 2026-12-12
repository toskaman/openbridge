"""DLNA/UPnP MediaRenderer descriptions -> one SOAP control endpoint in the fabric graph.

The control URLs stay on the internal device record, never in the snapshot. Only UPnP
control URLs (http, same private host as LOCATION) are kept: an attacker on the LAN must
not be able to point OpenBridge at a foreign or non-http URL through a description document.
"""
from urllib.parse import urljoin, urlsplit

from src.fabric import netguard
from src.fabric.contracts import Capability, Link

MAX_URL = 300
MAX_SERVICES = 8
EVIDENCE = ('DLNA SOAP AVTransport + RenderingControl: play/pause/stop/next/previous, load one '
            'media URL (SetAVTransportURI + Play) and volume/mute, read back after each write, '
            'exact Undo; verified against a wire-level HTTP SOAP emulator whose description feeds '
            'the real SSDP parser and this ingest, no real device run yet')


def _http_url(url, host=None):
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not url or len(url) > MAX_URL or any(ord(c) < 0x20 or c == ' ' for c in url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme != 'http' or not parts.hostname or parts.username or parts.password:
        return None
    if port is not None and not 1 <= port <= 65535:
        return None
    name = parts.hostname.lower().rstrip('.')
    if host is not None and name != host:
        return None
    return url if netguard.local_host(name) else None


def dlna_endpoint(description, location):
    """{'location','av_control','rc_control'} for one MediaRenderer description, or None."""
    if not isinstance(description, dict):
        return None
    loc = _http_url(location)
    if loc is None:
        return None
    host = urlsplit(loc).hostname.lower().rstrip('.')
    services = description.get('services')
    if not isinstance(services, (list, tuple)):
        return None
    av = rc = None
    for service in list(services)[:MAX_SERVICES]:
        if not isinstance(service, dict):
            continue
        kind = str(service.get('service_type') or '')
        control = service.get('control_url')
        if not isinstance(control, str) or not control.strip() or len(control.strip()) > MAX_URL:
            continue
        try:
            url = _http_url(urljoin(loc, control.strip()), host)
        except ValueError:
            url = None
        if url is None:
            continue
        if 'AVTransport' in kind and av is None:
            av = url
        elif 'RenderingControl' in kind and rc is None:
            rc = url
    if av is None:
        return None
    return {'location': loc, 'av_control': av, 'rc_control': rc}


def attach_dlna(registry, key, description, location):
    """Add the DLNA endpoint, capability and control link to an existing device. False when unusable."""
    endpoint = dlna_endpoint(description, location)
    if endpoint is None or key not in registry.devices:
        return False
    registry.devices[key]['dlna'] = endpoint
    registry.capability(key, Capability('media_control', 'write', 'IMPLEMENTED_UNVERIFIED',
                                        'DLNA', EVIDENCE))
    registry.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'), 'DLNA'))
    return True
