> **Français** · [English](WORKSPACE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Organisation et maintenance de l’espace de travail

| Emplacement | Rôle |
|---|---|
| `src/` | Application, runtime, adaptateurs et interface |
| `companion/` | Sources et fichiers de build du Companion Android |
| `tests/` | Vérifications unitaires, de contrat, d’intégration et de navigateur |
| `dev/`, `scripts/` | Outils maintenus de CLI, lancement, build et évaluation |
| `config/`, `.github/` | Configuration des modèles d’exécution et CI |
| `docs/` | [Index de la documentation](README.fr.md), liste de contrôle actuelle et preuves |
| `docs/archive/` | Points de contrôle historiques consolidés |
| `docs/internal/` | Notes de travail, plans et audits conservés pour la traçabilité (pas de la documentation produit) |
| `docs/jury/`, `docs/archive/submission/` | Matériel de soumission au hackathon (historique) |
| `docs/evidence/` | Registre de preuves, reçus et exécutions matérielles datées |
| `artifacts/` | Exécutions locales ignorées, captures d’écran, reçus et sorties temporaires ; certaines preuves peuvent n’exister qu’ici |
| `dist/` | Paquets de version ignorés ; à conserver tant qu’ils sont nécessaires à la distribution ou à la provenance |

## Nettoyage

Avant de modifier ou de supprimer des cibles existantes, créez un ZIP ciblé sous `D:/DevBackups/OpenBridge/OpenBridge_YYYY-MM-DD_HH-mm-ss.zip`. N’incluez que les fichiers concernés, enregistrez les chemins et les sommes de contrôle, et purgez les archives correspondantes de plus de 90 jours. Résolvez les cibles de suppression et assurez-vous qu’elles restent dans ce projet. Ne nettoyez pas les projets voisins, les journaux actifs, les identifiants, les registres de budget ni les caches de modèles.

Le bytecode Python (`__pycache__`, `*.pyc`) et `.pytest_cache` sont jetables et se régénèrent. Les brouillons locaux de messages de PR et les notes de reprise devenus obsolètes peuvent être supprimés une fois leur objectif couvert par le tableau d’équipe/GitHub et qu’aucun fichier suivi ne les référence ; conservez leur sauvegarde ciblée.

L’absence de référence à l’importation ne prouve pas qu’un code est mort : de nombreux outils `dev/` sont des commandes autonomes. Préservez le code source actif, les paquets de version, les preuves d’origine et les tentatives échouées, la provenance des modèles, les entrées gelées/gold/prompts/sommes de contrôle, les licences et les ressources CI, sauf si une revue de dépendance spécifique justifie une suppression. N’utilisez pas un `git clean -fdx` général ni la suppression du dossier artifacts entier.

## Chemins de statut consolidés

Les anciens `docs/REMAINING_WORK.md`, `docs/forge/WORK_STATUS.md` et `docs/jury/STATUS.md` sont consolidés avec les instantanés de version antérieurs dans [l’archive des points de contrôle](archive/RELEASE_CHECKPOINTS.md). Leurs responsabilités actuelles relèvent de [l’état de version et du travail restant](archive/RELEASE_STATUS.md). Les liens ont été migrés au lieu de conserver des pages de statut en double.
