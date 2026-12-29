"""The server keeps running when it starts before the network (seen on the ChinaPC W6 after a reboot)."""
import types
import unittest
from unittest.mock import patch

from src import server as server_mod


class WindowsBridgeAtBoot(unittest.TestCase):
    def test_starts_at_once_when_the_lan_is_up(self):
        srv = types.SimpleNamespace()
        with patch('src.fabric.mdns.lan_interface_ip', return_value='192.168.1.28'), \
                patch.object(server_mod, 'start_windows_bridge') as start:
            self.assertIsNone(server_mod.start_windows_bridge_at_boot(srv))
        start.assert_called_once_with(server=srv)

    def test_waits_for_a_late_network_instead_of_stopping_the_server(self):
        srv = types.SimpleNamespace()
        with patch('src.fabric.mdns.lan_interface_ip', side_effect=[None, None, '192.168.1.28']), \
                patch.object(server_mod, 'start_windows_bridge') as start:
            thread = server_mod.start_windows_bridge_at_boot(srv, retry_s=0.01)
            thread.join(5)
        self.assertFalse(thread.is_alive())
        start.assert_called_once_with(server=srv)

    def test_stops_waiting_when_the_server_stops(self):
        srv = types.SimpleNamespace()
        with patch('src.fabric.mdns.lan_interface_ip', return_value=None), \
                patch.object(server_mod, 'start_windows_bridge') as start:
            thread = server_mod.start_windows_bridge_at_boot(srv, retry_s=0.01)
            srv._windows_bridge_wait_stop.set()
            thread.join(5)
        self.assertFalse(thread.is_alive())
        start.assert_not_called()

    def test_a_missing_key_is_still_reported_at_once(self):
        with patch('src.fabric.mdns.lan_interface_ip', return_value='192.168.1.28'), \
                patch.object(server_mod, 'start_windows_bridge', side_effect=ValueError('key required')):
            with self.assertRaises(ValueError):
                server_mod.start_windows_bridge_at_boot(types.SimpleNamespace())

    def test_a_failure_after_the_network_came_up_is_logged(self):
        with patch('src.fabric.mdns.lan_interface_ip', side_effect=[None, '192.168.1.28']), \
                patch.object(server_mod, 'start_windows_bridge', side_effect=OSError('port taken')), \
                self.assertLogs(server_mod.__name__, 'WARNING') as logs:
            server_mod.start_windows_bridge_at_boot(types.SimpleNamespace(), retry_s=0.01).join(5)
        self.assertIn('port taken', logs.output[0])


if __name__ == '__main__':
    unittest.main()
