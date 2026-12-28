> **Français** · [English](SUPPORT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Politique de support

Ce qui est pris en charge, pendant combien de temps, et comment obtenir de l’aide. [Version française](#version-française).

## Versions

OpenBridge suit le schéma `MAJOR.MINOR.PATCH`. Avant la 1.0, une version mineure (0.5, 0.6…) peut modifier des commandes, des formats de fichiers ou le protocole du Companion ; chaque changement de ce type est décrit dans le [journal des modifications](../CHANGELOG.md) avec la marche à suivre.
Les versions publiées sont l’**édition démo** : les téléchargements, l’image Docker et les installeurs en une commande n’utilisent que des modèles d’IA publics (Llama 3.2 3B s’il est installé, sinon aucun modèle), jamais le modèle de commandes entraîné d’OpenBridge. L’édition complète tourne depuis les sources.

| Version | Statut | Correctifs de sécurité |
|---|---|---|
| **0.8.x** (actuelle) | prise en charge | jusqu’à 3 mois après la 0.9.0 |
| 0.7.x | fin de vie le 28 mars 2027 | jusque-là |
| 0.6.x | fin de vie le 13 mars 2027 | jusque-là |
| 0.5.x | fin de vie le 3 mars 2027 | correctifs critiques uniquement, jusque-là |
| 0.4.x | fin de vie le 23 février 2027 | correctifs critiques uniquement, jusque-là |
| 0.3.x et antérieures | fin de vie | aucun : veuillez mettre à jour |

Les correctifs arrivent d’abord sur `main`, puis dans une version de correctif. Un accord partenaire ou OEM peut ajouter une branche maintenue pour les versions qu’il distribue, pendant la période convenue (voir [Offres](partners/PLANS.fr.md)).

## Plateformes

| Plateforme | Niveau |
|---|---|
| Windows 10 et 11, x64 ([téléchargement prêt à l’emploi](https://github.com/toskaman/openbridge/releases)) | prise en charge, testée en CI et sur les PC de l’auteur |
| Linux et macOS, depuis les sources — Python 3.12+ (testé sous 3.14.4 en CI) | prise en charge pour le cœur et la ligne de commande, testée en CI ; les intégrations matérielles varient |
| Companion Android 0.42.0 (téléphone, Android TV, Wear OS) | prise en charge ; les 0.10 à 0.12 s’appairent encore avec un avertissement (pas de CPace) |
| Home Assistant (API REST, jeton de longue durée) | prise en charge, versions stables actuelles |
| Modèles locaux via Ollama | prise en charge ; les modèles et Ollama s’installent séparément |

## Obtenir de l’aide

| Canal | Pour | Réponse |
|---|---|---|
| [Issues GitHub](https://github.com/toskaman/openbridge/issues) | bogues, questions, demandes d’appareils | au mieux |
| [Politique de sécurité](../.github/SECURITY.fr.md) | vulnérabilités (signalement privé) | accusé de réception sous 72 heures |
| [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Support) | entreprises utilisant OpenBridge | au mieux, par e-mail |
| Canal convenu | offres partenaire et OEM | délais de réponse fixés dans l’accord |

OpenBridge est développé par un développeur indépendant : il n’existe pas de service 24 h/24 et 7 j/7. Un rapport de bogue est plus utile avec la commande exécutée, `openbridge doctor --json`, et le reçu de l’action qui a échoué (les reçus ne contiennent aucun secret).

## Ce que « pris en charge » ne signifie pas

Aucune garantie : la [licence](../LICENSE) (GNU AGPL-3.0, sections 15 et 16) le précise.
OpenBridge refuse par conception les actions dangereuses (déverrouiller des portes, portes de garage, alarmes, firmware) ; ce n’est pas un système de sûreté ou de sécurité et il ne doit pas être utilisé comme tel.

---

## Version française

Cette page est la version française complète de `SUPPORT.md`. En cas d’écart, la version anglaise reste la référence canonique. Les versions, plateformes et canaux d’aide ci-dessus sont la référence pour cette traduction.
