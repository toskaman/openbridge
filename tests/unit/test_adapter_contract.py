"""Unit tests for the standalone Apache-2.0 Partner Adapter Contract v1 SDK."""
import io
import json
import unittest

from src.sdk import adapter_contract as ac


class _MemoryAdapter(ac.PartnerAdapter):
    """Minimal in-memory PartnerAdapter used to verify JSON-RPC 2.0 contract v1."""

    def __init__(self):
        self._state = {'power': False, 'level': 50}
        self._undo = []

    def describe_capabilities(self):
        return {
            'contract_version': ac.CONTRACT_VERSION,
            'read': ['power', 'level'],
            'writable': ['power', 'level'],
            'commands': ['ping'],
            'policy': {'dangerous_actions': False},
        }

    def get_state(self):
        return dict(self._state)

    def execute_action(self, action, params=None, idempotency_key=None):
        params = params or {}
        if action == 'blocked':
            raise ac.AdapterBlockedError('refused by policy', data={'action': action})
        if action == 'offline':
            raise ac.AdapterUnavailableError('device offline')
        if action == 'perm':
            raise PermissionError('denied')
        if action == 'boom':
            raise RuntimeError('unexpected failure')
        if action == 'ping':
            return {'ok': True, 'action': 'ping', 'idempotency_key': idempotency_key}
        if action not in self._state:
            raise ValueError('unknown action: %s' % action)
        old = self._state[action]
        self._state[action] = params['value']
        uid = 'undo-%d' % (len(self._undo) + 1)
        self._undo.append((uid, action, old))
        return {'ok': True, 'undo_id': uid, 'value': self._state[action]}

    def undo_action(self, undo_id=None, setting=None):
        if not self._undo:
            raise ac.AdapterUndoError('nothing to undo')
        uid, key, old = self._undo.pop()
        self._state[key] = old
        return {'ok': True, 'undo_id': uid, 'setting': key, 'restored': old}


class TestAdapterContract(unittest.TestCase):
    def setUp(self):
        self.adapter = _MemoryAdapter()

    def test_contract_methods_and_roundtrip_undo(self):
        caps = ac.dispatch_jsonrpc(self.adapter, {
            'jsonrpc': '2.0', 'id': 1, 'method': 'describe_capabilities',
        })
        self.assertEqual(caps['result']['contract_version'], ac.CONTRACT_VERSION)

        health = ac.dispatch_jsonrpc(self.adapter, {
            'jsonrpc': '2.0', 'id': 2, 'method': 'health_check',
        })
        self.assertEqual(health['result']['status'], 'ok')

        exec_resp = ac.dispatch_jsonrpc(self.adapter, {
            'jsonrpc': '2.0', 'id': 3, 'method': 'execute_action',
            'params': {'action': 'level', 'params': {'value': 80}, 'idempotency_key': 'k1'},
        })
        self.assertTrue(exec_resp['result']['ok'])
        self.assertEqual(self.adapter.get_state()['level'], 80)

        undo_resp = ac.dispatch_jsonrpc(self.adapter, {
            'jsonrpc': '2.0', 'id': 4, 'method': 'undo_action',
        })
        self.assertEqual(undo_resp['result']['restored'], 50)
        self.assertEqual(self.adapter.get_state()['level'], 50)

    def test_jsonrpc_error_codes(self):
        bad_utf8 = ac.dispatch_jsonrpc(self.adapter, b'\xff\xfe')
        self.assertEqual(bad_utf8['error']['code'], ac.PARSE_ERROR)

        bad_json = ac.dispatch_jsonrpc(self.adapter, '{not json')
        self.assertEqual(bad_json['error']['code'], ac.PARSE_ERROR)

        not_obj = ac.dispatch_jsonrpc(self.adapter, '[]')
        self.assertEqual(not_obj['error']['code'], ac.INVALID_REQUEST)

        bad_ver = ac.dispatch_jsonrpc(self.adapter, {'jsonrpc': '1.0', 'id': 1, 'method': 'get_state'})
        self.assertEqual(bad_ver['error']['code'], ac.INVALID_REQUEST)

        unknown = ac.dispatch_jsonrpc(self.adapter, {'jsonrpc': '2.0', 'id': 2, 'method': 'nope'})
        self.assertEqual(unknown['error']['code'], ac.METHOD_NOT_FOUND)

        bad_params = ac.dispatch_jsonrpc(self.adapter, {
            'jsonrpc': '2.0', 'id': 3, 'method': 'get_state', 'params': ['bad'],
        })
        self.assertEqual(bad_params['error']['code'], ac.INVALID_PARAMS)

        # Notification without id returns None
        self.assertIsNone(ac.dispatch_jsonrpc(self.adapter, {'jsonrpc': '2.0', 'method': 'nope'}))

    def test_adapter_error_mapping(self):
        cases = [
            ('blocked', ac.ERR_BLOCKED),
            ('offline', ac.ERR_UNAVAILABLE),
            ('perm', ac.ERR_BLOCKED),
            ('unknown', ac.INVALID_PARAMS),
            ('boom', ac.INTERNAL_ERROR),
        ]
        for action, expected_code in cases:
            resp = ac.dispatch_jsonrpc(self.adapter, {
                'jsonrpc': '2.0', 'id': 10, 'method': 'execute_action',
                'params': {'action': action},
            })
            self.assertEqual(resp['error']['code'], expected_code, action)

        empty_undo = ac.dispatch_jsonrpc(self.adapter, {
            'jsonrpc': '2.0', 'id': 11, 'method': 'undo_action',
        })
        self.assertEqual(empty_undo['error']['code'], ac.ERR_UNDO_EMPTY)

    def test_serve_adapter_stdio_and_line_cap(self):
        oversized = '{"jsonrpc":"2.0","id":1,"method":"get_state","pad":"' + ('x' * ac.MAX_LINE_BYTES) + '"}\n'
        valid = json.dumps({'jsonrpc': '2.0', 'id': 2, 'method': 'get_state'}) + '\n'
        inp = io.StringIO('\n' + oversized + valid)
        out = io.StringIO()
        handled = ac.serve_adapter_stdio(self.adapter, stdin=inp, stdout=out)
        self.assertEqual(handled, 2)
        lines = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(lines[0]['error']['code'], ac.INVALID_REQUEST)
        self.assertEqual(lines[1]['result'], {'power': False, 'level': 50})

    def test_out_of_process_host_transport_and_errors(self):
        def transport(wire):
            resp = ac.dispatch_jsonrpc(self.adapter, wire)
            return json.dumps(resp) + '\n'

        host = ac.OutOfProcessAdapterHost(transport=transport)
        self.assertEqual(host.call('get_state'), {'power': False, 'level': 50})
        with self.assertRaises(ac.AdapterBlockedError):
            host.call('execute_action', {'action': 'blocked'})
        with self.assertRaises(ac.AdapterUnavailableError):
            host.call('execute_action', {'action': 'offline'})
        with self.assertRaises(ac.AdapterUndoError):
            host.call('undo_action')
        with self.assertRaises(ac.AdapterContractError):
            host.call('not_a_contract_method')

        empty_host = ac.OutOfProcessAdapterHost(transport=lambda _wire: '')
        with self.assertRaises(ac.AdapterUnavailableError):
            empty_host.call('get_state')

        huge_host = ac.OutOfProcessAdapterHost(transport=lambda _wire: 'x' * (ac.MAX_LINE_BYTES + 1))
        with self.assertRaises(ac.AdapterContractError):
            huge_host.call('get_state')

    def test_error_from_rpc_helpers(self):
        self.assertIsInstance(ac._error_from_rpc({'code': ac.ERR_BLOCKED, 'message': 'b'}), ac.AdapterBlockedError)
        self.assertIsInstance(ac._error_from_rpc({'code': ac.ERR_UNAVAILABLE, 'message': 'u'}), ac.AdapterUnavailableError)
        self.assertIsInstance(ac._error_from_rpc({'code': ac.ERR_UNDO_EMPTY, 'message': 'e'}), ac.AdapterUndoError)
        self.assertIsInstance(ac._error_from_rpc({'code': ac.ERR_ACTION_FAILED, 'message': 'f'}), ac.AdapterContractError)


if __name__ == '__main__':
    unittest.main()
