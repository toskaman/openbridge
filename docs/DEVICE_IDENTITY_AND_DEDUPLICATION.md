# Device identity and deduplication

> 🇫🇷 [Lire en français](DEVICE_IDENTITY_AND_DEDUPLICATION.fr.md)

Strong identifiers (merge allowed when equal): `android_serial` (ro.serialno), `freebox_uid` (api_domain), `mac_global` (universally administered MAC only), `mdns_host` (unique on a link by RFC 6762 conflict resolution), `cast_id`, `hap_id`, `ble_address` (static-random only), `companion_key`. All are HMAC-pseudonymized with a per-install 32-byte salt (`%LOCALAPPDATA%/OpenBridge/fabric-salt.bin`); raw values never leave the adapter.

Weak signals (never merge): IP address, announced name, randomized MAC, private BLE address. Two devices sharing a weak signal are reported as `possibly_same_as`; the UI shows "possible duplicate" and the detail explains that no action can target both.

Conflicts: if an observation carries strong identifiers belonging to two different existing devices, it becomes a third device with conflict hints rather than collapsing them.

Paired Companions: a phone running the OpenBridge Companion is seen twice, once over adb (`android_serial`) and once by its own mDNS announcement (`companion_relay`, the relay id). The pairing is the proof that the two are one device, so after discovery the announcement is folded into the adb entry (`Registry.merge`, `discovery.merge_paired`): the adb key is kept, so profiles and links that use it survive, and identifiers, facts, capabilities and links move over. Without a pairing nothing is merged. Tests: tests/fabric/test_registry_merge.py.

Facts keep one value per source; the displayed value prefers verified direct reads, then confidence, then recency. Missing facts are listed as unavailable, never guessed.

Tests: tests/fabric/test_identity.py (USB + Wi-Fi same phone, two IPs, IP reuse, same-model twins, random MAC, incomplete identity, conflict, source retention, no raw identifiers, category ranking).
Real observation: the LG TV is seen by mDNS and by the Freebox inventory and is shown as a possible duplicate; the Xiaomi phone seen over USB and in the Freebox inventory is not merged (no shared strong identifier).
