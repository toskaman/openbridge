# Support policy

> 🇫🇷 [Lire en français](SUPPORT.fr.md)

What is supported, for how long, and how to get help. [Version française](#version-française).

## Releases

OpenBridge follows `MAJOR.MINOR.PATCH`. Until 1.0, a minor release (0.5, 0.6...) may change commands, file formats
or the Companion protocol; every such change is listed in the [changelog](../CHANGELOG.md) with what to do.
Releases are the **demo edition**: the downloads, the Docker image and the one-command installers use public AI models only (Llama 3.2 3B when installed, otherwise no model), never OpenBridge's own trained command model. The full edition runs from source.

| Version | Status | Security fixes |
|---|---|---|
| **0.8.x** (current) | supported | until 3 months after 0.9.0 |
| 0.7.x | end of life on 28 March 2027 | until then |
| 0.6.x | end of life on 13 March 2027 | until then |
| 0.5.x | end of life on 3 March 2027 | critical fixes only, until then |
| 0.4.x | end of life on 23 February 2027 | critical fixes only, until then |
| 0.3.x and older | end of life | none: please upgrade |

Fixes land on `main` first, then in a patch release. A partner or OEM agreement can add a maintained branch for the
versions it ships, for the agreed period (see [Plans](partners/PLANS.md)).

## Platforms

| Platform | Level |
|---|---|
| Windows 10 and 11, x64 ([ready-to-run download](https://github.com/toskaman/openbridge/releases)) | supported, tested in CI and on the author's PCs |
| Linux and macOS, from source — Python 3.12+ (tested on 3.14.4 in CI) | supported for the core and the command line, tested in CI; hardware integrations vary |
| Android Companion 0.43.0 (phone, Android TV, Wear OS) | supported; 0.10 to 0.12 still pair with a warning (no CPace) |
| Home Assistant (REST API, long-lived token) | supported, current stable releases |
| Local models through Ollama | supported; models and Ollama are installed separately |

## Getting help

| Channel | For | Response |
|---|---|---|
| [GitHub issues](https://github.com/toskaman/openbridge/issues) | bugs, questions, device requests | best effort |
| [Security policy](../.github/SECURITY.md) | vulnerabilities (private reporting) | acknowledged within 72 hours |
| [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Support) | companies using OpenBridge | best effort, by email |
| Agreed channel | partner and OEM plans | response times set in the agreement |

OpenBridge is built by an independent developer: there is no 24/7 service. A bug report helps most with the command
you ran, `openbridge doctor --json`, and the receipt of the action that went wrong (receipts hold no secrets).

## What "supported" does not mean

No warranty: the [licence](../LICENSE) (GNU AGPL-3.0, sections 15 and 16) says so.
OpenBridge refuses dangerous actions (unlocking doors, garage doors, alarms, firmware) by design; it is not a safety
or security system and must not be used as one.

---

## Version française

- **Versions** : 0.8.x est maintenue ; la 0.7.x reçoit les correctifs de sécurité jusqu'au 28 mars 2027, la 0.6.x
  jusqu'au 13 mars 2027 ; 0.5.x reçoit les correctifs critiques jusqu'au 3 mars 2027, 0.4.x jusqu'au 23 février 2027 ; les versions plus anciennes ne sont plus
  maintenues. Les versions publiées sont l'**édition démo** : modèles d'IA publics uniquement, jamais le modèle de
  commandes entraîné d'OpenBridge ; l'édition complète tourne depuis les sources.
- **Plateformes** : Windows 10/11 x64 (téléchargement prêt à l'emploi), Linux et macOS depuis les sources, Companion
  Android 0.43.0, Home Assistant, modèles locaux via Ollama.
- **Aide** : issues GitHub (au mieux), politique de sécurité (accusé de réception sous 72 h), e-mail pour les
  licences d'évaluation, canal convenu pour les partenaires et OEM.
- **Aucune garantie**, et OpenBridge n'est pas un système de sécurité.
