> **Français** · [English](AGENTS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Instructions pour les assistants de programmation travaillant sur OpenBridge

## Journal « What’s new » : le mettre à jour à CHAQUE modification, avant de terminer (non négociable)

Le README contient une section « What’s new » juste au-dessus de « See it in action » (entre `<!-- whatsnew:start` et `<!-- whatsnew:end -->`).
Chaque modification ajoute une ligne ici, dans la même modification et sans qu’on le demande : fonctionnalité, mise à jour de partenaire,
correctif que les gens remarquent, test, CI, documentation, traduction ou fichier de règles. Aucune modification n’est trop petite pour avoir une entrée.

1. Format : ``- `YYYY-MM-DD HH:MM` **Titre court :** une phrase simple.`` Heure de Paris, les plus récentes en premier.
2. Le bloc du README contient 3 éléments et pas plus : la nouvelle entrée plus les 2 plus récentes, une phrase chacune, toutes datées.
   N’ajoutez pas de ligne non datée ni d’historique ici ; les entrées plus anciennes et le détail restent dans `CHANGELOG.md`.
   Quand le bloc contient plus d’éléments, lancez `python -m dev.check_whats_new --fix` : il ramène les deux README
   aux 3 entrées datées les plus récentes.
3. Ajoutez la même entrée, traduite, dans `README.fr.md` (même date et même heure).
4. Ajoutez aussi la ligne correspondante dans `CHANGELOG.md`, sous `## Unreleased`.
5. Mettez à jour les pages et documents des partenaires matériel concernés (`docs/partners/*.md`, `docs/partners/<partner>/README.md`, `docs/GLASSES.md`, `docs/ANDROID_COMPANION.md`), `docs/api/openapi.json` (si l’API change), et lancez `tests.unit.test_whats_new` + `tests.unit.test_partner_commitments` + `python -m dev.device_registry --check` avant de pousser ou de fusionner sur GitHub.
6. `tests/unit/test_whats_new.py` vérifie le format, l’ordre et la correspondance entre les deux langues.
7. La CI l’impose : la tâche `whats-new` (`python -m dev.check_whats_new --base origin/main`) fait échouer toute pull request
   qui n’ajoute pas une entrée datée dans les deux README et une ligne dans le CHANGELOG. Les bumps de
   manifestes/épingles de Dependabot (`dependabot[bot]`) sont exemptés — la tâche les saute, comme le contrôle
   CLA le fait déjà — parce qu’ils ne portent aucun changement visible à journaliser ; les tâches de test
   complètes tournent toujours sur eux, et la règle ci-dessus s’applique à tout changement humain.
8. Un commit direct sur `main` suit la même règle qu’une pull request. Ne poussez pas et ne fusionnez pas une modification sans son entrée.
9. Lancez `python -m dev.check_whats_new --base origin/main` avant de pousser.
10. Un hook pre-commit local fait le même contrôle sur les modifications indexées (`python -m dev.check_whats_new --staged`).
    Installez-le une fois avec `sh scripts/git-hooks/install.sh`. `git commit --no-verify` le saute pour un seul commit.

## Partenaires matériel : toujours conserver leurs crédits (non négociable)

OpenBridge a promis des choses à ses partenaires matériel (ENGO, Elecrow, ChinaPC, SSK Technology, Sawatell, Kalea Informatique, et tout partenaire ajouté plus tard).
Avant de modifier le README, la documentation, le site web ou tout ce qui en est généré :

1. Lisez [docs/partners/COMMITMENTS.md](docs/partners/COMMITMENTS.fr.md) et [docs/partners/partners.json](docs/partners/partners.json).
2. Conservez chaque crédit et lien partenaire qui y figure. Vous pouvez les restyler ou les déplacer, jamais les supprimer.
3. Quand un partenaire demande quelque chose de nouveau, enregistrez-le dans `partners.json`, sur la page du partenaire et dans
   `COMMITMENTS.md` dans la même modification, et étendez `tests/unit/test_partner_commitments.py` si cela peut être vérifié.
4. Ne publiez jamais de résultats partenaires qui n’ont pas été mesurés sur l’appareil réel. « Prévu » reste « prévu ».
5. Lancez `python -m unittest tests.unit.test_partner_commitments` avant de terminer.
6. Nommez toujours explicitement les partenaires matériel dans les logs, les étapes et sorties de CI, les benchmarks, les messages de commit et les PR
   (ENGO, ActiveLook by Microoled, Heltec Automation, Elecrow, AirGradient, ChinaPC, SSK Technology, Sawatell, Kalea Informatique, et tout partenaire dans
   `docs/partners/partners.json`) afin que les noms des partenaires apparaissent toujours visiblement dans les logs OpenBridge et la CI GitHub.

3. Ajoutez la même entrée, traduite, dans `README.fr.md` (même date et même heure).
4. Ajoutez aussi la ligne correspondante dans `CHANGELOG.md`, sous `## Unreleased`.
5. Mettez à jour les pages et documents des partenaires matériel concernés (`docs/partners/*.md`, `docs/partners/<partner>/README.md`, `docs/GLASSES.md`, `docs/ANDROID_COMPANION.md`), `docs/api/openapi.json` (si l’API change), et lancez `tests.unit.test_whats_new` + `tests.unit.test_partner_commitments` + `python -m dev.device_registry --check` avant de pousser ou de fusionner sur GitHub.
6. `tests/unit/test_whats_new.py` vérifie le format, l’ordre et la correspondance entre les deux langues.
7. La CI l’impose : la tâche `whats-new` (`python -m dev.check_whats_new --base origin/main`) fait échouer toute pull request
   qui n’ajoute pas une entrée datée dans les deux README et une ligne dans le CHANGELOG. Les bumps de
   manifestes/épingles de Dependabot (`dependabot[bot]`) sont exemptés — la tâche les saute, comme le contrôle
   CLA le fait déjà — parce qu’ils ne portent aucun changement visible à journaliser ; les tâches de test
   complètes tournent toujours sur eux, et la règle ci-dessus s’applique à tout changement humain. Lancez-la localement avant de pousser.

## Lunettes : ce qui manque au matériel va à ENGO (toujours)

Quand une fonctionnalité des lunettes est bloquée ou rendue peu pratique par les lunettes elles-mêmes (firmware, polices, gestes, Bluetooth,
documentation manquante), ajoutez-la à `docs/partners/engo/ENGO_FEATURE_REQUESTS.md` dans la même PR : ce qui a été mesuré, pourquoi cela
compte pour les porteurs, la plus petite modification qui la débloquerait, et une priorité. Mettez à jour la ligne « Last update ». Quand une
version de firmware ou de SDK livre un élément, déplacez-le dans « Done » avec la version. La même règle s’applique aux autres partenaires
matériel : gardez un fichier de ce type par partenaire dans son dossier.

## Langue de la documentation : anglais par défaut, parcours français (non négociable)

L’anglais est la langue par défaut et canonique de la documentation. Chaque page actuelle destinée aux utilisateurs
doit avoir une version française nommée `<page>.fr.md`, avec un bandeau français/anglais, les mêmes niveaux de
titres et le même nombre de blocs de code. Les pages françaises sont des traductions ; la page anglaise fait foi
en cas d’écart. Les données générées, les preuves historiques et les dossiers techniques approfondis des
partenaires restent en anglais et doivent être décrits dans l’[index français](docs/README.fr.md). Lisez
[docs/LANGUAGE.fr.md](docs/LANGUAGE.fr.md), mettez à jour [docs/translations.json](docs/translations.json) et
lancez `python -m dev.check_docs` dans le même changement.

## Autres règles de la maison

- Les résultats émulés ou simulés sont toujours étiquetés comme tels et ne comptent jamais comme preuve physique.
- `docs/HARDWARE_TEST_MATRIX.md` est généré : lancez `python -m dev.device_registry --render`, ne le modifiez pas à la main.
- Les faits du tableau d’installation vivent dans `docs/INSTALL_FACTS.json`. Après un changement, lancez `python scripts/site/install_facts.py --write`, puis `--check` ; la CI vérifie les deux blocs README.
- Les illustrations du README (sauf les animations faites à la main `hero.svg` et `interop-demo.svg`) sont générées par
  `python scripts/site/build_readme_art.py`.
- Écrivez simplement. Peu d’émojis, pas de remplissage marketing, aucune affirmation sans preuve.

<!-- TOKEN_SHIELD_START -->
## Protocole Token Shield et FastNav (statique)

### 1. Ciblage de fichiers (MCP d’abord)
- Passez toujours le **répertoire racine du dépôt** comme `root` (jamais un chemin de fichier) ; limitez les grands dépôts avec `glob` sur `repo_map`, `locate` et `symbol_refs`.
- **Routage conditionnel** :
  - Tâche large ou dépôt inconnu : appelez `repo_map(root, focus_files?, glob?, max_tokens=1024)` et `git_focus(root)` en parallèle.
  - Fichier ou symbole connu : passez directement à `locate(root, query, mode="auto"|"symbol"|"trigram"|"files"|"regex", glob?, offset?)` ou à `read_slice(root?, targets)`.
- Regroupez les lectures dans un seul appel `read_slice(root?, targets)` (prend en charge `symbol` y compris `Parent::method`, les plages de lignes ou le plan `skeleton: true` sur les gros fichiers ; lit automatiquement au plus 120 lignes).
- Repli seulement si MCP n’est pas disponible : `rg` / `fd` / `ast-grep` (`sg`). Ne déversez jamais de fichiers de plus de 150 lignes sans cible.

### 2. Token Shield et précision
- Avant tout renommage ou refactorisation, lancez `symbol_refs(root, symbol, glob?)` (AST et trigramme attrapent les commentaires, les chaînes et XAML).
- Isolez l’exploration bruyante sur plusieurs fichiers, la recherche ou le tri des logs de test dans des sous-agents ; ne retournez que des résumés compacts.
- Appliquez des modifications chirurgicales ; pour les refactorisations répétitives sur plusieurs portions et plusieurs fichiers, lancez un script Python/AST déterministe.
- Enveloppez les gros contrôles CLI verbeux (`git status/log`, `gh`, `cargo/dotnet build/test`, `pytest`, `ruff`, `mypy`) avec `rtk` en mode fail-open ; sautez `rtk` quand la sortie brute ou structurée est requise (`--nocapture`, `--json`, `--format`, diff/show ciblé).
- Invariant fail-open : ne masquez, ne résumez et ne tronquez jamais `stderr`, les erreurs du compilateur, les traces de pile, ni les sorties avec un code de sortie différent de 0.
- Style de prose : concis, sans remplissage, faits directs ; gardez le code, les identifiants, les chemins et les textes d’erreur tels quels.

### 3. Auto-optimisation du projet
- Si un espace de travail contient du code source et ne contient pas `TOKEN_SHIELD_START` dans les règles du projet, appelez `ensure_project_optimized(root, apply=true)` une seule fois.
<!-- TOKEN_SHIELD_END -->
