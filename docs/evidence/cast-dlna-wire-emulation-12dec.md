# Cast and DLNA media control: wire-level verification (no real device)

Date: 2026-12-12. Scope: issue #234 (Google Cast and DLNA media control) with no physical
Chromecast, Google TV, Nest Audio or DLNA renderer on the bench. Everything below runs on
loopback against emulators that speak the real protocols; no LAN broadcast, no device was
contacted, and no real-hardware claim is made.

## What was verified

| Level | Peer | Path exercised | Result |
|---|---|---|---|
| Cast wire | `src/adapters/cast_wire_emulator.py`: TLS socket, CASTV2 length framing and protobuf written independently from `src/adapters/cast.py`, receiver + media namespaces, self-signed certificate like real receivers | `Cast(CastTransport(127.0.0.1, port))`: facts, volume/mute verified with read-back and exact Undo, pause/play/next, `load` (LAUNCH when no session runs, then LOAD), dropped-write and no-app refusals, unreachable host, bad load URLs refused before any frame | pass |
| DLNA wire | `src/adapters/dlna_wire_emulator.py`: HTTP server, device description XML, SOAP AVTransport + RenderingControl with UPnP faults (HTTP 500 + SOAP Fault) | `Dlna(DlnaTransport(...))` over real HTTP; description fetched over HTTP, parsed by `src.fabric.ssdp.parse_description`, endpoint built by `dlna_ingest.dlna_endpoint`; volume/mute verified + exact Undo, pause/play, `load` (SetAVTransportURI + Play), no-RenderingControl, no-media fault, dropped write, slow renderer timeout, bad load URLs | pass |
| Primitives stack | registry device with a loopback endpoint, no injected adapter | `Executor`: `media_set` VERIFIED, `media_undo` REVERTED exact, `media_command` pause/load EXECUTED_UNVERIFIED, `read_facts` shows the loaded title, for both backings | pass |
| Home Assistant | loopback HTTP API with the real HA REST shapes (`/api/states`, `/api/services/media_player/...`), `media_player.tv` and `media_player.speaker` entities | `HomeAssistant` with its default urllib transport (no injected fake): ping, states, `set_volume` verified + Undo, `set_mute` + Undo, pause/play, unreachable HA fails closed | pass |
| In-process emulators | `CastEmulator`, `DlnaEmulator` | existing suites plus new `load` tests (title read-back, bad URL refusals) | pass |

Commands run for this record:

- `python -m pytest tests/unit/test_media_wire_emulation.py` — 20 passed.
- `python -m pytest tests/unit/test_cast_adapter.py tests/unit/test_dlna_adapter.py` plus the
  existing media suites (primitives, routing, ingest, CrowPanel, voice, consent, Home
  Assistant) — 139 passed, then 60 passed on the adapter+wire rerun after the load fix.
- `python -m dev.media_wire_demo` — transcript below.

## Demo transcript (abridged, ports omitted)

```text
== Google Cast: TLS CASTV2 wire emulator on loopback ==
facts            {'volume': 40, 'muted': 'off', 'app': 'Default Media Receiver', 'player_state': 'PLAYING', 'title': 'Song one', ...}
volume 40 -> 55  {'setting': 'volume', 'before': 40, 'after': 55, 'verified': True, 'reversible': True}
undo volume      {'setting': 'volume', 'restored': 40, 'exact': True}
pause            pause state now PAUSED
load url         load
facts            {..., 'title': 'breaking-news', 'player_state': 'PLAYING', ...}
frames decoded   32 namespaces ['connection', 'media', 'receiver']

== DLNA: HTTP SOAP wire emulator on loopback ==
facts            {'player_state': 'PLAYING', 'title': 'Emulated track', 'volume': 30, 'muted': 'off', ...}
volume 30 -> 55  {'setting': 'volume', 'before': 30, 'after': 55, 'verified': True, 'reversible': True}
undo volume      {'setting': 'volume', 'restored': 30, 'exact': True}
pause            pause state now PAUSED_PLAYBACK
load url         load
renderer saw     SetAVTransportURI -> https://cdn.example.net/clips/breaking-news.mp4
SOAP actions     29
```

## Not verified (needs hardware or a real LAN)

- A real Chromecast / Google TV / Nest Audio accepting the TLS connection from
  `CastTransport`, including certificate quirks and session behaviour after STOP.
- A real DLNA MediaRenderer: description quirks, DIDL-Lite metadata variants (some renderers
  refuse an empty `CurrentURIMetaData` on SetAVTransportURI), and eventing, which the adapter
  does not use.
- Multicast discovery on a real LAN (`_googlecast._tcp` mDNS answers, SSDP M-SEARCH replies);
  the parsers and ingest are covered by fixtures, the broadcasts are not.
- Media actually audible or visible; the emulators confirm the control plane and read-back,
  not playback of real streams.
- A real Home Assistant instance with its Cast/DLNA integrations: the loopback API mirrors the
  REST shapes and `media_player` state machine, not HAOS itself.

Next hardware step: one Cast receiver and one DLNA renderer on the bench LAN, run the same
operations, record the run in `docs/DEVICE_EVIDENCE.json`, and only then claim device support.
