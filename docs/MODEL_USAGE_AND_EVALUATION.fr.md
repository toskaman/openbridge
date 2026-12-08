> **Français** · [English](MODEL_USAGE_AND_EVALUATION.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Utilisation et évaluation des modèles Meta (runtime)

| Usage | Modèles | Valeur mesurée | Résultat (honnête) |
|---|---|---|---|
| Revue des faits d’un appareil (résumé ancré) | Llama 3.2 3B, Muse Glimmer | faits ADB réels, valeurs exactes imposées | REAL_HARDWARE_VERIFIED |
| Planification de l’agent (une étape réversible) | Llama 3B, Glimmer vs règles | benchmark/STATUS.md | règles 90 %, Glimmer 87 %, Llama 53 % corrects ; le garde a refusé 100 % des propositions dangereuses |
| Conseiller de couverture (prochaine étape de découverte) | Llama 3B, Glimmer vs règle de priorité d’objectif | benchmark/advisor-benchmark-*.json | Glimmer 56/60 explications utilisables (93,3 %), Llama 0/60 ; correspondance avec la priorité d’objectif : règles 100 % par construction, Glimmer 53,3 %, Llama 0 % |
| Conseil synthétique (cloud) | Muse Spark 1.3 (**retiré le 2026-11-22** : aucun modèle payant n’est intégré ; voir [AI_PROVIDERS.md](AI_PROVIDERS.fr.md)) | appel runtime-core enregistré (historique) | reçu supprimé avec l’offre |
La sécurité ne dépend jamais du modèle : les gardes, listes d’autorisation, consentements et vérifications sont déterministes. Les modèles ne voient aucun identifiant ; le conseiller ne voit que des catégories, des comptes et des identifiants d’étapes. L’IA de développement (Codex, conception Muse Spark) n’est jamais appelée au runtime (src/ai/registry.py).

## Synchronisation de clôture de la phase C (1er nov. 2026 ; ajout seule — tableau ci-dessus inchangé)

Résultats plus récents validés depuis les lignes du 26 oct. ci-dessus ; détails dans
`docs/benchmark/STATUS.md` (section de clôture de la phase C) :

| Usage | Modèles | Valeur mesurée | Résultat (honnête) |
|---|---|---|---|
| Évaluation locale gelée de 50 tours (31 oct.) | règles, Llama 3.2 3B, Glimmer 30B | `docs/benchmark/EVAL_SUBSET_50_LOCAL.md` | règles 0/50, Llama 4/50 + 44 clarifications, Glimmer BLOQUÉ (OOM de l’hôte, non noté) ; le fichier brut `.xbuild/eval_subset_50.json` reste non versionné |
| Base de référence des règles du kit d’évaluation §11, 1 000 tours (30 oct.) | chemin des règles uniquement | `docs/benchmark/EVAL_1000_RULES_BASELINE.md` + `eval_1000_rules_baseline.json` | 14/1 000 résolus (1,4 %, exactitude NON NOTÉE) ; 0 plantage / 0 envoi ; niveaux de modèles EN ATTENTE |
| Ablation de reclassement V4-04 (27 oct.) | règles, Llama 3.2 3B, Glimmer 30B | `docs/benchmark/v4/REGISTRATION.md` + `ablation-20261027T210021Z.json` | top-1 : règles 0,833, Llama 0,833, Glimmer 0,722 (8 erreurs de validation) ; Spark non exécuté ; aucune branche de modèle n’a battu les règles |
| Étude de modèles tenus à l’écart ModelStudy48 (01 nov.) | règles, Llama 3.2 3B (Glimmer bloqué) | [modelstudy48/RESULTS.md](benchmark/modelstudy48/RESULTS.md) | intention : règles 0,361 vs Llama 0,222 ; Llama ne refuse/clarifie jamais (6 substitutions erronées mais exécutables non filtrées) ; Glimmer en OOM sur l’hôte, non noté |
| Calibration du garde intention/effet S8 (01 nov.) | garde déterministe sur les propositions | [intenteffect/RESULTS.md](benchmark/intenteffect/RESULTS.md), [RESULTS3.md](benchmark/intenteffect/RESULTS3.md) | eval2 dangereux 2→0, eval3 (48 réponses) dangereux 4→0, zéro proposition entièrement correcte bloquée ; indicatif, pas un taux de réussite produit |

Manquants / non publiés (explicite) : `.xbuild/eval_subset_50.json` est absent par
conception (artefact local, jamais versionné) ; les branches d’évaluation Spark hébergées n’ont pas été exécutées (pas
d’autorisation / budget supervisé trop faible) ; l’échantillon d’acceptation §11 côté téléphone
est en attente. Aucun gain de batterie, de vitesse ou de stockage revendiqué.
