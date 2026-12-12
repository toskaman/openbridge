"""Google Cast devices seen by mDNS -> one cast control endpoint in the fabric graph.

The endpoint (LAN address + CASTV2 port) stays on the internal device record, never in the
snapshot: the snapshot is what agents and remote screens read, and an address is a capability
to reach the device, not a fact to publish. Identity and observations stay in discovery.py.
"""
import ipaddress

from src.fabric.contracts import Capability, Link

CAST_PORT = 8009
MAX_PORT = 65535
EVIDENCE = ('CASTV2 over TLS 8009: play/pause/stop/next/previous, load one media URL and '
            'volume/mute, read back after each write, exact Undo; verified against a wire-level '
            'CASTV2 emulator over TLS on loopback (independent codec) and through the primitives '
            'stack, no real device run yet')


def _ipv4(address):
    if not isinstance(address, str) or not address.strip():
        return None
    try:
        return str(ipaddress.IPv4Address(address.strip()))
    except ValueError:
        return None


def cast_endpoint(inst):
    """{'host','port'} for one _googlecast._tcp instance, or None when the instance cannot be dialled."""
    if not isinstance(inst, dict) or inst.get('service') != '_googlecast._tcp':
        return None
    host = next((ip for ip in (_ipv4(a) for a in inst.get('addresses') or ()) if ip), None)
    if host is None:
        return None
    port = inst.get('port')
    if port in (None, ''):
        port = CAST_PORT
    if isinstance(port, bool):
        return None
    try:
        port = int(port)
    except (TypeError, ValueError):
        return None
    if not 1 <= port <= MAX_PORT:
        return None
    return {'host': host, 'port': port}


def attach_cast(registry, key, inst):
    """Add the cast endpoint, capability and control link to an existing device. False when unusable."""
    endpoint = cast_endpoint(inst)
    if endpoint is None or key not in registry.devices:
        return False
    registry.devices[key]['cast'] = endpoint
    registry.capability(key, Capability('media_control', 'write', 'IMPLEMENTED_UNVERIFIED',
                                        'GOOGLE_CAST', EVIDENCE))
    registry.link(Link('pc', key, 'LAN', ('observe', 'read', 'control'), 'GOOGLE_CAST'))
    return True
