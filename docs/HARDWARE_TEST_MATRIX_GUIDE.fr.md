> **Français** · [Matrice en anglais](HARDWARE_TEST_MATRIX.md)
> Guide de lecture. En cas d’écart, la matrice anglaise générée fait foi.

# Comprendre la matrice matérielle

La [matrice de compatibilité et de preuves](HARDWARE_TEST_MATRIX.md) est **générée** depuis
[`docs/DEVICE_EVIDENCE.json`](DEVICE_EVIDENCE.json) par `python -m dev.device_registry --render`. Elle reste en
anglais pour que ses octets, ses liens et ses références de preuve restent stables. Ce guide explique comment la
lire sans la traduire à la main.

## À quoi elle sert

Elle répond à une seule question : **qu’a-t-on réellement exécuté, sur quel appareil, et avec quel niveau de
preuve ?** Elle ne dit pas qu’un appareil est pris en charge pour toutes ses fonctions. Une ligne correspond à une
exécution datée, pas à une promesse commerciale.

## Lire une ligne

| Colonne | Sens |
|---|---|
| `Device` | L’appareil ou l’environnement testé (par exemple un CrowPanel, une ENGO 3, une VM Debian). |
| `Environment` | `REAL_HARDWARE`, émulateur officiel, guest complet ou autre environnement distinct. |
| `Integration` | Le chemin utilisé : Companion natif, adaptateur d’application hôte ou point de terminaison du protocole. |
| `Platform` | Le logiciel ou le firmware exact, avec sa version quand elle est connue. |
| `Result` | `VERIFIED` ou le résultat honnête, y compris les échecs et les refus. |
| `Validity` | `CURRENT` pour une preuve encore valable, ou une mention plus ancienne. |
| `Tested operations` | Ce qui a été fait, ce qui a été relu et ce qui n’a pas pu l’être. |
| `Date (UTC)` | Date de l’exécution. |
| `Evidence` | Le fichier de preuve ou la référence qui permet de vérifier la ligne. |

Les environnements physiques et virtuels sont séparés : une réussite dans un émulateur ne devient jamais une
preuve matérielle. Les liens `docs/evidence/...` et les entrées du [registre de preuves](evidence/EVIDENCE_LEDGER.md)
sont conservés dans leur forme d’origine.

## Ce qui n’est pas dans la matrice

- Les fonctions simplement prévues, non exécutées.
- Les résultats d’un modèle ou d’un benchmark qui ne sont pas une preuve de compatibilité.
- Les dossiers techniques détaillés des partenaires, qui restent en anglais et sont accessibles depuis
  [l’index français](README.fr.md).

## La régénérer

```sh
python -m dev.device_registry --render
python -m dev.device_registry --check
```

`--check` échoue si le fichier généré n’est plus synchronisé avec le registre. Ne modifiez pas
`HARDWARE_TEST_MATRIX.md` à la main : ajoutez ou corrigez l’entrée de preuve, puis régénérez.

## Voir aussi

- [Historique des tests matériels](HARDWARE_TEST_HISTORY.fr.md) : les campagnes datées, en français.
- [Banc matériel pour le Companion](HARDWARE_BENCH.fr.md) : comment reproduire une exécution.
- [Politique de langue](LANGUAGE.fr.md) : pourquoi cette page générée reste en anglais.
