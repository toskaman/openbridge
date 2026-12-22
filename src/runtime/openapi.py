"""OpenAPI 3.0 description of the local /api/v2 surface.

Coverage is complete and enforced: tests/runtime/test_openapi.py fails when any GET_ROUTES or
POST_ROUTES entry is missing here, so the spec cannot rot as routes are added. Human summaries
are curated in SUMMARIES (mechanical fallback otherwise); request shapes are exact for the key
mutating routes in SCHEMAS and generic JSON objects elsewhere — shapes deepen over time.

Regenerate the committed file after touching routes or summaries:
    python -m src.runtime.openapi
writes docs/api/openapi.json (repo-relative). Third-party companions and the partner kit's
--from-openapi consumer start here.
"""
import json
from pathlib import Path

SPEC_REVISION = '1.0'

ERROR = {'type': 'object', 'properties': {'error': {'type': 'string'}}, 'required': ['error']}


def _err(*codes):
    out = {}
    for c in codes:
        out[str(c)] = {'description': {400: 'Bad request', 404: 'Unknown target',
                                       409: 'Conflict / consent required',
                                       503: 'Dependency unavailable'}[c],
                       'content': {'application/json': {'schema': ERROR}}}
    return out


SUMMARIES = {
    '/api/v2/ai/providers': ('AI providers', 'Configured command models and which one is active.'),
    '/api/v2/capabilities': ('Capabilities', 'Live device capabilities with STATUS vocabulary.'),
    '/api/v2/capabilities/explore': ('Explore capabilities', 'Probe what a device can do (read-only).'),
    '/api/v2/catalog': ('Device catalog', 'Known device classes and their integration status.'),
    '/api/v2/command/parse': ('Parse a command', 'Map free text to a skill proposal (no execution).'),
    '/api/v2/command/approve': ('Approve a command', 'Owner approves exactly one proposed command.'),
    '/api/v2/command/execute': ('Execute a command', 'Run an approved command through the gate.'),
    '/api/v2/companion/commands': ('Companion commands', 'Commands queued for paired Companions.'),
    '/api/v2/contract': ('Fabric contract', 'Contract version and schema.'),
    'POST /api/v2/dashboards/save': ('Save a dashboard', 'Persist a dashboard layout.'),
    '/api/v2/diagnosis': ('Diagnosis', 'What is wrong and what to do, in plain words.'),
    '/api/v2/events': ('Events', 'Recent timeline events.'),
    '/api/v2/execute': ('Execute a primitive', 'Run one typed primitive with receipts and Undo.'),
    '/api/v2/facts': ('Facts', 'Observed device facts.'),
    '/api/v2/graph': ('Device graph', 'Devices, links and capabilities snapshot.'),
    '/api/v2/hardware/facts': ('Hardware facts', 'This PC: CPU, RAM, GPU, radios.'),
    '/api/v2/library': ('Skill library', 'Saved skills: proposals, runs, buttons.'),
    'POST /api/v2/library/approve': ('Approve a skill', 'Approve exactly one saved recipe.'),
    'POST /api/v2/library/run': ('Run a skill', 'Run one approved recipe now.'),
    'POST /api/v2/library/enable': ('Enable/disable a skill', 'Toggle a recipe without deleting it.'),
    'POST /api/v2/library/remove': ('Remove a skill', 'Delete a recipe permanently.'),
    '/api/v2/primitives': ('Primitives', 'Typed action catalog with schemas and reversibility.'),
    '/api/v2/recovery': ('Recovery', 'Pending Undo and recovery state.'),
    '/api/v2/relays': ('Relays', 'Paired relay devices and routes.'),
    '/api/v2/remote_controls': ('Remote controls', 'Buttons granted to paired Companions.'),
    'POST /api/v2/remote_controls/skills': ('Grant skill buttons', 'Show approved skills as Companion buttons.'),
    '/api/v2/routes': ('Routes', 'How each device is reached.'),
    'POST /api/v2/route_intel/dispatch': ('Dispatch a route', 'Send a command down one route.'),
    '/api/v2/skill_routes': ('Skill routes', 'Which device serves each skill.'),
    '/api/v2/skills': ('Skills', 'Voice/command skill registry with policies.'),
    'POST /api/v2/skill_invoke': ('Invoke a skill', 'Run one registry skill through the gate.'),
    '/api/v2/timeline': ('Timeline', 'Receipts and events, newest first.'),
    'POST /api/v2/transplant/run': ('Run a transplant', 'Move a proven feature between devices.'),
    'POST /api/v2/workflows/run': ('Run a workflow', 'Start one multi-step workflow.'),
    '/api/v2/voice/intent': ('Voice intent', 'Map transcribed speech to an intent.'),
    '/api/v2/voice/transcribe': ('Transcribe', 'Speech to text on this PC.'),
    '/api/v2/watches': ('Watches', 'State watches feeding automations.'),
    '/api/v2/engo_watch_controls': ('ENGO 3 watch controls', 'Detected Wear OS watches and active ENGO 3 / ActiveLook by Microoled watch control pages.'),
    'POST /api/v2/engo_watch_controls': ('Push ENGO 3 controls to watch', 'Show, switch page, toggle or hide all ENGO 3 controls on a detected Wear OS watch.'),
    '/api/v2/crowpanel/status': ('CrowPanel 4.3 hub status', 'Live status and current synced controls of the Elecrow CrowPanel Advance 4.3-inch LAN bridge.'),
    'POST /api/v2/crowpanel/ask': ('Ask or build CrowPanel UI', 'Send a typed or spoken French/English command or question to update the CrowPanel screen and control surface.'),
    'POST /api/v2/crowpanel/execute': ('Execute CrowPanel hub control', 'Trigger one action or skill pack from the CrowPanel hub surface through OpenBridge.'),
    '/api/v2/audio/status': ('Audio bridge status', 'PC render devices, active audio bridge stream state, and paired phone Bluetooth audio status.'),
    'POST /api/v2/audio/bt-scan': ('Scan Bluetooth audio devices', 'Scan for nearby Bluetooth audio devices via the paired phone relay.'),
    'POST /api/v2/audio/bt-connect': ('Connect Bluetooth audio device', 'Connect or pair a Bluetooth audio device via the paired phone relay.'),
    'POST /api/v2/audio/stream/start': ('Start audio bridge stream', 'Start streaming PC audio to the paired phone relay.'),
    'POST /api/v2/audio/stream/stop': ('Stop audio bridge stream', 'Stop the active PC-to-phone audio bridge stream.'),
    '/api/v2/automations': ('Automations', 'List registered automations, recent traces, and upcoming scheduled runs.'),
    'POST /api/v2/automations': ('Register an automation', 'Register an automation or fail-closed draft without implicit consent.'),
    '/api/v2/automations/upcoming': ('Upcoming automations', 'List scheduled automation runs within the requested horizon.'),
    'POST /api/v2/automations/validate': ('Validate an automation', 'Run detailed validation checks against live devices without saving or executing.'),
    'POST /api/v2/automations/enable': ('Enable or disable an automation', 'Toggle an automation enabled state; enabling requires explicit consent and zero draft errors.'),
    'POST /api/v2/automations/pause': ('Pause or resume an automation', 'Pause or resume an automation without revoking its enabled consent state.'),
    'POST /api/v2/automations/favorite': ('Favorite an automation', 'Pin or unpin an automation as a favorite.'),
    'POST /api/v2/automations/script/parse': ('Parse automation script', 'Parse an automation script into a structured draft object.'),
    'POST /api/v2/automations/script/validate': ('Validate automation script', 'Validate an automation script against live devices, router capabilities, and existing names.'),
    'POST /api/v2/automations/script/export': ('Export automation script', 'Serialize an automation or draft dictionary into canonical script text.'),
    'POST /api/v2/automations/script/autocomplete': ('Autocomplete automation script', 'Return cursor-aware completion suggestions for an automation script.'),
    '/api/v2/skill_packs/suggest': ('Skill pack suggestions', 'Suggest automation skill packs matching currently available devices.'),
    'POST /api/v2/composer/revise': ('Revise composed workflow', 'Apply structured edits to a composed workflow proposal against live devices.'),
    'POST /api/v2/composer/compose_automation': ('Compose an automation', 'Build a draft automation from a composed proposal, triggers, and conditions.'),
    '/api/v2/nl/feedback': ('List NL plan feedback', 'List recent thumbs-up/thumbs-down feedback entries recorded for natural-language plans.'),
    'POST /api/v2/nl/feedback': ('Record NL plan feedback', 'Record a thumbs-up or thumbs-down verdict and optional comment for a generated plan.'),
}

SCHEMAS = {
    'POST /api/v2/crowpanel/ask': {'required': [],
                                   'properties': {'text': {'type': 'string'},
                                                  'transcript': {'type': 'string'},
                                                  'audio_b64': {'type': 'string'},
                                                  'language': {'type': 'string'},
                                                  'lang': {'type': 'string'},
                                                  'crowpanel_ip': {'type': 'string'},
                                                  'push_to_screen': {'type': 'boolean'}}},
    'POST /api/v2/crowpanel/execute': {'required': [],
                                       'properties': {'device_key': {'type': 'string'},
                                                      'primitive_id': {'type': 'string'},
                                                      'params': {'type': 'object'},
                                                      'pack_id': {'type': 'string'}}},
    'POST /api/v2/execute': {'required': [],
                             'properties': {'primitive_id': {'type': 'string'},
                                            'device_key': {'type': 'string'},
                                            'params': {'type': 'object'},
                                            'consent': {'type': 'boolean'},
                                            'idempotency_key': {'type': 'string', 'maxLength': 96}}},
    'POST /api/v2/library/approve': {'required': ['id', 'consent'],
                                     'properties': {'id': {'type': 'string'}, 'consent': {'type': 'boolean'}}},
    'POST /api/v2/library/run': {'required': ['id', 'consent'],
                                 'properties': {'id': {'type': 'string'}, 'consent': {'type': 'boolean'}}},
    'POST /api/v2/library/enable': {'required': ['id', 'enabled', 'consent'],
                                    'properties': {'id': {'type': 'string'}, 'enabled': {'type': 'boolean'},
                                                   'consent': {'type': 'boolean'}}},
    'POST /api/v2/library/remove': {'required': ['id', 'consent'],
                                    'properties': {'id': {'type': 'string'}, 'consent': {'type': 'boolean'}}},
    'POST /api/v2/remote_controls/skills': {'required': ['relay_id', 'recipe_ids', 'consent'],
                                            'properties': {'relay_id': {'type': 'string'},
                                                           'recipe_ids': {'type': 'array',
                                                                          'items': {'type': 'string'}},
                                                           'consent': {'type': 'boolean'}}},
    'POST /api/v2/engo_watch_controls': {'required': ['consent'],
                                         'properties': {'action': {'type': 'string'},
                                                        'page': {'type': 'string'},
                                                        'relay_id': {'type': 'string'},
                                                        'lang': {'type': 'string'},
                                                        'consent': {'type': 'boolean'}}},
    'POST /api/v2/audio/bt-scan': {'required': [],
                                   'properties': {'host': {'type': 'string'},
                                                  'relay_id': {'type': 'string'},
                                                  'seconds': {'type': 'integer'}}},
    'POST /api/v2/audio/bt-connect': {'required': [],
                                      'properties': {'host': {'type': 'string'},
                                                     'relay_id': {'type': 'string'},
                                                     'address': {'type': 'string'},
                                                     'name_hint': {'type': 'string'},
                                                     'open_settings': {'type': 'boolean'},
                                                     'use_cdm': {'type': 'boolean'}}},
    'POST /api/v2/audio/stream/start': {'required': [],
                                        'properties': {'host': {'type': 'string'},
                                                       'relay_id': {'type': 'string'},
                                                       'device_id': {'type': 'string'},
                                                       'rate': {'type': 'integer'},
                                                       'channels': {'type': 'integer'},
                                                       'require_bt': {'type': 'boolean'}}},
    'POST /api/v2/audio/stream/stop': {'required': [],
                                       'properties': {'host': {'type': 'string'},
                                                      'relay_id': {'type': 'string'}}},
    'POST /api/v2/automations/enable': {'required': ['enabled'],
                                        'properties': {'id': {'type': 'string'},
                                                       'automation_id': {'type': 'string'},
                                                       'enabled': {'type': 'boolean'},
                                                       'consent': {'type': 'boolean'}}},
    'POST /api/v2/automations/pause': {'required': ['paused'],
                                       'properties': {'id': {'type': 'string'},
                                                      'automation_id': {'type': 'string'},
                                                      'paused': {'type': 'boolean'}}},
    'POST /api/v2/automations/favorite': {'required': ['favorite'],
                                          'properties': {'id': {'type': 'string'},
                                                         'automation_id': {'type': 'string'},
                                                         'favorite': {'type': 'boolean'}}},
    'POST /api/v2/automations/script/validate': {'required': ['text'],
                                                 'properties': {'text': {'type': 'string'}}},
    'POST /api/v2/automations/script/parse': {'required': ['text'],
                                              'properties': {'text': {'type': 'string'}}},
    'POST /api/v2/automations/script/export': {'required': [],
                                               'properties': {'id': {'type': 'string'},
                                                              'automation_id': {'type': 'string'},
                                                              'automation': {'type': 'object'}}},
    'POST /api/v2/automations/script/autocomplete': {'required': ['text'],
                                                     'properties': {'text': {'type': 'string'},
                                                                    'cursor': {'type': 'integer'}}},
    'POST /api/v2/nl/feedback': {'required': ['utterance', 'verdict'],
                                 'properties': {'utterance': {'type': 'string'},
                                                'verdict': {'type': 'string'},
                                                'comment': {'type': 'string'},
                                                'plan': {'type': 'object'}}},
}


def _auto_summary(path):
    words = [w for w in path.split('/api/v2/')[-1].replace('_', ' ').replace('-', ' ').split('/') if w]
    return ' '.join(words).title() or 'API'


def _operation_id(method, path):
    return method.lower() + '_' + path.split('/api/v2/')[-1].replace('/', '_').replace('-', '_')


def build():
    from ..runtime import api_v2
    paths = {}
    for path in sorted(set(api_v2.GET_ROUTES) | set(api_v2.POST_ROUTES)):
        item = {}
        for method in [m for m, routes in (('get', api_v2.GET_ROUTES), ('post', api_v2.POST_ROUTES)) if path in routes]:
            key = '%s %s' % (method.upper(), path)
            summary, desc = SUMMARIES.get(key, SUMMARIES.get(path, (None, None)))
            op = {'operationId': _operation_id(method, path),
                  'summary': summary or _auto_summary(path)}
            if desc:
                op['description'] = desc
            if method == 'post':
                schema = SCHEMAS.get(key)
                if schema is None:
                    props = {'type': 'object'}
                    req = None
                else:
                    props = {'type': 'object', 'properties': schema['properties'],
                             'additionalProperties': False}
                    req = schema['required'] or None
                    if req:
                        props['required'] = req
                op['requestBody'] = {'required': True,
                                     'content': {'application/json': {'schema': props}}}
            op['responses'] = dict({'200': {'description': 'OK'}}, **_err(400, 404, 409, 503))
            item[method] = op
        paths[path] = item
    return {'openapi': '3.0.3',
            'info': {'title': 'OpenBridge local API', 'version': SPEC_REVISION,
                     'description': 'The PC-local HTTP API a browser app or companion speaks to. '
                                    'All routes live under /api/v2; mutating routes take JSON and answer JSON.'},
            'servers': [{'url': 'http://127.0.0.1:18765', 'description': 'Default (python -m src.server --port).'}],
            'paths': paths}


def main():
    root = Path(__file__).resolve().parent.parent.parent
    out = root / 'docs' / 'api' / 'openapi.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build(), indent=1) + '\n', encoding='utf-8')
    print('wrote %s (%d paths)' % (out.relative_to(root).as_posix(), len(build()['paths'])))


if __name__ == '__main__':
    main()
