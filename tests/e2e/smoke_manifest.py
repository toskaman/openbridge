"""The 24 browser smoke scripts and the resources each one needs.

``mode`` is the safe execution class:

- ``hermetic``: runs against local fixtures, a temporary server or a blank page;
  safe by default in CI;
- ``hardware``: needs a real device or the owner's real network;
- ``manual``: needs an already-running server on the owner's machine.

``server`` records ownership: ``owned`` means the script starts its own server
through ``tests.e2e._server.running``; ``external`` means it expects a server
started outside the script; ``none`` means it starts no server. ``browser`` says
whether the script launches Playwright through ``tests.e2e._browser``.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parents[2]
MODES = ('hermetic', 'hardware', 'manual')
SmokeMode = Literal['hermetic', 'hardware', 'manual']
ServerKind = Literal['owned', 'external', 'none']


@dataclass(frozen=True)
class Smoke:
    """One browser smoke, declared without importing or running it."""

    name: str
    mode: SmokeMode
    server: ServerKind
    description: str
    browser: bool = True

    @property
    def module(self):
        return 'tests.e2e.' + self.name

    @property
    def path(self):
        return ROOT / 'tests' / 'e2e' / (self.name + '.py')


SMOKES = (
    Smoke('agent_physical_smoke', 'hardware', 'external',
          'Real-hardware agent UI check with a server on port 18799 and an authorized phone.'),
    Smoke('agent_portal_smoke', 'hermetic', 'owned',
          'Headless onboarding against a mocked daemon, with no device or model calls.'),
    Smoke('android_events_smoke', 'hermetic', 'owned',
          'Controlled browser event tests with no device mutation or model requests.'),
    Smoke('browser_smoke', 'manual', 'external',
          'Optional browser check that expects a server already running on port 18765.'),
    Smoke('command_center_smoke', 'hermetic', 'owned',
          'Ask OpenBridge panel, tiers, fixtures-only flow and FR/EN switching.'),
    Smoke('control_consent_smoke', 'hermetic', 'none',
          'Consent regressions for UI panel functions, with no server or device calls.'),
    Smoke('demo_replay_smoke', 'hermetic', 'owned',
          'Demo fallback browser smoke at four widths.'),
    Smoke('fabric_real_smoke', 'hardware', 'external',
          'Real-network Device Fabric discovery with a server on port 18799.'),
    Smoke('fabric_smoke', 'hermetic', 'owned',
          'Device Fabric UI at four widths with controlled discovery and no network calls.'),
    Smoke('forge_expiry_smoke', 'hermetic', 'owned',
          'Expired-evidence recovery in the first planning card.'),
    Smoke('forge_injected_sim_smoke', 'hermetic', 'owned',
          'Injected simulated providers must not inherit invented device names.'),
    Smoke('forge_model_memory_smoke', 'hermetic', 'owned',
          'Explicit model-memory controls with a controlled no-model planner.'),
    Smoke('forge_publication_failure_smoke', 'hermetic', 'owned',
          'Failed first-read cleanup and explicit recovery with fixtures.'),
    Smoke('forge_revocation_during_plan_smoke', 'hermetic', 'owned',
          'Revocation stays usable while an untrusted proposal is pending.'),
    Smoke('forge_runtime_smoke', 'hermetic', 'owned',
          'Controlled runtime-mode UI checks; fixtures are not hardware proof.'),
    Smoke('forge_smoke', 'hermetic', 'owned',
          'Reproducible four-width Forge walkthrough with fixtures only.'),
    Smoke('forge_workspace_smoke', 'hermetic', 'owned',
          'Real source-selection HTTP and browser lifecycle with controlled runtime facts.'),
    Smoke('guided_smoke', 'hermetic', 'owned',
          'Hermetic guided UX: waiting, requires action, authorized.'),
    Smoke('integrate_page_smoke', 'hermetic', 'owned',
          'The Bring your device page, example API, mapping and downloaded zip.'),
    Smoke('meta_ui_smoke', 'hermetic', 'owned',
          'Mocked browser-only model UI verification; never calls a provider.'),
    Smoke('offline_smoke', 'hermetic', 'owned',
          'Hermetic local browser checks with synthetic state and mocked hardware.'),
    Smoke('relay_real_smoke', 'hardware', 'external',
          'Real-hardware relay UI check with a server on port 18799 and a phone.'),
    Smoke('route_inspector_smoke', 'hermetic', 'owned',
          'Read-only route inspector with contract fixtures.'),
    Smoke('ui_v2_smoke', 'hermetic', 'owned',
          'UI V2 workspace, motion, lifecycle, Studio and classic fallback.'),
)

BY_NAME = {smoke.name: smoke for smoke in SMOKES}

if len(SMOKES) != 24:
    raise AssertionError('the smoke manifest must contain all 24 scripts')
if len(BY_NAME) != len(SMOKES):
    raise AssertionError('duplicate smoke name in the manifest')
