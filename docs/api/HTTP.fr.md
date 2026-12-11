> **Français** · [English](HTTP.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Contrat HTTP

- GET /api/session : jeton CSRF propre au processus. Ce n’est pas un jeton d’authentification utilisateur.
- GET /api/devices?source=demo|android|freebox : inventaire avec provenance.
- GET /api/model-status : mode d’inférence, modèle et agent_enabled.
- POST /api/inspect : objet JSON avec un `device_id` de type chaîne ; Origin, Host et X-CSRF-Token exacts requis. Maximum 8192 octets. Retourne des preuves étiquetées par provenance (fixture, ADB ou Freebox).
- POST /api/recommend, /api/demo-transaction : voir SOURCES_AND_MODELS.md.
- POST /api/agent-plan {source:'android', device_id, goal:'review'|'declutter'} ; /api/agent-execute et /api/agent-undo {source:'android', device_id, plan_id, consent}. Disponibles uniquement au démarrage avec `--local-meta --agent` ; sinon 409. Execute exige la décision de gate REVIEW_REQUIRED et consent=true.
- Aucun autre point d’écriture n’existe. Les routes inconnues renvoient 404 ; un host/origin/token invalide renvoie 403 ; une entrée mal formée renvoie 400 ; une entrée excessive renvoie 413.

Seul 127.0.0.1 avec le port configuré est un Host accepté. Les ressources statiques sont limitées à /, /style.css et /app.js.

## Routes Device Fabric
- GET /api/fabric · POST /api/fabric-discover {device_id:'fabric', providers?} (single-flight)
- GET /api/freebox-authorization · POST /api/freebox-authorize {device_id:'freebox-local'}
- POST /api/tv-adb-connect {device_id:<device key>} (une connexion vers l’IPv4 privée de cette TV:5555)
- POST /api/companion-install {device_id:<série ADB | clé du graphe | handle ADB>} · GET /api/companion-install. La cible est résolue vers le handle ADB attaché ; une cible inconnue renvoie 404 et une clé du graphe non attachée renvoie 409, sans guide de débogage USB.
- POST /api/relay-pair-start / relay-pair-confirm {code} / relay-scan {relay_id, seconds}
- POST /api/fabric-advise {device_id:'fabric', goal}
- GET /api/session-changes · POST /api/session-restore {device_id:'session', restore:[ids]}
- GET /api/v2/crowpanel/status renvoie un seul objet `health` avec `crowpanel_ip`, le dernier scan (`last_scan` et `last_scan_at`), `state` et `reason` (`NO_PANEL` quand aucune adresse de panneau n’est connue). `/crowpanel/hub` intègre le même objet et son champ `ok` de premier niveau reflète `health.ok` : false pour `NO_PANEL` ou `NO_LISTENER`, true pour `READY`. POST /crowpanel/push_message renvoie 409 `NO_PANEL` quand ni le bridge ni la requête ne nomment un panneau.
Toutes les routes POST exigent un Host, une Origin et le jeton CSRF propre au processus exacts.

## Runtime v2 (contrat v1) — loopback uniquement
GET (vérification du Host) : `/api/v2/contract`, `/api/v2/graph`, `/api/v2/capabilities[?device=]`, `/api/v2/facts?device=[&source=RELAY:<id>]`, `/api/v2/routes`, `/api/v2/relays`, `/api/v2/primitives`, `/api/v2/recovery`, `/api/v2/events?since=`, `/api/v2/diagnosis`, `/api/v2/watches`.
POST (Host + Origin + CSRF, JSON ≤ 8 Kio) : `/api/v2/execute` `{primitive_id, device_key, params, consent}` → TransactionReceipt. Primitives : `read_facts`, `bounded_discovery`, `relay_ble_scan`, `relay_revoke`, `android_optional_app_state`, `undo_transaction`, `session_cleanup`, `diagnostic_report`, `watch_start`, `watch_stop`. Primitive inconnue ou champ supplémentaire → 409 BLOCKED ; aucune commande libre.

## Câblage F90 (loopback uniquement)
- GET `/api/v2/route_intel?target=` — énumération des routes de relais pour une cible, la meilleure d’abord (lecture purement indicative).
- POST `/api/v2/route_intel/dispatch` `{target, op, params?, capability?, relay_id?, down?}` — envoi au plus une fois par les routes de relais ; POST `/api/v2/route_intel/failover` `{record, target?, capability?, down?}` — renvoie uniquement un enregistrement NOT_SENT (résultats incertains → 409, rien n’est transmis) ; POST `/api/v2/route_intel/simulate_loss` `{target, lost_relay}` — simulation pure.
- POST `/api/v2/diagnose` `{question, bundle, device?}` — questions « pourquoi » du propriétaire sur un bundle de faits observés (mode déterministe ; l’explication cite uniquement les valeurs observées). Volontairement distinct de `/api/v2/diagnosis` : cette route sert les constats runtime par appareil, celle-ci répond à des questions à partir d’un bundle fourni et ne touche jamais aux appareils.
- POST `/api/v2/transplant/run|revoke|report|get` — cycle de vie d’une transplantation de capacités simulée uniquement. `run` exige `consent: true` (sinon 409) plus companions/links/bundle/manifest dans le corps ; le matériel réel est refusé, jamais transplanté.
- POST `/api/v2/command/parse` accepte un `prior` d’intention résolue facultatif : les tours de suivi (« mets-le en pause ») se résolvent de façon déterministe par rapport à lui ; les cas non résolus retombent dans le routeur normal sans modification.

## Appairage de montre connectée
POST `/api/watch-pair` `{device_id:"watch", address:"<private IPv4>:<port>", code:"<6 digits>"}` → `{state: AUTHORIZED|PAIR_FAILED|PAIRED_NOT_ADVERTISED|CONNECT_FAILED|NEED_INPUT, guide}`. Sans address/code, la route renvoie le tutoriel. Les connexions sont enregistrées dans le journal de session.
