> **Français** · [English](PARTNER_VOICE_MODEL.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Un modèle vocal adapté à chaque partenaire

Les gens prononcent des noms de produits qu’aucun modèle général ne connaît (« lance l’Acme X5 », « allume la lampe Glow »), et
la reconnaissance vocale les entend mal (« acmé x cinq »). Un **profil vocal partenaire** apprend à OpenBridge le vocabulaire
et les formulations d’un partenaire, dans ses langues, et tout reste hors ligne : aucun audio ni texte ne quitte la maison.

## Ce qu’un profil change

| Couche | Sans profil | Avec un profil |
|---|---|---|
| Reconnaissance vocale (modèle MMS local) | « lance acmé x cinq » | même transcription, conservée telle qu’entendue pour l’affichage et l’audit |
| Réparation de la transcription (`voice_normalize`) | aucune correspondance | « lance acme x5 », la réparation est listée (`acmé x cinq -> acme x5 (acme)`) |
| Modèle d’intention (`openbridge-intent`, Llama 3.2 3B + LoRA) | modèle domestique général | adaptateur partenaire facultatif entraîné sur les noms et formulations du partenaire |
| Sécurité | | inchangée : une demande qui ne correspond qu’à cause d’une réparation est renvoyée en question (« vous parliez de l’Acme X5 ? »), jamais exécutée directement |

## Le profil

Un fichier JSON, au format `openbridge-voiceprofile/1`. Un exemple complet (marque fictive) se trouve dans
[partners/examples/voice-profile.acme.json](partners/examples/voice-profile.acme.json).

- `products` : chacun avec une `ref` canonique, un `kind` (light, appliance, thermostat, speaker, cover, lock, vacuum),
  les `names` utilisés par les gens selon le dialecte (`fr`, `en-US`, `en-GB`, ou tout autre code de langue) et les variantes
  `misheard` mesurées sur de vrais enregistrements.
- `phrases` : les façons de demander propres au partenaire (`« Envoie {d} en mission »` pour lancer un nettoyage), rattachées à une
  famille de demandes existante. Elles ajoutent des formulations, jamais de nouvelles actions : ce qu’un appareil peut faire reste décidé par ses
  compétences typées et la politique.
- `languages` : les dialectes dont le partenaire a besoin.

Contrôles au chargement : une variante mal entendue ne peut être ni un mot courant ni une partie du nom du produit lui-même ; un
profil ne peut donc jamais réécrire la parole ordinaire.

## Langues

| Langue | Reconnaissance vocale | Modèle d’intention | Ce qu’il faut pour une nouvelle langue |
|---|---|---|---|
| Français | prêt | prêt | rien |
| Anglais (US, UK) | prêt | prêt | rien |
| Autres (de, es, it, nl…) | le modèle local a un adaptateur par langue, pas encore activé ni mesuré | non entraîné | activer l’adaptateur, enregistrer et mesurer des commandes, écrire des gabarits, entraîner l’adaptateur partenaire |

`partner_voice.coverage(profile)` affiche ce tableau pour un profil donné.

## Entraîner un adaptateur partenaire

```
python dev/ai_training/make_partner_dataset.py --profile docs/partners/examples/voice-profile.acme.json \
    --base-data E:/OpenBridgeAI/data_v4 --replay 800 --out E:/OpenBridgeAI/data_partner_acme
python dev/ai_training/train_lora.py --base <llama-3.2-3b-instruct> --init-adapter E:/OpenBridgeAI/runs/llama3b_v4c/adapter \
    --data E:/OpenBridgeAI/data_partner_acme --out E:/OpenBridgeAI/runs/llama3b_partner_acme --epochs 1 --lr 1e-4 \
    --vram-fraction 0.72
python dev/ai_training/evaluate.py --backend ollama --model openbridge-intent-acme-example \
    --data E:/OpenBridgeAI/data_partner_acme --split partner_test --out eval_acme_partner_test.json
```

Entre l’entraînement et l’évaluation, fusionnez l’adaptateur, convertissez-le en GGUF q8_0 et chargez-le dans Ollama exactement comme le
modèle officiel ([AI_TRAINING.fr.md](AI_TRAINING.fr.md)). Partez de l’adaptateur du modèle officiel (v4 aujourd’hui), jamais de
zéro, pour que le modèle partenaire conserve tout ce que le modèle officiel sait.

Le générateur rend chaque famille de demandes qui correspond à chaque produit (environ 700 lignes pour l’exemple), garde des gabarits entiers
hors du jeu de test partenaire et mélange une tranche de rejeu du jeu d’entraînement de base pour que l’adaptateur conserve
le reste de la maison. L’entraînement prend une à trois heures sur un GPU. L’adaptateur n’est publié que s’il fait au
moins aussi bien que le modèle de base sur les jeux de test de base et mieux sur le jeu de test partenaire ; le rapport d’évaluation l’accompagne.

## Exemple de résultats : la marque fictive Acme (24 novembre 2026)

Entraîné depuis le modèle officiel v4 sur le profil d’exemple (1 485 exemples dont 800 rejoués depuis le jeu de base,
186 pas, 1 h 49 min sur une RTX 4060 Ti 16 Go, pic à 9,7 Go). Mêmes éléments d’évaluation pour les deux modèles :

| Jeu de test | Éléments | Modèle officiel (v4) | Adaptateur Acme |
|---|---|---|---|
| Demandes Acme tenues à l’écart (`partner_test`) | 71 | 45,1 % | **98,6 %** |
| Demandes maison écrites à la main (`home_novel`) | 36 | 97,2 % | 97,2 % |
| Formulations inédites (`novel`) | 219 | 95,0 % | 95,4 % |
| Tâches ménagères écrites à la main (`chores_novel`) | 17 | 88,2 % | 100 % |

- Sur les demandes Acme, les actions erronées ou inventées tombent de 38 à 1. Le modèle officiel échouait sur les noms de produits Acme
  pour toutes les familles sauf celles de l’aspirateur (« turn on », « brightness », « undo » : 0 %).
- Aucun jeu de test de base n’a perdu en exactitude, donc l’adaptateur respecte la règle de publication ci-dessus. Une action erronée de plus sur
  `novel` (9 contre 8) est signalée dans le rapport d’évaluation.
- L’adaptateur n’est qu’un exemple : le modèle officiel est `openbridge-intent` v6. Cet adaptateur prolonge v4 et garde son format JSON.

## Ce que le partenaire fournit, ce qu’il reçoit

Le partenaire fournit les noms de produits, 20 à 50 commandes enregistrées par langue (pour mesurer les erreurs d’écoute) et ses
formulations habituelles. Il reçoit le profil, l’exactitude mesurée avant et après, et, dans une offre partenaire, l’adaptateur
et son rapport d’évaluation (voir [Offres](partners/PLANS.fr.md)).
