> **Français** · [English](INTEGRATE_YOUR_DEVICE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Intégrer votre appareil

Comment un appareil rejoint OpenBridge, de la première commande à la preuve enregistrée sur du matériel réel. Ce guide est écrit pour les ingénieurs d’un partenaire matériel ; aucune connaissance préalable du code n’est nécessaire.

> **Licence.** Ce guide, le kit (`src/partner_kit.py`) et tous les fichiers qu’il génère sont sous **Apache 2.0**
> ([texte](../LICENSES/Apache-2.0.txt)) : vous pouvez les modifier, les conserver et les distribuer, et le code que vous ajoutez vous appartient. Le cœur
> OpenBridge qu’ils importent est sous GNU AGPL-3.0 ([texte](../LICENSE)) ; le distribuer sans l’AGPL nécessite une [licence commerciale](partners/PARTNER_LICENSE.fr.md).
> [Vue d’ensemble des licences](LICENSING.fr.md)

> **Déjà dans Home Assistant ?** Si votre appareil dispose d’une intégration Home Assistant (y compris Matter, Zigbee ou Thread),
> il est déjà accessible via le [pont Home Assistant](HOME_ASSISTANT.fr.md). Une intégration native, décrite ci-dessous, ajoute
> ce qu’un pont générique ne peut pas offrir : l’ensemble de vos fonctionnalités, un émulateur, des tests dédiés et des benchmarks.

## Les règles que suit chaque intégration

Ce sont elles qui rendent OpenBridge sûr entre une IA et du matériel réel. Le code généré les applique déjà.

1. **Typé et sur liste autorisée.** Aucune commande libre n’atteint votre appareil : uniquement des réglages et des commandes nommés, chacun
   avec les valeurs autorisées.
2. **Consentement du propriétaire.** Chaque changement nécessite l’approbation du propriétaire, une fois, pour cette action.
3. **Relire, puis rendre compte.** Après un changement, l’appareil est relu. « Terminé » n’est annoncé que lorsque la relecture confirme le résultat ;
   sinon, le résultat est *échoué* ou *non vérifié*, jamais un faux succès.
4. **Annulation exacte lorsqu’elle existe.** Les réglages réversibles enregistrent la valeur précédente et peuvent la restaurer exactement.
   Les commandes ponctuelles (démarrer, identifier…) sont marquées comme irréversibles.
5. **La politique prime sur le consentement.** Certaines actions sont refusées quoi que dise le propriétaire (par exemple : modifications de firmware, déverrouillage
   d’une porte). Vous les définissez avec nous.
6. **Privé par défaut.** Les numéros de série et les adresses bruts n’atteignent jamais le graphe partagé : ce sont des pseudonymes
   salés.
7. **Statut honnête.** Les résultats émulés, simulés et obtenus sur du matériel réel sont étiquetés séparément. Seules les exécutions sur du matériel réel comptent comme
   preuve.

## 1. Générer le squelette

```sh
python -m src.cli partner new "Acme Lamp" --category lamp
python -m unittest tests.partners.test_acme_lamp -v      # 6 tests, passing against the emulator
```

Cette commande écrit cinq fichiers et n’écrase jamais rien (ajoutez `--dry-run` pour les lister seulement) :

| Fichier | Ce que c’est |
|---|---|
| `src/adapters/acme_lamp.py` | L’adaptateur typé : `READ`, `WRITABLE`, `COMMANDS`, `POLICY`, et le transport à compléter |
| `src/adapters/acme_lamp_emulator.py` | Un émulateur qui parle le même transport, pour que tout fonctionne avant l’arrivée du matériel |
| `src/fabric/acme_lamp_ingest.py` | Insère l’appareil dans le graphe OpenBridge, pseudonymisé, avec un statut honnête |
| `tests/partners/test_acme_lamp.py` | Des tests qui passent sur l’émulateur et doivent continuer à passer sur l’appareil réel |
| `docs/partners/acme_lamp/README.md` | Votre liste de contrôle d’intégration et votre statut de validation |

### À partir d’une description d’API

Si votre appareil dispose d’une API HTTP décrite en OpenAPI 3 (JSON), partez plutôt de cette description : les réglages, les commandes,
les refus, l’état de l’émulateur et les tests sont générés à partir de la description.

```sh
python -m src.cli partner new "Acme Glow" --category lamp --from-openapi acme-glow-openapi.json
python -m unittest tests.partners.test_acme_glow -v      # 7 tests: every setting, command and refusal
```

Aucune installation n’est nécessaire : la [page Integrate](https://toskaman.github.io/openbridge/integrate.html) fait la même chose dans votre
navigateur et vous remet un zip ; la description ne quitte jamais la page. Les deux appliquent les mêmes règles publiées
(`src/partner_kit_api.py`), et un test vérifie qu’ils écrivent des fichiers identiques :

| Dans la description | Devient |
|---|---|
| Un GET renvoyant un objet JSON (d’abord un chemin « state » ou « status ») | `READ` : les faits montrés au propriétaire |
| Un champ borné (énumération, booléen, ou minimum et maximum) dans un corps PUT/PATCH/POST que `READ` rapporte aussi | `WRITABLE` : un réglage, relu, avec annulation exacte |
| Un POST sans corps, ou un champ borné que `READ` ne rapporte pas | `COMMANDS` : ponctuel, consentement par commande |
| Un nom ou un chemin lié au firmware, à l’OTA, à une mise à jour, à une réinitialisation, à un redémarrage, à un déverrouillage, à un mot de passe, au Wi-Fi, à une suppression… | `POLICY` : toujours refusé |
| Un champ qui ressemble à un secret (mot de passe, jeton, clé) | même pas lu |
| Tout le reste (chaînes non bornées, paramètres de chemin, objets imbriqués) | listé dans le README avec la raison |

L’exemple utilisé par la page et les tests est
[partners/examples/openapi.acme-glow.json](partners/examples/openapi.acme-glow.json). Relisez le résultat comme n’importe
quel code généré : resserrez les plages sur ce que l’appareil accepte réellement et ajoutez des refus ; poursuivez ensuite à l’étape 3.

## 2. Décrire l’appareil

Dans l’adaptateur, remplissez les quatre tables :

```python
READ = {'power': '', 'level': '%', 'firmware': ''}                 # what the device reports
WRITABLE = {'power': ('on', 'off'), 'level': tuple(range(0, 101))}  # reversible settings
COMMANDS = {'identify': None}                                      # momentary, irreversible
POLICY = {('firmware', '*'): 'Firmware is never changed by OpenBridge.'}
```

Limitez `WRITABLE` aux réglages que vous pouvez relire exactement. Tout ce que vous ne pouvez pas relire appartient à `COMMANDS`.

## 3. Connecter le transport réel

`AcmeLampTransport` possède trois méthodes : `read()`, `write(name, value)` et `command(name, value)`. Implémentez-les avec
votre protocole (HTTP, BLE, série, votre SDK). Gardez les appels bornés : délais d’attente, limites de taille des réponses, pas de redirections. Pour
 des exemples, voir le [pont Home Assistant](../src/adapters/home_assistant.py) (HTTP) et
l’[adaptateur Tuya](../src/adapters/tuya_local.py) (protocole local).

## 4. Rendre l’émulateur fidèle

Reproduisez dans l’émulateur les plages, les délais et les particularités de l’appareil réel à mesure que vous les découvrez. L’émulateur est ce que votre QA,
vos démonstrations commerciales et notre CI utilisent ; le [ENGO HUD Studio](partners/engo/19_HUD_STUDIO_EMULATOR.md) montre jusqu’où il peut aller.

## 5. Tester

Les tests générés couvrent la relecture, l’annulation exacte, les refus avant tout envoi, un appareil qui ignore une écriture et
la pseudonymisation. Ajoutez des tests pour chaque particularité que vous trouvez. Exécutez ensuite les mêmes tests avec le transport réel.

## 6. L’exposer dans l’application

Pour rendre l’appareil pilotable depuis l’application et l’IA, ajoutez des primitives dans
[`src/runtime/primitives.py`](../src/runtime/primitives.py) (un schéma, le consentement, un texte de vérification et l’inverse), des exécuteurs
qui appellent votre adaptateur, et l’appel d’ingestion dans [`src/fabric/discovery.py`](../src/fabric/discovery.py). Le pont Home
Assistant (`ha_set`, `ha_command`, `ha_undo`) est un exemple complet et récent à copier.

## 7. Enregistrer la preuve

Lorsqu’une exécution passe sur l’appareil réel, enregistrez-la dans [`docs/DEVICE_EVIDENCE.json`](DEVICE_EVIDENCE.json) : les opérations,
le contrôle indépendant, les limitations et les fichiers de preuve. Elle apparaît alors dans la
[matrice de tests matériels](HARDWARE_TEST_MATRIX.md) et sur la
[page publique Compatibility](https://toskaman.github.io/openbridge/compatibility.html).

## Ce que vous obtenez, et ce que nous demandons

Voir le [programme partenaire](partners/README.fr.md). Questions : **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Integration)**.
