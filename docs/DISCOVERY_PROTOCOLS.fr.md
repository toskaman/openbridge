> **Français** · [English](DISCOVERY_PROTOCOLS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Protocoles de découverte

| Protocole | État | Implémentation | Limites |
|---|---|---|---|
| mDNS / DNS-SD | REAL_HARDWARE_VERIFIED (7 services sur le LAN du participant) | bibliothèque standard, une rafale de requêtes par exécution, réponses unicast historiques, interface LAN de la route par défaut | 6 s max, 400 paquets, 4000 enregistrements, TTL 1, portée privée uniquement, paquets malformés rejetés |
| ADB USB | REAL_HARDWARE_VERIFIED | `adb devices -l`, liste d’autorisation fixe de commandes shell en lecture seule | 8 s par commande |
| ADB Wi-Fi (`ip:port`, `_adb-tls-connect`) | REAL_HARDWARE_VERIFIED pour `ip:5555` (Android TV) ; appairage `_adb-tls-connect` REAL_HARDWARE_VERIFIED (Galaxy Watch7, code saisi par le propriétaire, `/api/watch-pair`) | listé une fois connecté ; une commande `adb connect` déclenchée par le propriétaire vers une TV trouvée sur le LAN (IPv4 privée uniquement, sans balayage) ; n’appaire jamais le débogage sans fil | identiques |
| API publique Freebox | REAL_HARDWARE_VERIFIED | GET /api_version | 4 s |
| Freebox LAN authentifié | REAL_HARDWARE_VERIFIED | autorisation de l’application officielle, GET lan/browser/pub/ | liste d’autorisation GET, réponse plafonnée à 2 Mo |
| BLE (PC) | NOT_SUPPORTED sur ce PC (aucun adaptateur) ; code INTEGRATION_VERIFIED | analyse passive bleak | 10 s, 300 appareils, ne se connecte jamais |
| BLE via relais | REAL_HARDWARE_VERIFIED (téléphone Android) | protocole de relais v1 + Companion Android | 15 s, 200 observations, uniquement activé par le propriétaire |
| SSDP/UPnP | REAL_HARDWARE_VERIFIED (Freebox IGD avec 10 types de service regroupés en un seul appareil ; Android TV DIAL vu dans 1 exécution sur 3, probablement en veille) | M-SEARCH stdlib ×2, GET de la description XML uniquement (pas de DTD, 64 Ko, portée privée) | 6 s, 200 réponses ; SOAP/redirection de port jamais utilisés (contrôle IGD BLOCKED) |
| Table ARP | NOT_SUPPORTED | — | l’inventaire Freebox fournit la même vue avec les noms |
| Balayage de ports | NOT_SUPPORTED par conception | — | jamais effectué |

Concurrence : `/api/fabric-discover` est à exécution unique (409 si occupé) ; les fournisseurs s’exécutent séquentiellement avec leurs propres délais d’expiration ; les sockets sont fermés dans un bloc `finally`.
