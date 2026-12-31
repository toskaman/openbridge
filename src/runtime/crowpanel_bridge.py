"""Dedicated authenticated LAN HTTP bridge for Elecrow CrowPanel Advance 4.3" (ESPHome + LVGL).

Exposes a compact, ESP32-friendly JSON API without weakening the 127.0.0.1 Host
restriction of src/server.py.

The LAN listener opens only when a token is configured (--crowpanel-token,
OPENBRIDGE_CROWPANEL_TOKEN or the vault entry crowpanel-bridge-token), the same
value as `ob_hub_token` in the panel's ESPHome secrets. Without one, the bridge
still serves the local Web UI (/api/v2/crowpanel/*) but opens no LAN port.
The token travels in a header only (never in a URL): `X-OpenBridge-Token`, or
`Authorization: Bearer <token>` (a failed auth answers 401 with
`WWW-Authenticate: Bearer`). ESPHome's http_request cannot do the v5 sealed
channel, so the panel-facing listener is plain HTTP by default and anyone on
the LAN can read the token there; when a TLS context or certificate is
configured (`ssl_context`/`tls_cert`, or OB_CROWPANEL_TLS with
OB_CROWPANEL_TLS_CERT/KEY) the same listener speaks HTTPS instead. Setting
OPENBRIDGE_CROWPANEL_IP also refuses every other client address.
"""

from __future__ import annotations

import hmac
import importlib
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from ._paths import top_package
from ..fabric.discovery import DEFAULT_PROVIDERS
from ..runtime.http_guard import GuardedHandlerMixin, GuardedServerMixin, read_body

# A scan replaces the device graph, so a panel scan asks every provider except the 5 s Bluetooth listen:
# the panel firmware waits 25 s at most for its answer.
SCAN_PROVIDERS = tuple(p for p in DEFAULT_PROVIDERS if p != 'ble')


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Panel calls never follow redirects: a LAN target answering 3xx must not bounce the
    request to an unvalidated address (same refusal as the Home Assistant adapter)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_LAN_OPENER = None


def _lan_opener():
    # Built once and shared: OpenerDirector.open is stateless here, and rebuilding an opener per
    # panel call would add measurable latency to the H2 probe polling loop.
    global _LAN_OPENER
    if _LAN_OPENER is None:
        _LAN_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    return _LAN_OPENER


def _tls_env_on() -> bool:
    for name in ("OB_CROWPANEL_TLS", "OPENBRIDGE_CROWPANEL_TLS"):
        if str(os.environ.get(name, "")).strip().lower() in ("1", "true", "yes", "on"):
            return True
    return False


def _env_first(*names: str) -> str:
    for name in names:
        value = str(os.environ.get(name, "")).strip()
        if value:
            return value
    return ""


def _client_tls_context(ssl_context: ssl.SSLContext | None = None) -> ssl.SSLContext:
    if ssl_context is not None:
        try:
            if ssl_context.minimum_version < ssl.TLSVersion.TLSv1_2:
                ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
        except Exception:
            pass
        return ssl_context
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return ctx


def _split_panel_target(target: str) -> tuple[str | None, str]:
    """Split an optional http(s):// scheme off a panel target; returns (scheme, host[:port])."""
    raw = (target or "").strip()
    lowered = raw.lower()
    for scheme in ("https://", "http://"):
        if lowered.startswith(scheme):
            return scheme[:-3], raw[len(scheme):]
    return None, raw


_PANEL_OPENER_INSTALLED = False


def _panel_open(req: urllib.request.Request, timeout: float, context: ssl.SSLContext | None = None):
    """Open a panel request through urlopen (the patch point tests use), with the
    hardened no-proxy/no-redirect opener installed as the global opener once, so
    redirects and environment proxies stay refused exactly like _lan_opener.
    A default opener another module installed first is replaced, not trusted."""
    global _PANEL_OPENER_INSTALLED
    if not _PANEL_OPENER_INSTALLED:
        urllib.request.install_opener(_lan_opener())
        _PANEL_OPENER_INSTALLED = True
    if context is not None:
        return urllib.request.urlopen(req, timeout=timeout, context=context)
    return urllib.request.urlopen(req, timeout=timeout)


MAX_HUB_BYTES = 3500
MAX_DEVICES = 8
MAX_PACKS = 6
MAX_NAME_LEN = 22
MAX_LAST_RESULT_LEN = 64
MAX_BODY_BYTES = 16384
MAX_ASK_BODY_BYTES = 700_000
BODY_TIMEOUT_S = 30          # total patience for one request body (a 700 kB ask over slow Wi-Fi)
H2_SETTLE_POLL_S = 0.25      # pause between H2 online reads (one cheap GET per poll, no firmware fetch)
DEFAULT_BIND_RETRIES = 4
DEFAULT_BIND_RETRY_DELAY_S = 0.35
POLL_LOG_OK_INTERVAL_S = 60.0
POLL_LOG_ERR_INTERVAL_S = 15.0

_LOCAL_HOST_RE = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.local$",
    re.IGNORECASE,
)


def _truncate(text: Any, limit: int) -> str:
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    if limit <= 1:
        return clean[:limit]
    return clean[: limit - 1] + "~"


def _extract_host(target: str) -> str:
    raw_in = target or ""
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in raw_in):
        return ""
    raw = raw_in.strip()
    if not raw or any(c in raw for c in (" ", "/", "\\", "@", "?", "#", "%")):
        return ""
    if raw.startswith("["):
        end = raw.find("]")
        if end == -1:
            return ""
        rest = raw[end + 1:]
        if rest and (not rest.startswith(":") or not rest[1:].isascii() or not rest[1:].isdigit() or not (1 <= int(rest[1:]) <= 65535)):
            return ""
        return raw[1:end]
    if raw.count(":") == 1:
        h, port = raw.split(":", 1)
        if not port.isascii() or not port.isdigit() or not (1 <= int(port) <= 65535):
            return ""
        return h
    return raw


def _validate_panel_target(
    ip: str,
    *,
    allow_loopback: bool = False,
    https: bool | None = None,
    ssl_context: ssl.SSLContext | None = None,
) -> tuple[str, str, str, bool] | None:
    """Validate and reconstruct (scheme, authority, base_url, use_https) for a LAN panel target."""
    raw_in = ip or ""
    if any(ord(c) < 0x20 or ord(c) == 0x7F for c in raw_in):
        return None
    raw = raw_in.strip()
    if not raw or any(c in raw for c in (" ", "\t", "@", "\\", "?", "#", "%")):
        return None

    explicit_scheme: str | None = None
    if "://" in raw:
        parsed = urllib.parse.urlsplit(raw)
        if parsed.scheme.lower() not in ("http", "https"):
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        if parsed.path or parsed.query or parsed.fragment:
            return None
        explicit_scheme = "https" if parsed.scheme.lower() == "https" else "http"
        authority = parsed.netloc
    else:
        if "/" in raw:
            return None
        authority = raw

    if not authority or "@" in authority:
        return None

    bracketed = False
    port: int | None = None
    if authority.startswith("["):
        bracketed = True
        end = authority.find("]")
        if end == -1:
            return None
        raw_host = authority[1:end]
        rest = authority[end + 1:]
        if rest:
            if not rest.startswith(":") or not rest[1:].isascii() or not rest[1:].isdigit():
                return None
            port = int(rest[1:])
    elif authority.count(":") == 1:
        raw_host, port_str = authority.split(":", 1)
        if not port_str or not port_str.isascii() or not port_str.isdigit():
            return None
        port = int(port_str)
    else:
        raw_host = authority

    if port is not None and not (1 <= port <= 65535):
        return None
    if not raw_host:
        return None

    try:
        addr = ipaddress.ip_address(raw_host)
        if bracketed and addr.version != 6:
            return None
        if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
            addr = addr.ipv4_mapped
        if addr.is_loopback:
            if not allow_loopback:
                return None
        elif not (
            addr.is_private
            and not addr.is_link_local
            and not addr.is_unspecified
            and not addr.is_multicast
            and not addr.is_reserved
        ):
            return None
        canonical_host = str(addr)
        is_ipv6 = addr.version == 6
    except ValueError:
        if bracketed:
            return None
        matched = _LOCAL_HOST_RE.fullmatch(raw_host)
        if not matched:
            return None
        canonical_host = matched.group(0).lower()
        is_ipv6 = False

    use_https = (
        bool(https)
        if https is not None
        else (explicit_scheme == "https" or ssl_context is not None or _tls_env_on())
    )
    scheme = "https" if use_https else "http"
    host_part = f"[{canonical_host}]" if is_ipv6 else canonical_host
    authority_out = f"{host_part}:{port}" if port is not None else host_part
    base_url = urllib.parse.urlunsplit((scheme, authority_out, "", "", ""))
    return scheme, authority_out, base_url, use_https


def _is_valid_lan_target(target: str, allow_loopback: bool = False) -> bool:
    """Allow only private LAN IPv4/IPv6 addresses or .local mDNS hostnames."""
    raw = (target or "").strip()
    if "://" in raw:
        return False
    return _validate_panel_target(raw, allow_loopback=allow_loopback) is not None


ALLOWED_CROWPANEL_PRIMITIVES = frozenset(
    {
        "esphome_light_setting",
        "esphome_light_command",
        "esphome_light_undo",
        "ha_set",
        "ha_command",
        "ha_undo",
        "media_set",
        "media_command",
        "media_undo",
        "home_set",
        "home_command",
        "home_undo",
        "tv_wake",
        "tv_sleep",
        "wake_on_lan",
        "fan_speed",
        "tuya_command",
        "read_facts",
    }
)


def _read_vault_token(server: Any, entry: str = "crowpanel-bridge-token") -> str | None:
    """Best-effort lookup of a vault secret without coupling to a single vault module."""
    try:
        from ..fabric.credential_vault import Vault

        val = Vault().get(entry)
        if isinstance(val, str) and val.strip():
            return val.strip()
    except Exception:
        pass

    vault_obj = getattr(server, "vault", None)
    for method in ("get", "read", "get_secret"):
        fn = getattr(vault_obj, method, None)
        if callable(fn):
            try:
                val = fn(entry)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            except Exception:
                pass

    pkg = top_package()
    for mod_name in (f"{pkg}.security.vault", f"{pkg}.runtime.vault", f"{pkg}.vault"):
        try:
            mod = importlib.import_module(mod_name)
            for method in ("get", "read", "get_secret"):
                fn = getattr(mod, method, None)
                if callable(fn):
                    val = fn(entry)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
        except Exception:
            continue
    return None


def push_message_to_crowpanel(
    ip: str,
    message: str,
    timeout: float = 2.0,
    allow_loopback: bool = False,
    https: bool | None = None,
    ssl_context: ssl.SSLContext | None = None,
    auth_token: str | None = None,
) -> dict[str, Any]:
    """Push a short status message to CrowPanel's ESPHome text entity."""
    _raw_scheme, raw_target = _split_panel_target(ip or "")
    if not raw_target:
        return {"ok": False, "ip": "", "error": "NO_PANEL", "state": "NO_PANEL"}
    validated = _validate_panel_target(
        ip or "", allow_loopback=allow_loopback, https=https, ssl_context=ssl_context
    )
    if validated is None:
        return {"ok": False, "ip": raw_target, "error": "invalid_lan_target"}
    _scheme, target, base_url, use_https = validated

    clean_msg = _truncate(message, 96)
    encoded = urllib.parse.quote(clean_msg, safe="")
    url = f"{base_url}/text/OpenBridge%20Message/set?value={encoded}"
    # base_url is rebuilt by _validate_panel_target: private LAN address or .local name only,
    # no redirect and no proxy (_panel_open); the message is percent-encoded.
    # codeql[py/partial-ssrf]
    req = urllib.request.Request(url, data=b"", method="POST")
    if auth_token:
        req.add_header("Authorization", f"Bearer {auth_token}")
        req.add_header("X-OpenBridge-Token", auth_token)
    try:
        with _panel_open(req, timeout=timeout, context=(_client_tls_context(ssl_context) if use_https else None)) as resp:
            status = getattr(resp, "status", 200)
            return {
                "ok": 200 <= int(status) < 300,
                "ip": target,
                "status": int(status),
                "message": clean_msg,
            }
    except urllib.error.HTTPError as exc:
        return {"ok": False, "ip": target, "status": exc.code, "error": f"http_{exc.code}"}
    except Exception as exc:
        return {"ok": False, "ip": target, "error": _truncate(exc, 64)}


def trigger_crowpanel_sync(
    ip: str,
    timeout: float = 2.0,
    allow_loopback: bool = False,
    https: bool | None = None,
    ssl_context: ssl.SSLContext | None = None,
    auth_token: str | None = None,
) -> dict[str, Any]:
    """Trigger CrowPanel's Sync OpenBridge Hub button over LAN HTTP."""
    _raw_scheme, raw_target = _split_panel_target(ip or "")
    validated = _validate_panel_target(
        ip or "", allow_loopback=allow_loopback, https=https, ssl_context=ssl_context
    )
    if validated is None:
        return {"ok": False, "ip": raw_target, "error": "invalid_lan_target"}
    _scheme, target, base_url, use_https = validated

    url = f"{base_url}/button/Sync%20OpenBridge%20Hub/press"
    req = urllib.request.Request(url, data=b"", method="POST")
    if auth_token:
        req.add_header("Authorization", f"Bearer {auth_token}")
        req.add_header("X-OpenBridge-Token", auth_token)
    try:
        with _panel_open(req, timeout=timeout, context=(_client_tls_context(ssl_context) if use_https else None)) as resp:
            status = getattr(resp, "status", 200)
            return {"ok": 200 <= int(status) < 300, "ip": target, "status": int(status)}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "ip": target, "status": exc.code, "error": f"http_{exc.code}"}
    except Exception as exc:
        return {"ok": False, "ip": target, "error": _truncate(exc, 64)}


def _esphome_get_json(
    url: str,
    timeout: float = 2.0,
    context: ssl.SSLContext | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[bool, int, dict[str, Any] | str]:
    req = urllib.request.Request(url, method="GET")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    try:
        opened = _panel_open(req, timeout=timeout, context=context) if context is not None else _lan_opener().open(req, timeout=timeout)
        with opened as resp:
            status = int(getattr(resp, "status", 200))
            raw = resp.read(8192).decode("utf-8", errors="replace")
            if not (200 <= status < 300):
                return False, status, f"http_{status}"
            try:
                data = json.loads(raw) if raw.strip() else {}
            except json.JSONDecodeError:
                return False, status, "invalid_json"
            if not isinstance(data, dict):
                return False, status, "invalid_json"
            return True, status, data
    except urllib.error.HTTPError as exc:
        return False, exc.code, f"http_{exc.code}"
    except Exception as exc:
        return False, 0, _truncate(exc, 64)


def _parse_esphome_binary(data: dict[str, Any]) -> bool:
    val = data.get("value")
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    state = str(data.get("state") if data.get("state") is not None else (val or "")).strip().lower()
    return state in ("on", "true", "1", "online", "yes")


def _parse_esphome_text(data: dict[str, Any]) -> str:
    raw = data.get("value")
    if raw is None or raw == "":
        raw = data.get("state")
    return _truncate(raw or "", 96)


def read_crowpanel_h2(
    ip: str,
    timeout: float = 2.0,
    allow_loopback: bool = False,
    https: bool | None = None,
    ssl_context: ssl.SSLContext | None = None,
    auth_token: str | None = None,
) -> dict[str, Any]:
    """Read CrowPanel ESP32-H2 wireless module online & firmware sensors over LAN HTTP."""
    _raw_scheme, raw_target = _split_panel_target(ip or "")
    validated = _validate_panel_target(
        ip or "", allow_loopback=allow_loopback, https=https, ssl_context=ssl_context
    )
    if validated is None:
        return {"ok": False, "ip": raw_target, "error": "invalid_lan_target"}
    _scheme, target, base, use_https = validated
    context = _client_tls_context(ssl_context) if use_https else None
    headers = {"Authorization": f"Bearer {auth_token}", "X-OpenBridge-Token": auth_token} if auth_token else None

    ok_on, st_on, data_on = _esphome_get_json(
        f"{base}/binary_sensor/ESP32-H2%20Online",
        timeout=timeout,
        context=context,
        headers=headers,
    )
    if not ok_on or not isinstance(data_on, dict):
        res: dict[str, Any] = {"ok": False, "ip": target, "error": str(data_on)}
        if st_on:
            res["status"] = st_on
        return res

    ok_fw, st_fw, data_fw = _esphome_get_json(
        f"{base}/text_sensor/ESP32-H2%20Firmware",
        timeout=timeout,
        context=context,
        headers=headers,
    )
    if not ok_fw or not isinstance(data_fw, dict):
        res = {"ok": False, "ip": target, "error": str(data_fw)}
        if st_fw:
            res["status"] = st_fw
        return res

    return {
        "ok": True,
        "ip": target,
        "online": _parse_esphome_binary(data_on),
        "firmware": _parse_esphome_text(data_fw),
        "online_state": _truncate(data_on.get("state") or "", 16),
    }


def probe_crowpanel_h2(
    ip: str,
    timeout: float = 2.0,
    allow_loopback: bool = False,
    settle_s: float = 0.0,
) -> dict[str, Any]:
    """Trigger CrowPanel's Probe ESP32-H2 button then read H2 online & firmware sensors.

    settle_s is the maximum wait, capped at 5 s. Polling starts at once, so settle_s=0 is exactly one
    read pair, and it stops as soon as the online sensor answers instead of burning the whole window.
    """
    raw_target = (ip or "").strip()
    validated = (
        None
        if "://" in raw_target
        else _validate_panel_target(ip or "", allow_loopback=allow_loopback, https=False)
    )
    if validated is None:
        return {"ok": False, "ip": raw_target, "error": "invalid_lan_target"}
    _scheme, target, base, _use_https = validated

    url = f"{base}/button/Probe%20ESP32-H2/press"
    req = urllib.request.Request(url, data=b"", method="POST")
    try:
        with _lan_opener().open(req, timeout=timeout) as resp:
            status = int(getattr(resp, "status", 200))
            if not (200 <= status < 300):
                return {"ok": False, "ip": target, "status": status, "error": f"http_{status}"}
    except urllib.error.HTTPError as exc:
        return {"ok": False, "ip": target, "status": exc.code, "error": f"http_{exc.code}"}
    except Exception as exc:
        return {"ok": False, "ip": target, "error": _truncate(exc, 64)}

    settle_limit = min(max(float(settle_s), 0.0), 5.0)
    deadline = time.monotonic() + settle_limit
    # The online sensor is the readiness signal: one GET per poll, and the firmware pair is read only
    # once the module answers. A healthy H2 costs three GETs; settle_s=0 skips the loop entirely.
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        ok_on, _, data_on = _esphome_get_json(
            f"{base}/binary_sensor/ESP32-H2%20Online",
            timeout=min(timeout, max(0.01, remaining / 2.0)),
        )
        if ok_on and isinstance(data_on, dict) and _parse_esphome_binary(data_on):
            break
        pause = deadline - time.monotonic()
        if pause > 0:
            time.sleep(min(H2_SETTLE_POLL_S, pause))
    # The full pair with its normal timeout, so an offline module still reports online=false plus any
    # firmware value it published.
    last = read_crowpanel_h2(target, timeout=timeout, allow_loopback=allow_loopback)
    last["probed"] = True
    return last


def _normalize_devices(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, dict):
        if isinstance(raw.get("devices"), list):
            return [d for d in raw["devices"] if isinstance(d, dict)]
        if isinstance(raw.get("devices"), dict):
            out: list[dict[str, Any]] = []
            for key, val in raw["devices"].items():
                if isinstance(val, dict):
                    item = dict(val)
                    item.setdefault("key", key)
                    out.append(item)
            return out
        return []
    if isinstance(raw, list):
        return [d for d in raw if isinstance(d, dict)]
    return []


def _extract_ha_meta(dev: dict[str, Any], caps: Any) -> tuple[str, set[str], bool]:
    """Extract (ha_domain, allowed_ha_actions, blocked) from snapshot observations/capabilities."""
    ha_domain = ""
    ha_entity = str(dev.get("ha_entity") or dev.get("ha_entity_id") or "").strip()
    if "." in ha_entity:
        ha_domain = ha_entity.split(".", 1)[0].lower()

    obs_list = dev.get("observations") or dev.get("facts") or ()
    if not ha_domain and isinstance(obs_list, (list, tuple)):
        for obs in obs_list:
            if isinstance(obs, dict):
                k = str(obs.get("finding") or obs.get("key") or "").lower()
                v = str(obs.get("value") or "").lower()
                if k == "ha_domain" and v:
                    ha_domain = v
                    break

    allowed: set[str] = set()
    blocked = False
    if isinstance(caps, (list, set, tuple)):
        for c in caps:
            if isinstance(c, dict) and str(c.get("name") or "").lower() == "ha_control":
                if str(c.get("level") or "").upper() == "BLOCKED":
                    blocked = True
                detail = str(c.get("detail") or "")
                if detail.lower().startswith("allowed:"):
                    head = detail.split(":", 1)[1].split(";", 1)[0]
                    allowed.update(x.strip().lower() for x in head.split(",") if x.strip())
    return ha_domain, allowed, blocked


def _filter_ha_actions(candidates: list[dict[str, Any]], allowed: set[str]) -> list[dict[str, Any]]:
    if not allowed:
        return candidates
    filtered: list[dict[str, Any]] = []
    for item in candidates:
        act = str((item.get("params") or {}).get("action") or "").lower()
        if not act or act in allowed:
            filtered.append(item)
    return filtered or candidates


def _device_actions(dev: dict[str, Any]) -> list[dict[str, Any]]:
    actions: list[dict[str, Any]] = []
    category = str(dev.get("category") or dev.get("kind") or dev.get("type") or "").lower()
    adapter = str(dev.get("adapter") or dev.get("protocol") or dev.get("source") or "").lower()
    links = dev.get("links") if isinstance(dev.get("links"), dict) else {}
    caps = dev.get("capabilities") or dev.get("primitives") or []
    caps_set: set[str] = set()
    has_cap_read = False
    if isinstance(caps, (list, set, tuple)):
        for c in caps:
            if isinstance(c, dict):
                name = c.get("name") or c.get("id") or c.get("capability") or ""
                if name:
                    caps_set.add(str(name).lower())
                if str(c.get("level") or "").lower() == "read":
                    has_cap_read = True
            elif isinstance(c, (list, tuple)) and c:
                caps_set.add(str(c[0]).lower())
                if len(c) > 1 and str(c[1]).lower() == "read":
                    has_cap_read = True
            elif c is not None:
                caps_set.add(str(c).lower())

    ha_domain, ha_allowed, ha_blocked = _extract_ha_meta(dev, caps)
    is_ha = bool(ha_domain) or "ha_control" in caps_set or "ha_state" in caps_set

    if is_ha and not ha_blocked:
        dom = ha_domain or category
        if dom == "light":
            actions.extend(_filter_ha_actions([
                {"label": "On", "primitive_id": "ha_set", "params": {"action": "turn_on"}},
                {"label": "Off", "primitive_id": "ha_set", "params": {"action": "turn_off"}},
                {"label": "50%", "primitive_id": "ha_set", "params": {"action": "set_brightness", "value": 50}},
                {"label": "100%", "primitive_id": "ha_set", "params": {"action": "set_brightness", "value": 100}},
            ], ha_allowed))
        elif dom in ("vacuum", "robot"):
            actions.extend(_filter_ha_actions([
                {"label": "Start", "primitive_id": "ha_command", "params": {"action": "start"}},
                {"label": "Pause", "primitive_id": "ha_command", "params": {"action": "pause"}},
                {"label": "Dock", "primitive_id": "ha_command", "params": {"action": "return_to_base"}},
            ], ha_allowed))
        elif dom == "media_player":
            actions.extend(_filter_ha_actions([
                {"label": "On", "primitive_id": "ha_set", "params": {"action": "turn_on"}},
                {"label": "Off", "primitive_id": "ha_set", "params": {"action": "turn_off"}},
                {"label": "Play", "primitive_id": "ha_command", "params": {"action": "play"}},
                {"label": "Pause", "primitive_id": "ha_command", "params": {"action": "pause"}},
            ], ha_allowed))
        elif dom in ("switch", "plug"):
            actions.extend(_filter_ha_actions([
                {"label": "On", "primitive_id": "ha_set", "params": {"action": "turn_on"}},
                {"label": "Off", "primitive_id": "ha_set", "params": {"action": "turn_off"}},
            ], ha_allowed))
        elif dom in ("climate", "thermostat"):
            actions.extend(_filter_ha_actions([
                {"label": "21C", "primitive_id": "ha_set", "params": {"action": "set_temperature", "value": 21}},
                {"label": "19C", "primitive_id": "ha_set", "params": {"action": "set_temperature", "value": 19}},
                {"label": "Heat", "primitive_id": "ha_set", "params": {"action": "set_mode", "mode": "heat"}},
                {"label": "Off", "primitive_id": "ha_set", "params": {"action": "turn_off"}},
            ], ha_allowed))
        elif dom == "fan":
            actions.extend(_filter_ha_actions([
                {"label": "On", "primitive_id": "ha_set", "params": {"action": "turn_on"}},
                {"label": "50%", "primitive_id": "ha_set", "params": {"action": "set_speed", "value": 50}},
                {"label": "Off", "primitive_id": "ha_set", "params": {"action": "turn_off"}},
            ], ha_allowed))
        elif dom == "cover":
            actions.extend(_filter_ha_actions([
                {"label": "Open", "primitive_id": "ha_command", "params": {"action": "open"}},
                {"label": "Close", "primitive_id": "ha_command", "params": {"action": "close"}},
                {"label": "Stop", "primitive_id": "ha_command", "params": {"action": "stop"}},
            ], ha_allowed))
    else:
        if "media_control" in caps_set:
            actions.append({"label": "Play", "primitive_id": "media_command", "params": {"action": "play"}})
            actions.append({"label": "Pause", "primitive_id": "media_command", "params": {"action": "pause"}})
            actions.append({"label": "Stop", "primitive_id": "media_command", "params": {"action": "stop"}})
            actions.append({"label": "Undo", "primitive_id": "media_undo", "params": {}})
        if category == "tv":
            actions.append({"label": "Wake", "primitive_id": "tv_wake", "params": {}})
            actions.append({"label": "Sleep", "primitive_id": "tv_sleep", "params": {}})

        # Tuya switch/socket/light (tuya-switch-v1): typed on/off commands.
        _facts_now = dev.get("facts") if isinstance(dev.get("facts"), dict) else {}
        if category in ("switch", "plug", "light", "lamp") and (
                "tuya" in adapter or "tuya" in str(dev.get("profile") or "").lower()
                or isinstance(dev.get("tuya"), dict) or "switch_1" in _facts_now):
            actions.append({"label": "On", "primitive_id": "tuya_command", "params": {"command": "turn_on"}})
            actions.append({"label": "Off", "primitive_id": "tuya_command", "params": {"command": "turn_off"}})

        if category == "vacuum":
            actions.append({"label": "Start", "primitive_id": "tuya_command", "params": {"command": "start"}})
            actions.append({"label": "Pause", "primitive_id": "tuya_command", "params": {"command": "pause"}})
            actions.append({"label": "Dock", "primitive_id": "tuya_command", "params": {"command": "dock"}})

        if (
            category in ("lamp", "light", "esphome_light")
            or "esphome" in adapter
            or "esphome" in category
            or "crowpanel" in str(dev.get("name") or dev.get("label") or "").lower()
            or "esphome_light_setting" in caps_set
            or "esphome_api" in caps_set
        ):
            actions.append({"label": "Off", "primitive_id": "esphome_light_setting", "params": {"setting": "power", "value": "off"}})
            actions.append({"label": "50%", "primitive_id": "esphome_light_setting", "params": {"setting": "brightness", "value": "50"}})
            actions.append({"label": "100%", "primitive_id": "esphome_light_setting", "params": {"setting": "brightness", "value": "100"}})

        if str(dev.get("key") or "") == "pc":
            actions.append({"label": "Scan", "primitive_id": "bounded_discovery", "params": {"providers": list(SCAN_PROVIDERS)}})
            actions.append({"label": "Report", "primitive_id": "diagnostic_report", "params": {}})

        if category in ("phone", "android") and ("relay_ble_scan" in caps_set or "ble_scan" in caps_set):
            actions.append({"label": "BLE Scan", "primitive_id": "relay_ble_scan", "params": {}})

    has_read = (
        has_cap_read
        or bool(links.get("read"))
        or bool(dev.get("read_url"))
        or bool(dev.get("readable"))
        or "read_facts" in caps_set
        or "esphome_light_status" in caps_set
        or "ha_state" in caps_set
        or "inspect" in caps_set
        or "freebox_api" in caps_set
        or "lan_inventory" in caps_set
        or not actions
    )
    if has_read and len(actions) < 4:
        actions.append({"label": "Facts", "primitive_id": "read_facts", "params": {}})

    return actions[:4]


_FAMILY_ALIASES: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("vacuum", "Aspirateur", ("aspirateur", "aspirateurs", "aspiro", "robot", "robots", "vacuum", "vacuums")),
    ("tv", "TV", ("tv", "tele", "teles", "television", "televisions", "televiseur", "televiseurs", "media", "lecteur")),
    ("pc", "PC", ("pc", "ordinateur", "ordinateurs", "ordi", "windows", "computer", "computers")),
    ("phone", "Telephone", ("telephone", "telephones", "tel", "portable", "portables", "mobile", "mobiles", "smartphone", "android", "phone", "phones")),
    ("light", "Lumieres", ("lumiere", "lumieres", "lampe", "lampes", "eclairage", "light", "lights", "esphome", "crowpanel", "retroeclairage", "backlight")),
    ("plug", "Prises", ("prise", "prises", "interrupteur", "interrupteurs", "cafe", "cafetiere", "plug", "plugs", "switch", "switches")),
    ("thermostat", "Thermostat", ("thermostat", "chauffage", "clim", "climate", "radiateur")),
    ("fan", "Ventilo", ("ventilateur", "ventilateurs", "ventilo", "fan", "fans")),
    ("cover", "Volets", ("volet", "volets", "store", "stores", "rideau", "rideaux", "blind", "blinds", "cover")),
    ("router", "Reseau", ("freebox", "routeur", "router", "box")),
)
_FAMILY_LABELS = {fam: lbl for fam, lbl, _ in _FAMILY_ALIASES}
_FAMILY_LABELS_EN = {
    "vacuum": "Vacuum",
    "tv": "TV",
    "pc": "PC",
    "phone": "Phone",
    "light": "Lights",
    "plug": "Plugs",
    "thermostat": "Thermostat",
    "fan": "Fan",
    "cover": "Covers",
    "router": "Router",
}


def _fold_ascii(text: str) -> str:
    norm = unicodedata.normalize("NFKD", str(text or ""))
    stripped = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", stripped.lower()).strip()


def _extract_requested_families(text: str) -> tuple[bool, list[str], bool]:
    """Return (is_ui_request, ordered_families, reset_all)."""
    folded = _fold_ascii(text)
    padded = f" {folded} "
    ui_verb = any(
        f" {kw} " in padded
        for kw in (
            "bouton", "boutons", "button", "buttons", "controler", "controle", "controles",
            "commander", "affiche", "afficher", "montre", "montrer", "met", "mets",
            "panneau", "ecran", "interface", "ui", "dashboard", "panel", "tout les", "tous les",
        )
    )
    reset_all = any(
        f" {kw} " in padded
        for kw in ("remets tout", "reset ui", "tous les appareils", "all devices", "tout reinitialiser")
    )
    found: list[tuple[int, str]] = []
    for fam, _lbl, words in _FAMILY_ALIASES:
        best_pos = None
        for w in words:
            idx = padded.find(f" {w} ")
            if idx != -1 and (best_pos is None or idx < best_pos):
                best_pos = idx
        if best_pos is not None:
            found.append((best_pos, fam))
    found.sort(key=lambda item: item[0])
    ordered = [fam for _pos, fam in found]
    is_ui = reset_all or (ui_verb and bool(ordered)) or (len(ordered) >= 2 and ui_verb)
    return is_ui, ordered, reset_all


def _device_matches_family(dev: dict[str, Any], family: str) -> bool:
    category = str(dev.get("category") or dev.get("kind") or "").lower()
    name = _fold_ascii(str(dev.get("name") or dev.get("label") or ""))
    key = str(dev.get("key") or dev.get("device_key") or "").lower()
    ha_dom, _, _ = _extract_ha_meta(dev, dev.get("capabilities") or ())

    if family == "vacuum":
        return category in ("vacuum", "robot") or ha_dom == "vacuum" or "robot" in name or "aspir" in name
    if family == "tv":
        return (category in ("tv", "media_player", "media", "speaker") or ha_dom == "media_player"
                or "tv" in name or "webos" in name)
    if family == "pc":
        return key == "pc" or (
            category in ("pc", "computer") and "crowpanel" not in name and "esphome" not in name
        )
    if family == "phone":
        return category in ("phone", "android") or "phone" in name or "android" in name
    if family == "light":
        return (
            category in ("lamp", "light", "esphome_light")
            or ha_dom == "light"
            or "crowpanel" in name
            or "esphome" in name
            or "light" in name
            or "lumiere" in name
        )
    if family == "plug":
        return category in ("plug", "switch") or ha_dom == "switch"
    if family == "thermostat":
        return category in ("thermostat", "climate") or ha_dom == "climate"
    if family == "fan":
        return category == "fan" or ha_dom == "fan"
    if family == "cover":
        return category == "cover" or ha_dom == "cover"
    if family == "router":
        return category == "router" or "freebox" in name
    return False


def _device_priority(dev: dict[str, Any]) -> tuple[int, str]:
    acts = _device_actions(dev)
    writable = sum(1 for a in acts if a.get("primitive_id") != "read_facts")
    ha_dom, _, blocked = _extract_ha_meta(dev, dev.get("capabilities") or ())
    cat = str(dev.get("category") or "").lower()
    score = writable * 15 + len(acts) * 2
    if ha_dom:
        score += 8
    if cat in ("tv", "vacuum", "robot", "light", "esphome_light", "pc", "phone", "thermostat", "plug"):
        score += 5
    if blocked:
        score -= 20
    if writable == 0 and cat in ("media", "sensor"):
        score -= 4
    name = str(dev.get("name") or dev.get("label") or dev.get("key") or "")
    return (-score, name.lower())


def _normalize_exec_result(res: Any) -> dict[str, Any]:
    if isinstance(res, dict):
        raw_state = res.get("state")
        if "ok" in res:
            ok = bool(res["ok"])
            state = str(raw_state or ("ok" if ok else "error"))
        else:
            state = str(raw_state or "error")
            ok = state.upper() in ("VERIFIED", "EXECUTED", "REVERTED", "EXECUTED_UNVERIFIED", "APPLIED", "OK")
        err = (res.get("errors") or [None])[0]
        msg = _truncate(
            res.get("message")
            or res.get("summary")
            or res.get("error")
            or err
            or (f"{state}: {res['after']}" if res.get("after") is not None else state),
            64,
        )
        tx = res.get("transaction_id") or res.get("tx") or res.get("tx_id") or ""
        return {"ok": ok, "state": state, "message": msg, "tx": str(tx)}
    ok = bool(getattr(res, "ok", True))
    state = str(getattr(res, "state", "ok" if ok else "error"))
    msg = _truncate(getattr(res, "message", None) or getattr(res, "error", None) or state, 64)
    tx = getattr(res, "tx", None) or getattr(res, "tx_id", None) or ""
    return {"ok": ok, "state": state, "message": msg, "tx": str(tx)}


class _CrowPanelHTTPServer(GuardedServerMixin, ThreadingHTTPServer):
    # One owner per port: a second process must fail its bind, not share the listener.
    # POSIX SO_REUSEADDR only permits re-binding TIME_WAIT sockets; on Windows
    # SO_REUSEADDR allows port hijacking, so Windows keeps SO_EXCLUSIVEADDRUSE only.
    allow_reuse_address = os.name != "nt"
    daemon_threads = True
    max_connections = 16         # one panel needs 2-3; the rest is a flood
    header_deadline_s = 5.0

    def server_bind(self) -> None:
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if os.name == "nt" and exclusive is not None:
            try:
                self.socket.setsockopt(socket.SOL_SOCKET, exclusive, 1)
            except OSError:
                pass
        super().server_bind()

    def __init__(self, server_address: tuple[str, int], handler_cls: type[BaseHTTPRequestHandler], bridge: "CrowPanelBridge"):
        self.bridge = bridge
        super().__init__(server_address, handler_cls)


class _CrowPanelHandler(GuardedHandlerMixin, BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 10                 # per recv/send; also closes idle keep-alive connections

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def handle_one_request(self) -> None:
        try:
            super().handle_one_request()
        except (TimeoutError, socket.timeout):
            self.close_connection = True
            bridge: CrowPanelBridge | None = getattr(self.server, "bridge", None)
            if bridge is not None:
                client_ip = self.client_address[0] if self.client_address else ""
                bridge.record_poll(client_ip, "timeout", path=getattr(self, "path", "") or "", status=408)

    def _send_json(self, status: int, payload: dict[str, Any], extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def _authenticate(self, parsed: urllib.parse.ParseResult) -> bool:
        bridge: CrowPanelBridge = self.server.bridge  # type: ignore[attr-defined]
        client_ip = self.client_address[0] if self.client_address else ""
        if bridge.client_ip_locked and self.client_address[0] != bridge.crowpanel_ip:
            bridge.record_poll(client_ip, "403_ip_locked", path=parsed.path, status=403)
            self._send_json(403, {"ok": False, "error": "client_not_allowed"})
            return False
        # Header only: a token in the URL ends up in proxy logs and browser history.
        # X-OpenBridge-Token (the panel's ESPHome header) or Authorization: Bearer.
        candidate = self.headers.get("X-OpenBridge-Token") or ""
        authorization = self.headers.get("Authorization") or ""
        bearer = authorization[7:].strip() if authorization[:7].lower() == "bearer " else ""
        token_bytes = bridge.token.encode("utf-8")
        if not any(hmac.compare_digest(value.encode("utf-8"), token_bytes) for value in (candidate, bearer) if value):
            bridge.record_poll(client_ip, "401_token", path=parsed.path, status=401)
            self._send_json(401, {"ok": False, "error": "unauthorized"}, {"WWW-Authenticate": "Bearer"})
            return False
        bridge.note_client_ip(self.client_address[0])
        return True

    def _read_json_body(self, max_bytes: int = MAX_BODY_BYTES) -> dict[str, Any] | None:
        length_hdr = self.headers.get("Content-Length", "0").strip()
        try:
            length = int(length_hdr)
        except ValueError:
            self._send_json(400, {"ok": False, "error": "invalid_content_length"})
            return None
        if length < 0 or length > max_bytes:
            self._send_json(413, {"ok": False, "error": "payload_too_large"})
            return None
        if length == 0:
            return {}
        try:
            raw = read_body(self.rfile, length, BODY_TIMEOUT_S)
        except (TimeoutError, ValueError, OSError):
            self.close_connection = True
            bridge: CrowPanelBridge | None = getattr(self.server, "bridge", None)
            if bridge is not None:
                client_ip = self.client_address[0] if self.client_address else ""
                bridge.record_poll(client_ip, "timeout", path=urllib.parse.urlsplit(self.path).path, status=408)
            try:
                self._send_json(408, {"ok": False, "error": "body_timeout"})
            except OSError:
                pass
            return None
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            self._send_json(400, {"ok": False, "error": "invalid_json"})
            return None
        if not isinstance(data, dict):
            self._send_json(400, {"ok": False, "error": "json_object_required"})
            return None
        return data

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if not self._authenticate(parsed):
            return
        bridge: CrowPanelBridge = self.server.bridge  # type: ignore[attr-defined]
        client_ip = self.client_address[0] if self.client_address else ""
        if parsed.path == "/crowpanel/health":
            bridge.record_poll(client_ip, "ok", path=parsed.path, status=200)
            self._send_json(200, bridge.health_lite())
            return
        if parsed.path == "/crowpanel/hub":
            bridge.record_poll(client_ip, "ok", path=parsed.path, status=200)
            self._send_json(200, bridge.hub_summary())
            return
        if parsed.path == "/crowpanel/h2":
            qs = urllib.parse.parse_qs(parsed.query)
            ip = str((qs.get("ip") or [""])[0] or bridge.crowpanel_ip or "").strip()
            res = bridge.handle_h2_status(ip=ip)
            status = 200 if res.get("ok") else (400 if res.get("error") == "invalid_lan_target" else 502)
            self._send_json(status, res)
            return
        self._send_json(404, {"ok": False, "error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlsplit(self.path)
        if not self._authenticate(parsed):
            return
        bridge: CrowPanelBridge = self.server.bridge  # type: ignore[attr-defined]

        if parsed.path == "/crowpanel/scan":
            self._send_json(200, bridge.handle_scan())
            return

        if parsed.path == "/crowpanel/h2/probe":
            body = self._read_json_body()
            if body is None:
                return
            ip = str(body.get("ip") or bridge.crowpanel_ip or "").strip()
            res = bridge.handle_h2_probe(ip=ip)
            status = 200 if res.get("ok") else (400 if res.get("error") == "invalid_lan_target" else 502)
            self._send_json(status, res)
            return

        if parsed.path == "/crowpanel/execute":
            body = self._read_json_body()
            if body is None:
                return
            result = bridge.handle_execute(body)
            self._send_json(200 if result.get("ok") else 400, result)
            return

        if parsed.path == "/crowpanel/push_message":
            body = self._read_json_body()
            if body is None:
                return
            ip = str(body.get("ip") or bridge.crowpanel_ip or "").strip()
            message = str(body.get("message") or "").strip()
            if not message:
                self._send_json(400, {"ok": False, "error": "message_required"})
                return
            if not ip:
                self._send_json(409, {"ok": False, "error": "NO_PANEL", "state": "NO_PANEL",
                                      "reason": "NO_PANEL", "health": bridge.health()})
                return
            res = push_message_to_crowpanel(ip, message)
            self._send_json(200 if res.get("ok") else 400, res)
            return

        if parsed.path == "/crowpanel/ask":
            body = self._read_json_body(max_bytes=MAX_ASK_BODY_BYTES)
            if body is None:
                return
            res = bridge.handle_ask(body)
            status = int(res.pop("_http_status", 200 if res.get("ok") else 400))
            self._send_json(status, res)
            return

        self._send_json(404, {"ok": False, "error": "not_found"})


class CrowPanelBridge:
    """Authenticated LAN bridge between OpenBridge runtime and Elecrow CrowPanel."""

    def __init__(
        self,
        server: Any,
        host: str = "0.0.0.0",
        port: int = 18799,
        token: str | None = None,
        auth_token: str | None = None,
        https: bool | None = None,
        ssl_context: ssl.SSLContext | None = None,
        tls_cert: str | None = None,
        tls_key: str | None = None,
    ):
        self.server = server
        self.host = host
        self._requested_port = int(port)
        self.port = int(port)
        sources = (
            ("argument", (token or auth_token or "").strip()),
            ("environment", ((os.environ.get("OPENBRIDGE_CROWPANEL_TOKEN") or os.environ.get("OB_CROWPANEL_TOKEN")) or "").strip()),
            ("vault", _read_vault_token(server, "crowpanel-bridge-token") or ""),
        )
        self.token_source, self.token = next(((src, tok) for src, tok in sources if tok), ("none", ""))
        if not self.token:
            self.token = secrets.token_urlsafe(18)   # never shown; no LAN listener is opened without a configured token
        self.auth_token = self.token
        # TLS is fail-closed: asking for it (explicitly, via env, via a context
        # or via a certificate) without a usable context/certificate refuses
        # to construct instead of silently falling back to plain HTTP.
        cert = (tls_cert or "").strip() or _env_first("OB_CROWPANEL_TLS_CERT", "OPENBRIDGE_CROWPANEL_TLS_CERT") or None
        key = (tls_key or "").strip() or _env_first("OB_CROWPANEL_TLS_KEY", "OPENBRIDGE_CROWPANEL_TLS_KEY") or None
        want_tls = bool(https) if https is not None else (_tls_env_on() or ssl_context is not None or bool(cert))
        if ssl_context is not None:
            want_tls = True
        if want_tls and ssl_context is None:
            if not cert:
                raise ValueError(
                    "CrowPanel TLS requested but no ssl_context or tls_cert configured "
                    "(OB_CROWPANEL_TLS_CERT / OPENBRIDGE_CROWPANEL_TLS_CERT); refusing plain-HTTP fallback"
                )
            ssl_context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
            ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
            ssl_context.load_cert_chain(cert, key)
        if ssl_context is not None:
            # Every path into the TLS listener gets the floor, including a
            # caller-supplied context: TLS 1.0/1.1 stay refused everywhere.
            try:
                if ssl_context.minimum_version < ssl.TLSVersion.TLSv1_2:
                    ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2
            except Exception:
                pass
        self.ssl_context = ssl_context
        self.tls_enabled = bool(want_tls)
        self.scheme = "https" if self.tls_enabled else "http"
        env_ip = (os.environ.get("OPENBRIDGE_CROWPANEL_IP") or "").strip()
        self.crowpanel_ip: str | None = env_ip if _is_valid_lan_target(env_ip) else None
        self.client_ip_locked = self.crowpanel_ip is not None
        self._last_result = "Ready"
        self._last_scan_at: str | None = None
        self._last_scan_ok: bool | None = None
        self._last_scan_result: str | None = None
        self._pinned_families: list[str] | None = None
        self._started_monotonic: float = time.monotonic()
        self._last_seen: str | None = None
        self._last_ip: str | None = None
        self._token_rejects: int = 0
        self._poll_ok: int = 0
        self._poll_timeouts: int = 0
        self._poll_log_state: dict[tuple[str, str], tuple[float, int]] = {}
        self._last_outcome_by_ip: dict[str, str] = {}
        self._warned_no_token: bool = False
        self._last_bind_error: str | None = None
        self._listener_error: str | None = None
        self._state_lock = threading.Lock()
        self._httpd: _CrowPanelHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def record_poll(
        self,
        source_ip: str,
        outcome: str,
        *,
        path: str = "",
        status: int = 0,
    ) -> None:
        """Record poll telemetry and emit rate-limited structured logs."""
        ip = (source_ip or "unknown").strip()
        now_mono = time.monotonic()
        now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
        interval = POLL_LOG_OK_INTERVAL_S if outcome == "ok" else POLL_LOG_ERR_INTERVAL_S
        should_log = False
        suppressed = 0
        token_rejects = 0
        with self._state_lock:
            if outcome == "ok":
                self._last_seen = now_iso
                self._last_ip = ip
                self._poll_ok += 1
            elif outcome == "401_token":
                self._token_rejects += 1
            elif outcome == "timeout":
                self._poll_timeouts += 1
            token_rejects = self._token_rejects

            prev_outcome = self._last_outcome_by_ip.get(ip)
            self._last_outcome_by_ip[ip] = outcome
            key = (ip, outcome)
            last_logged, sup = self._poll_log_state.get(key, (0.0, 0))
            if prev_outcome != outcome or last_logged == 0.0 or (now_mono - last_logged) >= interval:
                should_log = True
                suppressed = sup
                self._poll_log_state[key] = (now_mono, 0)
            else:
                self._poll_log_state[key] = (last_logged, sup + 1)

        if should_log:
            hint = ""
            if outcome == "401_token":
                hint = (
                    f" hint=\"panel ob_hub_token differs from server token "
                    f"(source={self.token_source})\""
                )
            print(
                f"[CrowPanelBridge] poll ip={ip} path={path or '-'} outcome={outcome} "
                f"status={status} token_rejects={token_rejects} suppressed={suppressed}{hint}",
                flush=True,
            )

    def poll_stats(self) -> dict[str, Any]:
        with self._state_lock:
            return {
                "last_seen": self._last_seen,
                "last_ip": self._last_ip,
                "token_rejects": self._token_rejects,
                "poll_ok": self._poll_ok,
                "poll_timeouts": self._poll_timeouts,
            }

    def health_lite(self) -> dict[str, Any]:
        """Cheap authenticated liveness payload (no fabric_lock acquisition)."""
        stats = self.poll_stats()
        return {
            "ok": self.listening,
            "listening": self.listening,
            "port": self.port if self.listening else None,
            "uptime_s": int(max(0.0, time.monotonic() - self._started_monotonic)),
            **stats,
        }

    def note_client_ip(self, ip: str) -> None:
        if not self.crowpanel_ip and _is_valid_lan_target(ip):
            with self._state_lock:
                if not self.crowpanel_ip:
                    self.crowpanel_ip = ip

    def _set_last_result(self, text: str) -> None:
        with self._state_lock:
            self._last_result = _truncate(text, MAX_LAST_RESULT_LEN)

    def _record_scan(self, ok: bool, text: str) -> None:
        message = _truncate(text, MAX_LAST_RESULT_LEN)
        with self._state_lock:
            self._last_result = message
            self._last_scan_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self._last_scan_ok = bool(ok)
            self._last_scan_result = message

    def health(self) -> dict[str, Any]:
        """One status object shared by the LAN hub and the local API."""
        with self._state_lock:
            ip = self.crowpanel_ip
            last_result = self._last_result
            last_scan_at = self._last_scan_at
            last_scan_ok = self._last_scan_ok
            last_scan_result = self._last_scan_result
        if not ip:
            state, reason = "NO_PANEL", "NO_PANEL"
        elif not self.listening:
            state, reason = "NO_LISTENER", "NO_LISTENER"
        else:
            state, reason = "READY", None
        return {
            "ok": state == "READY",
            "state": state,
            "reason": reason,
            "crowpanel_ip": ip,
            "crowpanel_ip_locked": self.client_ip_locked,
            "lan_listener": self.listening,
            "tls": self.tls_enabled,
            "scheme": self.scheme,
            "port": self.port if self.listening else None,
            "last_scan": {
                "at": last_scan_at,
                "ok": last_scan_ok,
                "message": last_scan_result,
            },
            "last_scan_at": last_scan_at,
            "last_scan_ok": last_scan_ok,
            "last_result": last_result,
        }

    def handle_h2_status(self, ip: str | None = None, *, allow_loopback: bool = False) -> dict[str, Any]:
        target = str(ip or self.crowpanel_ip or "").strip()
        return read_crowpanel_h2(target, allow_loopback=allow_loopback)

    def handle_h2_probe(
        self,
        ip: str | None = None,
        *,
        allow_loopback: bool = False,
        settle_s: float = 1.0,
    ) -> dict[str, Any]:
        target = str(ip or self.crowpanel_ip or "").strip()
        res = probe_crowpanel_h2(target, allow_loopback=allow_loopback, settle_s=settle_s)
        if res.get("ok"):
            state = "online" if res.get("online") else "offline"
            fw = str(res.get("firmware") or "").strip()
            summary = f"H2 {state}: {fw}" if fw else f"H2 {state}"
            self._set_last_result(summary)
        return res

    def _get_devices(self) -> list[dict[str, Any]]:
        lock = getattr(self.server, "fabric_lock", None)
        if lock is not None:
            from contextlib import contextmanager

            @contextmanager
            def _locked():
                acquired = lock.acquire(blocking=True, timeout=2.0)
                try:
                    yield acquired
                finally:
                    if acquired:
                        lock.release()

            with _locked() as acquired:
                if not acquired:
                    return []
                snap = self._read_snapshot_unlocked()
        else:
            snap = self._read_snapshot_unlocked()
        return _normalize_devices(snap)

    def _read_snapshot_unlocked(self) -> Any:
        snap = getattr(self.server, "fabric_snapshot", None)
        if snap:
            return snap
        reg = getattr(self.server, "fabric_registry", None)
        if reg is not None and callable(getattr(reg, "snapshot", None)):
            try:
                return reg.snapshot()
            except Exception:
                return []
        return []

    def _get_packs(self) -> list[dict[str, str]]:
        try:
            from ..runtime import skill_packs

            raw_packs = skill_packs.available() or []
        except Exception:
            return []
        packs: list[dict[str, str]] = []
        for p in raw_packs[:MAX_PACKS]:
            if not isinstance(p, dict):
                continue
            pid = str(p.get("id") or "").strip()
            if not pid:
                continue
            title = p.get("title")
            if isinstance(title, dict):
                label = title.get("en") or next(iter(title.values()), pid)
            else:
                label = title or pid
            packs.append({"id": pid, "label": _truncate(label, MAX_NAME_LEN)})
        return packs

    def _get_executor(self) -> Any:
        from ..runtime import api_v2

        return api_v2.executor(self.server)

    def _select_devices(self, all_devices: list[dict[str, Any]]) -> list[dict[str, Any]]:
        with self._state_lock:
            families = list(self._pinned_families) if self._pinned_families else None
        if not families:
            ordered = sorted(all_devices, key=_device_priority)
            return ordered[:MAX_DEVICES]

        buckets: list[list[dict[str, Any]]] = []
        for fam in families:
            matched = sorted([d for d in all_devices if _device_matches_family(d, fam)], key=_device_priority)
            if matched:
                buckets.append(matched)

        picked: list[dict[str, Any]] = []
        seen_keys: set[str] = set()
        depth = 0
        while len(picked) < MAX_DEVICES and buckets:
            progressed = False
            for bucket in buckets:
                if depth < len(bucket):
                    cand = bucket[depth]
                    key = str(cand.get("key") or cand.get("device_key") or cand.get("id") or "").strip()
                    if key and key not in seen_keys:
                        seen_keys.add(key)
                        picked.append(cand)
                        progressed = True
                        if len(picked) >= MAX_DEVICES:
                            break
            if not progressed:
                break
            depth += 1

        if len(picked) < MAX_DEVICES:
            for cand in sorted(all_devices, key=_device_priority):
                key = str(cand.get("key") or cand.get("device_key") or cand.get("id") or "").strip()
                if key and key not in seen_keys:
                    seen_keys.add(key)
                    picked.append(cand)
                    if len(picked) >= MAX_DEVICES:
                        break
        return picked

    def hub_summary(self) -> dict[str, Any]:
        all_devices = self._get_devices()
        selected_devices = self._select_devices(all_devices)
        compact_devices: list[dict[str, Any]] = []
        for dev in selected_devices:
            key = str(dev.get("key") or dev.get("device_key") or dev.get("id") or "").strip()
            if not key:
                continue
            name = _truncate(dev.get("name") or dev.get("label") or key, MAX_NAME_LEN)
            category = _truncate(dev.get("category") or dev.get("kind") or "device", 16).lower()
            status = _truncate(dev.get("status") or dev.get("state") or "ready", 16).lower()
            compact_devices.append(
                {
                    "key": key,
                    "name": name,
                    "category": category,
                    "status": status,
                    "actions": _device_actions(dev),
                }
            )

        with self._state_lock:
            last_result = self._last_result

        health = self.health()
        stats = self.poll_stats()
        payload: dict[str, Any] = {
            "ok": health["ok"],
            "device_count": len(all_devices),
            "devices": compact_devices,
            "packs": self._get_packs(),
            "last_result": last_result,
            "health": health,
            "last_seen": stats["last_seen"],
            "last_ip": stats["last_ip"],
            "token_rejects": stats["token_rejects"],
            "poll_ok": stats["poll_ok"],
            "poll_timeouts": stats["poll_timeouts"],
        }
        return self._fit_budget(payload)

    def _fit_budget(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Guarantee serialized JSON remains strictly under MAX_HUB_BYTES."""
        def size_of(obj: dict[str, Any]) -> int:
            return len(json.dumps(obj, ensure_ascii=True, separators=(",", ":")).encode("utf-8"))

        if size_of(payload) <= MAX_HUB_BYTES:
            return payload

        while len(payload["devices"]) > 6 and size_of(payload) > MAX_HUB_BYTES:
            payload["devices"].pop()
        if size_of(payload) <= MAX_HUB_BYTES:
            return payload

        for dev in payload["devices"]:
            if len(dev["actions"]) > 2:
                dev["actions"] = dev["actions"][:2]
        if size_of(payload) <= MAX_HUB_BYTES:
            return payload

        while payload["devices"] and size_of(payload) > MAX_HUB_BYTES:
            payload["devices"].pop()
        while payload["packs"] and size_of(payload) > MAX_HUB_BYTES:
            payload["packs"].pop()
        if size_of(payload) > MAX_HUB_BYTES:
            payload["last_result"] = _truncate(payload["last_result"], 24)
        if size_of(payload) > MAX_HUB_BYTES:
            health = payload.get("health")
            if isinstance(health, dict):
                health["last_result"] = _truncate(health.get("last_result"), 16)
                last_scan = health.get("last_scan")
                if isinstance(last_scan, dict):
                    last_scan["message"] = _truncate(last_scan.get("message"), 16)
        return payload

    def _sync_hub_async(self) -> None:
        ip = self.crowpanel_ip
        if not ip:
            return
        threading.Thread(
            target=trigger_crowpanel_sync,
            args=(ip,),
            daemon=True,
            name="crowpanel-sync-hub",
        ).start()

    def push_reply(self, text: str, sync_hub: bool = False) -> None:
        clean = _truncate(text, MAX_LAST_RESULT_LEN)
        self._set_last_result(clean)
        self._push_async(_truncate(text, 96))
        if sync_hub:
            self._sync_hub_async()

    def handle_ask(self, body: dict[str, Any]) -> dict[str, Any]:
        """Handle voice (PCM audio_b64) or written request and update CrowPanel live."""
        import base64
        import binascii

        transcript = None
        stt_used = False
        if isinstance(body.get("text"), str) and body["text"].strip():
            transcript = body["text"].strip()
        elif isinstance(body.get("transcript"), str) and body["transcript"].strip():
            transcript = body["transcript"].strip()
        elif isinstance(body.get("audio_b64"), str) and body["audio_b64"].strip():
            try:
                pcm = base64.b64decode(body["audio_b64"], validate=True)
            except (binascii.Error, ValueError):
                return {"ok": False, "error": "invalid audio_b64", "_http_status": 400}
            from ..ai import stt_local, voice_stt

            try:
                if not stt_local.available():
                    raise voice_stt.STTBlocked("local STT not installed")
                stt_res = stt_local.transcribe_pcm(bytes(pcm), str(body.get("language") or body.get("lang") or "fr"))
                transcript = str(stt_res.get("transcript") or "").strip()
                stt_used = True
            except voice_stt.STTBlocked as exc:
                return {"ok": False, "error": str(exc), "_http_status": 409}
            except Exception as exc:
                return {"ok": False, "error": f"STT failed: {type(exc).__name__}", "_http_status": 503}

        if not transcript:
            return {"ok": False, "error": "text, transcript, or audio_b64 required", "_http_status": 400}

        sync_ui = body.get("push_to_screen", True) is not False
        target_ip = str(body.get("crowpanel_ip") or "").strip()
        if target_ip and _is_valid_lan_target(target_ip):
            self.crowpanel_ip = target_ip

        lang = str(body.get("lang") or body.get("language") or "fr").strip().lower()[:2]
        if lang not in ("fr", "en"):
            lang = "fr"

        is_ui, families, reset_all = _extract_requested_families(transcript)
        if is_ui:
            with self._state_lock:
                self._pinned_families = None if (reset_all and not families) else (families or None)
            hub = self.hub_summary()
            labels = _FAMILY_LABELS_EN if lang == "en" else _FAMILY_LABELS
            all_label = "All" if lang == "en" else "Tous"
            names = ", ".join(labels.get(f, f) for f in families) if families else all_label
            reply = f"UI: {names} ({len(hub['devices'])}/{hub['device_count']})"
            if sync_ui:
                self.push_reply(reply, sync_hub=True)
            hub["last_result"] = _truncate(reply, MAX_LAST_RESULT_LEN)
            return {
                "ok": True,
                "mode": "ui_controls",
                "transcript": transcript,
                "stt_used": stt_used,
                "reply": reply,
                "pinned_families": list(families),
                "hub": hub,
            }

        from ..ai import oracle as Oracle

        qclass = Oracle.classify(transcript)
        folded = _fold_ascii(transcript)
        if qclass != "GENERAL" or "?" in transcript or re.search(
            r"\b(?:qui est|quel(?:le)? est|combien|capitale|meteo|heure|ou est)\b", folded
        ):
            ans = Oracle.oracle_answer(transcript)
            no_answer = "No answer available" if lang == "en" else "Pas de reponse"
            reply = _truncate(str(ans.get("answer") or no_answer), 96)
            if sync_ui:
                self.push_reply(reply, sync_hub=False)
            return {
                "ok": True,
                "mode": "oracle",
                "transcript": transcript,
                "stt_used": stt_used,
                "reply": reply,
                "oracle": ans,
            }

        from ..ai import voice_intent

        all_devs = self._get_devices()
        intent_res = voice_intent.compile_intent(
            transcript,
            [{"key": d.get("key", ""), "category": d.get("category", ""), "label": d.get("label", "")}
             for d in all_devs],
            lang_hint=lang,
        )
        outcome = intent_res.get("outcome")
        if outcome == "proposal":
            prim = intent_res.get("primitive_id")
            if prim == "bounded_discovery":
                hub = self.handle_scan()
                count = hub["device_count"]
                reply = f"Scan OK: {count} devices" if lang == "en" else f"Scan OK: {count} appareils"
                if sync_ui:
                    self.push_reply(reply, sync_hub=True)
                return {
                    "ok": True,
                    "mode": "command",
                    "transcript": transcript,
                    "stt_used": stt_used,
                    "reply": reply,
                    "intent": intent_res,
                    "hub": hub,
                }
            if prim == "diagnostic_report":
                res = _normalize_exec_result(self._get_executor().execute("diagnostic_report", "pc", {}, consent=True))
                reply = res["message"] or f"Diag: {res['state']}"
                if sync_ui:
                    self.push_reply(reply, sync_hub=False)
                return {
                    "ok": res["ok"],
                    "mode": "command",
                    "transcript": transcript,
                    "stt_used": stt_used,
                    "reply": reply,
                    "intent": intent_res,
                    "execution": res,
                }
            reply = _truncate(intent_res.get("says") or prim or "Proposal ready", 96)
            if sync_ui:
                self.push_reply(reply, sync_hub=False)
            return {
                "ok": True,
                "mode": "proposal",
                "transcript": transcript,
                "stt_used": stt_used,
                "reply": reply,
                "intent": intent_res,
            }

        not_understood = "Command not understood" if lang == "en" else "Commande non comprise"
        reply = _truncate(
            intent_res.get("clarifying_question")
            or intent_res.get("reason")
            or not_understood,
            96,
        )
        if sync_ui:
            self.push_reply(reply, sync_hub=False)
        return {
            "ok": False,
            "mode": outcome or "unsupported",
            "transcript": transcript,
            "stt_used": stt_used,
            "reply": reply,
            "intent": intent_res,
        }

    def _push_async(self, text: str) -> None:
        ip = self.crowpanel_ip
        if not ip:
            return
        threading.Thread(
            target=push_message_to_crowpanel,
            args=(ip, text),
            daemon=True,
            name="crowpanel-push",
        ).start()

    def handle_scan(self) -> dict[str, Any]:
        scanned = False
        msg = "Scan done"
        try:
            ex = self._get_executor()
            devices = self._get_devices()
            has_pc = any((d.get("key") or d.get("device_key")) == "pc" for d in devices)
            if has_pc or not devices:
                res = _normalize_exec_result(
                    ex.execute(
                        "bounded_discovery",
                        "pc",
                        {"providers": list(SCAN_PROVIDERS)},
                        consent=True,
                    )
                )
                if res["ok"]:
                    scanned = True
                    msg = res["message"] or "Scan ok"
        except Exception:
            scanned = False

        if not scanned:
            try:
                from ..fabric import discovery

                providers = ("esphome_light", "mdns", "ssdp")
                adapters_fn = getattr(self.server, "fabric_adapters", None)
                salt = getattr(self.server, "fabric_salt", None)
                if salt is None:
                    salt = getattr(self.server, "host_salt", b"")
                if callable(adapters_fn):
                    res = discovery.run(adapters_fn(providers), salt, providers=providers)
                    reg = getattr(self.server, "fabric_registry", None)
                    if reg is not None and res is not None:
                        ingest = getattr(reg, "ingest", None) or getattr(reg, "update", None)
                        if callable(ingest):
                            lock = getattr(self.server, "fabric_lock", None)
                            try:
                                if lock is not None:
                                    if lock.acquire(blocking=True, timeout=2.0):
                                        try:
                                            ingest(res)
                                            if hasattr(self.server, "fabric_snapshot") and callable(getattr(reg, "snapshot", None)):
                                                self.server.fabric_snapshot = reg.snapshot()
                                        finally:
                                            lock.release()
                                else:
                                    ingest(res)
                                    if hasattr(self.server, "fabric_snapshot") and callable(getattr(reg, "snapshot", None)):
                                        self.server.fabric_snapshot = reg.snapshot()
                            except Exception:
                                pass
                    msg = "Scan ok"
                else:
                    msg = "Scan skipped: fabric_adapters unavailable"
            except Exception as exc:
                msg = f"Scan err: {_truncate(exc, 48)}"
            scanned = True

        if not scanned:
            try:
                from ..fabric import discovery

                run_fn = getattr(discovery, "run", None)
                if callable(run_fn):
                    try:
                        snap = run_fn(self.server)
                    except TypeError:
                        snap = run_fn()
                    if isinstance(snap, dict):
                        lock = getattr(self.server, "fabric_lock", None)
                        if lock is not None:
                            with lock:
                                self.server.fabric_snapshot = snap
                        else:
                            self.server.fabric_snapshot = snap
                    msg = "Discovery updated"
                    scanned = True
            except Exception as exc:
                msg = f"Scan err: {_truncate(exc, 48)}"

        self._record_scan(bool(scanned) and not msg.startswith(("Scan err", "Scan skipped")), msg)
        return self.hub_summary()

    def handle_execute(self, body: dict[str, Any]) -> dict[str, Any]:
        pack_id = str(body.get("pack_id") or "").strip()
        if pack_id:
            return self._execute_pack(pack_id)

        device_key = str(body.get("device_key") or "").strip()
        primitive_id = str(body.get("primitive_id") or "").strip()
        params = body.get("params") if isinstance(body.get("params"), dict) else {}
        if not device_key or not primitive_id:
            return {
                "ok": False,
                "state": "invalid_request",
                "message": "device_key and primitive_id (or pack_id) required",
                "tx": "",
            }

        if primitive_id not in ALLOWED_CROWPANEL_PRIMITIVES:
            err = f"Primitive '{primitive_id}' is not allowed from CrowPanel"
            self._set_last_result(err)
            return {
                "ok": False,
                "state": "BLOCKED",
                "error": err,
                "message": err,
                "tx": "",
            }

        try:
            ex = self._get_executor()
            raw = ex.execute(primitive_id, device_key, params, consent=True)
            res = _normalize_exec_result(raw)
        except Exception as exc:
            res = {"ok": False, "state": "error", "message": _truncate(exc, 64), "tx": ""}

        summary = f"{device_key}:{primitive_id} -> {res['state']}"
        self._set_last_result(res["message"] or summary)
        self._push_async(summary)
        return res

    @staticmethod
    def _pack_action_for_device(
        pack: dict[str, Any], dev_key: str, dev: dict[str, Any]
    ) -> tuple[str, dict[str, Any]] | None:
        pack_text = _fold_ascii(
            f"{pack.get('id', '')} {pack.get('name', '')} {pack.get('title', '')} {pack.get('description', '')}"
        )
        desired = "off" if any(
            kw in f" {pack_text} " for kw in (" off ", " night ", " nuit ", " sleep ", " veille ", " etein", " eco ")
        ) else "on"

        steps = pack.get("actions") or pack.get("steps") or []
        if isinstance(steps, list):
            for step in steps:
                if not isinstance(step, dict):
                    continue
                prim = str(step.get("primitive_id") or step.get("primitive") or "").strip()
                if prim in ALLOWED_CROWPANEL_PRIMITIVES and prim != "read_facts":
                    params = step.get("params") if isinstance(step.get("params"), dict) else {}
                    return prim, dict(params)

        explicit_prim = str(pack.get("primitive_id") or pack.get("primitive") or "").strip()
        if explicit_prim in ALLOWED_CROWPANEL_PRIMITIVES and explicit_prim != "read_facts":
            params = pack.get("params") if isinstance(pack.get("params"), dict) else {}
            return explicit_prim, dict(params)

        cat = str(dev.get("category") or "").lower()
        prov = str(dev.get("provider") or "").lower()
        key_l = dev_key.lower()
        if "esphome" in prov or "esphome" in key_l or (cat in ("lamp", "light") and "crowpanel" in key_l):
            return "esphome_light_setting", {"setting": "power", "value": desired}
        if cat in ("lamp", "light", "switch", "plug"):
            return "ha_set", {"state": desired}
        if cat in ("tv", "media_player"):
            return ("tv_sleep" if desired == "off" else "tv_wake"), {}
        if cat == "fan":
            return "fan_speed", {"speed": "off" if desired == "off" else "medium"}
        return None

    def _execute_pack(self, pack_id: str) -> dict[str, Any]:
        try:
            from ..runtime import skill_packs

            packs = skill_packs.available() or []
            pack = next((p for p in packs if isinstance(p, dict) and p.get("id") == pack_id), None)
            if not pack:
                return {"ok": False, "state": "not_found", "message": f"Unknown pack: {pack_id}", "tx": ""}

            devices = self._get_devices()
            devices_map = {d["key"]: d for d in devices if isinstance(d, dict) and d.get("key")}
            mapping, _missing, _amb = skill_packs.auto_map(pack, devices_map)
            targets = self._extract_mapped_keys(mapping)
            if not targets:
                msg = f"Pack {pack_id}: no matched devices"
                self._set_last_result(msg)
                return {"ok": False, "state": "no_targets", "message": msg, "tx": ""}

            ex = self._get_executor()
            ok_count = 0
            last_tx = ""
            for dev_key in targets[:MAX_DEVICES]:
                dev = devices_map.get(dev_key) or {}
                r = {"ok": False, "state": "failed", "message": "", "tx": ""}
                action = self._pack_action_for_device(pack, dev_key, dev)
                if action is not None:
                    act_prim, act_params = action
                    if act_prim in ALLOWED_CROWPANEL_PRIMITIVES:
                        try:
                            r = _normalize_exec_result(ex.execute(act_prim, dev_key, act_params, consent=True))
                        except Exception:
                            r = {"ok": False, "state": "error", "message": "", "tx": ""}
                if not r["ok"]:
                    r = _normalize_exec_result(ex.execute("read_facts", dev_key, {}, consent=True))
                if r["ok"]:
                    ok_count += 1
                if r["tx"]:
                    last_tx = r["tx"]

            ok = ok_count > 0
            state = "ok" if ok else "failed"
            msg = f"Pack {pack_id}: {ok_count}/{len(targets)} ok"
            self._set_last_result(msg)
            self._push_async(msg)
            return {"ok": ok, "state": state, "message": _truncate(msg, 64), "tx": last_tx}
        except Exception as exc:
            msg = f"Pack err: {_truncate(exc, 52)}"
            self._set_last_result(msg)
            return {"ok": False, "state": "error", "message": msg, "tx": ""}

    @staticmethod
    def _extract_mapped_keys(mapping: Any) -> list[str]:
        keys: list[str] = []
        if isinstance(mapping, dict):
            for val in mapping.values():
                if isinstance(val, str) and val.strip():
                    keys.append(val.strip())
                elif isinstance(val, dict):
                    k = val.get("key") or val.get("device_key") or val.get("id")
                    if k:
                        keys.append(str(k))
                elif isinstance(val, list):
                    for item in val:
                        if isinstance(item, str) and item.strip():
                            keys.append(item.strip())
                        elif isinstance(item, dict):
                            k = item.get("key") or item.get("device_key") or item.get("id")
                            if k:
                                keys.append(str(k))
        elif isinstance(mapping, list):
            for item in mapping:
                if isinstance(item, str) and item.strip():
                    keys.append(item.strip())
                elif isinstance(item, dict):
                    k = item.get("key") or item.get("device_key") or item.get("id")
                    if k:
                        keys.append(str(k))
        seen: set[str] = set()
        deduped: list[str] = []
        for k in keys:
            if k not in seen:
                seen.add(k)
                deduped.append(k)
        return deduped

    @property
    def base_url(self) -> str:
        return f"{self.scheme}://{self.host}:{self.port}"

    @property
    def listening(self) -> bool:
        return self._httpd is not None

    def _warn_missing_token_once(self) -> None:
        with self._state_lock:
            if self._warned_no_token:
                return
            self._warned_no_token = True
        how = ("set the panel's token in OPENBRIDGE_CROWPANEL_TOKEN (or OB_CROWPANEL_TOKEN, --crowpanel-token, "
               "or the vault entry 'crowpanel-bridge-token') and restart OpenBridge")
        if self.crowpanel_ip or self.tls_enabled:      # a panel was set up on this PC: without a token it stays offline
            print(f"[CrowPanelBridge] ERROR: No LAN listener: no token configured. The panel stays offline: {how}.",
                  flush=True)
        else:
            print("[CrowPanelBridge] No LAN listener: no token configured. Nothing to do unless you have an "
                  f"Elecrow CrowPanel; then {how}.", flush=True)

    def _serve_forever(self, httpd: _CrowPanelHTTPServer) -> None:
        try:
            httpd.serve_forever(poll_interval=0.25)
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}"
            with self._state_lock:
                self._listener_error = err
            if self._httpd is httpd:
                self._httpd = None
            print(
                f"[CrowPanelBridge] FATAL: LAN listener on {self.host}:{self.port} exited unexpectedly ({err})",
                flush=True,
            )

    def start(
        self,
        *,
        bind_retries: int = DEFAULT_BIND_RETRIES,
        bind_retry_delay_s: float = DEFAULT_BIND_RETRY_DELAY_S,
    ) -> "CrowPanelBridge":
        if self._httpd is not None:
            return self
        if self.token_source == "none":
            self._warn_missing_token_once()
            return self          # local Web UI only: no LAN port without a token the panel can know
        attempts = max(1, int(bind_retries))
        delay_s = max(0.0, float(bind_retry_delay_s))
        last_exc: OSError | None = None
        httpd: _CrowPanelHTTPServer | None = None
        for attempt in range(1, attempts + 1):
            try:
                httpd = _CrowPanelHTTPServer((self.host, self._requested_port), _CrowPanelHandler, self)
                break
            except OSError as exc:
                last_exc = exc
                with self._state_lock:
                    self._last_bind_error = str(exc)
                print(
                    f"[CrowPanelBridge] ERROR: bind {self.host}:{self._requested_port} failed "
                    f"(attempt {attempt}/{attempts}): {exc}",
                    flush=True,
                )
                if attempt < attempts and delay_s > 0:
                    time.sleep(delay_s)
        if httpd is None:
            assert last_exc is not None
            raise last_exc

        self._httpd = httpd
        with self._state_lock:
            self._last_bind_error = None
            self._listener_error = None
        self.port = int(self._httpd.server_port)
        if self.tls_enabled and self.ssl_context is not None:
            ctx = self.ssl_context
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
            # Floor pinned in __init__ on every context path and again above:
            # the remaining CodeQL alert on this wrap call is a false positive.
            # codeql[py/insecure-protocol]
            self._httpd.socket = ctx.wrap_socket(self._httpd.socket, server_side=True)
        self._thread = threading.Thread(
            target=self._serve_forever,
            args=(self._httpd,),
            daemon=True,
            name=f"crowpanel-bridge-{self.port}",
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        httpd = self._httpd
        self._httpd = None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)


def start_crowpanel_bridge(
    server: Any,
    host: str = "0.0.0.0",
    port: int = 18799,
    token: str | None = None,
    auth_token: str | None = None,
    https: bool | None = None,
    ssl_context: ssl.SSLContext | None = None,
    tls_cert: str | None = None,
    tls_key: str | None = None,
) -> CrowPanelBridge:
    """Create, start, and return a CrowPanelBridge attached to the OpenBridge server."""
    bridge = CrowPanelBridge(
        server, host=host, port=port, token=token, auth_token=auth_token,
        https=https, ssl_context=ssl_context, tls_cert=tls_cert, tls_key=tls_key,
    ).start()
    if bridge.listening:
        transport = "TLS enabled." if bridge.tls_enabled else "Plain HTTP: the token is readable on the LAN."
        print(
            f"[CrowPanelBridge] Listening on {bridge.host}:{bridge.port} "
            f"(token from {bridge.token_source}, crowpanel_ip={bridge.crowpanel_ip or 'auto'}"
            f"{', other clients refused' if bridge.client_ip_locked else ''}). {transport}",
            flush=True,
        )
    return bridge
