> **Français** · [English](CLI_REFERENCE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Référence de la CLI OpenBridge

Exécutable : `openbridge` (`openbridge.cmd` sous Windows) ou `python -m src.cli`
depuis la racine du dépôt. La CLI utilise le même cœur en processus que l’interface
graphique (`src/server.py` + gestionnaires `/api/v2` + `Executor`), donc son
comportement est identique par construction. Aucune dépendance à l’interface
graphique n’est chargée.

## Options globales

`--json` `--quiet` `--verbose` `--no-color` `--timeout SECONDS` `--model TIER`
`--provider local|custom` `--session ID` `--evidence-dir DIR` `--dry-run`
`--yes` `--consent HASH` `--providers a,b,c` `--server URL`

La sortie JSON est une enveloppe stable et versionnée :

```json
{"cli_version": 1, "command": "devices list", "ok": true, "data": {}, "error": null}
```

Les diagnostics vont sur stderr ; avec `--json`, stdout ne contient toujours que
du JSON pur.

## Codes de sortie

0 succès · 1 erreur interne · 2 arguments invalides · 3 dépendance manquante ·
4 échec d’authentification · 5 permission refusée · 6 appareil indisponible ·
7 délai dépassé · 8 échec d’inférence · 9 vérification échouée · 10 issue
physique incertaine · 11 annulé.

## Modèle de consentement

Les opérations privilégiées (`approvals approve`, `workflows run`,
`capabilities publish`, `sessions undo`, `restore`) exigent un consentement lié à l’aperçu :
l’étape d’aperçu affiche un `--consent HASH` qu’il faut renvoyer.
`--yes` ne contourne JAMAIS un consentement obligatoire et est refusé avec le
code de sortie 5.

## Commandes

- `version` `doctor` `init`
- `backup [--out FILE]` — exporter les fichiers d’état JSON du dossier privé (appairages, consentement PC, appareils mémorisés) dans un seul zip avec manifeste SHA-256 ; les fichiers au nom secret (clé de coffre, jetons, PSK) ne sont jamais inclus et sont listés comme exclus. `restore FILE --consent H` — vérifier chaque hash, photographier l’état actuel sous `backups/pre-restore-<stamp>/`, puis écrire ; une écriture en échec revient à la photographie. Les secrets du coffre système restent sur la machine d’origine : après une restauration ailleurs, les appairages du coffre peuvent être à refaire.
- `models list|status|test [--provider local|custom] [--deep]|benchmark`
- `ai list|add --name N --base-url URL --model M [--kind openai|ollama] [--api-key-env VAR|--store-key] [--timeout-s S] [--max-tokens T] [--json-mode] [--no-activate]|use NAME|test NAME [--consent ALLOW-REMOTE]|remove NAME` — connecter manuellement votre propre IA ou API ([guide](AI_PROVIDERS.fr.md)).
- `devices discover [--providers mdns,ssdp,android,freebox,ble,tuya,home_assistant,airgradient_one,shelly_ht_g3,esphome_light,sonoff_zigbee]|list|inspect ID|pair ID|status`
- `ask "TEXT" [--prior intent.json]` — résout la demande via le routeur de compétences ; les commandes qui modifient un état renvoient une demande d’approbation. `--prior` résout les demandes de suivi (« mets-la en pause ») par rapport au tour précédent.
- `routes list --target T|dispatch --target T [--op OP] [--params JSON] [--capability C] [--relay ID]|simulate-loss --target T --lost-relay R` — énumération des routes de relais et distribution au plus une fois.
- `diagnose --question Q --bundle facts.json [--device ID]` — questions « pourquoi » du propriétaire sur des faits observés (déterministe ; la liste des questions se trouve dans `src/fabric/diagnostics.py`).
- `transplant run --request plan.json --consent H` — transplantation de capacité en simulation uniquement (la requête contient `consent: true`) ; nécessite le consentement du propriétaire lié à l’aperçu ; les requêtes de cycle de vie passent par les routes `/api/v2/transplant/*`.
- `migrate propose --text T [--source S] [--target D] [--match M]|apply --proposal P.json --consent H|rollback --receipt R.json --consent H` — déplace des contrôles liés à une compétence entre des interfaces Companion appairées ; `apply` et `rollback` exigent un consentement lié à l’aperçu (`--yes` ne le contourne jamais).
- `capabilities list|generate --intent T --target C [--model TIER] [--retries N]|inspect|publish|revoke ID`
- `dashboards propose|install|revoke|export|import` — panneaux générés par un modèle, y compris des lots portables scellés (export → contrôle d’intégrité → remappage → nouveau consentement ; aucune autorisation héritée).
- `workflows list|plan [TEXT|--file]|run ID [--file]|status ID`
- `approvals list|approve ID --consent H|deny ID`
- `sessions list|inspect ID|undo ID --consent ID`
- `evidence list|verify ID|export ID`
- `test smoke|integrations|hardware|models|jury`
- `demo` — démonstration scriptée en lecture seule, terminée par l’export d’une preuve, sans matériel (`judge demo` est l’ancien nom et fonctionne toujours).
- `serve [--port 18765] [--headless]` — serveur au premier plan, arrêt propre sur SIGINT/SIGTERM.
- `agent start [--port 9876]` — écoute de l’agent Bridge, arrêt propre.
- `install-page [--minutes 30] [--port 8790] [--ip ADDR] [--no-agent]` — page d’installation sur le réseau local : ouvrez son adresse sur un nouvel appareil ; elle reconnaît la plateforme à partir du navigateur et propose l’agent ou le Companion correspondant ; elle affiche l’adresse, un QR code dans le terminal et chaque visite. Voir [INSTALL_PAGE.md](INSTALL_PAGE.fr.md).

## Mode client

`--server http://127.0.0.1:PORT` envoie les appels avec état à un serveur en cours
d’exécution au lieu de créer un nouveau cœur en processus. Utilisez ce mode lorsque
l’interface graphique et la CLI doivent partager l’état en direct (approbations en
attente, workflows en cours).

## IA connectée (aucun modèle payant intégré)

OpenBridge ne fournit aucun modèle payant ; l’ancien niveau hébergé, `--spend` et
les options de crédit ou de budget ont disparu. Les niveaux de modèle sont `AUTO`,
`LOCAL-FAST`, `LOCAL-QUALITY` et `CUSTOM` (l’IA que vous avez connectée avec
`ai add` ; les anciens noms `CLOUD-*` correspondent à `CUSTOM`). Les clés vont dans
le coffre de secrets du système d’exploitation (`--store-key`, saisie masquée) ou
dans une variable d’environnement (`--api-key-env`), jamais dans un argument de la
CLI. Un fournisseur qui n’est pas sur ce PC nécessite
`--consent ALLOW-REMOTE` (alias `ALLOW-CLOUD`). Voir [AI_PROVIDERS.md](AI_PROVIDERS.fr.md).

## Pont Home Assistant

- `ha connect --url URL [--store-token | --token-env VAR]` — relier une instance Home Assistant ; le jeton va dans le coffre du système ou dans une variable d’environnement, jamais dans les arguments.
- `ha status` — vérifier la liaison et compter les appareils par domaine.
- `ha devices` — lister les appareils, leurs actions autorisées et les refus de politique.
- `ha do ENTITY ACTION [--value N] --consent ALLOW` — exécuter une action par le même passage contrôlé que l’application (consentement, relecture, reçu).
- `ha disconnect` — oublier l’URL et le jeton stocké.

Voir [Pont Home Assistant](HOME_ASSISTANT.fr.md).

## Kit d’intégration partenaire

- `partner new NAME [--category C] [--title T] [--from-openapi FILE] [--dry-run]` — génère un adaptateur, un émulateur, une entrée de graphe, des tests qui passent et une liste de contrôle ; n’écrase jamais de fichiers. Avec `--from-openapi`, les réglages, commandes, refus et tests proviennent de la description OpenAPI 3 de l’appareil (mêmes règles que la [page d’intégration](https://toskaman.github.io/openbridge/integrate.html)).

Voir [Intégrer votre appareil](INTEGRATE_YOUR_DEVICE.fr.md).

## Apprentissage, nouvelles fonctions et liens

| Commande | Ce qu’elle fait |
|---|---|
| `openbridge ha say "TEXT" [--consent ALLOW] [--lang auto|en|fr] [--intent-model M] [--endpoint URL]` | Demande en langage naturel (français, anglais américain ou britannique) comprise par le modèle propre à OpenBridge, contrôlée par le filtre de sécurité, exécutée sur Home Assistant et relue ; sans `--consent ALLOW`, elle affiche seulement le plan. Les liens sont créés sans approbation |
| `openbridge ha soak --cycles N --consent ALLOW [--include-covers] [--seed S]` | Long test réel de chaque action autorisée ; chaque changement est annulé |
| `openbridge learn report [--summary]` | Ce qu’OpenBridge a appris sur chaque appareil |
| `openbridge learn reset --consent ALLOW` | Oublier tout ce qui a été appris |
| `openbridge create suggest [--limit N]` | Fonctions inter-appareils construites à partir de capacités prouvées |
| `openbridge links add --when E --state S --then E --action A [--value V] [--title T] [--cooldown S]` | Proposer un lien (inactif jusqu’à approbation) |
| `openbridge links approve ID --consent ALLOW` | Autoriser un lien à agir |
| `openbridge links list` / `remove ID` | Gérer les liens |
| `openbridge links watch [--seconds N] [--interval S]` | Exécuter le moteur de liens sur les états en direct |
| `openbridge skills list` / `show ID` / `remove ID` | Compétences enregistrées (fonctions qui s’exécutent sans modèle d’IA) |
| `openbridge skills export [ID ...] --out FILE` / `import FILE` | Partager des compétences sous forme de fichier signé ; les imports arrivent sans approbation |
| `openbridge skills approve ID --consent ALLOW` | Autoriser une compétence à agir ; toute modification ultérieure annule l’approbation |
| `openbridge skills run ID` | Exécuter maintenant une compétence approuvée, par le passage contrôlé et la relecture habituels |
| `openbridge skills packs [--lang en\|fr]` / `pack-show ID` | Packs de compétences prêts à l’emploi, toutes marques |
| `openbridge skills install-pack ID [--map ROLE=ENTITY ...] [--lang en\|fr]` | Installer un pack sur vos appareils ; ses compétences arrivent sans approbation |
| `openbridge skills pack-check FILE` | Vérifier un pack partenaire et afficher son SHA-256 pour relecture |
| `openbridge quality status` / `enable --consent ALLOW` / `disable [--forget]` | Rapports de qualité par modèle et micrologiciel d’appareil : désactivés par défaut, jamais envoyés |
| `openbridge quality report [--month YYYY-MM] [--markdown FILE]` | Taux de réussite, latences p95 et régressions de micrologiciel du mois |
| `openbridge quality export [--month YYYY-MM] --out FILE` | Un fichier que vous pouvez choisir de partager (compteurs uniquement, aucune donnée identifiante) |
| `openbridge quality merge FILE... [--markdown FILE]` | Pour un fabricant d’appareils : fusionner les fichiers envoyés par les propriétaires dans un rapport mensuel |

Voir [Des appareils qui apprennent et se parlent](DEVICE_LEARNING.fr.md), [Compétences](SKILLS.fr.md) et [Packs de compétences](SKILL_PACKS.fr.md).

## Lunettes

| Commande | Ce qu’elle fait |
|---|---|
| `openbridge glasses run --link studio\|ble\|phone\|none [--glasses "ENGO 3"] [--mirror] [--site] [--seconds N] [--offline] [--takeover]` | Lancer le hub des lunettes : menus, messages du téléphone, TV, aspirateur, voix |
| `openbridge glasses run ... --sport run\|ride\|hike [--gpx FILE] [--workout 6x400@4:15] [--max-hr N] [--simulate M/S]` | Démarrer une séance de sport : tableau de bord, navigation, intervalles ; `--simulate` déplace une position fictive le long du GPX |
| `openbridge glasses grant --allow tv_remote,tv_apps,tv_power,vacuum --consent ALLOW` / `revoke` | Ce que les lunettes peuvent exécuter sur un geste ou une commande vocale |
| `openbridge glasses set [--rotate on\|off] [--privacy full\|sender\|off] [--apps ...] [--lang auto\|fr\|en] [--hud-lang follow\|fr\|en] [--units metric\|imperial]` | Orientation de l’affichage, confidentialité des messages, applications autorisées, langue, langue des lunettes, unités |
| `openbridge glasses preview [--out DIR] [--glasses MODEL]` | Chaque écran en PNG et une planche de contact |
| `openbridge glasses press EVENT` / `notify --app A --from F --text T` / `say TEXT` / `status` | Piloter un hub en cours d’exécution |

Voir [Lunettes ENGO](GLASSES.fr.md).
