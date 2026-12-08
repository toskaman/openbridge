# Rapport de campagne OpenBridge — 8 décembre 2026

**Trois ensembles distincts.** Le soak de 9 h n'inclut ni le parcours PICO ni les
smoke E2E, exécutés séparément.

| Ensemble | Fenêtre (UTC) | Nature | Preuve |
|---|---|---|---|
| Soak 9 h | `00:52:30` → `09:52:35` | F90 simulé + 25 cycles pytest | [campaign.json](nightly-soak-08dec/campaign.json) |
| PICO | hors soak | émulateur officiel, vérification séparée | [verdict](pico-emulator-deep-08dec.json) |
| Smoke E2E | `00:31:44` → `00:37:16` | 20 smoke locaux, hors soak | [summary](nightly-soak-08dec/browser-smokes-summary.log) |

**Verdict :** flux Companion **PASS sur l'émulateur PICO** ; soak **FAIL** avec
**24 cycles verts sur 25** et un test en échec ; F90 avec **arrêt propre**, mais
**entièrement simulé** ; **aucun matériel physique testé**.

## 1. PICO — flux vérifié sur émulateur, pas sur casque

Environnement : **PICO Emulator 6.2.1 officiel** (PICO OS 6.2.0, Android 16,
x86_64), AVD `OpenBridge_PICO`, Companion construit avec `--software-rendering`.
Le parcours `cloud_e2e.py` a validé : découverte de l'émulateur comme `phone`,
installation de l'APK, `CODE_SHOWN_ON_DEVICE` puis lecture du code par
uiautomator, appairage signé `PAIRED`, échange relay signé terminé par un refus
**409 « Bluetooth is off on this device »**, oracle ADB (`RelayService` +
`tcp:47800`), puis refus signé après révocation.

**Ce que cela prouve :** le flux OpenBridge/Companion (installation, appairage,
signature, refus, révocation) fonctionne dans l'environnement Android émulé.

**Ce que cela ne prouve pas :** un scan BLE positif, un casque PICO physique, le
rendu matériel accéléré, ou un effet sur un accessoire réel. Le test BLE se
termine par un **refus signé**, pas par une découverte ; le `PASS` porte sur le
**flux**, pas sur le matériel. Le log serveur contient douze
`poll failed: RemoteDisconnected` non investigués, sans effet sur les étapes
vérifiées.

## 2. Simulé ou local

### F90 — endurance simulée

| F90 | Valeur |
|---|---|
| Durée | 32 403,8 s |
| Charge | 120 appareils et 8 relays simulés ; 64 800 cycles ; 201 675 opérations ; 0 abandon |
| Erreurs | 1 157 `RelayError` (0,57 %) |
| Latence | p50 32,09 ms ; p95 34,02 ms |
| Ressources | RSS 28,4 → 38,6 Mo ; threads 1 ; sockets 0 ; file vide |
| Arrêt | propre, 1,96 s |

Fabric **simulé** : aucun réseau, aucune radio BLE, aucun ADB. Le JSON ne permet
pas de classer toutes les erreurs comme injectées.

### Cycles pytest du soak

| Type | Cycles | Résultat |
|---|---:|---|
| Passe complète | 3 | 2 vertes, **1 échec** |
| Cycles ciblés | 22 | 22 verts |
| **Total** | **25** | **24 verts, 1 échec** |

Passes complètes vertes : `3 299 passed, 3 skipped, 4 794 subtests`. Cycles
ciblés : `393 passed, 1 skipped, 3 365 subtests`.

**Échec unique :** cycle complet n°12, à `05:24:58Z`, sur
`tests/unit/test_http_guard.py::GuardedServerTests::test_full_server_of_finished_requests_refuses_new_ones`
(`connections_refused` attendu à 1, observé à 0) ; bilan `3 298 passed, 1 failed,
3 skipped`. Le test **repasse isolément** (`1 passed` en 0,56 s, log joint) ;
l'échec n'est pas reproduit hors charge, mais sa cause n'est pas établie. La
campagne est donc **FAIL**, pas un sans-faute.

### Smoke E2E, hors soak

Les **20 smoke E2E locaux** (agent portal, Android events, Forge, UI v2, etc.)
ont tous passé séparément. Plusieurs pilotent un navigateur ; tous utilisent des
serveurs locaux. Ils ne sont ni des tests matériels ni des cycles du soak.

## 3. Matériel physique non testé

**Aucun appareil physique n'a été testé dans cette campagne.** Le relevé ADB
**post-campagne** conservé ne montre que trois entrées `offline`
(127.0.0.1:16384, 127.0.0.1:5555, emulator-5554) et aucun appareil en ligne à
ce moment. Il documente ce relevé, pas le début de la campagne, et ne permet pas
de conclure à une absence physique absolue.

Non testés ici : casque PICO physique ; téléphone, tablette, TV ou montre
Android ; lunettes ENGO/ActiveLook ; CrowPanel, ESP32, capteurs, robot ou autre
appareil partenaire ; tout accessoire BLE réel.

Le dépôt contient des preuves **REAL_HARDWARE** antérieures (téléphone, TV,
montre, ENGO, CrowPanel, etc.). Elles sont **hors de cette campagne** et ne sont
pas revendiquées ici.

## 4. Autres preuves

- PICO : [doc](pico-emulator-deep-08dec.md), [log serveur](pico-emulator-deep-08dec-server.log), brut `C:/Users/TheBox/ob-e2e-pico/`.
- Soak : [f90.json](nightly-soak-08dec/f90.json), [heartbeat](nightly-soak-08dec/heartbeat.jsonl), [relance isolée](nightly-soak-08dec/isolated-rerun.log), logs des cycles 0 et 12, brut `C:/Users/TheBox/ob-soak-9h/`.
- ADB : [relevé post-campagne](nightly-soak-08dec/adb-devices.txt).

**Conclusion :** logique et endurance simulées, flux Companion sur émulateur ;
le cycle 12 reste un point ouvert.
