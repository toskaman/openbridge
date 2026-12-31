"""Device registry with conservative identity resolution.

Rules: observations merge into one device only when they share a STRONG identifier of the same kind.
Weak signals (same IP, same name, randomized MAC) only create a 'possible_same' hint; they never merge
and never let an action target a different device."""
import hashlib
import re
import threading
import uuid
from ..fabric.contracts import DeviceObservation, Capability, Link, LINK_GRANTS, now
from ..fabric.contracts import Identifier as Identifier  # re-exported: imported from here elsewhere

MAX_DEVICES = 2000
# More specific evidence wins: a TV that also speaks HomeKit stays a TV.
CATEGORY_RANK = {'unknown': 0, 'ble': 1, 'iot': 2, 'nas': 3, 'printer': 3, 'media': 4, 'computer': 5, 'hub': 5, 'android': 5,
                 'network': 5, 'apple': 5, 'vacuum': 6, 'phone': 6, 'watch': 6, 'tv': 6, 'router': 7}
MAX_OBSERVATIONS_PER_DEVICE = 200
LABEL_MAX = 80
_CTRL_CHARS = re.compile(r'[\x00-\x1f\x7f]+')


def sanitize_label(label):
    """Make an untrusted discovery label safe for prompts, UI and logs.

    Labels arrive from LAN/radio data (mDNS txt, BLE names, SSDP/UPnP
    descriptions, DHCP hostnames) and are interpolated into model prompts
    (nl_plan/composer build one '- label (category)' line per device), so
    a newline in a label breaks out of its line. Controls collapse to a
    space, whitespace runs collapse, over-long labels truncate, and an
    empty/non-string label falls back to 'Device' (never drop the device).
    """
    if not isinstance(label, str):
        return 'Device'
    clean = ' '.join(_CTRL_CHARS.sub(' ', label).split())
    if not clean:
        return 'Device'
    return clean[:LABEL_MAX]


class Registry:
    def __init__(self):
        self._lock = threading.RLock()
        self.devices = {}        # key -> {'key','category','label','identifiers':set,'observations':{},'capabilities':{},'last_seen'}
        self.links = {}          # (parent, child, transport, source) -> Link
        self.hints = set()       # frozenset({key_a, key_b}) weak possible-same pairs

    def _by_identifier(self, ident):
        for key, dev in self.devices.items():
            if ident in dev['identifiers']:
                return key
        return None

    def upsert(self, identifiers, *, category='unknown', label='Device', observations=(), weak=()):
        """Return the device key. `weak` are (kind, value) hints such as IP or announced name."""
        label = sanitize_label(label)
        with self._lock:
            strong = [i for i in identifiers if i.strong]
            matches = {self._by_identifier(i) for i in strong} - {None}
            if len(matches) > 1:
                # Strong identifiers disagree: refuse to merge; record a new device and hint the conflict.
                key = self._new(category, label)
                for other in matches:
                    self.hints.add(frozenset((key, other)))
            elif matches:
                key = matches.pop()
            else:
                key = self._new(category, label, stable=strong)
            dev = self.devices[key]
            dev['identifiers'].update(identifiers)
            if CATEGORY_RANK.get(category, 0) > CATEGORY_RANK.get(dev['category'], 0):
                dev['category'] = category
            if label and dev['label'] in ('Device', '') :
                dev['label'] = label
            for obs in observations:
                self.observe(key, obs)
            for kind, value in weak:
                for other, odev in self.devices.items():
                    if other != key and (kind, value) in odev['weak']:
                        self.hints.add(frozenset((key, other)))
                dev['weak'].add((kind, value))
            dev['last_seen'] = now()
            return key

    def _new(self, category, label, stable=()):
        if len(self.devices) >= MAX_DEVICES:
            raise OverflowError('Device registry limit reached')
        # A device first seen through strong (already opaque) identifiers gets the same key on every run,
        # so what OpenBridge learns about it and the links that use it survive restarts.
        key = None
        if stable:
            seed = '|'.join(sorted('%s=%s' % (i.kind, i.value) for i in stable))
            key = 'dev-' + hashlib.sha256(seed.encode('utf-8')).hexdigest()[:12]
        if not key or key in self.devices:
            key = 'dev-' + uuid.uuid4().hex[:12]
        self.devices[key] = {'key': key, 'category': category, 'label': label, 'identifiers': set(),
                             'weak': set(), 'observations': {}, 'capabilities': {}, 'last_seen': now()}
        return key

    def observe(self, key, obs: DeviceObservation):
        with self._lock:
            dev = self.devices[key]
            bucket = dev['observations'].setdefault(obs.key, {})
            bucket.pop(obs.source, None)    # re-insert at the end: insertion order tracks write recency
            bucket[obs.source] = obs        # keep distinct sources; never overwrite another source's view
            if sum(len(b) for b in dev['observations'].values()) > MAX_OBSERVATIONS_PER_DEVICE:
                raise OverflowError('Too many observations for one device')

    def capability(self, key, cap: Capability):
        with self._lock:
            if key not in self.devices:
                raise ValueError('Unknown device %r' % (key,))
            self.devices[key]['capabilities'][(cap.name, cap.via)] = cap

    def link(self, link: Link):
        if not set(link.grants) <= set(LINK_GRANTS):
            raise ValueError('Unknown link grant')
        with self._lock:
            self.links[(link.parent, link.child, link.transport, link.source)] = link

    def merge(self, keep, drop):
        """Fold device `drop` into `keep` when the two are proven to be one device (for example a paired Companion
        seen once over adb and once by its own mDNS announcement). `keep` keeps its key, so profiles and links that
        name it survive; identifiers, observations, capabilities, handles and links of `drop` move over."""
        import dataclasses
        with self._lock:
            if keep == drop or keep not in self.devices or drop not in self.devices:
                return False
            a, b = self.devices[keep], self.devices.pop(drop)
            a['identifiers'] |= b['identifiers']
            a['weak'] |= b['weak']
            for field, bucket in b['observations'].items():
                for source, obs in bucket.items():
                    a['observations'].setdefault(field, {}).setdefault(source, obs)
            for k, cap in b['capabilities'].items():
                a['capabilities'].setdefault(k, cap)
            if b.get('handles'):
                a.setdefault('handles', {})
                for transport, handle in b['handles'].items():
                    a['handles'].setdefault(transport, handle)
            if CATEGORY_RANK.get(b['category'], 0) > CATEGORY_RANK.get(a['category'], 0):
                a['category'] = b['category']
            if a['label'] in ('Device', '') or a['label'].startswith(('Android device', 'Android emulator')):
                a['label'] = b['label']
            a['last_seen'] = max(a['last_seen'], b['last_seen'])
            links = {}
            for (parent, child, transport, source), link in self.links.items():
                parent, child = (keep if parent == drop else parent), (keep if child == drop else child)
                if parent != child:
                    links[(parent, child, transport, source)] = dataclasses.replace(link, parent=parent, child=child)
            self.links = links
            self.hints = {h for h in (frozenset(keep if x == drop else x for x in h) for h in self.hints) if len(h) == 2}
            return True

    def best_value(self, key, field):
        """Prefer verified direct reads over third-party reports; never invent missing fields."""
        obs = self.devices[key]['observations'].get(field)
        if not obs:
            return None
        # Reversed input + stable sort: on an exact (verified, confidence, observed_at) tie
        # the most recently written observation (last inserted) wins deterministically.
        return sorted(reversed(list(obs.values())),
                      key=lambda o: (o.verified, o.confidence, o.observed_at), reverse=True)[0]

    def _same_address(self, a, b):
        """Both answered at one IP address during this discovery: one machine, announced by several services.

        Not when the same source tells them apart: a router never lists two connected hosts at one address, and two
        serial numbers are two devices. This explains a hint to a person; it merges nothing and removes no hint.
        """
        one, two = self.devices.get(a), self.devices.get(b)
        if not one or not two or not any(kind == 'ip' for kind, _ in one['weak'] & two['weak']):
            return False
        if all('FREEBOX_API' in d['observations'].get('lan_active', {}) for d in (one, two)):
            return False
        for kind in ('android_serial', 'airgradient_serial', 'shelly_id', 'tuya_device_id'):
            if all(any(i.kind == kind for i in d['identifiers']) for d in (one, two)):
                return False
        return True

    def snapshot(self):
        with self._lock:
            devices = []
            for dev in self.devices.values():
                facts = {}
                for f, obs in dev['observations'].items():
                    bv = self.best_value(dev['key'], f)
                    facts[f] = {'value': bv.value,
                                'sources': sorted(o.source for o in obs.values()),
                                'verified': bv.verified,
                                'observed_at': bv.observed_at}
                devices.append({'key': dev['key'], 'category': dev['category'], 'label': dev['label'],
                    'identifier_kinds': sorted({i.kind for i in dev['identifiers']}),
                    'facts': facts,
                    'capabilities': [vars(c) for c in dev['capabilities'].values()],
                    'handles': dict(dev.get('handles', {})), 'last_seen': dev['last_seen']})
            links = [vars(l) | {'grants': list(l.grants)} for l in self.links.values()]
            hints = [sorted(h) for h in self.hints]
            for d in devices:
                d['possibly_same_as'] = sorted(o for h in self.hints if d['key'] in h for o in h if o != d['key'])
                d['same_address_as'] = [o for o in d['possibly_same_as'] if self._same_address(d['key'], o)]
            return {'schema_version': 1, 'devices': devices, 'links': links, 'possible_duplicates': hints}
