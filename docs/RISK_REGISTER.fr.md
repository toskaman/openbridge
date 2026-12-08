> **Français** · [English](RISK_REGISTER.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Risques actuels

Mis à jour le 3 décembre 2026 (ligne 2 : CPace est désormais requis par défaut). Modèle de menaces complet : [THREAT_MODEL.md](THREAT_MODEL.fr.md). L’instantané du 27 octobre est conservé ci-dessous pour l’historique.

| # | Risque | Atténuation actuelle | Prochaine étape |
|---|---|---|---|
| 1 | **Diversité matérielle.** Les preuves sur matériel réel couvrent quelques appareils (téléphones Xiaomi et Blackview, une TV Android, une Galaxy Watch7, un aspirateur Tuya, une Freebox, des PC Windows). D’autres fabricants peuvent se comporter différemment. | Les adaptateurs échouent en mode fermé ; chaque action est relue et signalée comme non vérifiée lorsqu’elle ne peut pas être confirmée. | Matériel partenaire ; vrais appareils Zigbee / Matter via Home Assistant ([procédure](HOME_ASSISTANT.fr.md#tester-avec-vos-vrais-appareils)). |
| 2 | **Les anciens Companions s’appairent avec la dérivation de code héritée**, qu’un appairage enregistré expose à une attaque par force brute hors ligne. | Appairage CPace depuis le Companion 0.13.0, désormais **requis par défaut** : l’appairage hérité est refusé sauf si le propriétaire définit `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1` pour un Companion trop ancien ([relay.py](../src/fabric/relay.py)). Les relais appairés auparavant conservent leurs clés et restent étiquetés `legacy-v1`. | Réinstaller un Companion à jour sur chaque appareil et réappairer les relais `legacy-v1` restants. |
| 3 | **BridgeWindows v4 est authentifié mais non chiffré** sur le réseau local. | PSK de 16 caractères ou plus, HMAC mutuel, adresse de liaison LAN spécifique, liste d’autorisation en lecture seule. | Transport scellé v5 (X25519 + XChaCha20-Poly1305) : maître, agents Linux et Windows et firmware CrowPanel terminés ; agents v4 refusés par défaut depuis le 6 décembre 2026 (`OPENBRIDGE_ALLOW_PLAIN=1` pour les accepter, avec un avertissement à chaque connexion) ; agents Arduino ESP32 en attente. |
| 4 | **Les modèles locaux sont faibles en planification** ; le modèle de commandes dédié (`openbridge-intent` v4) ne transforme qu’une phrase en une compétence, la planification reste confiée aux modèles généraux. | La sécurité ne dépend jamais du modèle : compétences typées, consentement par action, relecture, refus par politique. | Garder la planification sur des modèles généraux revus ; mesurer le modèle de commandes sur chaque nouvelle classe d’appareils ([entraînement IA](AI_TRAINING.fr.md)). |
| 5 | **Les grands modèles locaux se disputent un seul GPU.** | Registre de modèles épinglé, admission VRAM pour la STT avec repli CPU, isolation des workers. | TTL d’inactivité pour le worker STT. |
| 6 | **L’isolation de la boucle locale n’arrête pas un logiciel malveillant exécuté sous le même utilisateur local.** | Hors périmètre par conception ; secrets dans le coffre de l’OS, jamais journalisés. | — |
| 7 | **Un appareil appairé compromis peut rapporter de fausses observations.** | Les observations sont en lecture seule et ne déclenchent jamais d’action par elles-mêmes. | Corroboration entre appareils pour les observations liées à la sécurité. |

## Instantané du 27 octobre 2026 (historique)

1. Diversité matérielle : les preuves proviennent d’un téléphone (Xiaomi, Android 14) et d’une TV Android (Android 11). D’autres fabricants peuvent différer ; les adaptateurs échouent en mode fermé et l’interface affiche des conseils adaptés au fabricant.
2. Le débranchement physique d’un câble pendant un retour arrière est vérifié sur un téléphone, y compris la quarantaine et la récupération exacte après rebranchement. La perte de câble pendant d’autres phases d’écriture ou sur d’autres appareils reste non prouvée. Cinq points de reprise après arrêt de processus sont enregistrés séparément dans EVIDENCE_LEDGER.md.
3. Muse Glimmer nécessite environ 18 Go ; sur un GPU de 16 Go partagé avec d’autres modèles, il peut falloir décharger d’autres modèles locaux. Le produit ne substitue jamais silencieusement un autre modèle.
4. La sécurité du relais repose sur l’appairage à l’écran et sur le Companion au premier plan ; un appareil appairé compromis pourrait rapporter de fausses observations (elles sont en lecture seule et ne déclenchent jamais d’action).
5. L’isolation de la boucle locale ne protège pas contre un logiciel malveillant exécuté sous le même utilisateur local.
6. La confirmation du début d’événement a été rapportée par les participants ; les réponses de l’organisateur aux questions des permanences étaient en attente.
