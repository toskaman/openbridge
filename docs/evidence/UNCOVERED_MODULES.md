# Modules `src/` sans fichier test dedie - census de couverture

> Genere le 14 décembre 2026 (2026-12-14), Europe/Paris. Lecture seule, aucun test lance.

## Synthese

- Modules `src/**/*.py` au total : **247**.
- Census strict (importe ou nomme dotted par `tests/**/*.py`) : **245** couverts, **2** ni importes ni nommes : `src/glasses/icons.py`, `src/sdk/adapter_contract.py`.
- Sans fichier test dedie (`test_<module>.py`, hors `__init__.py` exclus du classement) : **101**, dont purs/sans effet de bord : **51** et reseau/IO : **50** ; avec fichier dedie (y compris `__init__.py`) : **137**.

## Methode (5 lignes)

- Script Python stdlib dans `%TEMP%` : `ast` sur `tests/**/*.py` (imports absolus, relatifs et `from ... import ...`, plus `import_module`/`__import__` dynamiques) et recherche du nom dotted du module dans le texte des tests.
- Couvert au sens strict : un test importe le module, nomme son dotted (ou son chemin `<stem>.py` en import dynamique) ; la mention nue du stem ne compte pas. Fichier dedie : `test_<stem>.py` / `<stem>_test.py` (par stem, approximation si homonymes).
- Imports entrants : nombre de fichiers `src/` distincts important le module (AST, hors auto-import), packages `__init__` inclus par prefixe dotted.
- Classe pur vs reseau/IO : heuristique sur imports (`socket`, `urllib`, `http`, `subprocess`, `asyncio`, `threading`, serial/BLE...) et motifs d'appel (`open(`, `read_text/write_text`, `connect/listen`, `Popen`...).
- Classement pour suites futures : modules sans fichier dedie (hors `__init__.py`, packages sans logique propre), purs d'abord (testables vite), puis imports entrants et lignes decroissants ; les modules avec fichier dedie sont exclus et listes en fin de fichier.

## Modules sans fichier test dedie (classement)

| # | Module | Lignes | Imports entrants | Classe de testabilite | Recommandation |
|---:|---|---:|---:|---|---|
| 1 | `src/fabric/contracts.py` | 96 | 15 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 2 | `src/ai/glimmer.py` | 123 | 12 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 3 | `src/forge/v4_schemas.py` | 70 | 9 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 4 | `src/runtime/intent.py` | 87 | 8 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 5 | `src/runtime/skills.py` | 321 | 7 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 6 | `src/glasses/watch_controls.py` | 573 | 6 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 7 | `src/glasses/ui.py` | 968 | 5 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 8 | `src/glasses/sport.py` | 228 | 5 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 9 | `src/ai/voice_stt.py` | 30 | 4 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 10 | `src/runtime/qr.py` | 228 | 3 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 11 | `src/glasses/panel.py` | 206 | 3 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 12 | `src/glasses/nav.py` | 204 | 3 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 13 | `src/runtime/plain_text.py` | 106 | 3 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 14 | `src/forge/v4_ui.py` | 93 | 3 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 15 | `src/forge/planner.py` | 32 | 3 | pur | Suite unitaire directe en premier : logique pure et forte fan-in. |
| 16 | `src/ai/vad.py` | 343 | 2 | pur | Couvrir les fonctions pures par famille, en commencant par les branches principales. |
| 17 | `src/adapters/hud_features.py` | 263 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 18 | `src/glasses/icons.py` | 230 | 2 | pur | Priorite absolue : ni importe ni nomme par un test ; suite dediee a creer. |
| 19 | `src/glasses/preview.py` | 190 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 20 | `src/forge/v4_synthesize.py` | 159 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 21 | `src/glasses/live.py` | 142 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 22 | `src/runtime/hypotheses.py` | 91 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 23 | `src/fabric/home_assistant_ingest.py` | 46 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 24 | `src/runtime/fabric_diagnosis.py` | 43 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 25 | `src/adapters/simulated.py` | 13 | 2 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 26 | `src/glasses/sensors.py` | 207 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 27 | `src/adapters/alook_layouts.py` | 168 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 28 | `src/runtime/capabilities.py` | 93 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 29 | `src/fabric/shelly_ht_g3_ingest.py` | 82 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 30 | `src/fabric/freebox_ingest.py` | 69 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 31 | `src/fabric/cast_ingest.py` | 58 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 32 | `src/forge/local_models.py` | 35 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 33 | `src/runtime/fabric_status.py` | 26 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 34 | `src/fabric/esphome_light_ingest.py` | 25 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 35 | `src/core/gate.py` | 23 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 36 | `src/forge/fixtures.py` | 5 | 1 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 37 | `src/ai/wake_word.py` | 289 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 38 | `src/airquality_phrases.py` | 122 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 39 | `src/adapters/cast_emulator.py` | 84 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 40 | `src/fabric/heltec_lora_ingest.py` | 69 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 41 | `src/adapters/esphome_light_emulator.py` | 60 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 42 | `src/fabric/mqtt_ingest.py` | 60 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 43 | `src/forge/v4_provenance.py` | 43 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 44 | `src/forge/v4_evidence.py` | 40 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 45 | `src/adapters/fritzbox_router_emulator.py` | 38 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 46 | `src/adapters/openwrt_router_emulator.py` | 37 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 47 | `src/forge/v4_workflow.py` | 30 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 48 | `src/fabric/airgradient_one_ingest.py` | 29 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 49 | `src/fabric/fritzbox_router_ingest.py` | 25 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 50 | `src/fabric/openwrt_router_ingest.py` | 25 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 51 | `src/forge/v4_gap.py` | 13 | 0 | pur | Ajouter des tests unitaires cibles, cas limites et entrees invalides inclus. |
| 52 | `src/runtime/api_v2.py` | 2701 | 17 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 53 | `src/forge/compiler.py` | 73 | 9 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 54 | `src/runtime/nl_router.py` | 1363 | 7 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 55 | `src/ai/oracle.py` | 686 | 7 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 56 | `src/fabric/credential_vault.py` | 267 | 7 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 57 | `src/runtime/command.py` | 1038 | 5 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 58 | `src/ai/stt_local.py` | 549 | 5 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 59 | `src/ai/broker.py` | 22 | 5 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 60 | `src/glasses/industrial.py` | 800 | 4 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 61 | `src/ai/voice_intent.py` | 487 | 4 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 62 | `src/runtime/companion_commands.py` | 312 | 4 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 63 | `src/glasses/i18n.py` | 94 | 4 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 64 | `src/tts.py` | 497 | 3 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 65 | `src/runtime/tutorial_help.py` | 382 | 3 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 66 | `src/fabric/sealed.py` | 363 | 3 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 67 | `src/glasses/metrics.py` | 125 | 3 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 68 | `src/glasses/notifications.py` | 106 | 3 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 69 | `src/glasses/events.py` | 98 | 3 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 70 | `src/forge/service.py` | 79 | 3 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 71 | `src/adapters/activelook_emulator.py` | 1664 | 2 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 72 | `src/adapters/dlna.py` | 389 | 2 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 73 | `src/runtime/route_contract.py` | 213 | 2 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 74 | `src/runtime/device_learning.py` | 179 | 2 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 75 | `src/fabric/apk_portal.py` | 85 | 2 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 76 | `src/runtime/automations.py` | 1472 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 77 | `src/glasses/hub.py` | 861 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 78 | `src/glasses/industrial_feed.py` | 631 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 79 | `src/runtime/rbac.py` | 627 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 80 | `src/runtime/fleet.py` | 623 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 81 | `src/glasses/backup.py` | 559 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 82 | `src/sdk/adapter_contract.py` | 527 | 1 | reseau/IO | Priorite absolue : ni importe ni nomme par un test ; suite dediee a creer. |
| 83 | `src/adapters/cast.py` | 519 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 84 | `src/runtime/audit_log.py` | 416 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 85 | `src/runtime/timeseries.py` | 393 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 86 | `src/runtime/license.py` | 368 | 1 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 87 | `src/glasses/transport.py` | 151 | 1 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 88 | `src/runtime/device_links.py` | 134 | 1 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 89 | `src/forge/demo_host.py` | 133 | 1 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 90 | `src/fabric/dlna_ingest.py` | 84 | 1 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 91 | `src/fabric/ble_local.py` | 69 | 1 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 92 | `src/adapters/simulated_setting.py` | 26 | 1 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 93 | `src/adapters/crowpanel_emulator.py` | 620 | 0 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 94 | `src/adapters/heltec_lora_emulator.py` | 438 | 0 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 95 | `src/adapters/cast_wire_emulator.py` | 367 | 0 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 96 | `src/adapters/sonoff_zigbee_emulator.py` | 355 | 0 | reseau/IO | Commencer par les doubles reseau/fichier et le decodage, puis les erreurs IO. |
| 97 | `src/adapters/dlna_wire_emulator.py` | 275 | 0 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 98 | `src/adapters/shelly_ht_g3_emulator.py` | 241 | 0 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 99 | `src/adapters/airgradient_one_emulator.py` | 201 | 0 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 100 | `src/forge/v4_metaclient.py` | 95 | 0 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |
| 101 | `src/adapters/dlna_emulator.py` | 75 | 0 | reseau/IO | Tester avec fakes/doublures (socket, fichier ou subprocess mockes) et cas d'erreur. |

## Modules avec fichier test dedie (exclus du classement)

Au nombre de **137** (sous-ensemble des 245 modules couverts au sens strict).

| Module | Fichier test dedie |
|---|---|
| `src/adapters/activelook.py` | `tests/unit/test_activelook.py` |
| `src/adapters/airgradient_one.py` | `tests/partners/test_airgradient_one.py` |
| `src/adapters/android.py` | `tests/unit/test_android.py` |
| `src/adapters/android_events.py` | `tests/unit/test_android_events.py` |
| `src/adapters/android_package.py` | `tests/unit/test_android_package.py` |
| `src/adapters/android_timeout.py` | `tests/unit/test_android_timeout.py` |
| `src/adapters/crowpanel.py` | `tests/partners/test_crowpanel.py` |
| `src/adapters/engo_ai_bridge.py` | `tests/unit/test_engo_ai_bridge.py` |
| `src/adapters/esphome_light.py` | `tests/partners/test_esphome_light.py` |
| `src/adapters/freebox.py` | `tests/unit/test_freebox.py` |
| `src/adapters/freebox_auth.py` | `tests/fabric/test_freebox_auth.py` |
| `src/adapters/fritzbox_router.py` | `tests/partners/test_fritzbox_router.py` |
| `src/adapters/heltec_lora.py` | `tests/partners/test_heltec_lora.py` |
| `src/adapters/home_assistant.py` | `tests/fabric/test_home_assistant.py` |
| `src/adapters/hud_studio.py` | `tests/unit/test_hud_studio.py` |
| `src/adapters/mqtt.py` | `tests/fabric/test_mqtt.py` |
| `src/adapters/openwrt_router.py` | `tests/partners/test_openwrt_router.py` |
| `src/adapters/retroarch.py` | `tests/unit/test_retroarch.py` |
| `src/adapters/shelly_ht_g3.py` | `tests/partners/test_shelly_ht_g3.py` |
| `src/adapters/shelly_ht_g3_commission.py` | `tests/partners/test_shelly_ht_g3_commission.py` |
| `src/adapters/sim_fleet.py` | `tests/interop/test_sim_fleet.py` |
| `src/adapters/tuya_local.py` | `tests/fabric/test_tuya_local.py` |
| `src/adapters/upnp_igd.py` | `tests/fabric/test_upnp_igd.py` |
| `src/adapters/windows_bridge.py` | `tests/runtime/test_windows_bridge.py` |
| `src/ai/custom_provider.py` | `tests/unit/test_custom_provider.py` |
| `src/ai/discovery.py` | `tests/unit/test_discovery.py` |
| `src/ai/local_meta.py` | `tests/unit/test_local_meta.py` |
| `src/ai/mic_oracle.py` | `tests/unit/test_mic_oracle.py` |
| `src/ai/own_model.py` | `tests/runtime/test_own_model.py` |
| `src/ai/partner_voice.py` | `tests/voice/test_partner_voice.py` |
| `src/ai/registry.py` | `tests/unit/test_registry.py` |
| `src/ai/router.py` | `tests/unit/test_router.py` |
| `src/ai/scheduler.py` | `tests/unit/test_scheduler.py` |
| `src/ai/visual_readback.py` | `tests/unit/test_visual_readback.py` |
| `src/ai/voice_normalize.py` | `tests/voice/test_voice_normalize.py` |
| `src/airquality.py` | `tests/unit/test_airquality.py` |
| `src/airquality_qa.py` | `tests/unit/test_airquality_qa.py` |
| `src/cli.py` | `tests/unit/test_cli.py` |
| `src/core/__init__.py` | `tests/forge/test_core.py` |
| `src/core/agent.py` | `tests/unit/test_agent.py` |
| `src/core/policy.py` | `tests/unit/test_policy.py` |
| `src/core/transactions.py` | `tests/unit/test_transactions.py` |
| `src/fabric/advisor.py` | `tests/fabric/test_advisor.py` |
| `src/fabric/aead.py` | `tests/fabric/test_aead.py` |
| `src/fabric/agent_matrix.py` | `tests/fabric/test_agent_matrix.py` |
| `src/fabric/android_actions.py` | `tests/fabric/test_android_actions.py` |
| `src/fabric/atomic_write.py` | `tests/unit/test_atomic_write.py` |
| `src/fabric/capability_explorer.py` | `tests/fabric/test_capability_explorer.py` |
| `src/fabric/cpace.py` | `tests/fabric/test_cpace.py` |
| `src/fabric/diagnostics.py` | `tests/runtime/test_diagnostics.py` |
| `src/fabric/discovery.py` | `tests/unit/test_discovery.py` |
| `src/fabric/guidance.py` | `tests/fabric/test_guidance.py` |
| `src/fabric/hardware_intel.py` | `tests/fabric/test_hardware_intel.py` |
| `src/fabric/install_portal.py` | `tests/fabric/test_install_portal.py` |
| `src/fabric/matter_tlv.py` | `tests/fabric/test_matter_tlv.py` |
| `src/fabric/mdns.py` | `tests/fabric/test_mdns.py` |
| `src/fabric/netguard.py` | `tests/fabric/test_netguard.py` |
| `src/fabric/onboarding.py` | `tests/fabric/test_onboarding.py` |
| `src/fabric/pairing_qr.py` | `tests/fabric/test_pairing_qr.py` |
| `src/fabric/pc_audio.py` | `tests/fabric/test_pc_audio.py` |
| `src/fabric/pc_consent.py` | `tests/fabric/test_pc_consent.py` |
| `src/fabric/permissions.py` | `tests/fabric/test_permissions.py` |
| `src/fabric/registry.py` | `tests/unit/test_registry.py` |
| `src/fabric/relay.py` | `tests/fabric/test_relay.py` |
| `src/fabric/relay_store.py` | `tests/fabric/test_relay_store.py` |
| `src/fabric/route_intel.py` | `tests/fabric/test_route_intel.py` |
| `src/fabric/session.py` | `tests/fabric/test_session.py` |
| `src/fabric/ssdp.py` | `tests/fabric/test_ssdp.py` |
| `src/fabric/wear_manifest.py` | `tests/fabric/test_wear_manifest.py` |
| `src/forge/manual_skill.py` | `tests/forge/test_manual_skill.py` |
| `src/forge/meta_planner.py` | `tests/forge/test_meta_planner.py` |
| `src/forge/meta_result.py` | `tests/forge/test_meta_result.py` |
| `src/forge/planner_v2.py` | `tests/forge/test_planner_v2.py` |
| `src/forge/runtime_bridge.py` | `tests/forge/test_runtime_bridge.py` |
| `src/forge/transplant.py` | `tests/forge/test_transplant.py` |
| `src/forge/v4_plan.py` | `tests/forge/test_v4_plan.py` |
| `src/forge/v4_substrate.py` | `tests/forge/test_v4_substrate.py` |
| `src/forge/v4_uidraft.py` | `tests/forge/test_v4_uidraft.py` |
| `src/forge/workspace.py` | `tests/forge/test_workspace.py` |
| `src/glasses/__init__.py` | `tests/unit/test_glasses.py` |
| `src/glasses/cli.py` | `tests/unit/test_cli.py` |
| `src/glasses/phone_feed.py` | `tests/unit/test_phone_feed.py` |
| `src/mcp/server.py` | `tests/mcp/test_server.py` |
| `src/partner_kit.py` | `tests/unit/test_partner_kit.py` |
| `src/partner_kit_api.py` | `tests/unit/test_partner_kit_api.py` |
| `src/runtime/auto_probe.py` | `tests/runtime/test_auto_probe.py` |
| `src/runtime/ble_zones.py` | `tests/runtime/test_ble_zones.py` |
| `src/runtime/capture_store.py` | `tests/runtime/test_capture_store.py` |
| `src/runtime/command_drain.py` | `tests/runtime/test_command_drain.py` |
| `src/runtime/companion_modules.py` | `tests/unit/test_companion_modules.py` |
| `src/runtime/companion_update.py` | `tests/runtime/test_companion_update.py` |
| `src/runtime/composer.py` | `tests/runtime/test_composer.py` |
| `src/runtime/contract.py` | `tests/runtime/test_contract.py` |
| `src/runtime/control_profiles.py` | `tests/runtime/test_control_profiles.py` |
| `src/runtime/conversation_context.py` | `tests/runtime/test_conversation_context.py` |
| `src/runtime/crowpanel_bridge.py` | `tests/runtime/test_crowpanel_bridge.py` |
| `src/runtime/custom_ui.py` | `tests/runtime/test_custom_ui.py` |
| `src/runtime/dashboard_port.py` | `tests/runtime/test_dashboard_port.py` |
| `src/runtime/dashboards.py` | `tests/runtime/test_dashboards.py` |
| `src/runtime/demo_replay.py` | `tests/unit/test_demo_replay.py` |
| `src/runtime/device_context.py` | `tests/unit/test_device_context.py` |
| `src/runtime/device_names.py` | `tests/runtime/test_device_names.py` |
| `src/runtime/device_profiles.py` | `tests/runtime/test_device_profiles.py` |
| `src/runtime/diagnostics.py` | `tests/runtime/test_diagnostics.py` |
| `src/runtime/edition.py` | `tests/unit/test_edition.py` |
| `src/runtime/grounded.py` | `tests/runtime/test_grounded.py` |
| `src/runtime/http_guard.py` | `tests/unit/test_http_guard.py` |
| `src/runtime/intent_effect.py` | `tests/runtime/test_intent_effect.py` |
| `src/runtime/migrate.py` | `tests/runtime/test_migrate.py` |
| `src/runtime/montage.py` | `tests/runtime/test_montage.py` |
| `src/runtime/nl_followup.py` | `tests/runtime/test_nl_followup.py` |
| `src/runtime/nl_plan.py` | `tests/runtime/test_nl_plan.py` |
| `src/runtime/openapi.py` | `tests/runtime/test_openapi.py` |
| `src/runtime/preflight.py` | `tests/runtime/test_preflight.py` |
| `src/runtime/primitives.py` | `tests/runtime/test_primitives.py` |
| `src/runtime/quality_reports.py` | `tests/runtime/test_quality_reports.py` |
| `src/runtime/readiness.py` | `tests/unit/test_readiness.py` |
| `src/runtime/redact.py` | `tests/runtime/test_redact.py` |
| `src/runtime/relay_health.py` | `tests/runtime/test_relay_health.py` |
| `src/runtime/remote_controls.py` | `tests/runtime/test_remote_controls.py` |
| `src/runtime/report.py` | `tests/runtime/test_report.py` |
| `src/runtime/routing.py` | `tests/runtime/test_routing.py` |
| `src/runtime/skill_library.py` | `tests/runtime/test_skill_library.py` |
| `src/runtime/skill_memory.py` | `tests/runtime/test_skill_memory.py` |
| `src/runtime/skill_packs.py` | `tests/runtime/test_skill_packs.py` |
| `src/runtime/skill_service.py` | `tests/runtime/test_skill_service.py` |
| `src/runtime/state_store.py` | `tests/runtime/test_state_store.py` |
| `src/runtime/timeline.py` | `tests/runtime/test_timeline.py` |
| `src/runtime/voice_layout.py` | `tests/runtime/test_voice_layout.py` |
| `src/runtime/watchers.py` | `tests/runtime/test_watchers.py` |
| `src/runtime/whats_new.py` | `tests/unit/test_whats_new.py` |
| `src/runtime/workflows.py` | `tests/runtime/test_workflows.py` |
| `src/server.py` | `tests/mcp/test_server.py` |
| `src/substrate/kernel.py` | `tests/substrate/test_kernel.py` |
| `src/substrate/registry.py` | `tests/unit/test_registry.py` |
| `src/substrate/workflow.py` | `tests/substrate/test_workflow.py` |
| `src/voice.py` | `tests/unit/test_voice.py` |
