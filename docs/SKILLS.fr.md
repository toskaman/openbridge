> **Français** · [English](SKILLS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Les skills que l’IA crée, et qui continuent de fonctionner sans elle

L’IA d’OpenBridge n’est nécessaire **qu’une fois** : pour transformer une phrase en nouvelle fonctionnalité. Après
validation par le propriétaire, la fonctionnalité devient une **recette** enregistrée qui s’exécute sans aucun modèle
d’IA : depuis le PC, depuis un bouton d’un appareil appairé, selon un horaire, ou lorsqu’un autre appareil change
d’état. Elle peut être exportée dans un fichier puis importée sur une autre installation.

> **État (23 nov. 2026) :** la bibliothèque est implémentée, testée et raccordée : ligne de commande
> (`openbridge skills ...`), [packs de skills](SKILL_PACKS.fr.md), application (Workflows → Skills enregistrés :
> approuver, exécuter, activer / désactiver, supprimer), boutons sur les appareils appairés (recettes manuelles
> approuvées envoyées à une montre, un téléphone ou une TV) et boucle serveur
> (`src/runtime/skill_service.py` : ticks d’état depuis Home Assistant toutes les 15 s, horaires chaque minute).
> Voir [Étapes suivantes](#étapes-suivantes) pour ce qui reste à faire.

## D’une phrase à un skill

```text
"When the TV starts playing, dim the living room to 20 % and switch off the desk lamp"
        │  AI (once): sentence → recipe proposal, checked against the typed catalog
        ▼
{ trigger: TV becomes "playing",
  steps:   [ living room light → set_brightness 20, desk lamp plug → turn_off ] }
        │  owner approves (exactly this recipe; any later edit voids the approval)
        ▼
runs forever without a model: Executor → consent → read-back → receipt
```

D’où viennent les propositions :

| Origine | Comment |
|---|---|
| `ai` | le modèle de commandes transforme une demande en recette (le modèle dédié est en cours d’entraînement ; voir [le modèle](#le-modèle-dédié)) |
| `suggestion` | `openbridge create suggest` combine les capacités que chaque appareil a **prouvées** (apprentissage des appareils) en idées inter-appareils, puis `Library.from_suggestion()` |
| `owner` | écrite ou modifiée à la main |
| `import` | un fichier de skills venu d’une autre installation, toujours non approuvé à l’arrivée |

## Ce que peut faire une recette

- **Déclencheurs :** manuel (un bouton ou une commande), un changement d’état d’appareil (sur front uniquement, par
  exemple la TV qui passe à `playing`), ou une heure (`07:15` les jours choisis).
- **Étapes :** de 1 à 8 actions typées sur des appareils connus, à partir d’une liste fixe : faits d’appareil,
  actions Home Assistant et leur annulation, commandes d’aspirateur robot, réveil et mise en veille de TV, actions
  d’appareil Android, ouverture d’une URL ou changement de fond d’écran sur un PC, consoles rétro. **Jamais** de
  commande libre, de tâche PC ou de transfert de fichier.
- **Garde-fous :** une exécution s’arrête à la première étape non vérifiée ; les déclencheurs automatiques ont un
  délai de refroidissement de 30 s, un plafond de 20 exécutions par heure et une protection contre les chaînes (un
  appareil qu’un skill vient de modifier ne peut pas déclencher un autre skill pendant 10 s, pour que deux skills ne
  se renvoient pas la balle).

## Utiliser les skills ailleurs que sur le PC

| Où | Aujourd’hui | Comment |
|---|---|---|
| **Ce PC** | ✅ | `Library.run()`, `tick()` pour les déclencheurs d’état, `run_due()` une fois par minute pour les horaires |
| **Un bouton sur la montre, le téléphone ou la TV** | ✅ | `Library.buttons()` liste les skills manuels approuvés sous la forme `{control_id, label}` ; `RemoteControls.set_skill_controls()` les envoie par le canal signé et un appui exécute `Library.run(actor='relay:<id>')`, au plus une fois par appui. |
| **Une autre installation OpenBridge** | ✅ | `export()` → fichier signé `openbridge-skills/1` → `import_bundle()` avec une table d’appareils ; les skills importés sont non approuvés |
| **Depuis l’extérieur du domicile** | ✅ avec un maillage privé | voir ci-dessous |
| **Sans aucun PC** (un téléphone exécute les skills) | concept | [OpenBridge sans PC](concepts/PC_LESS_OPENBRIDGE.md) : une recette est une donnée simple avec des étapes typées, ce qui la rend portable vers un client téléphone |

## Utiliser OpenBridge par Internet

Le serveur OpenBridge reste sur le PC du propriétaire, avec son modèle. Pour y accéder depuis l’extérieur :

1. **Recommandé : un maillage WireGuard tel que Tailscale.** Installez-le sur le PC et sur le téléphone, la montre
   ou l’ordinateur portable. Les appareils se voient sur des adresses privées `100.x.y.z`, chiffrées de bout en bout,
   **sans aucun port ouvert** sur le routeur. OpenBridge traite le maillage comme le réseau local (les adresses
   `100.64.0.0/10` et les noms `*.ts.net` sont acceptés, par exemple pour un Home Assistant joint via le maillage).
2. **Ne redirigez jamais** un port du routeur vers le serveur OpenBridge ou vers BridgeWindows : la liaison
   BridgeWindows v4 est authentifiée mais non chiffrée, et l’API locale est conçue pour la boucle locale.
3. Un relais public (le « OpenBridge Server » du concept sans PC) est une étape ultérieure : identité, rendez-vous et
   relais chiffré de bout en bout pour les appareils qui ne peuvent pas rejoindre un maillage.

## Le modèle dédié

Aujourd’hui, OpenBridge utilise des modèles locaux généralistes (Llama 3.2 3B, Qwen 2.5) derrière une porte typée
stricte. Un modèle dédié, entraîné sur les propres commandes d’OpenBridge (français et anglais, style parlé, fautes
de frappe), est en cours d’entraînement (`dev/ai_training/`). Le test qui compte est un ensemble de demandes écrites à
la main que le modèle ne voit jamais pendant l’entraînement (`dev/ai_training/novel_test.py`). Son rôle passera de
« choisir un skill » à « proposer une recette ».

## Étapes suivantes

1. Fait : `openbridge skills list | show | approve | run | remove | export | import`, les [packs de skills](SKILL_PACKS.fr.md)
   prêts à l’emploi (`skills packs | install-pack`), et `create suggest --save [N]` (toutes les idées, ou une par son
   numéro, enregistrées comme propositions non approuvées).
2. Fait : section Skills de l’application (Workflows → Skills enregistrés : propositions à approuver, exécutions et
   reçus, activer / désactiver), `GET /api/v2/library`, `POST /api/v2/library/approve|run|enable|remove`.
3. Fait : boutons de télécommande liés aux skills (identifiants de contrôle `skill-…` →
   `Library.run(actor='relay:<id>')`, `RemoteControls.set_skill_controls`,
   `POST /api/v2/remote_controls/skills`, au plus une fois par appui).
4. Fait : `SkillService` alimente `tick()` depuis Home Assistant toutes les 15 s et appelle `run_due()` chaque minute ;
   un tick est ignoré, jamais deviné, lorsque la source d’état est indisponible.
5. Le modèle propose des recettes, et plus seulement des skills isolés (`links.create` et demandes à plusieurs étapes).
