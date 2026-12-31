"""Readable names and kinds for discovered devices, for a list a person has to choose from.

Discovery keeps what each source announced: a chip maker's name, a model code, a UUID, "workstation" for every ESP
board. This module turns that into something recognisable, from the observed facts only. Nothing is merged or removed,
the owner's own names always win, and the announced name stays visible whenever it is all there is to tell two devices apart.
"""
import re

_UUID = re.compile(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}', re.I)
_ESP = re.compile(r'(esp(32|8266)?[a-z0-9]*[_-]|espressif\b)', re.I)
_PHONE = re.compile(r'(redmi|xiaomi|poco|galaxy|realme|oneplus|pixel|iphone|oppo|vivo|huawei|honor|motorola|nokia)\b', re.I)
_SHELLY = re.compile(r'shelly([a-z0-9]*)-[0-9a-f]{6,12}', re.I)
_NOUN = {'phone': 'phone', 'tablet': 'tablet', 'tv': 'TV', 'computer': 'computer', 'iot': 'smart device', 'network': 'network device'}


def _fact(dev, name):
    fact = (dev.get('facts') or {}).get(name)
    value = fact.get('value') if isinstance(fact, dict) else None
    return value.strip() if isinstance(value, str) else ''


def clear_identity(dev):
    """Return (label, category) for one fabric snapshot device."""
    label = str(dev.get('label') or '').strip()
    category = str(dev.get('category') or 'unknown')
    owner_named = bool(dev.get('original_label')) and dev['original_label'] != label
    raw = str(dev.get('original_label') or label).strip()
    maker = _fact(dev, 'manufacturer')
    generic_kind = category in ('computer', 'unknown', 'phone')      # what a router guesses from the network alone

    shelly = _SHELLY.fullmatch(raw)
    esp = _ESP.match(raw) is not None or ('espressif' in maker.lower() and generic_kind)
    if shelly and generic_kind:
        category = 'sensor' if shelly.group(1).lower().startswith('ht') else 'iot'
    elif esp and category in ('computer', 'unknown'):
        category = 'iot'
    elif re.match(r'(meta )?quest\b', raw, re.I) and category in ('phone', 'android', 'unknown'):
        category = 'glasses'                                         # a headset, which Android calls a phone
    elif raw.upper().startswith(('SM-T', 'SM-X')) and generic_kind:
        category = 'tablet'
    elif _PHONE.match(raw) and category in ('computer', 'unknown'):
        category = 'phone'
    elif 'mercusys' in maker.lower() and generic_kind:
        category = 'network'
    if owner_named or not raw:
        return label or 'Unnamed device', category

    if _UUID.fullmatch(raw):
        brand = maker.split()[0] if maker else ''
        return f'Unnamed device ({brand})' if brand else 'Unnamed device', category
    if shelly:
        kind = 'temperature sensor' if shelly.group(1).lower().startswith('ht') else 'device'
        return f'Shelly {kind} ({raw})', category
    if raw.lower().startswith('crowpanel'):
        return f'Elecrow CrowPanel ({raw})', category
    if esp:
        return ('ESP board' if raw.lower() == 'espressif' else f'ESP board ({raw})'), category
    if re.match(r'(DESKTOP|WIN|LAPTOP)-[A-Z0-9]+$', raw):
        return f'Windows PC ({raw})', category
    if re.fullmatch(r'SM-[A-Z0-9]+', raw, re.I):
        return f'Samsung {_NOUN.get(category, "device")} ({raw})', category
    if re.fullmatch(r'Android(-\d+)?', raw, re.I):
        return f'Unidentified Android device ({raw})', category
    if raw.lower() == 'android tv':
        return 'Android TV', category
    if _PHONE.match(raw):
        return raw.replace('-', ' ').replace('_', ' '), category
    if 'mercusys' in maker.lower() and 'mercusys' not in raw.lower():
        return f'Mercusys {raw}', category
    return raw, category


def is_virtual(dev):
    """An emulator is software: there is nothing in the room to point at."""
    return 'EMULATOR' in (dev.get('handles') or {}) or str(dev.get('label') or '').startswith('Android emulator')
