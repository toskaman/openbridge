> **Français** · [English](UNIVERSAL_DEVICE_ARCHITECTURE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Tissu d’appareils universel — architecture

Cinq préoccupations séparées, chacune dans son propre module :

| Préoccupation | Où | Règle |
|---|---|---|
| Découverte | src/fabric/mdns.py, ble_local.py, relay.py, src/adapters/android.py, freebox_auth.py, src/fabric/discovery.py | Bornée en temps, en paquets et en enregistrements ; périmètre approuvé (réseaux privés, TTL lien-local 1) ; lecture seule |
| Identité | src/fabric/contracts.py, registry.py | Fusion uniquement sur un identifiant fort partagé ; les signaux faibles deviennent des indices `possibly_same_as` |
| Transport | Objets Link (USB, WIFI, LAN, INVENTORY, BLE, EMULATOR) | Un lien n’accorde que ce qu’il déclare : observer, lire ou contrôler |
| Capacités | Objets Capability avec vocabulaire STATUS | Chaque capacité a un niveau, une route (`via`) et une preuve |
| Actions | src/core/gate.py, agent.py, transactions.py | Gate déterministe + consentement du propriétaire + instantané + vérification indépendante + Undo exact |

Flux de données : fournisseurs -> Registry.upsert/observe/link/capability -> instantané (pseudonymisé) -> /api/fabric -> interface. L’agent Meta ne reçoit que des faits numériques figurant sur la liste d’autorisation et des listes de candidats ; il ne reçoit jamais d’identifiants et ne peut atteindre un adaptateur que par le gate.

Sémantique du graphe : `pc -> device` pour les transports directs, `freebox -> host` (INVENTORY, observe) pour les appareils vus par la box, `relay device -> BLE device` (BLE, observe) pour les scans relayés. Voir un appareil n’implique jamais qu’il est joignable ou contrôlable depuis le PC.

IA d’exécution : Meta uniquement (Llama 3.2 3B local, Muse Glimmer local, Muse Spark 1.3 cloud), appliqué par src/ai/registry.py. Assistance au développement : Codex et Meta Muse Spark auparavant.
