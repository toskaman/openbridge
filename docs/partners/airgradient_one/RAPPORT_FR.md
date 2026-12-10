# AirGradient ONE × OpenBridge — Rapport de campagne de tests

> **Ce document est un résumé de lecture en français.** En cas d'écart, la version anglaise
> [TEST_CAMPAIGN_2026-12-10.md](TEST_CAMPAIGN_2026-12-10.md) fait foi.
> Destinataires : équipe R&D AirGradient (Altair, ticket `#1404`) et mainteneurs OpenBridge.

| | |
| :--- | :--- |
| Date | 2026-12-10 |
| Commit testé | `9d779c937da6c27d8e4363f2b15436d096e5b354` |
| Plateforme | Windows 10 x86_64, Python 3.14.4, pytest 9.2.0, coverage.py 7.18.0 |
| Matériel réel utilisé | **aucun.** Tous les résultats réseau viennent de l'émulateur du dépôt ou d'une boucle locale. |

---

## 1. Conclusion

L'intégration AirGradient ONE est **fonctionnelle et sérieusement défendue** : lecture seule par défaut,
écritures typées sur liste blanche, redirections refusées, numéro de série pseudonymisé avant d'entrer
dans le graphe, et 148 tests qui verrouillent ce comportement aujourd'hui.

Elle **n'est pas prête à être présentée à AirGradient comme une intégration vérifiée**. Trois points s'y
opposent :

1. **La promesse d'annulation exacte n'est pas tenue dans un cas atteignable.** Si l'appareil applique un
   réglage puis que la relecture échoue, l'ancienne valeur n'est jamais mémorisée et le propriétaire ne
   peut plus revenir en arrière.
2. **La moitié MQTT de l'intégration n'existe pas à l'exécution.** Un analyseur de charge utile existe et
   est testé, mais rien dans `src/` ne l'appelle, et les motifs de découverte MQTT ne couvrent pas le
   sujet AirGradient.
3. **L'émulateur ne correspond pas au matériel de référence.** Il expose 16 mesures, dont température,
   humidité et indices de gaz ; le kit de référence a été livré sans les modules SHT40 et SGP41 et n'en
   expose que 9.

Les onze constats principaux ont été **réexécutés sur le commit courant** et les onze se reproduisent :
`logs/00-lead/reproduction_probe.txt`.

### Bilan par gravité

| Gravité | OpenBridge | AirGradient | Total |
| :--- | ---: | ---: | ---: |
| Critique | 1 | 0 | 1 |
| Haute | 6 | 1 | 7 |
| Moyenne | 9 | 1 | 10 |
| Basse / info | 5 | 1 | 6 |
| **Total** | **21** | **3** | **24** |

---

## 2. Constats majeurs

| ID | Gravité | Constat | Preuve |
| :--- | :--- | :--- | :--- |
| **OB-01** | **Critique** | **Fenêtre d'écriture irréversible.** L'écriture atterrit sur l'appareil, la relecture échoue, l'enregistrement d'annulation n'est jamais créé. Mesuré : `ledBarBrightness` 50 → 42, `undo()` répond « nothing to undo ». | `src/adapters/airgradient_one.py:359-369` |
| OB-02 | Haute | La boucle de stabilisation envoie **18 `GET /config` en 0,8 s, soit ~22 req/s** sur un ESP32-C3 monocœur. | `airgradient_one.py:73-74, 324-334` |
| OB-03 | Haute | Aucun consommateur d'exécution pour `parse_mqtt_payload` ; `PATTERNS` ne contient pas `airgradient/readings/#`. La page partenaire dit « livré » en ligne 20 et « prévu » en ligne 43. | `docs/partners/AIRGRADIENT.md:20,43` |
| OB-04 | Haute | `netguard.local_host` accepte `0.0.0.0`, `255.255.255.255` et `169.254.169.254` comme hôtes locaux. Le garde-fou SSRF ne borne pas à la boucle locale. | `src/fabric/netguard.py:31-40` |
| OB-05 | Haute | `OverflowError` s'échappe de `parse_mqtt_payload` sur un grand entier JSON. | `airgradient_one.py:116` |
| OB-06 | Haute | `RecursionError` s'échappe sur du JSON imbriqué (40 007 octets, sous la limite de 65 536). | `airgradient_one.py:205` |
| OB-07 | Haute | Un premier chargement en échec laisse la bannière bloquée sur « Waiting for the first reading » : `update()` lit `snap.config.poll_s` hors du garde `!snap`. | `src/ui/airquality.js:126,373` |
| OB-15 | Moyenne | Un transport est reconstruit à chaque cycle et chaque construction prépare le magasin de certificats Windows pour du HTTP en clair : **123 ms p50 par cycle contre 0,8 ms en réutilisant le transport (×150)**. | `src/airquality.py:302-304` |
| **AG-01** | **Haute** | **Le critère d'acceptation du test de longue durée est faux.** Il exige que `boot` reste constant ; AirGradient documente `boot` comme « Counts every measurement cycle ». Aucun appareil sain ne peut le satisfaire. | `docs/evidence/airgradient-one-10dec.md` vs doc constructeur |

Les constats moyens restants (identité, contrat d'API, tampon MQTT, champs jetés, accessibilité, Home
Assistant) sont détaillés dans la version anglaise.

---

## 3. Vérification par rapport à la documentation AirGradient

Documentation récupérée le 2026-12-10 depuis `github.com/airgradienthq/arduino/blob/master/docs/local-server.md`
et la base de connaissances AirGradient.

| Fait constructeur | Conséquence pour OpenBridge |
| :--- | :--- |
| `/measures/current` documente 27 propriétés | `READ` en expose 16 ; 12 champs documentés sont jetés. |
| `boot` « Counts every measurement cycle » | Le critère de soak enregistré est invalide (AG-01). |
| `bootCount` « Required for Home Assistant compatibility » | Le champ utilisé par Home Assistant n'est pas exposé. |
| `configurationControl` ∈ `both`, `local`, `cloud` | Seul `cloud` est refusé ; une valeur inconnue autorise silencieusement les écritures. |
| Sujet `airgradient/readings/<serialno>`, publication toutes les 60 s, même générateur JSON que `/measures/current` | L'hypothèse de sujet est correcte ; l'analyseur ne peut pas diverger du parseur REST côté appareil. |
| Aucun horodatage ni unité dans la charge utile MQTT | Une mesure venue de MQTT ne peut pas être datée sans estampille locale. |
| Le kit de référence est livré sans SHT40 ni SGP41 | `atmp`, `rhum`, `tvocIndex`, `noxIndex`, `pm02Compensated` sont absents sur l'unité de référence, alors que l'émulateur les émet toujours. |

---

## 4. Couverture

Couverture de branches, `coverage run --branch` : jeu de tests AirGradient initial, puis avec les tests de
cette campagne.

| Module | Avant | Après |
| :--- | ---: | ---: |
| `src/adapters/airgradient_one.py` | 84 % | 99 % |
| `src/adapters/airgradient_one_emulator.py` | 86 % | 98 % |
| `src/fabric/airgradient_one_ingest.py` | 85 % | 100 % |
| `src/airquality.py` | 82 % | 99 % |
| `src/airquality_qa.py` | 97 % | 100 % |
| `src/fabric/mdns.py` | 72 % | 100 % |
| `src/fabric/discovery.py` | 20 % | 38 % |
| `src/adapters/home_assistant.py` | 82 % | 100 % |
| `src/ui/airquality.js` | 0 % | 96 % des lignes |

Deux faits comptent plus que les pourcentages :

- Sur les 578 écarts identifiés, **292 sont couverts par le reste de la suite**. Mais pour l'adaptateur,
  l'émulateur et l'ingestion, ce chiffre est **zéro** : aucun autre fichier de test du dépôt n'atteint un
  seul garde de l'adaptateur.
- **La surface HTTP `/api/airquality/*` n'est testée de bout en bout nulle part.** `src/server.py:267-328`
  est absent de la couverture de la suite complète.

---

## 5. Ce qui n'a pas été fait

- **Aucun matériel réel.** Chaque échange réseau est l'émulateur du dépôt ou une boucle locale.
- **Aucun banc physique.** `BENCH_PROTOCOL.md` est un protocole à exécuter, pas un résultat.
- **Aucun Home Assistant réel, aucun broker MQTT réel.** Les interactions passent par des doublures.
- **La suite complète du dépôt a 3 échecs préexistants** à ce commit (`unit.test_consent_inventory`,
  `verify.test_emu_harness_timeout`, plus un), tous hors AirGradient. Cette campagne n'a ajouté que de la
  documentation et des fichiers de test, aucun code de production.

---

## 6. Actions recommandées

| # | Action | Effort |
| :--- | :--- | :--- |
| 1 | Fermer OB-01 (enregistrer `before` avant l'écriture) | 0,5 j |
| 2 | Corriger AG-01 dans le fichier de preuves et le protocole de banc | 0,5 j |
| 3 | Aligner l'émulateur sur le kit de référence (profil sans SHT40/SGP41) | 1 j |
| 4 | Trancher la position MQTT : câbler, ou corriger les deux lignes de doc | 0,5 j (doc) ou 3 j (câblage) |
| 5 | Durcir `netguard` (rejeter `0.0.0.0`, broadcast, link-local) | 0,5 j |
| 6 | Borner la boucle de stabilisation et réutiliser le transport | 1 j |
| 7 | Faire du contrat « seul `AirgradientOneError` s'échappe » une garantie structurelle | 1 j |
| 8 | Ajouter un seuil de couverture en CI sur les modules AirGradient | 0,5 j |
| 9 | Exécuter `BENCH_PROTOCOL.md` sur du matériel réel | 2 j de banc |

---

## 7. Reproduire

```bash
# 1. Les onze constats principaux, une commande
python docs/partners/airgradient_one/tests/run_probe.py

# 2. Le jeu de tests AirGradient d'origine
python -m pytest tests/partners/test_airgradient_one.py tests/unit/test_airquality.py \
    tests/unit/test_airquality_qa.py tests/fabric/test_home_assistant.py \
    tests/fabric/test_mdns.py tests/unit/test_discovery.py tests/runtime/test_primitives.py -q

# 3. Les nouveaux tests, par domaine
for area in adapter coverage e2e homeassistant improvements mqtt; do
  python -m pytest "docs/partners/airgradient_one/tests/$area" -q
done

# 4. Le front (aucune dépendance, Node >= 22)
node --test docs/partners/airgradient_one/tests/frontend/
```

Résultats de la dernière exécution complète : **397 tests réussis, 8 `xfail` volontaires, 0 échec**.
La sortie brute de chaque commande est archivée sous `logs/`, un répertoire par domaine.
