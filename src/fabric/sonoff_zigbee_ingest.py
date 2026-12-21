# SPDX-License-Identifier: Apache-2.0
"""SONOFF Zigbee: puts the device in the OpenBridge graph.

Identity is a salted pseudonym of the Zigbee IEEE address; the raw address never
reaches the snapshot — including via the label (a friendly name that *is* an
IEEE-shaped string is replaced). The friendly name otherwise stays the public
label (it is what owners see in Zigbee2MQTT). Battery sensors that stay silent
are reported UNAVAILABLE; entries without an IEEE identity are refused instead
of merging into one shared pseudonym.
"""
import re

from ..fabric.contracts import (
    Capability,
    DeviceObservation,
    Identifier,
    Link,
    now,
    opaque,
)

_IEEE_TOKEN = re.compile(r'(0x)?[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){7}|(0x)?[0-9a-fA-F]{16}', re.IGNORECASE)


def _safe_label(friendly_name, ieee_address):
    label = str(friendly_name).strip() if friendly_name is not None else ''
    if not label or _IEEE_TOKEN.search(label) or label.lower() == str(ieee_address).lower():
        return 'SONOFF Zigbee'
    return label


def ingest_sonoff_z2m(registry, device, salt, ieee_address, friendly_name, model=None, emulated=True):
    if not ieee_address or not str(ieee_address).strip():
        return {'status': 'UNAVAILABLE', 'detail': 'missing_ieee_address'}
    status = 'SIMULATED_VERIFIED' if emulated else 'IMPLEMENTED_UNVERIFIED'
    t = now()
    try:
        facts = device.facts()
    except Exception as error:  # noqa: BLE001 - ingest reports UNAVAILABLE, never aborts discovery
        return {'status': 'UNAVAILABLE', 'detail': type(error).__name__}
    try:
        obs = []
        for f in facts:
            if not isinstance(f, dict) or 'name' not in f or 'value' not in f:
                raise ValueError('malformed fact entry')
            obs.append(DeviceObservation(f['name'], f['value'], 'SONOFF_ZIGBEE', 'LAN', t, True))
        writable = bool(getattr(device, 'allow_writes', False)) and bool(getattr(device, 'is_plug', lambda: False)())
        category = 'switch' if writable else 'sensor'
        key = registry.upsert([Identifier('sonoff_ieee', opaque('sonoff_ieee', ieee_address, salt), True)],
                              category=category, label=_safe_label(friendly_name, ieee_address), observations=obs)
        perms = ('observe', 'read', 'control') if writable else ('observe', 'read')
        registry.link(Link('pc', key, 'LAN', perms, 'SONOFF_ZIGBEE'))
        registry.capability(key, Capability('sonoff_status', 'read', status, 'SONOFF_ZIGBEE',
                                            f"Zigbee2MQTT state read locally ({model or 'SONOFF Zigbee'})"))
        if writable:
            registry.capability(key, Capability('sonoff_power', 'write', status, 'SONOFF_ZIGBEE',
                                                'typed relay control, read back, exact Undo'))
    except Exception as error:  # noqa: BLE001 - ingest reports UNAVAILABLE, never aborts discovery
        return {'status': 'UNAVAILABLE', 'detail': type(error).__name__}
    return {'status': 'OK', 'devices': 1, 'emulated': emulated}
