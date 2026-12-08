> **Français** · [English](DEVICE_CAPABILITY_SCHEMA.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Schéma des capacités des appareils (schema_version 1)

Instantané (`GET /api/fabric`) : `devices[]` {key, category, label, identifier_kinds[], facts{name: {value, sources[], verified}}, capabilities[] {name, level: observe|read|write|restore, status: REAL_HARDWARE_VERIFIED|INTEGRATION_VERIFIED|SIMULATED_VERIFIED|IMPLEMENTED_UNVERIFIED|NOT_SUPPORTED|BLOCKED, via, evidence}, possibly_same_as[], handles{transport: opaque}, last_seen}; `links[]` {parent, child, transport: USB|WIFI|EMULATOR|LAN|INVENTORY|BLE, grants: subset of observe/read/control, source, observed_at}; `possible_duplicates[]`; `providers{}` statuses.
Contrats : src/fabric/contracts.py (DeviceObservation, Identifier, Capability, Link, ProposedAction). Commandes du relais : [RELAY_SECURITY.md](RELAY_SECURITY.fr.md).

## Correspondance du vocabulaire de statut (pack de planification V4 ↔ dépôt)
| Pack V4 | Dépôt |
|---|---|
| IMPLEMENTED_HARDWARE_TESTED / VERIFIED | REAL_HARDWARE_VERIFIED |
| IMPLEMENTED_SIMULATED / SIMULATED | SIMULATED_VERIFIED |
| UNVERIFIED | IMPLEMENTED_UNVERIFIED |
| BLOCKED_BY_VENDOR | BLOCKED (avec raison) |
| DOCUMENTED_NOT_IMPLEMENTED / PROPOSED | NOT_SUPPORTED (avec « not implemented ») |
