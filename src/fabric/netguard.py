"""Local-network host guard, shared by every adapter and client.

One definition of "local enough for plain HTTP / direct pairing": loopback, private and
link-local IPs, the Tailscale/WireGuard mesh (100.64.0.0/10, *.ts.net — the mesh already
encrypts), localhost-style names and LAN suffixes (.local, .lan, .home.arpa). Anything else —
public IPs, public DNS names, URLs with credentials or odd characters — is refused.

Callers add their own extras (a vendor default name) and decide whether bare single-label
hostnames are acceptable: device adapters allow them (mDNS short names like `lamp`), URL
validators do not (a bare name could resolve through a search domain to the public internet).

This module also owns the one shared default TLS context (`shared_tls_context`): urllib's
default HTTPSHandler otherwise rebuilds it — reloading the OS certificate store — for every
opener an adapter builds per call.
"""
import ipaddress
import ssl

TAILNET = ipaddress.ip_network('100.64.0.0/10')   # Tailscale / CGNAT range: reachable only inside the private mesh

LOCAL_NAMES = ('localhost', 'homeassistant')
LOCAL_SUFFIXES = ('.localhost', '.local', '.lan', '.home.arpa', '.ts.net')


def local_host(host, bare_names=False, extra_names=(), extra_suffixes=()):
    """True when host is clearly local. See module docstring for the exact rules."""
    h = (host or '').strip().lower().rstrip('.') if isinstance(host, str) else ''
    if not h or '/' in h or '\\' in h or '@' in h or ' ' in h:
        return False
    extra_n = {str(e).lower() for e in (extra_names or ())}
    extra_s = tuple(str(e).lower() for e in (extra_suffixes or ()))
    if h in LOCAL_NAMES or h in extra_n:
        return True
    if h.endswith(LOCAL_SUFFIXES + extra_s):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        pass
    else:
        # ::1 is loopback but also inside the reserved ::/8, so loopback is settled first.
        if ip.is_loopback:
            return True
        # 0.0.0.0 and 255.255.255.255 are wildcards: they name "every address", never one device.
        # IPv4 link-local (169.254.0.0/16) is autoconfiguration and the cloud metadata surface, not a LAN.
        if ip.is_unspecified or ip.is_multicast or ip.is_reserved or (ip.version == 4 and ip.is_link_local):
            return False
        return ip.is_private \
            or (ip.version == 4 and ip in TAILNET) \
            or (ip.version == 6 and ip.is_link_local)
    if not bare_names:
        return False
    return '.' not in h and h.replace('-', '').replace('_', '').isalnum()


def require_local(host, what='host', **kw):
    """local_host(), but raising ValueError with a readable reason instead of returning False."""
    if not local_host(host, **kw):
        raise ValueError('refusing non-local %s %r' % (what, host))
    return host


_SHARED_TLS_CONTEXT = None


def shared_tls_context():
    """The default TLS context, created once per process and shared by every adapter opener.

    `ssl.create_default_context(ssl.Purpose.SERVER_AUTH)` is the exact context urllib's
    HTTPSHandler builds by default (its private `_create_default_https_context` is an alias
    of it); sharing it avoids reloading the OS certificate store on every call (measured
    ~0.16 s per rebuild on Windows). An SSLContext is thread-safe for wrapping sockets once
    created, so concurrent adapter calls may share it.
    """
    global _SHARED_TLS_CONTEXT
    if _SHARED_TLS_CONTEXT is None:
        _SHARED_TLS_CONTEXT = ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    return _SHARED_TLS_CONTEXT
