"""Declarative primitive schemas, descriptors, and stateless helpers (contract v1).

Extracted from `primitives.py` so the static catalog (`PRIMITIVES`, `ARGS_SCHEMA`),
input schema validation (`validate`), error type (`PrimitiveError`), and pure
helpers live separately from the runtime `Executor`. Every module-level symbol
defined here is re-exported by `primitives.py` for full backwards compatibility."""
import re
from datetime import datetime, timezone

from .contract import ActionDescriptor, ReversibilityClass

R = ReversibilityClass


def wake_on_lan(mac, send=None):
    """Send the standard magic packet (6 x FF + 16 x MAC) to UDP 9 on the limited broadcast address. Returns targets."""
    import socket
    raw = bytes.fromhex(mac.replace(':', '').replace('-', ''))
    if len(raw) != 6:
        raise ValueError('MAC must have 6 bytes')
    packet = b'\xff' * 6 + raw * 16
    targets = [('255.255.255.255', 9), ('255.255.255.255', 7)]
    if send is not None:
        for t in targets:
            send(packet, t)
        return [f'{h}:{p}' for h, p in targets]
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            s.sendto(packet, t)
    return [f'{h}:{p}' for h, p in targets]


class PrimitiveError(Exception):
    """Refusal before anything was attempted (status: BLOCKED)."""
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _s(type_, **kw):
    return dict(type=type_, **kw)


def _read_wakefulness(android, handle):
    # dumpsys power measured 435 KB on the owner TV (wake-lock history) — cap high, still bounded.
    out = android.shell(handle, ('dumpsys', 'power'), max_bytes=1048576)
    m = re.search(r'mWakefulness=(\w+)', out)
    return m.group(1) if m else None


def _focused_package(android, handle):
    # dumpsys activity measured 69 KB and grows with task history — cap high, still bounded.
    out = android.shell(handle, ('dumpsys', 'activity', 'activities'), max_bytes=4194304)
    m = re.search(r'mFocusedApp=ActivityRecord\{[^}]* (\S+)/', out)
    return m.group(1) if m else None


ARGS_SCHEMA = {'type': 'object', 'additionalProperties': False, 'properties': {
    'key': {'type': 'string', 'maxLength': 24}, 'text': {'type': 'string', 'maxLength': 100}, 'package': {'type': 'string', 'maxLength': 120},
    'url': {'type': 'string', 'maxLength': 300}, 'setting': {'type': 'string', 'maxLength': 32}, 'value': {'type': 'integer', 'minimum': 0, 'maximum': 1800000},
    'x': {'type': 'number'}, 'y': {'type': 'number'}, 'x1': {'type': 'number'}, 'y1': {'type': 'number'}, 'x2': {'type': 'number'}, 'y2': {'type': 'number'},
    'ms': {'type': 'integer', 'minimum': 0, 'maximum': 10000}, 'name': {'type': 'string', 'maxLength': 64}}}

PRIMITIVES = {p.primitive_id: p for p in (
    ActionDescriptor('read_facts', 'Read diagnostics from one device',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('read grant on a current link',), ('device present in the graph', 'identity re-verified for ADB devices'),
                     ('none: read-only',), 'each finding names its source; INFERRED findings state their basis', '',
                     R.NONE.value, ('DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED', 'NOT_READABLE'), 60, 'single-per-device', False),
    ActionDescriptor('bounded_discovery', 'Run one bounded local discovery',
                     {'type': 'object', 'properties': {'providers': _s('array', items=_s('string', enum=['mdns', 'ssdp', 'android', 'freebox', 'ble', 'windows', 'tuya', 'home_assistant', 'esphome_light', 'airgradient_one', 'shelly_ht_g3', 'sonoff_zigbee']), maxItems=12)},
                      'additionalProperties': False},
                     (), ('no discovery already running',), ('graph replaced by a fresh snapshot',), 'snapshot returned with per-provider status', '',
                     R.NONE.value, ('BUSY',), 60, 'single-global', False),
    ActionDescriptor('relay_ble_scan', 'Ask a paired Companion relay for a bounded BLE advertisement scan',
                     {'type': 'object', 'properties': {'relay_id': _s('string', maxLength=64), 'seconds': _s('integer', minimum=1, maximum=15)},
                      'required': ['relay_id'], 'additionalProperties': False},
                     ('relay paired (HMAC key)', 'BLUETOOTH_SCAN granted on the relay', 'owner enabled scans'),
                     ('relay online and not busy',), ('advertisements added to the graph with RELAY provenance',),
                     'signed relay report validated (nonce, expiry, bounds)', 'relay_revoke', R.SESSION_CLEANUP.value,
                     ('RELAY_UNAVAILABLE', 'RELAY_PERMISSION', 'BAD_SIGNATURE'), 25, 'single-per-device', True),
    ActionDescriptor('relay_revoke', 'Revoke a paired relay (forget its key and tell it to stop)',
                     {'type': 'object', 'properties': {'relay_id': _s('string', maxLength=64)}, 'required': ['relay_id'], 'additionalProperties': False},
                     (), ('relay known',), ('local key deleted; relay asked to revoke access',), 'relay absent from manager after call', '',
                     R.IRREVERSIBLE.value, ('UNKNOWN_RELAY',), 15, 'single-per-device', True),
    ActionDescriptor('android_optional_app_state', 'Disable one allowlisted optional app for Android user 0 (agent plan)',
                     {'type': 'object', 'properties': {'plan_id': _s('string', maxLength=64)}, 'required': ['plan_id'], 'additionalProperties': False},
                     ('owner consent', 'gate decision ALLOW_WITH_CONSENT'),
                     ('plan produced by the agent for this device', 'identity re-verified', 'exact backup recorded before write'),
                     ('package enabled state = disabled-user',), 'independent pm read-back equals target', 'undo_transaction',
                     R.EXACT.value, ('GATE_DENIED', 'CONSENT_REQUIRED', 'READBACK_MISMATCH', 'DEVICE_UNAVAILABLE'), 60, 'single-per-device', True),
    ActionDescriptor('undo_transaction', 'Restore the exact state saved before a verified transaction',
                     {'type': 'object', 'properties': {'plan_id': _s('string', maxLength=64)}, 'required': ['plan_id'], 'additionalProperties': False},
                     ('owner consent',), ('transaction VERIFIED',), ('state equals the recorded before value',),
                     'independent read-back equals the recorded before value', '', R.EXACT.value,
                     ('NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 60, 'single-per-device', True),
    ActionDescriptor('session_cleanup', 'Restore or keep the environment changes OpenBridge made this session',
                     {'type': 'object', 'properties': {'restore': _s('array', items=_s('string', maxLength=64), maxItems=64)},
                      'required': ['restore'], 'additionalProperties': False},
                     ('owner consent',), ('open session changes exist',), ('selected changes restored, others marked KEPT',),
                     'per-change restore result read back where the device allows it', '', R.SESSION_CLEANUP.value,
                     ('PARTIAL',), 120, 'single-global', True),
    ActionDescriptor('watch_start', 'Watch one diagnostic finding on a device and raise an event when it crosses a threshold',
                     {'type': 'object', 'properties': {
                         'finding': _s('string', maxLength=48), 'op': _s('string', enum=['lt', 'le', 'gt', 'ge', 'eq', 'ne']),
                         'threshold_number': _s('number'), 'threshold_text': _s('string', maxLength=32),
                         'interval_s': _s('integer', minimum=30, maximum=3600), 'lifetime_s': _s('integer', minimum=30, maximum=86400)},
                      'required': ['finding', 'op', 'interval_s'], 'additionalProperties': False},
                     ('owner consent',), ('device present in the graph', 'at most 16 running watches'),
                     ('periodic read_facts on this device; events only, never an action',),
                     'watch listed RUNNING in /api/v2/watches; every run is a normal read_facts receipt', 'watch_stop',
                     R.SESSION_CLEANUP.value, ('INVALID_WATCH', 'DEVICE_UNKNOWN'), 10, 'single-global', True),
    ActionDescriptor('diagnostic_report', 'Read every readable device once and build a redacted report',
                     {'type': 'object', 'properties': {'redact': _s('boolean')}, 'additionalProperties': False},
                     ('read grants of each device',), ('graph exists',), ('none: read-only',),
                     'each device section is a normal read_facts receipt (state + verified)', '', R.NONE.value,
                     ('DEVICE_UNKNOWN',), 120, 'single-global', False),
    ActionDescriptor('diagnostic_probe', 'Re-measure a few devices a bounded number of times and update the timeline hypotheses (read-only)',
                     {'type': 'object', 'properties': {
                         'device_keys': _s('array', items=_s('string', maxLength=64), maxItems=4),
                         'samples': _s('integer', minimum=1, maximum=5), 'interval_s': _s('integer', minimum=2, maximum=30),
                         'window_s': _s('integer', minimum=10, maximum=600)},
                      'required': ['device_keys'], 'additionalProperties': False},
                     ('read grants of each device',), ('devices present in the graph', 'samples x interval <= 120 s'),
                     ('none: read-only; timeline gains the new samples',),
                     'every sample is a normal read_facts receipt; hypotheses recomputed before/after', '', R.NONE.value,
                     ('DEVICE_UNKNOWN', 'INVALID_PARAMS'), 180, 'single-global', False),
    ActionDescriptor('visual_readback', 'Capture one screenshot and compare a local Muse Glimmer reading with the structured screen state',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent (screenshots are sensitive)', 'read grant on a current ADB link'),
                     ('identity re-verified', 'local Glimmer only; no cloud path'),
                     ('none: read-only; frame kept as a hash only',),
                     'CONFIRMED only when structured read and screenshot agree; disagreement is INCONCLUSIVE', '', R.NONE.value,
                     ('DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED'), 330, 'single-per-device', True),
    ActionDescriptor('tuya_setting', 'Change one allowlisted Tuya setting (vacuum: suction, volume; switch/socket: switch_1, countdown_s) with read-back',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['suction', 'volume', 'switch_1', 'countdown_s']), 'value': _s(['string', 'boolean', 'integer'])},
                      'required': ['setting', 'value'], 'additionalProperties': False},
                     ('owner consent', 'owner-linked Tuya key'), ('device ready (robot idle or docked)', 'value in the setting allowlist'),
                     ('setting equals the requested value',), 'independent status read equals target', 'tuya_undo', R.EXACT.value,
                     ('NOT_LINKED', 'BLOCKED', 'READBACK_MISMATCH'), 30, 'single-per-device', True),
    ActionDescriptor('tuya_undo', 'Restore the Tuya setting value recorded before the change',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['suction', 'volume', 'switch_1', 'countdown_s'])}, 'required': ['setting'], 'additionalProperties': False},
                     ('owner consent',), ('a change was recorded',), ('setting equals the recorded before value',),
                     'independent status read equals before value', '', R.EXACT.value, ('NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 30, 'single-per-device', True),
    ActionDescriptor('tuya_command', 'Send one typed command to a Tuya device (vacuum: start, pause, dock, mode, move, seek, empty dust, resets, water, work mode; switch/socket: turn_on, turn_off)',
                     {'type': 'object', 'properties': {'command': _s('string', enum=['start', 'pause', 'mode', 'dock', 'move', 'seek', 'empty_dust',
                                                                                        'reset_side_brush', 'reset_main_brush', 'reset_filter', 'water_level', 'work_mode',
                                                                                        'turn_on', 'turn_off']),
                                                       'value': _s(['string', 'boolean']), 'move_s': _s('number')},
                      'required': ['command'], 'additionalProperties': False},
                     ('owner consent for this command',), ('owner-linked Tuya key', 'value in the command allowlist', 'manual moves end with stop after <= 3 s'),
                     ('device acted on the command',), 'status read after the command; momentary commands report verified=null', '',
                     R.IRREVERSIBLE.value, ('NOT_LINKED', 'BLOCKED'), 30, 'single-per-device', True),
    ActionDescriptor('wake_on_lan', 'Start a computer with a Wake-on-LAN magic packet (MAC entered by the owner)',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent', 'MAC address entered by the owner when naming the computer'),
                     ('computer present in the graph', 'Wake-on-LAN enabled in its firmware'),
                     ('computer powers on',), 'packet sent on the local broadcast; the computer answering on the network later is the read-back',
                     '', R.NONE.value, ('NOT_CONFIGURED', 'BLOCKED'), 10, 'single-per-device', True),
    ActionDescriptor('esphome_light_setting', 'Change one ESPHome light setting (power or brightness) with read-back and exact Undo',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['power', 'brightness']), 'value': _s('string', maxLength=16)},
                      'required': ['setting', 'value'], 'additionalProperties': False},
                     ('esphome_light_setting',), ('ESPHome light adapter or _esphomelib._tcp endpoint linked',),
                     ('light setting equals the requested value',), 'independent state read through the ESPHome local HTTP API', 'esphome_light_undo', R.EXACT.value,
                     ('NOT_LINKED', 'BLOCKED', 'READBACK_MISMATCH'), 15, 'single-per-device', True),
    ActionDescriptor('esphome_light_undo', 'Restore the ESPHome light setting recorded before the change',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['power', 'brightness'])},
                      'required': ['setting'], 'additionalProperties': False},
                     ('esphome_light_setting',), ('a prior esphome_light_setting recorded a before value',),
                     ('light setting equals the recorded before value',), 'independent state read through the ESPHome local HTTP API', '', R.EXACT.value,
                     ('NOT_LINKED', 'NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 15, 'single-per-device', True),
    ActionDescriptor('media_set', 'Set the exact volume or mute state of one local Cast or DLNA media device, read back, with exact Undo',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['volume', 'mute']), 'value': _s('integer', minimum=0, maximum=100)},
                      'required': ['setting', 'value'], 'additionalProperties': False},
                     ('owner consent',), ('Cast or DLNA media device linked on the local network', 'no pending Undo on that setting'),
                     ('the media setting equals the requested value',), 'independent state read through the Cast or DLNA adapter', 'media_undo', R.EXACT.value,
                     ('NOT_LINKED', 'BLOCKED', 'READBACK_MISMATCH'), 20, 'single-per-device', True),
    ActionDescriptor('media_command', 'Send one transport command to a local Cast or DLNA media device (play, pause, stop, next, previous, or load one media URL)',
                     {'type': 'object', 'properties': {'action': _s('string', enum=['play', 'pause', 'stop', 'next', 'previous', 'load']),
                                                        'url': _s('string', maxLength=1000)},
                      'required': ['action'], 'additionalProperties': False},
                     ('owner consent for this command',), ('the device is a linked Cast or DLNA media device', 'a media session is running, or load starts one'),
                     ('the device acted on the command',), 'state read after the command; momentary commands report EXECUTED_UNVERIFIED', '',
                     R.IRREVERSIBLE.value, ('NOT_LINKED', 'BLOCKED'), 20, 'single-per-device', True),
    ActionDescriptor('media_undo', 'Restore the volume or mute value recorded before the last Cast or DLNA change',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['volume', 'mute'])}, 'additionalProperties': False},
                     ('owner consent',), ('a media_set change recorded a before value',),
                     ('the setting equals the recorded before value',), 'independent read-back equals the recorded before value', '', R.EXACT.value,
                     ('NOT_LINKED', 'NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 20, 'single-per-device', True),
    ActionDescriptor('airgradient_one_read', 'Read local air quality measurements from an AirGradient ONE monitor (/measures/current)',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('read grant on a local AirGradient ONE link',), ('AirGradient ONE adapter or _airgradient._tcp endpoint linked',),
                     ('none: read-only',), 'each finding names AirGradient ONE local HTTP as its source; serialno omitted', '', R.NONE.value,
                     ('NOT_LINKED', 'DEVICE_UNAVAILABLE', 'NOT_READABLE'), 15, 'single-per-device', False),
    ActionDescriptor('airgradient_one_setting', 'Change one allowlisted AirGradient ONE setting with read-back and exact Undo',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['ledBarMode', 'ledBarBrightness', 'displayBrightness', 'temperatureUnit', 'pmStandard']), 'value': _s('string', maxLength=16)},
                      'required': ['setting', 'value'], 'additionalProperties': False},
                     ('airgradient_one_setting',), ('AirGradient ONE adapter or _airgradient._tcp endpoint linked', 'configurationControl is local'),
                     ('AirGradient ONE setting equals the requested value',), 'independent state read through the AirGradient ONE local HTTP API', 'airgradient_one_undo', R.EXACT.value,
                     ('NOT_LINKED', 'BLOCKED', 'READBACK_MISMATCH'), 15, 'single-per-device', True),
    ActionDescriptor('airgradient_one_undo', 'Restore the AirGradient ONE setting recorded before the change',
                     {'type': 'object', 'properties': {'setting': _s('string', enum=['ledBarMode', 'ledBarBrightness', 'displayBrightness', 'temperatureUnit', 'pmStandard'])},
                      'required': ['setting'], 'additionalProperties': False},
                     ('airgradient_one_setting',), ('a prior airgradient_one_setting recorded a before value',),
                     ('AirGradient ONE setting equals the recorded before value',), 'independent state read through the AirGradient ONE local HTTP API', '', R.EXACT.value,
                     ('NOT_LINKED', 'NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 15, 'single-per-device', True),
    ActionDescriptor('shelly_ht_g3_read', 'Read local temperature, humidity, battery and deep-sleep freshness from a Shelly H&T Gen3 sensor',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('read grant on a local Shelly H&T Gen3 link',), ('Shelly H&T Gen3 adapter or _shelly._tcp endpoint linked',),
                     ('none: read-only',), 'each finding names Shelly H&T Gen3 local HTTP as its source; sleeping reads report cache age and freshness without fabricating values; MAC, IP and raw id omitted', '', R.NONE.value,
                     ('NOT_LINKED', 'DEVICE_UNAVAILABLE', 'NOT_READABLE'), 15, 'single-per-device', False),
    ActionDescriptor('companion_show_sensors', 'Read local AirGradient ONE and Shelly H&T Gen3 sensors and display their measurements on a paired Companion',
                     {'type': 'object',
                      'properties': {
                          'relay_id': _s('string', maxLength=64),
                          'sensors': _s('array', items=_s('string', maxLength=64), maxItems=8),
                          'target_name': _s('string', maxLength=64),
                      },
                      'additionalProperties': False},
                     ('owner consent', 'paired Companion relay with remote_controls'),
                     ('paired Companion online', 'at least one local AirGradient ONE or Shelly H&T Gen3 sensor available'),
                     ('sensor status widgets updated or installed on the Companion screen',),
                     'each sensor reading is verified independently and pushed over the signed relay channel', '',
                     R.NONE.value, ('RELAY_UNAVAILABLE', 'AMBIGUOUS_RELAY', 'DEVICE_UNKNOWN', 'NOT_READABLE'), 30, 'single-global', True),
    ActionDescriptor('ha_set', 'Change one Home Assistant device (on/off, brightness, colour temperature, colour, volume, mute, target temperature, mode, fan speed) with read-back and exact Undo',
                     {'type': 'object', 'properties': {'action': _s('string', enum=['turn_on', 'turn_off', 'set_brightness', 'set_color_temp', 'set_color', 'set_volume', 'set_mute', 'set_temperature', 'set_mode', 'set_speed']),
                                                       'value': _s('number'), 'mode': _s('string', maxLength=16)}, 'required': ['action'], 'additionalProperties': False},
                     ('owner consent', 'Home Assistant connected by the owner'), ('action in the allowlist for this device', 'device available'),
                     ('entity state equals the requested value',), 'independent state read through the Home Assistant API', 'ha_undo', R.EXACT.value,
                     ('NOT_LINKED', 'BLOCKED', 'READBACK_MISMATCH'), 30, 'single-per-device', True),
    ActionDescriptor('ha_undo', 'Restore the Home Assistant device state recorded before the change',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent',), ('a change was recorded',), ('entity state equals the recorded before value',),
                     'independent state read equals before value', '', R.EXACT.value, ('NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 30, 'single-per-device', True),
    ActionDescriptor('ha_command', 'Send one command to a Home Assistant device (play, pause, next/previous track, open/close/stop a cover, lock, start/pause/dock a robot)',
                     {'type': 'object', 'properties': {'action': _s('string', enum=['play', 'pause', 'next', 'previous', 'open', 'close', 'stop', 'lock', 'start', 'return_to_base'])},
                      'required': ['action'], 'additionalProperties': False},
                     ('owner consent for this command',), ('action in the allowlist for this device', 'never unlock, never a garage door or an alarm'),
                     ('device acted on the command',), 'state read after the command; still-moving devices report EXECUTED_UNVERIFIED', '',
                     R.IRREVERSIBLE.value, ('NOT_LINKED', 'BLOCKED'), 30, 'single-per-device', True),
    ActionDescriptor('mqtt_set', 'Change one MQTT device (Tasmota / Shelly Gen1 / Zigbee2MQTT power or brightness) with read-back and exact Undo',
                     {'type': 'object', 'properties': {'action': _s('string', enum=['turn_on', 'turn_off', 'set_brightness']), 'value': _s('number')}, 'required': ['action'], 'additionalProperties': False},
                     ('owner consent', 'MQTT broker connected by the owner'), ('action in the allowlist for this device', 'device available'),
                     ('device state equals the requested value',), 'independent state read through the MQTT gateway', 'mqtt_undo', R.EXACT.value,
                     ('NOT_LINKED', 'BLOCKED', 'READBACK_MISMATCH'), 30, 'single-per-device', True),
    ActionDescriptor('mqtt_command', 'Send one command to an MQTT device (toggle power)',
                     {'type': 'object', 'properties': {'action': _s('string', enum=['toggle'])}, 'required': ['action'], 'additionalProperties': False},
                     ('owner consent for this command',), ('action in the allowlist for this device', 'never reset, firmware or configuration'),
                     ('device acted on the command',), 'state read after the command', '',
                     R.IRREVERSIBLE.value, ('NOT_LINKED', 'BLOCKED'), 30, 'single-per-device', True),
    ActionDescriptor('mqtt_undo', 'Restore the MQTT device state recorded before the change',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent',), ('a change was recorded',), ('setting equals the recorded before value',),
                     'independent state read equals before value', '', R.EXACT.value, ('NOTHING_TO_UNDO', 'RESTORE_NOT_EXACT'), 30, 'single-per-device', True),
    ActionDescriptor('device_capabilities', 'Measure which typed actions an Android phone, TV or watch supports (read-only probe)',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('read grant on a current ADB link',), ('identity re-verified',), ('none: read-only',),
                     'each entry measured on the device now', '', R.NONE.value, ('DEVICE_UNAVAILABLE',), 60, 'single-per-device', False),
    ActionDescriptor('device_action', 'Run one typed action on an Android phone, TV or watch (remote keys, mouse, text, apps, URL, settings)',
                     {'type': 'object', 'properties': {'action': _s('string', enum=sorted(['key', 'text', 'tap', 'swipe', 'long_press', 'launch_app', 'open_url', 'set', 'get', 'restore', 'list_apps', 'screen_state', 'audio_state', 'view_file'])),
                                                       'args': ARGS_SCHEMA}, 'required': ['action'], 'additionalProperties': False},
                     ('owner consent for this action',), ('identity re-verified', 'args valid for the action'),
                     ('device acted; settings read back',), 'settings: independent read-back (undo = device_action with action=restore); other actions report the screen state', '',
                     R.IRREVERSIBLE.value, ('DEVICE_UNAVAILABLE', 'INVALID_ACTION'), 60, 'single-per-device', True),
    ActionDescriptor('device_macro', 'Run a short sequence of typed actions (a new feature built from the catalog) under one consent listing every step',
                     {'type': 'object', 'properties': {'steps': _s('array', maxItems=20, items={'type': 'object', 'properties': {
                         'action': _s('string', enum=sorted(['key', 'text', 'tap', 'swipe', 'long_press', 'launch_app', 'open_url', 'set', 'get', 'restore', 'screen_state', 'audio_state', 'wait'])),
                         'args': ARGS_SCHEMA}, 'required': ['action'], 'additionalProperties': False})},
                      'required': ['steps'], 'additionalProperties': False},
                     ('owner consent for the whole listed sequence',), ('identity re-verified', 'at most 20 steps, waits <= 10 s each'),
                     ('steps ran in order; stops at the first failure',), 'per-step result returned', '', R.IRREVERSIBLE.value,
                     ('DEVICE_UNAVAILABLE', 'INVALID_ACTION'), 300, 'single-per-device', True),
    ActionDescriptor('pc_job', 'Run one owner-typed command on a client PC through its BridgeWindows agent',
                     {'type': 'object', 'properties': {'command': _s('string', maxLength=2000), 'shell': _s('string', enum=['cmd', 'powershell']),
                                                       'timeout_s': _s('integer', minimum=1, maximum=600)},
                      'required': ['command'], 'additionalProperties': False},
                     ('owner consent for this exact command',), ('agent connected', 'identity re-verified'),
                     ('the command ran once on that PC',), 'exit code and captured output returned; nothing is retried', '',
                     R.IRREVERSIBLE.value, ('DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED', 'FAILED'), 630, 'single-per-device', True),
    ActionDescriptor('pc_open_url', 'Open one http(s) URL in the client PC default browser through its BridgeWindows agent',
                     {'type': 'object', 'properties': {'url': _s('string', maxLength=300)},
                      'required': ['url'], 'additionalProperties': False},
                     ('owner consent for this exact URL',), ('agent connected', 'identity re-verified'),
                     ('the browser was asked to open the URL once on that PC',),
                     'process launch acknowledged; page load is NOT verified', '',
                     R.IRREVERSIBLE.value, ('DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED', 'FAILED', 'BAD_URL'), 60, 'single-per-device', True),
    ActionDescriptor('pc_place_file', 'Place staged bytes as one managed file on a full-control PC (hashed pull)',
                     {'type': 'object', 'properties': {'transfer_id': _s('string', maxLength=32), 'name': _s('string', maxLength=64)},
                      'required': ['transfer_id', 'name'], 'additionalProperties': False},
                     ('owner consent for this exact file', 'full control enabled for this PC'),
                     ('agent connected', 'identity re-verified', 'transfer id exists'),
                     ('file written under the managed dir on that PC',),
                     'Get-FileHash on the PC equals the staged sha256', '',
                     R.MANUAL.value, ('FULL_CONTROL_OFF', 'UNKNOWN_TRANSFER', 'BAD_NAME', 'NOT_AN_IMAGE', 'TOO_LARGE', 'DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED', 'HASH_MISMATCH', 'FAILED'), 120, 'single-per-device', True),
    ActionDescriptor('pc_wallpaper', 'Apply one managed image as wallpaper on a full-control PC (previous recorded)',
                     {'type': 'object', 'properties': {'name': _s('string', maxLength=64)},
                      'required': ['name'], 'additionalProperties': False},
                     ('owner consent for this exact file', 'full control enabled for this PC'),
                     ('agent connected', 'identity re-verified', 'file present in the managed dir'),
                     ('wallpaper set to the managed file on that PC',),
                     'HKCU Wallpaper value read back equals the managed path; previous recorded', '',
                     R.MANUAL.value, ('FULL_CONTROL_OFF', 'BAD_NAME', 'MISSING_FILE', 'DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED', 'FAILED'), 90, 'single-per-device', True),
    ActionDescriptor('watch_stop', 'Stop a watch',
                     {'type': 'object', 'properties': {'watch_id': _s('string', maxLength=32)}, 'required': ['watch_id'], 'additionalProperties': False},
                     (), ('watch exists',), ('no further reads',), 'watch state STOPPED', '', R.NONE.value, ('UNKNOWN_WATCH',), 10, 'single-global', False),
    ActionDescriptor('screen_capture', 'Capture one screenshot PNG and store it server-side under a capture id',
                     {'type': 'object', 'properties': {'label': _s('string', maxLength=64)}, 'additionalProperties': False},
                     ('owner consent (screenshots are sensitive)', 'read grant on a current ADB link'),
                     ('identity re-verified',),
                     ('frame stored server-side under a capture id; nothing leaves the PC',),
                     'PNG signature validated; width/height/sha256 read back from stored bytes', '',
                     R.NONE.value, ('DEVICE_UNAVAILABLE', 'IDENTITY_CHANGED', 'CAPTURE_FAILED'), 30, 'single-per-device', True),
    ActionDescriptor('capture_send', 'Push a stored capture PNG to /sdcard/OpenBridge/ on an Android target, hash-verified',
                     {'type': 'object', 'properties': {'capture_id': _s('string', maxLength=32), 'name': _s('string', maxLength=64)},
                      'required': ['capture_id'], 'additionalProperties': False},
                     ('owner consent for this exact transfer',),
                     ('capture id exists in the server store', 'identity re-verified'),
                     ('PNG pushed to /sdcard/OpenBridge/ on the target',),
                     'sha256sum on the device equals the stored hash', '',
                     R.MANUAL.value, ('UNKNOWN_CAPTURE', 'DEVICE_UNAVAILABLE', 'PUSH_FAILED', 'HASH_MISMATCH'), 90, 'single-per-device', True),
    ActionDescriptor('capture_montage', 'Combine stored captures into one PNG (row or grid), server-side, stdlib only',
                     {'type': 'object', 'properties': {'capture_ids': _s('array', maxItems=16, items=_s('string', maxLength=32)),
                                                       'layout': _s('string', enum=['row', 'grid'])},
                      'required': ['capture_ids'], 'additionalProperties': False},
                     (), ('every capture id exists in the server store', 'no new device capture is made'),
                     ('combined PNG stored server-side under a new capture id',),
                     'output PNG decodes; dimensions equal the tile math', '',
                     R.NONE.value, ('UNKNOWN_CAPTURE', 'MONTAGE_FAILED'), 60, 'single-global', False),
    ActionDescriptor('tv_sleep', 'Put an Android TV to sleep (screen off, wakes on remote)',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent for this physical act', 'control grant on a current ADB link'),
                     ('target is a TV', 'identity re-verified'),
                     ('TV asleep; any remote key or tv_wake restores',),
                     'mWakefulness read back Asleep via dumpsys power', 'tv_wake',
                     R.MANUAL.value, ('DEVICE_UNAVAILABLE', 'SLEEP_FAILED'), 30, 'single-per-device', True),
    ActionDescriptor('tv_wake', 'Wake an Android TV (screen on)',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent for this physical act', 'control grant on a current ADB link'),
                     ('target is a TV', 'identity re-verified'),
                     ('TV awake',),
                     'mWakefulness read back Awake via dumpsys power', 'tv_sleep',
                     R.MANUAL.value, ('DEVICE_UNAVAILABLE', 'WAKE_FAILED'), 30, 'single-per-device', True),
    ActionDescriptor('companion_foreground', 'Bring the OpenBridge Companion app to the foreground',
                     {'type': 'object', 'properties': {}, 'additionalProperties': False},
                     ('owner consent (interrupts what is on screen)', 'control grant on a current ADB link'),
                     ('screen awake (tv_wake first if asleep)', 'identity re-verified'),
                     ('Companion activity focused; HOME/remote undoes',),
                     'mFocusedApp names fr.openbridge.companion via dumpsys activity', '',
                     R.MANUAL.value, ('DEVICE_UNAVAILABLE', 'DEVICE_ASLEEP', 'FOREGROUND_FAILED'), 30, 'single-per-device', True),
    ActionDescriptor('file_pull', 'Copy one file from under /sdcard/ into the server transfer store',
                     {'type': 'object', 'properties': {'remote': _s('string', maxLength=256)}, 'required': ['remote'], 'additionalProperties': False},
                     ('owner consent (file contents are sensitive)', 'read grant on a current ADB link'),
                     ('remote path stays under /sdcard/',),
                     ('file bytes copied to the server transfer store; device untouched',),
                     'sha256 of the stored bytes reported', '',
                     R.NONE.value, ('DEVICE_UNAVAILABLE', 'PULL_FAILED'), 60, 'single-per-device', True),
    ActionDescriptor('retro_command', 'Send one allowlisted command to the local RetroArch over loopback UDP',
                     {'type': 'object', 'properties': {'command': _s('string', enum=['VERSION', 'GET_STATUS', 'PAUSE_TOGGLE', 'VOLUME_UP', 'VOLUME_DOWN'])},
                      'required': ['command'], 'additionalProperties': False},
                     ('owner consent for this command',),
                     ('local RetroArch running with network_cmd enabled',),
                     ('queries return a reply; actions are delivered without reply',),
                     'queries: reply text read back; actions: EXECUTED_UNVERIFIED (delivery only)', '',
                     R.IRREVERSIBLE.value, ('RETRO_UNAVAILABLE',), 15, 'single-global', True),
    ActionDescriptor('engo_control', 'Control ENGO 3 / ActiveLook by Microoled smart glasses or Wear OS watch ENGO panel',
                     {'type': 'object',
                      'properties': {
                          'op': _s('string', maxLength=32),
                          'value': _s('string', maxLength=40),
                          'relay_id': _s('string', maxLength=64),
                          'control_port': _s('integer', minimum=1024, maximum=65535),
                      },
                      'required': ['op'], 'additionalProperties': False},
                     ('owner consent for this ENGO 3 control',),
                     ('ENGO 3 glasses hub running or paired BLE relay available',),
                     ('executes the requested display, optical, navigation or watch-page control',),
                     'ENGO 3 hub reply or BLE write receipt returned', '',
                     R.IRREVERSIBLE.value, ('ENGO_UNAVAILABLE', 'UNKNOWN_ENGO_OP'), 15, 'single-global', True),
    ActionDescriptor('motion_schedule', 'Configure quiet hours, active windows, weekdays, or off-delay for the local motion-light automation',
                     {'type': 'object',
                      'properties': {
                          'op': _s('string', enum=['show', 'clear', 'set_enabled', 'set_off_delay',
                                                   'add_quiet_window', 'set_active_window',
                                                   'add_quiet_days', 'set_quiet_days']),
                          'start': _s('string', maxLength=5),
                          'end': _s('string', maxLength=5),
                          'days': {'type': 'array', 'maxItems': 7,
                                   'items': {'type': 'integer', 'minimum': 0, 'maximum': 6}},
                          'enabled': {'type': 'boolean'},
                          'off_delay_s': {'type': 'number', 'minimum': 1, 'maximum': 3600},
                          'lang': _s('string', enum=['fr', 'en']),
                      },
                      'required': ['op'], 'additionalProperties': False},
                     ('owner consent to update the local motion schedule',),
                     ('writable data_dir() / motion_schedule.json',),
                     ('writes motion_schedule.json atomically with a 1-step .prev.json backup',),
                     'updated schedule JSON and human summary returned', '',
                     R.IRREVERSIBLE.value, ('INVALID_SCHEDULE',), 10, 'single-global', True),
    ActionDescriptor('file_push', 'Push stored transfer bytes to /sdcard/OpenBridge/<name>, hash-verified',
                     {'type': 'object', 'properties': {'transfer_id': _s('string', maxLength=32), 'name': _s('string', maxLength=64)},
                      'required': ['transfer_id', 'name'], 'additionalProperties': False},
                     ('owner consent for this exact transfer',),
                     ('transfer id exists in the server store', 'name is a bare file name'),
                     ('bytes pushed to /sdcard/OpenBridge/<name> on the target',),
                     'sha256sum on the device equals the stored hash', '',
                     R.MANUAL.value, ('UNKNOWN_TRANSFER', 'DEVICE_UNAVAILABLE', 'PUSH_FAILED', 'HASH_MISMATCH'), 90, 'single-per-device', True),
    ActionDescriptor('ui_generate', 'Generate a control screen for a paired Companion from the devices found, and save it as a profile',
                     {'type': 'object', 'properties': {'relay_id': _s('string', maxLength=96),
                                                       'form_factor': _s('string', enum=['phone', 'tv', 'watch']),
                                                       'name': _s('string', maxLength=40), 'save': _s('boolean')},
                      'additionalProperties': False},
                     ('owner consent', 'paired Companion relay with remote_controls'),
                     ('at least one device with a ready route',),
                     ('a screen proposal; with save: true a profile is stored',),
                     'every proposed control names a registered skill and passed control_profiles.check_buttons; a saved profile is read back from the store',
                     '', R.SESSION_CLEANUP.value, ('RELAY_UNAVAILABLE', 'NO_READY_CONTROLS', 'PROFILE_INVALID'), 30, 'single-global', True),
)}

GLOBAL_KEY = 'fabric'


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def validate(schema, value, path='params'):
    """Small strict JSON-schema subset: object/array/string/integer/boolean, enum, bounds, required, no extras."""
    t = schema.get('type')
    checks = {'object': lambda v: isinstance(v, dict), 'array': lambda v: isinstance(v, list),
              'number': lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) < 1e12,
              'string': lambda v: isinstance(v, str), 'boolean': lambda v: isinstance(v, bool),
              'integer': lambda v: isinstance(v, int) and not isinstance(v, bool)}
    if isinstance(t, (list, tuple)):
        matched = next((ty for ty in t if checks[ty](value)), None)
        ok = matched is not None
        if matched is not None:
            t = matched
    else:
        ok = checks[t](value)
    if not ok:
        raise PrimitiveError('INVALID_PARAMS', f'{path} must be {t}')
    if 'enum' in schema and value not in schema['enum']:
        raise PrimitiveError('INVALID_PARAMS', f'{path} not allowed')
    if t == 'string' and len(value) > schema.get('maxLength', 256):
        raise PrimitiveError('INVALID_PARAMS', f'{path} too long')
    if t == 'integer' and not schema.get('minimum', value) <= value <= schema.get('maximum', value):
        raise PrimitiveError('INVALID_PARAMS', f'{path} out of range')
    if t == 'array':
        if len(value) > schema.get('maxItems', 64):
            raise PrimitiveError('INVALID_PARAMS', f'{path} too many items')
        for i, v in enumerate(value):
            validate(schema['items'], v, f'{path}[{i}]')
    if t == 'object':
        props = schema.get('properties', {})
        extra = set(value) - set(props)
        if extra and schema.get('additionalProperties') is False:
            raise PrimitiveError('INVALID_PARAMS', f'unexpected field {sorted(extra)[0]!r}')
        for k in schema.get('required', ()):
            if k not in value:
                raise PrimitiveError('INVALID_PARAMS', f'{path}.{k} required')
        for k, v in value.items():
            validate(props[k], v, f'{path}.{k}')
