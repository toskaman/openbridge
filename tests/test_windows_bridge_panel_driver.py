import logging
import threading
from types import SimpleNamespace

from src import server as server_mod
from src.adapters import windows_bridge as wb_mod
from src.fabric import mdns as mdns_mod
from src.runtime import panel_driver as pd_mod


def test_start_windows_bridge_starts_panel_driver_and_logs_driver_failure(monkeypatch, caplog):
    class _FakeBridge:
        def __init__(self, psk, bind_ip, port, require_sealed=True):
            self.psk = psk
            self.bind_ip = bind_ip
            self.port = port
            self.require_sealed = require_sealed
            self.started = False

        def start(self):
            self.started = True
            return self

        def running(self):
            return self.started

    created = []

    class _FakePanelDriver:
        def __init__(self, srv, bridge):
            self.server = srv
            self.bridge = bridge
            self.started = False
            created.append(self)

        def start(self):
            self.started = True
            return self

    monkeypatch.setattr(wb_mod, 'WindowsBridge', _FakeBridge)
    monkeypatch.setattr(mdns_mod, 'lan_interface_ip', lambda _scope=None: '127.0.0.1')
    monkeypatch.setattr(mdns_mod, 'default_scope', lambda: None)
    monkeypatch.setattr(pd_mod, 'PanelDriver', _FakePanelDriver)

    srv = SimpleNamespace(windows_bridge=None, _windows_bridge_lock=threading.Lock())
    started = server_mod.start_windows_bridge(server=srv, psk='test-psk', force_sealed=True)

    assert started is srv.windows_bridge
    assert len(created) == 1
    assert srv.panel_driver is created[0]
    assert srv.panel_driver.server is srv
    assert srv.panel_driver.bridge is started
    assert srv.panel_driver.started is True

    class _FailingPanelDriver(_FakePanelDriver):
        def start(self):
            raise RuntimeError('panel driver startup boom')

    monkeypatch.setattr(pd_mod, 'PanelDriver', _FailingPanelDriver)
    srv_fail = SimpleNamespace(windows_bridge=None, _windows_bridge_lock=threading.Lock())

    with caplog.at_level(logging.WARNING, logger=server_mod.__name__):
        started_fail = server_mod.start_windows_bridge(server=srv_fail, psk='test-psk', force_sealed=True)

    assert started_fail is srv_fail.windows_bridge
    assert getattr(srv_fail, 'panel_driver', None) is None
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING and r.name == server_mod.__name__]
    assert len(warnings) == 1
    assert warnings[0].exc_info is not None
    assert isinstance(warnings[0].exc_info[1], RuntimeError)
    assert 'panel driver startup boom' in str(warnings[0].exc_info[1])
