> **Français** · [English](HOME_ASSISTANT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Passerelle Home Assistant

Connectez OpenBridge à votre Home Assistant : les lumières, prises, thermostats, lecteurs multimédias, stores, serrures et robots qu’il connaît déjà rejoignent OpenBridge immédiatement. Cela inclut les appareils Matter, Zigbee et Thread appairés dans Home Assistant. OpenBridge ajoute sa propre couche par-dessus : le consentement pour chaque action, la relecture de l’état avant d’annoncer « c’est fait », l’annulation exacte, les reçus, et des actions refusées quoi qu’il arrive.

> **État de validation :** vérifié sur une vraie instance Home Assistant (image Docker officielle) avec les appareils de démonstration Home Assistant : 13/13 contrôles ([preuve](evidence/home-assistant-real-instance-22nov.md)), plus les tests automatisés contre une API simulée ([`tests/fabric/test_home_assistant.py`](../tests/fabric/test_home_assistant.py)). Les appareils physiques via Home Assistant ne sont pas encore testés.

## Connexion

1. Dans Home Assistant, ouvrez votre profil, puis **Sécurité**, et créez un **jeton d’accès de longue durée**.
2. Sur le PC OpenBridge :

```sh
python -m src.cli ha connect --url http://homeassistant.local:8123 --store-token   # token kept in the Windows vault
python -m src.cli ha status
python -m src.cli ha devices
```

Sous Linux ou macOS, placez plutôt le jeton dans une variable d’environnement : `--token-env OPENBRIDGE_HA_TOKEN`.
Le jeton n’est jamais écrit en clair, jamais journalisé et jamais affiché par une API.

Le simple `http://` n’est accepté que sur votre réseau local ; tout le reste doit utiliser `https://`. Les redirections sont refusées.

## Utilisation

Les appareils Home Assistant apparaissent dans l’application avec le reste de vos appareils, chacun avec ses actions autorisées. Depuis la ligne de commande :

```sh
python -m src.cli ha do light.living_room set_brightness --value 40 --consent ALLOW
python -m src.cli ha do switch.coffee_machine turn_on --consent ALLOW
```

Sans `--consent ALLOW`, rien n’est envoyé.

## Ce qu’OpenBridge peut faire

| Appareil | Actions | Annulation |
|---|---|---|
| Lumières | allumer, éteindre, régler la luminosité, la température de couleur (kelvin), la couleur (teinte 0-360) | exacte : marche/arrêt, luminosité et couleur (température ou teinte) |
| Prises et interrupteurs | allumer, éteindre | exacte |
| Ventilateurs | allumer, éteindre, régler la vitesse (0-100 %) | exacte |
| Thermostats | régler la température cible (7 à 30 °C, dans la plage propre de l’appareil), régler le mode (off, heat, cool, auto, dry, fan_only) | exacte |
| Lecteurs multimédias | allumer, éteindre, régler le volume, couper/rétablir le son, lire, mettre en pause, piste suivante/précédente | exacte pour l’alimentation (lecture / pause reviennent aussi), le volume et le son coupé ; suivante/précédente vérifient que le lecteur est actif |
| Stores et volets | ouvrir, fermer, arrêter | non (mouvement physique) |
| Serrures | verrouiller | non |
| Robots aspirateurs | démarrer, mettre en pause, retour à la base | non |
| Capteurs, alarmes | lecture seule | s.o. |

> **Deux chemins vers un aspirateur Tuya.** Un robot Tuya exposé à la fois nativement et via Home Assistant peut être piloté de deux façons : les skills natives `vacuum.*` (plus l’autorisation `vacuum` des lunettes ENGO, toutes deux via `tuya_command`) et les skills Home Assistant `home.vacuum_start`, `home.vacuum_pause`, `home.vacuum_dock` (via `ha_command`). Dites « vacuum » pour le chemin natif, « robot … » pour le chemin Home Assistant. Choisissez une seule cible par automatisation ou bouton afin que deux chemins ne pilotent jamais le même robot.

## Appareils lents

Une commande n’est « faite » que lorsque Home Assistant relit l’état attendu. Les appareils lents bénéficient d’une fenêtre de relecture plus longue : 20 s pour démarrer un robot aspirateur, 30 s pour le renvoyer à sa base, 20 s pour une serrure, 60 s pour des stores, 10 à 15 s pour les lecteurs multimédias, 6 s pour tout le reste. Lorsqu’OpenBridge a appris qu’un appareil est plus lent (latence du 95e centile), la fenêtre passe au double de cette latence plus une seconde, jusqu’à 90 s. Une action encore non confirmée après sa fenêtre est signalée comme *non vérifiée*, jamais comme faite ; une nouvelle lecture de l’appareil plus tard (`ha.confirm`) peut la confirmer.

## Tester avec vos vrais appareils

Le test de soak modifie des appareils et annule les changements. Sur une vraie maison, **listez les appareils qu’il peut toucher**, et laissez de côté tout ce qui doit rester alimenté (réfrigérateur, congélateur, matériel réseau, dispositifs médicaux) :

```sh
python -m src.cli ha devices                          # entity ids
python -m src.cli ha soak --cycles 5 --consent ALLOW --entity light.desk --entity light.kitchen --entity switch.lamp_plug
```

Première exécution suggérée, et ce qu’il faut renvoyer (la sortie JSON, ou `docs/evidence/` si vous voulez qu’elle soit publiée) :

| Appareil | Pourquoi |
|---|---|
| 1 ampoule Zigbee avec température de couleur | annulation exacte de la luminosité et de la couleur |
| 1 ampoule couleur Zigbee ou Matter | annulation exacte de la teinte / saturation |
| 1 prise Matter ou Wi-Fi **avec une lampe branchée dessus** | marche/arrêt et latence de relecture |
| 1 lecteur multimédia (TV ou enceinte) | lecture / pause après annulation, relecture plus lente |
| 1 thermostat, si vous en avez un | température cible et son annulation |

La sortie indique, par action : exécutions, vérifiées, non vérifiées, taux d’annulation exacte, et `verified_late` (actions plus lentes que leur fenêtre mais confirmées par une seconde relecture ; signe que la fenêtre devrait grandir).

## Prévu : un vrai hôte Home Assistant (ChinaPC W6)

Le partenaire matériel [ChinaPC](partners/CHINAPC.fr.md) a envoyé un mini-PC W6 avec un Sonoff ZBDongle-E, un capteur de porte Zigbee et une prise intelligente Zigbee. Le kit est reçu, mais **le W6 tourne aujourd’hui sous Windows 10, pas sous Home Assistant**. Il doit toujours servir aux premiers appareils physiques testés via Home Assistant : ZHA, puis Zigbee2MQTT, une coupure de courant, puis OpenBridge par-dessus ([plan](https://github.com/toskaman/openbridge/issues/243)). `python -m dev.w6_eval` exécute et journalise chaque phase ([comment](partners/chinapc/W6_REPRODUCIBILITY.md)). État : non exécuté ; rien n’est encore affirmé.

## Ce qu’OpenBridge ne fait jamais

- **Déverrouiller ou ouvrir une porte**, quel que soit le consentement.
- **Bouger une porte de garage ou un portail.**
- **Toucher à un système d’alarme** (armer, désarmer ou déclencher).
- **Lister des caméras, des personnes ou des traceurs d’appareils.** Leur état est une donnée personnelle et OpenBridge n’a aucune action pour eux.
- **Appeler un service qui n’est pas dans le tableau ci-dessus.** Il n’y a pas d’appel de service libre.

## Déconnexion

```sh
python -m src.cli ha disconnect     # removes the URL and the stored token
```

## Matter

Les appareils Matter sont joignables aujourd’hui via l’intégration Matter de Home Assistant. Un contrôleur Matter natif dans OpenBridge est sur la [feuille de route](ROADMAP.fr.md).
