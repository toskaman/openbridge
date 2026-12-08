> **Français** · [English](AI_TRAINING.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Le modèle de commandes propre à OpenBridge

OpenBridge comprend les demandes grâce à un petit modèle local entraîné pour cela : **Llama 3.2 3B + un adaptateur LoRA**,
exécuté sur le GPU du propriétaire. Il n’agit jamais seul : chaque réponse passe par le routeur
(`src/runtime/nl_router.py`), une compétence enregistrée, la primitive typée, le consentement et une relecture de l’état.

## Le modèle officiel, partout où une demande est comprise

Depuis le 23 novembre 2026, `openbridge-intent:latest` (v4 depuis le 24 novembre) est déclaré dans [config/runtime_models.json](../config/runtime_models.json)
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

## v4 (24 novembre 2026) : tâches ménagères, désormais le modèle officiel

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
    demandes de tâches ménagères écrites à la main tenues à l’écart (`chores_novel`). Intégrées dans v4 : voir [v4](#v4-24-novembre-2026-tâches-ménagères-désormais-le-modèle-officiel).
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
