> **Français** · [English](CONTRIBUTING.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Contribuer à OpenBridge

Merci d’aider OpenBridge. Lisez [AGENTS.fr.md](../AGENTS.fr.md), [docs/README.fr.md](../docs/README.fr.md) et la [politique de langue de la documentation](../docs/LANGUAGE.fr.md) avant de modifier le code ou la documentation.

## Avant de commencer

- Une seule développeuse ou un seul développeur indépendant maintient OpenBridge. Les relectures et les réponses peuvent prendre du temps.
- Ouvrez d’abord un ticket sur [GitHub](https://github.com/toskaman/openbridge/issues) avant d’entreprendre un gros changement.
- Gardez des changements ciblés et testez-les localement avant d’ouvrir une pull request.

## Ouvrir une issue

Commencez par la [page de création d’une issue](https://github.com/toskaman/openbridge/issues/new/choose). Elle mène au [formulaire de signalement de bug](https://github.com/toskaman/openbridge/blob/main/.github/ISSUE_TEMPLATE/bug_report.yml) et au [formulaire de demande de fonctionnalité](https://github.com/toskaman/openbridge/blob/main/.github/ISSUE_TEMPLATE/feature_request.yml). Les deux se trouvent dans le [dossier des modèles d’issue](https://github.com/toskaman/openbridge/tree/main/.github/ISSUE_TEMPLATE).

- **Bug :** le formulaire demande la commande ou l’action exacte, la version ou le commit, l’environnement, les étapes, le comportement attendu et le résultat obtenu. Ajoutez :
  - la sortie de `openbridge doctor --json` ;
  - le reçu de l’action qui a échoué ;
  - un court extrait de journal.

  Retirez les secrets, jetons, mots de passe, données personnelles et chemins de fichiers personnels avant d’envoyer le ticket.
- **Demande de fonctionnalité :** décrivez d’abord le problème, puis la plus petite solution utile et son domaine.
- **Pull request :** remplissez les sections Summary, Linked issue, Type of change, What changed, How I tested et Checklist du [modèle de pull request](https://github.com/toskaman/openbridge/blob/main/.github/PULL_REQUEST_TEMPLATE.md). Une pull request avec un modèle vide est fermée.

Pour les canaux d’aide et les délais de réponse, consultez [docs/SUPPORT.fr.md](../docs/SUPPORT.fr.md).

### Signaler une vulnérabilité

Ne signalez pas une vulnérabilité de sécurité dans un ticket ou une discussion publique. Suivez [SECURITY.fr.md](SECURITY.fr.md) et écrivez à `info@lepcpro.fr` avec l’objet `[SECURITY] OpenBridge`.

## Installation

OpenBridge fonctionne avec Python 3.14 (`3.14.4` en CI) et uniquement la bibliothèque standard de Python (sans dépendance d’exécution dans [pyproject.toml](../pyproject.toml)). Sous Linux et macOS, utilisez `python3` là où ces étapes indiquent `python`.

1. Clonez le dépôt et entrez dans son dossier :

   ```sh
   git clone https://github.com/toskaman/openbridge.git
   cd openbridge
   ```

2. Lancez la démo hors ligne sans matériel :

   ```sh
   python -m src.cli demo
   ```

   Pour démarrer l’interface web locale sur `http://127.0.0.1:18765`, lancez `python -m src.server`.

3. Facultatif : installez-le comme commande. `python -m pip install -e .` ajoute `openbridge` et `openbridge-server` à votre
   PATH (installation éditable : le code reste dans votre clone).

4. Les extras facultatifs se trouvent dans [pyproject.toml](../pyproject.toml) sous `[project.optional-dependencies]` (`bleak` pour l’observation
   Bluetooth LE du PC, `tinytuya` pour les appareils Tuya locaux, `pillow` via l’extra `hud` pour l’émulateur HUD ENGO / ActiveLook) :

   ```sh
   python -m pip install -e ".[hud]"
   ```

5. Les outils de test navigateur se trouvent dans [pyproject.toml](../pyproject.toml) sous `[dependency-groups].dev` (Playwright, uniquement pour les contrôles navigateur) :

   ```sh
   python -m pip install --group dev
   python -m playwright install --with-deps chromium
   ```

Un clone depuis GitHub exécute l’**édition complète**. Les téléchargements publics exécutent l’**édition démo** (modèles publics uniquement) ;
définissez `OB_EDITION=demo` pour l’essayer depuis les sources. Voir [docs/ARCHITECTURE.fr.md](../docs/ARCHITECTURE.fr.md).

## Lancer les tests

Lancez les contrôles du dépôt et les tests unitaires avant de pousser ou d’ouvrir une pull request :

```bash
python -m unittest tests.unit.test_whats_new tests.unit.test_partner_commitments
python -m unittest -v tests.unit.test_docs_bilingual
python -m dev.check_docs
python -m dev.device_registry --check
python -m dev.check_whats_new --base origin/main
```

Lancez la suite complète sans dépendances et la vérification du bytecode (mêmes commandes que `.github/workflows/verify.yml`) :

```bash
python -m unittest -v tests.unit.test_partner_commitments
python -m unittest -v tests.unit.test_cli_read_only_matrix
python -m unittest -v tests.integration.test_nightly_soak_cycle
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

Suites de tests facultatives issues de `.github/workflows/verify.yml` :

- Micro-benchmarks :
  ```bash
  python scripts/verify/bench.py
  ```
- Tests de l’émulateur HUD ENGO / ActiveLook (nécessite `pillow` via `python -m pip install -e ".[hud]"` depuis [pyproject.toml](../pyproject.toml)) :
  ```bash
  python -m unittest -v tests.unit.test_activelook tests.unit.test_engo_killer_features tests.unit.test_engo_ai_bridge tests.unit.test_engo_openbridge_neural_integration tests.unit.test_hud_studio
  ```
- Tests de fumée navigateur (nécessite `--group dev` depuis [pyproject.toml](../pyproject.toml) et les navigateurs Playwright) :
  ```bash
  python -m tests.e2e.run_smokes --list
  python -m tests.e2e.run_smokes --mode hermetic
  python -m tests.e2e.command_center_smoke
  python -m tests.e2e.route_inspector_smoke
  python -m tests.e2e.control_consent_smoke
  python -m tests.e2e.agent_portal_smoke
  python -m tests.e2e.offline_smoke
  python -m tests.e2e.guided_smoke
  python -m tests.e2e.fabric_smoke
  python -m tests.e2e.ui_v2_smoke
  python -m tests.e2e.integrate_page_smoke
  ```

## Règles que chaque pull request doit respecter

Ces règles sont définies dans [AGENTS.fr.md](../AGENTS.fr.md) et vérifiées en CI :

- **Mettez à jour « What’s new » et le changelog à chaque changement, sans qu’on le demande.** C’est la première règle : les tests, la CI, la documentation, les traductions et les fichiers de règles comptent comme des changements. Ajoutez une ligne dans [README.md](../README.md) entre `<!-- whatsnew:start` et `<!-- whatsnew:end -->` au format `` - `YYYY-MM-DD HH:MM` **Short title:** one plain sentence. `` (heure de Paris, du plus récent au plus ancien). Le bloc contient 3 éléments et pas plus : la nouvelle entrée plus les 2 plus récentes, une phrase chacune, toutes datées, sans ligne non datée ni historique ; les entrées plus anciennes et le détail restent dans `CHANGELOG.md`. `tests/unit/test_whats_new.py` et `dev.check_whats_new` échouent quand le bloc en contient plus de trois, et `python -m dev.check_whats_new --fix` ramène les deux README aux trois entrées datées les plus récentes. Ajoutez l’entrée traduite correspondante, avec la même date et la même heure, dans [README.fr.md](../README.fr.md), puis la ligne correspondante sous `## Unreleased` dans [CHANGELOG.md](../CHANGELOG.md). La tâche CI `whats-new` exécute `python -m dev.check_whats_new --base origin/main` et fait échouer les pull requests qui omettent l’un de ces trois changements. Un hook pre-commit local bloque un commit qui les omet : installez-le une fois avec `sh scripts/git-hooks/install.sh` (`git commit --no-verify` le saute pour un seul commit).
- **Ne supprimez jamais les crédits des partenaires matériel.** Lisez `docs/partners/COMMITMENTS.md` et `docs/partners/partners.json` avant de modifier `README.md`, la documentation ou le site web. Vous pouvez déplacer ou remettre en forme les crédits et liens des partenaires, jamais les supprimer. Quand un partenaire ajoute un engagement, mettez à jour `docs/partners/partners.json`, la page du partenaire et `docs/partners/COMMITMENTS.md` dans la même pull request, et étendez `tests/unit/test_partner_commitments.py` si c’est vérifiable.
- **Étiquetez les résultats simulés.** Les résultats émulés ou simulés doivent toujours être signalés comme tels et jamais comptés comme une preuve matérielle physique.
- **Ne publiez jamais de résultats non mesurés.** Ne publiez pas de chiffres sur un appareil ou un partenaire qui n’ont pas été mesurés sur du matériel réel. Laissez les éléments « prévus » marqués comme prévus.
- **Nommez les partenaires matériel dans les commits et les journaux.** Nommez explicitement les partenaires matériel concernés dans les messages de commit, les pull requests, les journaux, les étapes CI et les benchmarks (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient, ChinaPC, SSK Technology, Sawatell, Kalea Informatique, et tout partenaire présent dans `docs/partners/partners.json`).
- **Gardez les fichiers générés synchronisés.** Ne modifiez pas à la main [docs/HARDWARE_TEST_MATRIX.md](../docs/HARDWARE_TEST_MATRIX.md) ; régénérez-le avec `python -m dev.device_registry --render`. Si un changement concerne le matériel, le firmware, les polices, les gestes ou le Bluetooth des lunettes, mettez à jour `docs/partners/engo/ENGO_FEATURE_REQUESTS.md` dans la même pull request.
- **Gardez la documentation bilingue.** L’anglais est la langue par défaut et canonique. Chaque page actuelle destinée aux utilisateurs doit avoir une version française `<page>.fr.md` avec les mêmes titres et blocs de code, un bandeau français/anglais et un lien local valide. Mettez à jour [docs/translations.json](../docs/translations.json), l’[index français](../docs/README.fr.md) pour les nouvelles entrées, et lancez `python -m dev.check_docs`. Les données générées, les preuves historiques et les dossiers techniques approfondis des partenaires restent en anglais et doivent être décrits en français dans l’index. Voir [docs/LANGUAGE.fr.md](../docs/LANGUAGE.fr.md).

## Ajouter un appareil

Suivez [docs/INTEGRATE_YOUR_DEVICE.fr.md](../docs/INTEGRATE_YOUR_DEVICE.fr.md) pour ajouter une nouvelle intégration d’appareil.

Vous pouvez générer l’adaptateur, l’émulateur, le module d’ingestion fabric, les tests et la liste de contrôle partenaire avec :

```bash
python -m src.cli partner new "Acme Lamp" --category lamp
```

Avec une installation éditable (`python -m pip install -e .`), vous pouvez aussi lancer `openbridge partner new`. Passez `--from-openapi <file.json>` pour générer l’intégration à partir d’une description OpenAPI 3.

## Licence des contributions

OpenBridge est distribué sous [GNU AGPL-3.0](../LICENSE) (le kit d’intégration partenaire dans `src/partner_kit.py` est sous [Apache 2.0](../LICENSES/Apache-2.0.txt)). Une licence commerciale est disponible pour les produits fermés ; voir [docs/LICENSING.fr.md](../docs/LICENSING.fr.md).

Pour préserver la double licence (AGPL-3.0 open source et licences commerciales/OEM), les contributions fusionnées dans le cœur d’OpenBridge doivent signer le [CLA OpenBridge](../docs/CLA.fr.md) (trailer DCO `Signed-off-by` + acceptation de `docs/CLA.md`). Les intégrations du kit partenaire conservées dans le dépôt du partenaire restent sous la licence choisie par le partenaire et ne nécessitent pas la signature du CLA.
