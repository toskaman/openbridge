> **Français** · [English](CONFORMANCE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Batterie de conformité des adaptateurs partenaires et matrice de traçabilité

Batterie de conformité réutilisable pour les adaptateurs partenaires, plus
la matrice de traçabilité des exigences aux tests puis aux résultats pour
les constructeurs. Noms des colonnes : Requirement (Exigence), Method
(Méthode), Acceptance criteria (Critère d’acceptation), Result (Résultat).

La batterie elle-même se trouve dans
[tests/partners/test_partner_conformance.py](../../tests/partners/test_partner_conformance.py)
(bibliothèque standard uniquement, boucle locale `127.0.0.1` uniquement,
aucun réseau externe). La spécification (le quoi, identifiants d’exigence
PC-00 à PC-07) est séparée de la procédure (le comment : aides à
l’injection de fautes et à la détection de blocages dans le même fichier,
basées sur le faux serveur existant dans
[tests/partners/httpfake.py](../../tests/partners/httpfake.py)).

Lancez la batterie depuis la racine du dépôt :

```
python -m unittest tests.partners.test_partner_conformance -v
```

## Adaptateurs couverts

Seuls les adaptateurs dont le client peut être instancié en boucle locale
avec les faux serveurs existants sont couverts. La sonde uniforme est le
point d’entrée du client `<Transport>.read()`.

| Adaptateur | Module source | Sonde (point d’entrée du client) | Erreur métier | MAX_BODY |
| --- | --- | --- | --- | --- |
| AirGradient ONE (I-9PSL-DE) | `src/adapters/airgradient_one.py` | `AirgradientOneTransport.read()` | `AirgradientOneError` | 65536 |
| ESPHome Light | `src/adapters/esphome_light.py` | `EsphomeLightTransport.read()` | `EsphomeLightError` | 65536 |
| Shelly H&T Gen3 (S3SN-0U12A) | `src/adapters/shelly_ht_g3.py` | `ShellyHtG3HttpTransport.read()` | `ShellyHtG3Error` | 65536 |

Note Shelly : au niveau de l’appareil, `ShellyHtG3.facts()` convertit
volontairement le cas « inaccessible, cache vide » en `sleeping_no_data`,
sans aucune mesure fabriquée (service en sommeil profond ; couvert par
`tests/partners/test_shelly_ht_g3.py`). Cette batterie sonde donc le
client HTTP Shelly, dont le contrat est une erreur typée
`ShellyHtG3Error` (`ShellyHtG3Sleeping` est une sous-classe, observée lors
de la sonde sur port fermé). Les noms sont conservés comme dans le code
et la documentation existants : ChinaPC et Sonoff apparaissent dans la
liste hors périmètre ci-dessous.

## Méthode (résumé de la procédure)

- Mêmes cas de faute pour chaque adaptateur, paramétrés par un
  `AdapterSpec` (fabrique de transport, type d’erreur métier, `MAX_BODY`,
  charge utile valide).
- Faux serveurs en boucle locale uniquement : `httpfake.serve()` sur un
  port `127.0.0.1` éphémère, ou un port de boucle locale fraîchement fermé
  pour le refus de connexion. Les variables d’environnement de proxy sont
  retirées pour le module de test, afin qu’aucun trafic ne puisse être
  redirigé hors de la boucle locale.
- Preuve de non-blocage : chaque `read()` tourne dans un thread démon
  joint avec un chien de garde de 10 s (délai de transport de 1,5 s) ; un
  blocage fait échouer le cas au lieu de bloquer la suite. Le processus
  de test lui-même ne plante jamais.
- Preuve de refus : le cas passe uniquement si `read()` lève une instance
  de l’erreur métier de l’adaptateur. Retourner une valeur quelconque
  (faux succès) ou lever une exception hors métier fait échouer le cas
  (RED honnête, enregistré ici ; les sources des adaptateurs ne sont
  jamais corrigées depuis cette batterie).
- PC-00 est un contrôle positif (une charge utile valide doit être
  analysée) afin qu’un adaptateur qui refuserait tout ne puisse pas
  passer à vide.
- La déconnexion en pleine lecture utilise les modes de faute de
  `httpfake` : `truncate_body` (en-têtes `Content-Length` complètes,
  moitié du corps, FIN propre) et `reset_connection` (arrêt par
  SO_LINGER 0, aucune réponse).

## Matrice de traçabilité

La colonne Résultat enregistre le dernier passage de la batterie :
`Ran 25 tests in 11.297s - OK` (24 cas de conformité plus 1 test
d’inventaire de la batterie). Par adaptateur : 8/8 PASS, 0 RED. Relancez
la commande ci-dessus après tout changement d’adaptateur et mettez ce
tableau à jour ; une ligne RED signifie que l’adaptateur a laissé passer
une exception hors métier, qu’il a bloqué, ou qu’il a signalé un faux
succès sur cette faute.

| Req ID | Adaptateur | Exigence | Méthode (test) | Critère d’acceptation | Résultat |
| --- | --- | --- | --- | --- | --- |
| PC-00 | airgradient_one | La charge utile valide est analysée (contrôle positif) | `AirgradientOneConformanceTests.test_pc00_positive_control_valid_payload` | `read()` retourne un dictionnaire contenant `pm02` | PASS |
| PC-01 | airgradient_one | Le refus de connexion (port fermé) échoue proprement | `AirgradientOneConformanceTests.test_pc01_connection_refused_closed_port` | `AirgradientOneError` levée dans le délai du chien de garde de 10 s ; aucune valeur retournée | PASS |
| PC-02 | airgradient_one | Le JSON tronqué est refusé | `AirgradientOneConformanceTests.test_pc02_truncated_json` | `AirgradientOneError` levée ; aucune valeur retournée | PASS |
| PC-03 | airgradient_one | Les types incorrects (enveloppe non objet) sont refusés | `AirgradientOneConformanceTests.test_pc03_wrong_types_envelope_not_object` | `AirgradientOneError` pour les enveloppes liste, chaîne et nombre (3 sous-tests) | PASS |
| PC-04 | airgradient_one | Les octets non UTF8 sont refusés | `AirgradientOneConformanceTests.test_pc04_non_utf8_bytes` | `AirgradientOneError` levée ; aucune valeur retournée | PASS |
| PC-05 | airgradient_one | La déconnexion en pleine lecture (en-têtes envoyées, corps tronqué) échoue proprement | `AirgradientOneConformanceTests.test_pc05_disconnect_mid_read_truncated_body` | `AirgradientOneError` levée ; le corps partiel n’est jamais livré comme un succès | PASS |
| PC-06 | airgradient_one | La réinitialisation de connexion sans réponse échoue proprement | `AirgradientOneConformanceTests.test_pc06_connection_reset_no_response` | `AirgradientOneError` levée ; aucune valeur retournée | PASS |
| PC-07 | airgradient_one | La charge utile surdimensionnée est refusée explicitement | `AirgradientOneConformanceTests.test_pc07_oversized_payload` | `AirgradientOneError` pour un corps supérieur à `MAX_BODY` (65536) | PASS |
| PC-00 | esphome_light | La charge utile valide est analysée (contrôle positif) | `EsphomeLightConformanceTests.test_pc00_positive_control_valid_payload` | `read()` retourne un dictionnaire contenant `power` | PASS |
| PC-01 | esphome_light | Le refus de connexion (port fermé) échoue proprement | `EsphomeLightConformanceTests.test_pc01_connection_refused_closed_port` | `EsphomeLightError` levée dans le délai du chien de garde de 10 s ; aucune valeur retournée | PASS |
| PC-02 | esphome_light | Le JSON tronqué est refusé | `EsphomeLightConformanceTests.test_pc02_truncated_json` | `EsphomeLightError` levée ; aucune valeur retournée | PASS |
| PC-03 | esphome_light | Les types incorrects (enveloppe non objet) sont refusés | `EsphomeLightConformanceTests.test_pc03_wrong_types_envelope_not_object` | `EsphomeLightError` pour les enveloppes liste, chaîne et nombre (3 sous-tests) | PASS |
| PC-04 | esphome_light | Les octets non UTF8 sont refusés | `EsphomeLightConformanceTests.test_pc04_non_utf8_bytes` | `EsphomeLightError` levée ; aucune valeur retournée | PASS |
| PC-05 | esphome_light | La déconnexion en pleine lecture (en-têtes envoyées, corps tronqué) échoue proprement | `EsphomeLightConformanceTests.test_pc05_disconnect_mid_read_truncated_body` | `EsphomeLightError` levée ; le corps partiel n’est jamais livré comme un succès | PASS |
| PC-06 | esphome_light | La réinitialisation de connexion sans réponse échoue proprement | `EsphomeLightConformanceTests.test_pc06_connection_reset_no_response` | `EsphomeLightError` levée ; aucune valeur retournée | PASS |
| PC-07 | esphome_light | La charge utile surdimensionnée est refusée explicitement | `EsphomeLightConformanceTests.test_pc07_oversized_payload` | `EsphomeLightError` pour un corps supérieur à `MAX_BODY` (65536) | PASS |
| PC-00 | shelly_ht_g3 | La charge utile valide est analysée (contrôle positif) | `ShellyHtG3ConformanceTests.test_pc00_positive_control_valid_payload` | `read()` retourne un dictionnaire contenant `temperature_c` | PASS |
| PC-01 | shelly_ht_g3 | Le refus de connexion (port fermé) échoue proprement | `ShellyHtG3ConformanceTests.test_pc01_connection_refused_closed_port` | `ShellyHtG3Error` levée dans le délai du chien de garde de 10 s ; aucune valeur retournée | PASS |
| PC-02 | shelly_ht_g3 | Le JSON tronqué est refusé | `ShellyHtG3ConformanceTests.test_pc02_truncated_json` | `ShellyHtG3Error` levée ; aucune valeur retournée | PASS |
| PC-03 | shelly_ht_g3 | Les types incorrects (enveloppe non objet) sont refusés | `ShellyHtG3ConformanceTests.test_pc03_wrong_types_envelope_not_object` | `ShellyHtG3Error` pour les enveloppes liste, chaîne et nombre (3 sous-tests) | PASS |
| PC-04 | shelly_ht_g3 | Les octets non UTF8 sont refusés | `ShellyHtG3ConformanceTests.test_pc04_non_utf8_bytes` | `ShellyHtG3Error` levée ; aucune valeur retournée | PASS |
| PC-05 | shelly_ht_g3 | La déconnexion en pleine lecture (en-têtes envoyées, corps tronqué) échoue proprement | `ShellyHtG3ConformanceTests.test_pc05_disconnect_mid_read_truncated_body` | `ShellyHtG3Error` levée ; le corps partiel n’est jamais livré comme un succès | PASS |
| PC-06 | shelly_ht_g3 | La réinitialisation de connexion sans réponse échoue proprement | `ShellyHtG3ConformanceTests.test_pc06_connection_reset_no_response` | `ShellyHtG3Error` levée ; aucune valeur retournée | PASS |
| PC-07 | shelly_ht_g3 | La charge utile surdimensionnée est refusée explicitement | `ShellyHtG3ConformanceTests.test_pc07_oversized_payload` | `ShellyHtG3Error` pour un corps supérieur à `MAX_BODY` (65536) | PASS |

Total de la suite : 25 tests exécutés (24 cas de conformité ci-dessus plus
`BatteryInventoryTests.test_battery_covers_at_least_two_distinct_adapters`),
résultat OK, 0 échec, 0 erreur. Aucune ligne RED n’a été observée lors de
ce passage ; il s’agit d’un constat sur ce passage uniquement, pas d’une
preuve pour d’autres révisions.

## Hors périmètre

Cette batterie ne prouve **pas** :

- Le comportement sur matériel réel : aucun appareil physique, aucune
  version de firmware, aucune liaison Wi-Fi ou RF, aucune alimentation ni
  aucun réveil après sommeil profond n’ont été exercés. Faux serveurs en
  boucle locale uniquement.
- Les transports non HTTP : Shelly BLE RPC, Heltec LoRa (série ou RF),
  ENGO et ActiveLook BLE, firmware ESP32 CrowPanel et Elecrow.
- Les voies MQTT : les appareils SONOFF Zigbee disposent d’un adaptateur +
  d’une ingestion fabric depuis le 2026-12-21 (`src/adapters/sonoff_zigbee.py`,
  `src/fabric/sonoff_zigbee_ingest.py`), vérifiés en unitaire/émulateur. Aucune exécution
  de l’adaptateur contre le Zigbee2MQTT réel du W6 n’est encore consignée. Ils sont
  couverts par la suite dédiée `tests/partners/test_sonoff_zigbee.py`
  (payloads Zigbee2MQTT fidèles à l’émulateur). Ils ne figurent pas dans cette
  batterie HTTP car leur transport est les topics d’état MQTT, pas un client
  HTTP `read()` ; la couverture MQTT de bout en bout Sawatell vit sous
  `docs/partners/sawatell/tests/`.
- Les protocoles authentifiés ou non JSON : OpenWrt Router (flux de
  connexion LuCI ; un contrôle positif demande un faux serveur
  d’authentification, reporté) et Fritzbox Router (famille SOAP et XML,
  donc des cas uniformes d’enveloppe JSON seraient vides de sens) sont
  des clients instanciables, mais ils sont exclus de cette batterie
  uniforme.
- ChinaPC : `docs/partners/chinapc/` contient uniquement des documents de
  protocole et de campagne ; il n’y a aucun client dans `src/adapters/` à
  instancier. Kalea et SSK sont de même uniquement des documents de
  retour.
- Les voies d’écriture (`set_reversible`, `command`, `undo`), l’ingestion
  et la pseudonymisation du registre, la gestion des redirections et les
  fautes de latence ou de transfert progressif : couverts par les suites
  propres à chaque adaptateur dans `tests/partners/`, pas par cette
  batterie.
- La politique de types incorrects au niveau des champs dans un objet par
  ailleurs valide : les analyseurs omettent volontairement les champs
  invalides au lieu de faire échouer des charges utiles entières (par
  exemple `parse_measures` chez AirGradient et `parse_rpc_status` chez
  Shelly) ; PC-03 vise donc le type de l’enveloppe, qui est le contrat
  uniforme. Les cas au niveau des champs vivent dans les suites propres à
  chaque adaptateur.
- La sémantique du cache de sommeil au niveau de l’appareil Shelly
  (`sleeping_no_data` avec un cache vide) : choix de conception délibéré,
  couvert hors de cette batterie (voir plus haut).

## Paire française (point ouvert)

Aucun fichier `CONFORMANCE.fr.md` n’a été créé avec cette page. Avant que
cette matrice puisse être déclarée comme paire anglais et français, une
traduction française doit être ajoutée et enregistrée dans
`docs/translations.json` ; enregistrer une paire dont le fichier français
n’existe pas ferait échouer `python -m dev.check_docs`. Jusque-là, la
page reste en anglais uniquement et le contrôle de documentation passe
parce que ses vérifications de paires sont pilotées par le manifeste.

## Vérification enregistrée

- `python -m unittest tests.partners.test_partner_conformance -v` :
  `Ran 25 tests in 11.297s - OK` (airgradient_one 8/8 PASS,
  esphome_light 8/8 PASS, shelly_ht_g3 8/8 PASS, inventaire 1/1 PASS).
- `python -m dev.check_docs` :
  `Documentation OK: 106 English/French pairs, links, images and defaults
  checked.` (nombre de paires inchangé parce que cette page n’est pas
  encore une paire enregistrée).

