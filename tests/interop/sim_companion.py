"""Headless v3 Companion relay + fleet-backed test server.

SimCompanion enrolls in server.relays and answers the signed relay protocol
in-process (set_controls / get_requests / report_result / update_status /
get_commands / report_command). It stores pushed layouts and synthesizes
presses addressable by control id. Wire timestamps use real time (the PC
verifies against its own clock); press timing uses an injectable fake clock
shared with RemoteControls to defeat rate limits deterministically.

build_server(fleet) wires a SimFleet into a registry + snapshot + stub server
sufficient for Router, Executor, RemoteControls and custom_ui.generate.
"""
import os
import secrets
import tempfile
import threading
import time
from types import SimpleNamespace

from src.fabric import relay as R
from src.fabric.registry import Registry
from src.fabric import discovery as D
from src.fabric import home_assistant_ingest as HAI
from src.fabric import mqtt_ingest as MI

SALT = b'sim-fleet-test-salt'
RID = 'sim-companion-01'


class FakeClock:
    def __init__(self):
        self.t = time.time()

    def __call__(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


class SimCompanion:
    def __init__(self, server, rid=RID, clock=None,
                 capabilities=('remote_controls', 'controls_v3', 'command_submit')):
        self.server, self.rid = server, rid
        self.clock = clock or FakeClock()
        self.key = secrets.token_bytes(32)
        server.relays.enroll(rid, self.key, 'sim-companion-key',
                             {'capabilities': list(capabilities), 'permissions': {},
                              'battery_powered': False})
        self.relay = server.relays.relays[rid]
        self.relay['send'] = self._send
        self.layouts = []
        self.results = []
        self.statuses = []
        self.command_reports = []
        self._requests = []
        self._commands = []
        self._seen = {}
        self._seq = 0
        self._rev = 0

    def _reply(self, params):
        now = int(time.time())
        msg = {'protocol': R.PROTOCOL, 'relay_id': self.rid, 'op': 'reply',
               'params': params, 'nonce': secrets.token_hex(12),
               'issued_at': now, 'expires_at': now + R.COMMAND_TTL}
        return {**msg, 'mac': R.sign(self.key, msg)}

    def _send(self, relay, msg):
        R.verify(self.key, msg, self._seen)
        op, params = msg['op'], msg.get('params', {}) or {}
        if op == 'set_controls':
            self.layouts.append(params)
            if isinstance(params.get('revision'), int):
                self._rev = params['revision']
            return self._reply({})
        if op == 'get_requests':
            reqs, self._requests = self._requests, []
            return self._reply({'requests': reqs, 'applied_revision': self._rev,
                                'full_control': False})
        if op == 'report_result':
            self.results.append(params)
            return self._reply({})
        if op == 'update_status':
            self.statuses.append(params)
            return self._reply({})
        if op == 'get_commands':
            cmds, self._commands = self._commands, []
            return self._reply({'commands': cmds})
        if op == 'report_command':
            self.command_reports.append(params)
            return self._reply({})
        if op == 'get_status':
            return self._reply({'capabilities': list(self.relay['capabilities'])})
        return self._reply({})

    def _req(self, control_id, queue=True, **kw):
        self._seq += 1
        r = {'request_id': secrets.token_hex(16), 'control_id': control_id,
             'pressed_at': int(self.clock() * 1000), 'seq': self._seq}
        r.update(kw)
        if queue:
            self._requests.append(r)
        return r

    def tap(self, control_id, queue=True):
        return self._req(control_id, queue=queue)

    def toggle(self, control_id, on, queue=True):
        return self._req(control_id, queue=queue, value=1 if on else 0)

    def slide(self, control_id, value, queue=True):
        return self._req(control_id, queue=queue, value=value)

    def confirm(self, control_id, queue=True):
        return self._req(control_id, queue=queue, gesture='confirm')

    def queue_command(self, request_id=None, kind='text', text='', lang='en',
                      quality='low', **kw):
        cmd = {'request_id': request_id or secrets.token_hex(16), 'kind': kind,
               'text': text, 'lang': lang, 'quality': quality}
        cmd.update(kw)
        self._commands.append(cmd)
        return cmd


class FleetServer:
    """SimFleet + registry + ingests + stub server. Use as a context manager."""

    def __init__(self, mqtt_seconds=0.5):
        try:
            from src.adapters.sim_fleet import SimFleet
            self._old_profiles = os.environ.get('OPENBRIDGE_DEVICE_PROFILES_DIR')
            self._profiles_dir = tempfile.mkdtemp(prefix='sim-profiles-')
            os.environ['OPENBRIDGE_DEVICE_PROFILES_DIR'] = self._profiles_dir
            self.fleet = SimFleet()
            self.registry = Registry()
            self.ha_report = HAI.ingest_home_assistant(self.registry, self.fleet.ha, SALT)
            self.mqtt_report = MI.ingest_mqtt(self.registry, self.fleet.mqtt, SALT,
                                              seconds=mqtt_seconds)
            d = D.ingest_tuya(self.registry, self.fleet.tuyas[0], SALT)
            self.tuya_report = d
            self.snapshot = self.registry.snapshot()
            from src.fabric.relay import RelayManager
            self.server = SimpleNamespace(
                fabric_registry=self.registry, fabric_snapshot=self.snapshot,
                relays=RelayManager(self._dead_transport), relay_ledger=None,
                home_assistant=self.fleet.ha, tuya=self.fleet.tuyas[0],
                mqtt_gateway=SimpleNamespace(client=self.fleet.mqtt, devices={},
                                             last_setting={}),
                fabric_adapters=lambda providers=None: {'home_assistant': self.fleet.ha,
                                                        'tuya': self.fleet.tuyas[0]},
                runtime_executor=None, command_exec_lock=threading.Lock(),
                command_inflight={})
        except Exception:
            self.close()
            raise
    @staticmethod
    def _dead_transport(relay, message):
        raise OSError('sim server has no relay transport; companions answer in-process')

    def device_keys(self, category=None):
        return [d['key'] for d in self.snapshot['devices']
                if category is None or d['category'] == category]

    def close(self):
        self.fleet.close()
        if self._old_profiles is None:
            os.environ.pop('OPENBRIDGE_DEVICE_PROFILES_DIR', None)
        else:
            os.environ['OPENBRIDGE_DEVICE_PROFILES_DIR'] = self._old_profiles

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False
