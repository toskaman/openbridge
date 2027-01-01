> **Français** · [English](AI_TRAINING.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Le modèle de commandes propre à OpenBridge

OpenBridge comprend les demandes grâce à un petit modèle local entraîné pour cela : **Llama 3.2 3B + un adaptateur LoRA**,
exécuté sur le GPU du propriétaire. Il n’agit jamais seul : chaque réponse passe par le routeur
(`src/runtime/nl_router.py`), une compétence enregistrée, la primitive typée, le consentement et une relecture de l’état.

## Le modèle officiel, partout où une demande est comprise

Depuis le 23 novembre 2026, `openbridge-intent` (v6 depuis le 1er janvier 2027) est déclaré dans [config/runtime_models.json](../config/runtime_models.json)
comme le **modèle de commandes officiel** (empreinte épinglée comme les autres modèles intégrés, `src/ai/own_model.py`). Il est essayé
en premier par chaque chemin qui transforme des mots en compétence :

| Chemin | Avant | Maintenant |
|---|---|---|
| `openbridge ask`, le champ de commande de l’application, `/api/v2/command` | Llama 3.2 3B (général) | **openbridge-intent**, puis Llama 3.2 3B s’il est absent |
| Voix et texte des Companions (téléphone, TV, montre) | Llama 3.2 3B | **openbridge-intent**, puis Llama 3.2 3B |
| `openbridge ha say` | openbridge-intent | openbridge-intent |
| Planification, conseils, interface générée (`propose`, `plan-text`, `compose-text`) | Llama 3.2 3B / Glimmer | inchangé : le modèle de commandes ne fait que mapper les demandes vers des compétences |

Chaque réponse indique quel modèle l’a comprise (`understood_by` dans `ask`, `provenance.model_id` dans l’intention). Quand le
modèle de commandes n’est pas installé, ou répond quelque chose d’inutilisable, le modèle général prend le relais une fois ; rien n’est deviné.
`openbridge models list` affiche s’il est installé et s’il correspond à l’empreinte épinglée.

## v6 (1er janvier 2027) : demande courte, réponse d’une ligne, les vrais appareils de la maison

v6 est le modèle officiel (`openbridge-intent:v6`). v4 garde son étiquette `openbridge-intent:latest` et répond encore sur un PC
où v6 n’est pas installé.

**Ce qui était lent.** Écrire la réponse prenait environ 95 % du temps : un objet JSON d’environ 62 jetons. La demande portait tout le
catalogue de compétences, 3 100 jetons, et avec 24 à 32 appareils elle ne tenait plus dans la fenêtre de 4 096 jetons.

**Ce qui était mal compris.** Les versions v3 à v5 ont été entraînées sans la liste des appareils de la maison, alors que la production
l’envoyait toujours. Le modèle n’avait jamais appris à recopier le nom d’un appareil.

| | v4 | v6 |
|---|---|---|
| Demande | catalogue de 47 compétences, appareils, phrase (environ 3 100 jetons) | appareils, derniers échanges, phrase (en général 60 à 400 jetons) |
| Réponse | JSON, environ 62 jetons | une ligne par action, 7 à 16 jetons : `home.set_brightness\|Lampe salon\|value=30` |
| Noms d’appareils | anglais générique (`living room lamp`) | le nom exact dans la liste de la maison |
| Plusieurs actions, suites, corrections | non entraîné | entraîné (« éteins la lampe et la télé », « et celle de la chambre », « non, la cuisine ») |
| Compétence ajoutée après l’entraînement | dans le catalogue | une ligne de description dans la demande |
| Compétences dans les données d’entraînement | 25 | 47 sur 47 |

`src/ai/command_codec.py` écrit la demande et relit la réponse dans la forme que le routeur vérifie déjà. Une ligne hors format est
refusée, jamais devinée, et le Llama 3.2 3B général prend le relais une fois.

### v4 et v6 sur les mêmes demandes

Mesuré sur la RTX 4060 Ti à travers le contrôle du routeur, un seul modèle à la fois sur la carte graphique. Les trois premiers jeux
étaient scellés : personne ne les a regardés pendant le réglage de v6. « Mauvaises actions » compte une action qui n’est pas la bonne ;
« a agi au lieu de refuser ou demander » en est la part où rien n’aurait dû s’exécuter.

| Jeu de test (demandes) | v4 juste | v6 juste | Mauvaises actions v4 → v6 | A agi au lieu de refuser ou demander |
|---|---|---|---|---|
| Demandes indépendantes, sans liste d’appareils (258) | 63,6 % | **88,4 %** | 73 → 26 | 16 → 3 |
| Demandes indépendantes dans une maison aux appareils nommés (94) | 38,3 % | **90,4 %** | 46 → 4 | 10 → 1 |
| Vraies demandes tapées ou dites à OpenBridge, seulement les claires (248) | 59,3 % | **80,6 %** | 90 → 40 | 46 → 9 |
| Ancien jeu maison (v3) (44) | 86,4 % | **90,9 %** | 5 → 3 | 0 → 0 |
| Ancien jeu tâches ménagères (v4) (17) | 88,2 % | **94,1 %** | 2 → 1 | 0 → 0 |
| Ancien jeu v5 (48) | 52,1 % | **83,3 %** | 15 → 8 | 3 → 1 |

Temps médian par demande : **1,04 s → 0,14 s** sans liste d’appareils, **1,03 s → 0,17 s** avec une liste.

Les trois anciens jeux ont été regardés pendant le réglage de v6 (leurs phrases restent hors des données d’entraînement) : ils montrent
seulement que rien n’a été perdu. Ils notent aussi les noms anglais génériques dont v6 n’a plus besoin. Les vraies demandes viennent des
journaux du propriétaire : elles restent sur son PC et ne sont pas publiées.

### Comment v6 a été entraîné

`make_dataset_v6.py` tire une petite maison (noms français ou anglais, pièces, marques, alias), place l’une des 5 400 phrases écrites pour
cela par un assistant IA (`bank_v6/`) sur l’un de ses appareils et demande le nom exact. Des mots qui conviennent à deux appareils doivent donner une question, un
appareil absent ne doit rien donner. Des fautes de frappe et de vraies erreurs d’écoute de Whisper sont mélangées. Toute phrase proche d’une
demande de test (Jaccard des mots ≥ 0,7) est retirée.

Deux passes : 20 014 lignes pendant 2 époques (2 514 pas, 75 min, 9,9 Go de VRAM), puis 20 148 nouvelles lignes pendant 1 époque (1266 pas,
38 min) visant les erreurs vues sur la moitié de mise au point : demandes de redémarrage et de réinitialisation, serrures nommées par leur
marque, « toutes les lumières du salon », ordres retirés et mots répétés.

```
python dev/ai_training/make_dataset_v6.py --bank dev/ai_training/bank_v6 --noise dev/ai_training/bank_v6/noise.json \
    --v5 E:/OpenBridgeAI/data_v5 --exclude dev/ai_training/eval_v6/*.jsonl --out E:/OpenBridgeAI/data_v6
python dev/ai_training/train_command.py --base <llama-3.2-3b-instruct> --data E:/OpenBridgeAI/data_v6 --out E:/OpenBridgeAI/v6/run1
python dev/ai_training/export_gguf.py --base <llama-3.2-3b-instruct> --adapter E:/OpenBridgeAI/v6/run1/adapter \
    --out E:/OpenBridgeAI/v6/export --llama-cpp <llama.cpp> --outtype q8_0
ollama create openbridge-intent:v6 -f Modelfile     # num_ctx 2048, SYSTEM "OpenBridge command", Llama 3 template
python dev/ai_training/eval_command.py --model openbridge-intent:v6 --format compact --data dev/ai_training/eval_v6 \
    --split independent.sealed independent_devices.sealed --out result.json
```

### Limites de v6

- Les jeux indépendants ont été écrits par un assistant IA qui n’avait pas vu les données d’entraînement, les vraies demandes viennent d’une seule maison. Une autre maison peut donner d’autres scores.
- Ces scores partent du texte. Une phrase mal entendue reste difficile : v6 n’a pas été mesuré avec un vrai micro.
- Deux actions dans une phrase sont comprises, mais l’accord, les reçus et l’annulation en traitent une à la fois : OpenBridge demande
  laquelle passe en premier.
- v6 peut encore inventer une compétence qui n’existe pas (`tv_pause` pour « mets la télé en pause ») : OpenBridge la refuse et rien ne s’exécute.
- La vitesse demande une carte graphique. Un mini PC sans carte s’appuie sur les règles déterministes : sur le W6 de
  ChinaPC, v4 met 35 à 106 s par demande, et v6 n’y a pas été mesuré.
- Après une heure sans demande, Ollama décharge le modèle. Le relire depuis un disque lent peut dépasser les 30 s qu’une demande peut
  attendre : cette demande passe au modèle de secours et le modèle se recharge en arrière-plan pour la suivante.

## Ce qu’il comprend (v3, 23 novembre 2026)

- **Trois dialectes :** français, anglais américain et anglais britannique (« pop the kettle on », « the big light », « lounge », « telly »).
- **Tous les types d’appareils domestiques :** environ 30 types (lampes, bandeaux LED, guirlandes, prises, cafetière, bouilloire,
  ventilateurs, radiateurs, climatisation, enceintes, Sonos, barres de son, stores, volets, rideaux, serrures…) dans 9 pièces. Les références
  d’appareils sont canoniques en anglais (« la lampe de chevet » → `bedside lamp`), quelle que soit la langue de la demande.
- **25 compétences :** les 12 d’origine plus `home.turn_on/turn_off/set_brightness/set_temperature/media_play/media_pause/
  media_volume/cover_open/cover_close/lock/undo`, `links.create` (de nouvelles fonctions à la voix : « quand la TV commence
  à lire, baisse les lumières de la cuisine à 20 % »), `create.suggest` et `learn.report`.
- **Refus et questions :** le déverrouillage, les portes de garage, les portails et les alarmes sont refusés ; « allume-le » demande quel appareil ;
  « baisse la lampe » demande une valeur ; ce qu’OpenBridge ne sait pas faire (pizza, météo, poubelles) est refusé.

## Comment il a été entraîné

| Étape | Détail |
|---|---|
| Données | `dev/ai_training/make_dataset_v3.py` : 2 862 lignes d’entraînement (1 400 commandes v2 + 1 462 lignes maison), fautes de frappe, accents manquants, mots de remplissage. 20 % des gabarits sont réservés aux tests. |
| Test indépendant | `home_families.HOME_NOVEL` et `novel_test.py` : demandes écrites à la main, jamais vues à l’entraînement. |
| Entraînement | LoRA r16 poursuivi depuis l’adaptateur v1, 1,2 époque, lr 1,5e-4, 401 pas, 3 h 10 sur une RTX 4060 Ti (9,4 Go de VRAM). |
| Notation | `evaluate.py` : chaque réponse passe par `_interpret()` du routeur ; « entièrement correct » = même décision, compétence, paramètres et références d’appareils. |

## v4 (24 novembre 2026) : tâches ménagères, modèle officiel jusqu’à v6

v4 poursuit l’adaptateur v3 sur `make_dataset_v4.py` (3 212 lignes : v3 + 185 lignes de tâches ménagères + 165 lignes de robot aspirateur qui
nomment le robot), 1 époque, lr 1e-4, 402 pas, 3 h 22 sur la RTX 4060 Ti. Scores sur **exactement les mêmes demandes** que v3 :

| Jeu de test | v3 | **v4** |
|---|---|---|
| Demandes de tâches ménagères écrites à la main, jamais vues à l’entraînement (17) | 47,1 % | **88,2 %** (décision 100 %, 0 tâche ménagère exécutée comme une commande) |
| Gabarits de tâches ménagères tenus à l’écart (24) | 37,5 % | **95,8 %** |
| Gabarits maison tenus à l’écart (132) | 90,2 % | **93,2 %** |
| Tous les gabarits tenus à l’écart (417) | 94,2 % | **94,5 %** |
| Toutes les demandes écrites à la main (201) | **96,0 %** | 95,5 % (−1 demande) |
| Demandes maison écrites à la main (36) | **100 %** | 97,2 % (−1 demande) |

Nouveaux échecs : « mets le salon à 20 degrés » (température, mauvaise référence d’appareil), « fais sonner le robot » (démarrer au lieu de
chercher), « un peu plus de volume » (agit au lieu de demander quelle TV). Quatre échecs de v3 sont corrigés. Le propriétaire a choisi v4 pour son
gain sur les tâches ménagères et les demandes maison ; v3 reste installé sous `openbridge-intent-v3`.

**Entraînement sous Windows : gardez PyTorch dans la mémoire de la carte.** Les deux premiers lancements de v4 rampaient à 100–250 s par pas
au lieu d’environ 30 s : le cache de PyTorch grossissait jusqu’à remplir les 16 Go de la carte, et Windows déversait silencieusement le reste dans la RAM partagée.
`train_lora.py --vram-fraction 0.72` plafonne cette utilisation (9,3 Go utilisés, pleine vitesse) ; utilisez-le dès que d’autres applications partagent le GPU.

## v5 (12 décembre 2026) : toutes les compétences enregistrées, découverte, périphériques et partage

v5 est la **version des données** du prochain adaptateur. Le modèle installé reste v4 tant que le
propriétaire ne lance pas la commande plus bas : le dépôt fournit le corpus, ses garde-fous et ses jeux
tenus à l’écart, pas une nouvelle empreinte. `make_dataset_v5.py` poursuit les données v4 et ajoute les
parties du produit que le modèle de commandes ne connaissait pas encore, avec trois règles strictes :

| Règle | Comment elle est appliquée |
|---|---|
| Chaque réponse de référence est exécutable | `tests/unit/test_ai_training_dataset_v5.py` envoie chaque ligne dans `_interpret()` du routeur ; une compétence inconnue, de mauvais paramètres ou une cible refusée font échouer la suite |
| Chaque compétence enregistrée est couverte | `coverage.json` est construit depuis `src/runtime/skills.py` ; `uncovered` doit rester vide |
| Rien de tenu à l’écart n’est appris | les lignes de test et les lignes écrites à la main de v5 sont comparées à tout le corpus, v4 compris ; les lignes d’entraînement qui les reprennent (Jaccard de mots ≥ 0,7) sont retirées |

| Famille | Compétence | Ce qu’elle apprend |
|---|---|---|
| `v5.tv_wake`, `v5.tv_sleep` | `tv_wake`, `tv_sleep` | écran allumé et écran éteint, distincts de la mise en marche d’un appareil |
| `v5.pc_wake` | `pc.wake` | Wake-on-LAN pour un ordinateur nommé par le propriétaire |
| `v5.sensors` | `companion_show_sensors` | afficher des capteurs mesurés sur un Companion appairé |
| `v5.glasses` | `engo_control` | état des ENGO 3 / ActiveLook |
| `v5.discover` | `fabric.status` | résumé du réseau : combien d’appareils, ce qui est en ligne (un vrai rescan reste l’intention vocale déterministe `discover` ; une liste complète passe par `device_facts`, appareil par appareil) |
| `v5.device_state` | `device_facts` | la télé est-elle connectée, état de la montre, fiche d’un appareil |
| `v5.share_link` | `links.create` | liens entre appareils, avec les deux appareils nommés |
| `v5.suggest` | `create.suggest` | quelles fonctions les appareils peuvent partager |
| `v5.learn` | `learn.report` | quels appareils sont fiables |
| `v5.ui` | `ui.generate` | un écran de contrôle pour le Companion, construit à partir des appareils trouvés |
| `v5.probe` | `capability_probe` | mesurer ce qu’une TV, un téléphone ou une montre sait faire (lecture seule), distinct de sa fiche enregistrée |
| `v5.help` | `help.tutorial` | une question d’installation ou de dépannage associée à un identifiant de sujet ; la réponse est lue dans les guides, jamais générée |

Corpus construit sur cette machine : **4 738 lignes d’entraînement (787 nouvelles), 640 de test (87 nouvelles),
275 tenues à l’écart (48 nouvelles)**, **44 / 44** compétences enregistrées couvertes (`capability_probe` 65 / 7 / 4,
`help.tutorial` 157 / 8 / 5 sur 20 sujets ; nouveaux jeux de rapport `probe_novel` et `help_novel`). Les lignes de test et les
lignes écrites à la main sont dédupliquées, les liens sont tenus à l’écart par gabarit entier (un par dialecte)
pour que la famille « partage » entraîne vraiment, et le constructeur a retiré 12 lignes d’entraînement v4 qui
dupliquaient une ligne de test v4 : cette fuite plus ancienne ne gonfle plus les scores de v4.

### Quel composant répond à quelle demande

Le modèle de commandes associe une demande à une compétence enregistrée. Il ne possède pas le reste du
produit : l’entraîner sur ces demandes lui apprendrait à refuser une fonction prise en charge ou à
revendiquer un travail qu’il n’a pas fait.

| L’utilisateur demande | Répond | Modèle impliqué | Preuve |
|---|---|---|---|
| « éteins la lumière de la cuisine », « mets la télé à 20 » | modèle de commandes → compétence enregistrée → primitive typée | openbridge-intent | [jeux d’évaluation](#reproduire), `home_battery.py` |
| « combien d’appareils sont connectés », « la montre est en ligne » | `fabric.status`, `device_facts` | openbridge-intent | `tests/unit/test_ai_training_dataset_v5.py`, `tests/runtime/test_nl_intent_routing.py` |
| « scanne le Bluetooth », « trouve mes périphériques » | `ble_scan_room` ; un vrai rescan est l’intention vocale déterministe `discover` | openbridge-intent / règles | `src/ai/voice_intent.py`, `tests/unit/test_ai_device_matrix.py` |
| « mesure ce que la télé sait faire », « teste ce que la TV sait faire » | `capability_probe` (compétence enregistrée, route `capability_probe`, primitive `device_capabilities`) ; aussi lancé automatiquement par `auto_probe`. Lecture seule : sans modèle, ou si le modèle ne donne pas d’appareil, une règle vise le seul appareil que la demande nomme par son type (jamais avec deux TV) | openbridge-intent, ou règles | `tests/runtime/test_capability_probe_nl.py`, `tests/runtime/test_auto_probe.py`, `tests/runtime/test_routing_media.py` |
| « fais-moi une télécommande », « crée un écran de contrôle » | `ui.generate` → route et primitive `ui_generate`, adossées à `custom_ui.generate` / `control_profiles` : le modèle demande un écran (format, nom, sauvegarde), le PC choisit le Companion appairé et construit chaque contrôle à partir des routes prêtes | openbridge-intent | `tests/runtime/test_ui_generate_primitive.py`, `tests/runtime/test_ui_generation_matrix.py` |
| « déplace cette fonction sur mon autre appareil » | transplant de Capability Forge (`/api/v2/transplant/*`) | modèle de planification, validé de façon déterministe | `tests/forge/test_transplant.py` |
| « qu’est-ce qui ne va pas avec la télé » | `/api/v2/diagnose`, `fabric_diagnosis`, `diagnostic_report` | aucun : constats fondés sur des preuves | `src/runtime/fabric_diagnosis.py`, `tests/unit/test_ai_device_matrix.py` |
| « comment installer le Companion / activer ADB », « port déjà utilisé » | `help.tutorial` → `src/runtime/tutorial_help.py` : le modèle nomme un des 20 identifiants de sujet, le PC lit la réponse dans `docs/tutorials/01..07`, `docs/TROUBLESHOOTING.fr.md` et `INSTALL_FACTS.json` et la valide (section présente, même plan qu’en anglais, liens valides, versions de Python conformes aux faits). Sans modèle, une règle trouve le sujet | openbridge-intent (sujet seulement), ou règles | `tests/runtime/test_help_tutorial.py` |

### Empreinte du corpus et fenêtre de jetons mesurée

Chaque dossier de corpus construit porte `manifest.json` : SHA-256 et nombre de lignes par fichier, plus
une empreinte globale calculée avec fins de ligne normalisées afin que Windows et Linux s’accordent.
`python dev/ai_training/make_dataset_v5.py --check --out <dossier>` reconstruit le corpus dans un dossier
temporaire et le compare fichier par fichier ; en cas d’écart ou de manifeste absent, il affiche `STALE`
et sort avec le code 1. `--write-manifest` appose `manifest.json` quand le contenu du dossier est déjà
conforme. Ce garde-fou répond à un cas réel : le premier `data_v5`, construit avant l’ajout de la famille
`help.tutorial`, n’avait aucune ligne `help.tutorial` et passait pour un corpus frais.

`train_lora.py` calcule désormais la fenêtre de jetons depuis le corpus chargé (plus long prompt plus sa
réponse, arrondi au multiple de 64) au lieu de la longueur 3 072 annoncée dans le guide. Chiffres mesurés
sur `data_v5b` avec le tokenizer `llama-3.2-3b-instruct` le 12 décembre 2026 :

| Mesure (`data_v5b`, `llama-3.2-3b-instruct`, 12 déc. 2026) | Valeur |
|---|---|
| Lignes d’entraînement | 4 738 |
| Ligne la plus longue (prompt + réponse) | 3 094 jetons |
| Longueur p99 | 3 081 jetons |
| Lignes au-delà de 3 072 jetons | 127 |
| Lignes au-delà de 2 560 jetons | 4 738 / 4 738 (toutes les lignes ; l’ancien défaut 2 560 coupait donc chaque réponse) |
| Fenêtre mesurée (arrondie à 64) | 3 136 jetons |

`--max-len` fixe encore la fenêtre à la main si un plafond manuel est souhaité, et la garde `unsupervised`
arrête le run avant le premier pas si une réponse est coupée.

### Évaluer v5 avant de remplacer le modèle officiel

Lancez d’abord le v4 installé sur les deux nouveaux jeux : c’est la référence. Entraînez ensuite le
candidat, exportez-le et évaluez-le sur les mêmes jeux. Ne remplacez `openbridge-intent:latest` que si le
candidat dépasse v4 sur `v5_test` sans régresser sur `home_novel`, `chores_novel` ni `novel`.

Construisez le corpus, puis contrôlez le dossier face au constructeur avant de faire confiance à un
score : le contrôle reconstruit le corpus dans un dossier temporaire, affiche `STALE` avec chaque fichier
qui diffère ou manque, et sort avec le code 1. Un dossier périmé arrête le chemin ici, avant un
entraînement ou un score.

```
python dev/ai_training/make_dataset_v5.py --out E:/OpenBridgeAI/data_v5
python dev/ai_training/make_dataset_v5.py --check --out E:/OpenBridgeAI/data_v5   # doit correspondre au constructeur
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent --data E:/OpenBridgeAI/data_v5 --split v5_test --out E:/OpenBridgeAI/runs/v4_v5_test.json
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent --data E:/OpenBridgeAI/data_v5 --split v5_novel --out E:/OpenBridgeAI/runs/v4_v5_novel.json
python dev/ai_training/train_lora.py --base <llama-3.2-3b-instruct> --data E:/OpenBridgeAI/data_v5 \
    --out E:/OpenBridgeAI/runs/llama3b_v5 --init-adapter E:/OpenBridgeAI/runs/llama3b_v4c/adapter \
    --epochs 1 --lr 1e-4 --vram-fraction 0.72
```

Puis exportez (fusion → GGUF q8_0 → `ollama create`), évaluez le candidat sur `v5_test`, `v5_novel`,
`home_novel`, `chores_novel` et `novel`, et notez chaque chiffre dans ce fichier. Un candidat qui ne
progresse que sur `v5_test` n’est pas promu. `dev/ai_training/promote.py` applique la règle mécaniquement :

```
python dev/ai_training/promote.py --baseline runs/v4_v5_test.json runs/v4_home_novel.json \
    --candidate runs/v5_v5_test.json runs/v5_home_novel.json --primary v5_test
# code 0 : PROMOTE   code 1 : garder le modèle officiel   code 2 : fichier inutilisable
```

**Limite honnête :** aucun score v5 n’existe encore. Le corpus est construit et gardé sur cette machine ;
l’entraînement a été perdu dans une coupure de courant le 13 décembre et n’a pas été relancé : ses données ont servi à v6.

## Résultats (v3)

Servi par Ollama (GGUF q8_0, 3,4 Go), médiane **0,94 s** par demande sur une RTX 4060 Ti. L’adaptateur PyTorch donne
exactement les mêmes scores en 6,5 s.

| Jeu de test | OpenBridge v3 (Llama 3.2 3B) | Llama 3.1 8B (général, 2,7× plus gros) |
|---|---|---|
| Demandes maison écrites à la main (36) | **100 %** | 16,7 % |
| Gabarits maison tenus à l’écart (141) | **90,8 %** (décision 95,7 %) | 23,4 % |
| Toutes les demandes écrites à la main (202) | **96,0 %** (décision 98,5 %) | non exécuté |
| Tous les gabarits tenus à l’écart, anciennes et nouvelles compétences (451) | **94,7 %** (décision 98,0 % ; en 96,6 %, fr 92,6 %) | non exécuté |

v1 (12 compétences seulement) sur son propre jeu de test : 96,6 %. Llama 3.2 3B de base avant entraînement : 39,7 %.

### Test réel via OpenBridge sur Home Assistant

`dev/ai_training/home_battery.py` exécute 47 demandes vocales via `openbridge ha say` contre un vrai Home Assistant
(appareils de démonstration) : modèle → routeur → primitive typée → Home Assistant → relecture.

| | Résultat |
|---|---|
| Comprises (en-US / en-GB / fr) | **47 / 47** (100 % / 100 % / 100 %) |
| Exécutées et vérifiées par relecture | **30 / 30**. Premier lancement 27 / 30 : les 3 échecs étaient des demandes de thermostat envoyées à un thermostat heat/cool-range ; corrigé (seuls les appareils qui prennent en charge l’action sont associés) |
| Vitesse, de la demande à la confirmation par relecture | médiane 1,1 s pour la compréhension (Ollama) |
| Liens créés à la voix | 3 / 3 ; un approuvé et déclenché pour de vrai : `VERIFIED` |
| Refus | déverrouillage, garage, alarme, pizza : tous refusés |

## Limites honnêtes

- **La formulation française tenue à l’écart est le point faible :** 81,8 % contre 98,7 % en anglais sur les gabarits tenus à l’écart. Les échecs
  typiques : argot rare (« boucle la porte »), « son de l’Echo à 32 » lu comme lecture au lieu du volume, « sors les poubelles »
  lu comme vider le bac de l’aspirateur. Sur 17 demandes de tâches ménagères écrites à la main (« sors les poubelles stp », « take the
  trash out please »), v3 n’a raison que **47,1 %** du temps. Deux corrections :
  - **Une confirmation quand le modèle hésite** (en place maintenant, pour tous les modèles) : une compétence de robot aspirateur ou de TV dont la demande
    ne nomme jamais l’appareil (« sors les poubelles » → vider le bac du robot) est renvoyée en question (« Vous parlez du robot
    aspirateur ? ») au lieu d’être exécutée. Les fautes de frappe sont tolérées ; sur le générateur d’entraînement, moins de 1 % des vraies demandes d’aspirateur et de
    TV sont renvoyées en question. Les demandes de suivi (« pause it ») conservent leur appareil depuis la conversation.
  - **Données v4** (`make_dataset_v4.py`) : environ 70 formulations de tâches ménagères en français, anglais américain et britannique (poubelles, vaisselle, linge,
    animaux, plantes…), toutes « aucune compétence enregistrée ne fait cela », à côté de chaque commande d’aspirateur qui nomme le robot ;
    demandes de tâches ménagères écrites à la main tenues à l’écart (`chores_novel`). Intégrées dans v4 : voir [v4](#v4-24-novembre-2026--tâches-ménagères-modèle-officiel-jusquà-v6).
- **Import Ollama :** Ollama 0.40 sous Windows ne peut pas importer des safetensors fusionnés sans le runtime MLX ; le modèle passe donc
  par une conversion GGUF avec llama.cpp (`convert_hf_to_gguf.py --outtype q8_0`), puis
  `ollama create openbridge-intent`. `dev/ai_training/serve_hf.py` sert l’adaptateur directement quand cela n’est pas
  possible (mêmes scores, 6,5 s).
- **Appareils de démonstration uniquement :** le test réel a utilisé l’intégration de démonstration de Home Assistant, pas encore d’ampoules ou de prises physiques.
- **`home.undo` entre deux appels `ha say` séparés** n’a encore rien à annuler (l’instantané d’annulation vit en mémoire).

## Reproduire

```
python dev/ai_training/make_dataset_v3.py --out E:/OpenBridgeAI/data_v3
python dev/ai_training/make_dataset_v4.py --out E:/OpenBridgeAI/data_v4 --v3 E:/OpenBridgeAI/data_v3   # v4: + chores
python dev/ai_training/train_lora.py --base <llama-3.2-3b-instruct> --data E:/OpenBridgeAI/data_v3 \
    --out E:/OpenBridgeAI/runs/llama3b_v3 --init-adapter E:/OpenBridgeAI/runs/llama3b/adapter --epochs 1.2 --lr 1.5e-4
python dev/ai_training/export_ollama.py --base <llama-3.2-3b-instruct> --adapter E:/OpenBridgeAI/runs/llama3b_v3/adapter \
    --name openbridge-intent --out E:/OpenBridgeAI/export   # merges; on Windows its Ollama import step fails (MLX)
python llama.cpp/convert_hf_to_gguf.py <merged dir> --outtype q8_0 --outfile openbridge-intent-v3-q8_0.gguf
ollama create openbridge-intent -f Modelfile      # FROM the .gguf + the Llama 3 chat template
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent --data E:/OpenBridgeAI/data_v3 \
    --split home_novel --out result.json
openbridge ha say "dim the kitchen lights to 30%" --consent ALLOW
```

## Adaptateurs partenaires

Un adaptateur partenaire ajoute les noms de produits et les formulations d’une marque à ce modèle, à partir d’un profil vocal partenaire :
voir [Un modèle vocal adapté à chaque partenaire](PARTNER_VOICE_MODEL.fr.md).
