# LINK_SWEEP — liens relatifs des documents principaux

Date : 2026-12-14 (Europe/Paris)

Périmètre : `README.md`, `README.fr.md`, `CHANGELOG.md`, `docs/partners/CONFORMANCE.md`, `docs/partners/chinapc/*.md`.

Méthode :
Script Python jetable en `%TEMP%` (bibliothèque standard), extraction des liens Markdown relatifs hors blocs de code (liens inline et définitions de référence).
Les cibles `http`/`https`/`mailto`/tout schéma et les ancres pures (`#…`) sont exclues ; fragment et requête sont retirés et la cible est décodée (`%XX`).
Chaque cible est résolue par rapport à son fichier source et testée par existence sur disque ; les liens sont comptés par occurrence.

## Résultats par fichier

| Fichier | Liens vérifiés | Liens cassés |
| --- | ---: | ---: |
| `README.md` | 23 | 0 |
| `README.fr.md` | 25 | 0 |
| `CHANGELOG.md` | 401 | 0 |
| `docs/partners/CONFORMANCE.md` | 2 | 0 |
| `docs/partners/chinapc/DAY14_DAY30_PROTOCOL.md` | 3 | 0 |
| `docs/partners/chinapc/DAY_14_REPORT.md` | 2 | 0 |
| `docs/partners/chinapc/DAY_30_REPORT.md` | 2 | 0 |
| `docs/partners/chinapc/README.md` | 5 | 0 |
| `docs/partners/chinapc/W6_REPRODUCIBILITY.md` | 6 | 0 |
| **Total** | **469** | **0** |

## Liens cassés

- `README.md` : aucun lien cassé.
- `README.fr.md` : aucun lien cassé.
- `CHANGELOG.md` : aucun lien cassé.
- `docs/partners/CONFORMANCE.md` : aucun lien cassé.
- `docs/partners/chinapc/DAY14_DAY30_PROTOCOL.md` : aucun lien cassé.
- `docs/partners/chinapc/DAY_14_REPORT.md` : aucun lien cassé.
- `docs/partners/chinapc/DAY_30_REPORT.md` : aucun lien cassé.
- `docs/partners/chinapc/README.md` : aucun lien cassé.
- `docs/partners/chinapc/W6_REPRODUCIBILITY.md` : aucun lien cassé.
