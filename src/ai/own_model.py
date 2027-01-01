"""OpenBridge's own command model: the official model for understanding requests.

openbridge-intent v6 = Llama 3.2 3B Instruct + a LoRA adapter trained for OpenBridge (dev/ai_training, docs/AI_TRAINING.md),
served by the owner's local Ollama. It reads the home's devices, the last turns and the request, and answers with one short
line per action (src/ai/command_codec.py), in French, US English or UK English. v4, the previous version, reads the whole
skill catalogue and answers in JSON: it keeps its own tag and still answers while v6 is not installed.
Every request path that understands text (`openbridge ask`, the app, the Companions' voice, `openbridge ha say`) tries it
first; when it is not installed, the pinned general Llama 3.2 3B (LOCAL-FAST) takes over, and the receipt says which
model answered. It is digest-pinned like the other built-in models, and it never plans or writes code: planning and
advice stay on the general models.
"""
import json
from .glimmer import resolve_ollama_endpoint

MODEL_ID = 'openbridge-intent:v6'
V4_INSTALLED_ID = 'openbridge-intent:latest'   # the tag v4 was installed under
V4_MODEL_ID = 'openbridge-intent:v4'
V5_MODEL_ID = 'openbridge-intent:v5'
MODEL_DIGEST = '0000000000000000000000000000000000000000000000000000000000000000'
V4_DIGEST = '6e20da0a7dbd2ddc0bded47c9a2a6b3cdf2cbc3719d5eccca8ad50d2a433bf60'
ENDPOINT = resolve_ollama_endpoint()
VERSION = 'v6'
SUPPORTED_VERSIONS = ('v4', 'v5')   # of the JSON reply (normalize_reply)
MAX_COMPOSED_ACTIONS = 8
BASE = 'Llama 3.2 3B Instruct + LoRA'
LANGUAGES = ('fr', 'en-US', 'en-GB')
# Skills v6 was trained on. A skill registered later is described in the prompt (nl_router.CompactIntentTransport).
TRAINED_SKILLS = tuple('''
    app_launch ble_scan_room capability_probe companion_show_sensors create.suggest device_facts engo_control
    fabric.status help.tutorial home.cover_close home.cover_open home.cover_stop home.fan_speed home.lock
    home.media_mute home.media_next home.media_pause home.media_play home.media_previous home.media_volume
    home.set_brightness home.set_color home.set_color_temp home.set_mode home.set_temperature home.turn_off
    home.turn_on home.undo home.vacuum_dock home.vacuum_pause home.vacuum_start learn.report links.create
    motion_schedule pc.wake tuya.turn_off tuya.turn_on tv_sleep tv_volume_set tv_volume_step tv_wake ui.generate
    vacuum.dock vacuum.empty_dust vacuum.pause vacuum.seek vacuum.start
'''.split())

INTENT_V5_SCHEMA = {
    'type': 'object',
    'properties': {
        'schema_version': {'type': 'string', 'enum': list(SUPPORTED_VERSIONS)},
        'outcome': {'type': 'string'},
        'skill_id': {'type': ['string', 'null']},
        'targets': {'type': 'array'},
        'params': {'type': 'object'},
        'actions': {
            'type': 'array',
            'maxItems': MAX_COMPOSED_ACTIONS,
            'items': {
                'type': 'object',
                'required': ['skill_id'],
                'properties': {
                    'skill_id': {'type': 'string'},
                    'targets': {'type': 'array'},
                    'params': {'type': 'object'},
                },
            },
        },
        'confidence': {'type': 'number'},
        'ambiguities': {'type': 'array'},
        'clarifying_question': {'type': ['string', 'null']},
    },
}


def names():
    """Ways an owner may name it on the command line (Ollama adds ':latest' itself)."""
    return {MODEL_ID, MODEL_ID.split(':')[0], V4_INSTALLED_ID, V4_MODEL_ID, V5_MODEL_ID}


def _normalize_targets(raw):
    if raw is None:
        return []
    if isinstance(raw, list):
        return list(raw)
    if isinstance(raw, dict):
        return [dict(raw)]
    if isinstance(raw, str) and raw.strip():
        return [{'kind': 'device', 'ref': raw.strip()}]
    raise ValueError('invalid targets shape')


def _normalize_action(item):
    if not isinstance(item, dict):
        raise ValueError('action must be an object')
    sid = item.get('skill_id')
    if not isinstance(sid, str) or not sid.strip():
        raise ValueError('action missing valid skill_id')
    params = item.get('params')
    if params is None:
        params = {}
    elif not isinstance(params, dict):
        raise ValueError('action params must be an object')
    raw_targets = item['targets'] if 'targets' in item else item.get('target')
    action = {
        'skill_id': sid.strip(),
        'targets': _normalize_targets(raw_targets),
        'params': dict(params),
    }
    if isinstance(item.get('outcome'), str) and item['outcome'].strip():
        action['outcome'] = item['outcome'].strip()
    return action


def detect_output_version(reply):
    """Identify whether a model reply uses v5 composed actions[] or v4 single skill_id."""
    if not isinstance(reply, dict):
        raise ValueError('reply must be a dict')
    declared = reply.get('schema_version') or reply.get('version')
    if 'actions' in reply or declared == 'v5':
        return 'v5'
    if 'skill_id' in reply or declared == 'v4':
        return 'v4'
    raise ValueError('unrecognized openbridge-intent reply format')


def extract_actions(reply):
    """Extract a canonical list of action dicts from a v4 (skill_id) or v5 (actions[]) reply."""
    if isinstance(reply, str):
        reply = json.loads(reply)
    if not isinstance(reply, dict):
        raise ValueError('reply must be a dict or JSON object')
    if 'actions' in reply:
        raw_actions = reply.get('actions')
        if not isinstance(raw_actions, list):
            raise ValueError('v5 actions must be a list')
        if len(raw_actions) > MAX_COMPOSED_ACTIONS:
            raise ValueError('too many composed actions (max %d)' % MAX_COMPOSED_ACTIONS)
        return [_normalize_action(a) for a in raw_actions]
    sid = reply.get('skill_id')
    if sid is None or (isinstance(sid, str) and not sid.strip()):
        return []
    return [_normalize_action(reply)]


def is_composed(reply):
    """Return True when a v5 reply contains more than one composed action."""
    return len(extract_actions(reply)) > 1


def normalize_reply(reply):
    """Normalize a v4 or v5 reply while preserving v4 top-level keys and exposing actions[]."""
    if isinstance(reply, str):
        reply = json.loads(reply)
    version = detect_output_version(reply)
    actions = extract_actions(reply)
    out = dict(reply)
    out['version'] = version
    out['actions'] = actions
    out['is_composed'] = len(actions) > 1
    if actions and not out.get('skill_id'):
        first = actions[0]
        out['skill_id'] = first['skill_id']
        out.setdefault('targets', list(first['targets']))
        out.setdefault('params', dict(first['params']))
    return out
