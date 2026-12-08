"""Read-only CLI commands, their seeded fixtures and their execution contracts.

The matrix is deliberately data-only: importing it never runs a CLI handler or
touches the owner's state. Every command in ``CASES`` is a leaf of the real
argparse tree; the companion test proves that, applies the declared seed,
forbids network/subprocess/Core side effects and compares the JSON document
with a checked-in snapshot.

The classification is intentionally smaller than the whole CLI. A command is
read-only only when its handler returns state without changing an initialized
profile, and it is safe to run in the matrix only when its data can be supplied
by a local seed: model probes and commands that construct the in-process Core
are excluded. A few commands also create their storage on first use; those
carry ``initializes=True`` so the guarantee remains explicit: after the seed
they must not change the tree.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

SNAPSHOT_FILE = Path(__file__).with_name('snapshots.json')

# These guards are installed by the test for every case. Keeping the list in
# the manifest makes the contract visible instead of hiding it in the runner.
COMMON_MOCKS = ('network', 'subprocess', 'core', 'vault')

# A first-use initializer creates its own storage on a fresh profile. Keeping
# one canonical set here derives both ``initializes`` and ``read_only`` on the
# cases, so the two properties cannot drift apart.
FIRST_USE_INITIALIZERS = frozenset({
    ('sessions', 'list'),
    ('sessions', 'inspect'),
    ('workflows', 'list'),
    ('workflows', 'summary'),
    ('capabilities', 'list'),
})


@dataclass(frozen=True)
class ReadOnlyCase:
    path: tuple
    args: tuple
    category: str
    seed: str
    mocks: tuple = COMMON_MOCKS

    @property
    def command(self):
        return self.path + self.args

    @property
    def key(self):
        return ' '.join(self.command)

    @property
    def initializes(self):
        return self.path in FIRST_USE_INITIALIZERS

    @property
    def read_only(self):
        return not self.initializes


CASES = (
    ReadOnlyCase(('version',), (), 'identity', 'none'),
    ReadOnlyCase(('edition',), (), 'identity', 'none'),
    ReadOnlyCase(('ai', 'list'), (), 'local-state', 'ai'),
    ReadOnlyCase(('links', 'list'), (), 'local-state', 'links'),
    ReadOnlyCase(('skills', 'list'), (), 'local-state', 'skills'),
    ReadOnlyCase(('skills', 'show'), ('skill-demo',), 'local-state', 'skills'),
    ReadOnlyCase(('skills', 'packs'), (), 'catalog', 'none'),
    ReadOnlyCase(('skills', 'pack-show'), ('cinema',), 'catalog', 'none'),
    ReadOnlyCase(('quality', 'status'), (), 'local-state', 'quality'),
    ReadOnlyCase(('approvals', 'list'), (), 'local-state', 'approvals'),
    ReadOnlyCase(('sessions', 'list'), (), 'history', 'sessions'),
    ReadOnlyCase(('sessions', 'inspect'), ('chg-demo',), 'history', 'sessions'),
    ReadOnlyCase(('workflows', 'list'), (), 'history', 'workflows'),
    ReadOnlyCase(('workflows', 'summary'), ('wf-demo',), 'history', 'workflows'),
    ReadOnlyCase(('evidence', 'list'), (), 'evidence', 'evidence'),
    ReadOnlyCase(('evidence', 'verify'), ('session-demo',), 'evidence', 'evidence'),
    ReadOnlyCase(('capabilities', 'list'), (), 'catalog', 'capabilities'),
    ReadOnlyCase(('capabilities', 'inspect'), ('cap-demo',), 'catalog', 'capabilities'),
    ReadOnlyCase(('devices', 'inspect'), ('dev-demo',), 'devices', 'devices'),
    ReadOnlyCase(('learn', 'report'), (), 'learning', 'learning'),
)

# The category buckets are derived from CASES, so a command cannot be
# classified in one list and run from another.
CLASSES = {}
for _case in CASES:
    CLASSES.setdefault(_case.category, []).append(_case.command)
CLASSES = {category: tuple(commands) for category, commands in CLASSES.items()}

# Commands that read data but are not in this hermetic matrix. Models probes
# reach localhost endpoints; devices list constructs the in-process Core and
# asks its relay API; quality report defaults to the current month; pack-check
# needs a caller file; workflows status is covered by workflows summary and is
# left out to stay at the 20-case cap. Keeping them out avoids pretending they
# are isolated or deterministic.
EXCLUDED = {
    ('models', 'list'): 'probes local model endpoints',
    ('models', 'status'): 'probes local model endpoints',
    ('devices', 'list'): 'constructs the in-process Core and relay API',
    ('quality', 'report'): 'defaults to the current month, so its output is time-dependent',
    ('skills', 'pack-check'): 'reads a caller-supplied file instead of a fixed fixture',
    ('workflows', 'status'): 'covered by workflows summary; omitted for the 20-case cap',
}


def _private(root):
    return Path(root) / 'local' / 'OpenBridge'


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not isinstance(data, bytes):
        data = data.encode('utf-8')
    # Write bytes so a seed is identical on Windows (no CRLF translation),
    # Linux and macOS; evidence-list byte counts are part of the snapshot.
    path.write_bytes(data)


def seed_none(root):
    """Identity/catalog commands need no owner state."""


def seed_ai(root):
    _write(_private(root) / 'ai_providers.json', json.dumps({
        'schema_version': 1,
        'active': 'desk',
        'providers': [{
            'name': 'desk',
            'kind': 'openai',
            'base_url': 'http://127.0.0.1:1234/v1',
            'model': 'qwen2.5-7b-instruct',
            'api_key_env': None,
            'timeout_s': 60,
            'max_tokens': 1024,
            'json_mode': False,
        }],
    }, indent=1))


def seed_links(root):
    _write(_private(root) / 'device_links.json', json.dumps({
        'version': 1,
        'links': {
            'link-demo': {
                'id': 'link-demo',
                'title': 'Desk follows the TV',
                'when': {'device': 'media_player.tv', 'state': 'playing'},
                'then': {'device': 'light.desk', 'primitive': 'ha_set',
                         'params': {'action': 'turn_on'}},
                'approved': False,
                'enabled': True,
                'cooldown_s': 30,
                'max_per_hour': 20,
                'fired': [],
            },
        },
    }, indent=1))


def seed_skills(root):
    _write(_private(root) / 'skill_library.json', json.dumps({
        'version': 1,
        'key': '00' * 32,
        'recipes': {
            'skill-demo': {
                'id': 'skill-demo',
                'name': 'Read the desk facts',
                'description': '',
                'origin': {'kind': 'owner', 'model': None, 'request': None},
                'trigger': {'kind': 'manual'},
                'steps': [{'device': 'desk', 'primitive': 'read_facts', 'params': {}}],
                'approved': None,
                'enabled': True,
                'created_at': 0,
                'runs': [],
            },
        },
    }, indent=1))


def seed_quality(root):
    _write(_private(root) / 'quality.json', json.dumps({
        'format': 'openbridge-quality/1',
        'consent': {'enabled': True, 'at': 1700000000,
                    'scope': 'aggregated counts, kept on this PC'},
        'months': {},
    }, indent=1))


def seed_approvals(root):
    _write(_private(root) / 'cli_pending.json', json.dumps({
        'req-demo': {
            'text': 'dim the desk light',
            'hash': 'preview-hash',
            'created': 1700000000,
        },
    }, indent=1))


def seed_sessions(root):
    _write(_private(root) / 'cli_sessions.json', json.dumps([{
        'id': 'chg-demo',
        'kind': 'companion_installed',
        'title': 'OpenBridge Companion app installed',
        'device': 'Desk phone',
        'target': {'serial': 'SERIAL-DEMO'},
        'before': False,
        'after': True,
        'recorded_at': '2026-12-08T00:00:00+0000',
        'state': 'OPEN',
    }], indent=1))
    _write(_private(root) / 'cli_sessions.lock', b'0')


def seed_workflows(root):
    _write(_private(root) / 'cli_workflows.json', json.dumps({
        'version': 1,
        'workflows': {
            'wf-demo': {
                'workflow_id': 'wf-demo',
                'status': 'waiting_approval',
                'steps': [],
                'spec': {'workflow_id': 'wf-demo', 'steps': []},
            },
        },
    }, indent=1))
    _write(_private(root) / 'cli_workflows.lock', b'0')


def seed_evidence(root):
    evidence = Path(root) / 'evidence'
    receipt = evidence / 'receipt.json'
    _write(receipt, b'read-only')
    digest = hashlib.sha256(receipt.read_bytes()).hexdigest()
    _write(evidence / 'session-demo.sha256', '%s  receipt.json\n' % digest)


def seed_capabilities(root):
    _write(_private(root) / 'capabilities' / 'cap-demo.json', json.dumps({
        'state': 'candidate',
        'target_category': 'lamp',
    }, indent=1))


def seed_devices(root):
    _write(_private(root) / 'cli_snapshot.json', json.dumps({
        'devices': [{
            'id': 'dev-demo',
            'key': 'dev-demo',
            'label': 'Desk lamp',
            'category': 'light',
            'transport': 'fixture',
        }],
    }, indent=1))


def seed_learning(root):
    _write(_private(root) / 'device_learning.json', json.dumps({
        'version': 1,
        'devices': {
            'dev-demo': {
                'category': 'light',
                'actions': {
                    'read_facts': {'runs': 3, 'verified': 3, 'blocked': 0, 'failed': 0,
                                   'latency_s': [0.1, 0.2, 0.3]},
                },
                'states_seen': {'on': 3},
                'values': {},
                'last_seen': 1700000000,
            },
        },
    }, indent=1))


SEEDS = {
    'none': seed_none,
    'ai': seed_ai,
    'links': seed_links,
    'skills': seed_skills,
    'quality': seed_quality,
    'approvals': seed_approvals,
    'sessions': seed_sessions,
    'workflows': seed_workflows,
    'evidence': seed_evidence,
    'capabilities': seed_capabilities,
    'devices': seed_devices,
    'learning': seed_learning,
}
