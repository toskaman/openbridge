> **Français** · [English](IMPROVEMENTS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Shelly H&T Gen3 — Backlog d’améliorations et d’optimisations

<p align="center">
  <a href="https://sawatell.shop/"><img src="../../assets/readme/partner-sawatell.svg" width="100%" alt="Partenaire matériel officiel : Sawatell, capteur de température et d’humidité Shelly H&amp;T Gen3"></a>
</p>

Ce backlog liste le travail qui rendrait l’intégration du Shelly H&T Gen3 plus rapide, plus fiable et plus simple
à exploiter sur le banc de test Sawatell. Il s’adresse au mainteneur et à Sawatell : chaque élément dit pourquoi il
compte, comment l’accepter, et ce qui est volontairement hors périmètre.

Aucun élément ici n’est une promesse de date. Un élément passe à `done` seulement après l’exécution du contrôle
d’acceptation.

## Comment utiliser ce backlog

- **Un élément, un changement.** Gardez l’adaptateur en lecture seule par défaut.
- **La preuve d’abord.** Un élément de banc est terminé quand une commande reproductible, un journal et une date existent.
- **Ne jamais cacher une limite.** Si une optimisation rend une valeur moins certaine, elle est refusée.
- **Mettre à jour ce fichier et le guide ensemble.** Un nouveau comportement sans documentation n’est pas terminé.

## Priorité et statut

| Priorité | Signification |
|---|---|
| **P0** | Nécessaire à l’objectif du banc Sawatell : cadence de 5 minutes et collecte locale |
| **P1** | Fort gain de fiabilité ou de preuve, risque faible |
| **P2** | Optimisation utile, aucun blocage actuel |
| **P3** | Agréable à avoir, à revoir après la campagne de banc |

| Statut | Signification |
|---|---|
| `proposed` | Décrit, pas commencé |
| `in progress` | En cours d’implémentation ou de mesure |
| `done` | Contrôle d’acceptation réussi, avec un lien vers le dossier |
| `rejected` | Ne sera pas fait ; la raison est écrite ici |

## Validation sur le banc

| ID | Priorité | Amélioration | Pourquoi c’est important | Contrôle d’acceptation |
|---|---|---|---|---|
| SHELLY-01 | **P0** | Capture de cadence de 60 minutes sur alimentation USB-C | Prouve l’intervalle de 5 minutes convenu au lieu de le supposer | ≥10 remontées, médiane 300 s ± 10 %, écart maximal ≤ 600 s, aucune valeur inventée ; fichier de preuve + entrée au registre |
| SHELLY-02 | **P0** | Exécution sur un vrai broker Mosquitto pour MQTT Gen3 | MQTT est le collecteur fiable pour un capteur qui dort ; il n’est aujourd’hui validé que sur émulateur | Broker 2.x, capteur qui publie, topics retenus et live analysés, capture d’une heure, aucun secret dans les journaux |
| SHELLY-03 | **P1** | Capture BTHome v2 réelle | Le BLE passif est le seul chemin sans réseau et sans mise en service Wi-Fi | Capture avec un sniffer BLE ou un relais téléphone ; champs cohérents avec HTTP dans la tolérance du capteur ; cas chiffré signalé, pas deviné |
| SHELLY-04 | **P1** | Soak veille/réveil de 24 heures | Détecte la croissance du cache, la dérive des dates et les échecs de reconnexion qu’une heure cache | 24 h, mémoire bornée, chaque lecture fraîche ou honnêtement datée, zéro exception |
| SHELLY-05 | **P2** | Contrôle des remontées sur seuil en mode pile | Les remontées sur seuil et la remontée périodique de 2 heures relèvent du mode pile, pas de la cadence USB | USB débranché, un franchissement de seuil produit une remontée et la remontée périodique arrive toujours |

## Collecteur et adaptateur

| ID | Priorité | Amélioration | Pourquoi c’est important | Contrôle d’acceptation |
|---|---|---|---|---|
| SHELLY-06 | **P1** | Lecture HTTP à vol unique | Deux sondeurs ne doivent pas ouvrir deux connexions vers un capteur réveillé peu de temps | Des appels `facts()` simultanés partagent une requête ; une seule socket s’ouvre ; les tests couvrent les deux appelants |
| SHELLY-07 | **P1** | Prouver sur matériel le chemin réversible de l’unité d’affichage | Le guide nomme `temperature_unit` (C/F), mais l’appel et son comportement sur l’appareil restent à tester | Une exécution matérielle réelle avec relecture et annulation exacte ; captures et firmware consignés |
| SHELLY-08 | **P2** | Sondage adaptatif aligné sur les fenêtres de réveil | Sonder toutes les 30 s consomme des requêtes pendant que le capteur dort | Après une expiration, reculer et ajouter un jitter ; le nombre de requêtes baisse, la capture de cadence réussit toujours |
| SHELLY-09 | **P2** | Réutilisation de connexion HTTP | Le keep-alive peut réduire la latence dans une fenêtre de réveil courte | Mesurer p50/p95 avec et sans réutilisation ; ne garder qu’un gain mesuré, avec un test |
| SHELLY-10 | **P2** | Déduplication entre transports | HTTP et MQTT peuvent rapporter deux fois la même observation dans un instantané du graphe | Même valeur et même date produisent une observation ; les tests couvrent les deux ordres de source |
| SHELLY-11 | **P2** | État « pile non mesurée » | `0 %` et `0,01 V` sur USB peuvent ressembler à une pile vide | Quand l’alimentation externe est présente et la pile non mesurable, exposer un état clair ; les valeurs brutes restent disponibles |
| SHELLY-12 | **P2** | TTL déduit de la cadence mesurée | Une fenêtre fixe de 15 minutes peut être trop courte ou trop longue sur une autre unité | Le TTL dérive de la médiane observée, borné et documenté ; aucun changement sans exécution de cadence |
| SHELLY-13 | **P3** | Découverte IPv6 seule et lecture link-local | La découverte mDNS filtre les instances IPv6 seules ; la lecture HTTP directe en IPv6 link-local n’est pas testée | Une instance IPv6 seule est exposée ou signalée comme non prise en charge ; une lecture link-local garde le même garde-fou d’hôte |

## CI/CD et preuves

| ID | Priorité | Amélioration | Pourquoi c’est important | Contrôle d’acceptation |
|---|---|---|---|---|
| SHELLY-14 | **P1** | Tâche de banc nocturne qui s’ignore proprement | La CI doit tourner quand le capteur est présent et réussir honnêtement quand il ne l’est pas | La tâche détecte le capteur, lance lecture + smoke de cadence, écrit un reçu ; l’absence donne `SKIPPED`, pas un faux succès |
| SHELLY-15 | **P1** | Générateur de reçu de cadence | Un tableau en prose ne s’audite pas | Une commande écrit JSON + Markdown avec dates, écarts, firmware, commit et résultat ; lié depuis les preuves |
| SHELLY-16 | **P2** | Contrôle de fraîcheur des lignes émulateur | D’anciennes lignes « SIMULATED_VERIFIED » peuvent sembler périmées après un changement de firmware | Un contrôle liste les lignes validées sur émulateur de plus de 90 jours ; aucun changement de statut automatique |
| SHELLY-17 | **P2** | Rapport de banc en une commande | Le rapport partenaire est aujourd’hui assemblé à la main | La commande produit un résumé Markdown daté depuis le registre et les reçus, sans donnée privée |

## Observabilité

| ID | Priorité | Amélioration | Pourquoi c’est important | Contrôle d’acceptation |
|---|---|---|---|---|
| SHELLY-18 | **P2** | Journal de lecture structuré | Déboguer la veille et les erreurs d’analyse demande la source, l’âge et le statut | Une ligne JSON par lecture : transport, statut, âge, durée ; aucune adresse, aucun id, aucun secret |
| SHELLY-19 | **P2** | Compteurs de lectures, veilles et erreurs d’analyse | Une hausse silencieuse des expirations est invisible aujourd’hui | Compteurs exposés dans la surface de statut existante ; les tests couvrent les incréments et la remise à zéro |

## Sécurité

| ID | Priorité | Amélioration | Pourquoi c’est important | Contrôle d’acceptation |
|---|---|---|---|---|
| SHELLY-20 | **P1** | Entrée du modèle de menaces pour la mise en service BLE | Le seul chemin qui change le réseau mérite sa propre revue | L’entrée couvre qui peut la lancer, ce qui est écrit, le rejeu et ce qui est journalisé ; revue consignée |
| SHELLY-21 | **P2** | Revue de durée de vie du mot de passe | Le mot de passe traverse une liaison BLE une fois, mais la durée de vie du tampon n’est pas spécifiée | La revue confirme qu’aucune copie ne survit à l’appel ; note ajoutée à la section sécurité |
| SHELLY-22 | **P2** | Ligne d’audit de mise en service | Le propriétaire doit voir que la mise en service a eu lieu, sans le secret | Enregistrement local : date, résultat, SSID omis ou haché ; aucun champ mot de passe |

## Documentation et expérience partenaire

| ID | Priorité | Amélioration | Pourquoi c’est important | Contrôle d’acceptation |
|---|---|---|---|---|
| SHELLY-23 | **P2** | Fiche rapide d’une page | Un opérateur de banc a besoin des cinq commandes sans lire tout le guide | PDF A4, anglais et français, généré depuis le guide, vérifié en CI |
| SHELLY-24 | **P2** | Photos du banc avec crédit Sawatell | Une page partenaire avec un vrai banc est plus convaincante | Photos prises avec accord écrit, créditées, sans adresse LAN ni mot de passe visible |
| SHELLY-25 | **P3** | Courte vidéo d’installation | Montre le réveil `SEt` et la première lecture en moins de deux minutes | Vidéo sous-titrée, liée depuis le guide, aucun secret à l’écran |

## Non prévu

| Élément | Raison |
|---|---|
| Mise à jour firmware ou OTA via OpenBridge | Hors politique de sécurité ; le propriétaire met à jour le capteur avec les outils Shelly |
| Écriture des réglages Wi-Fi, MQTT ou cloud depuis l’adaptateur | L’adaptateur reste en lecture seule ; la mise en service Wi-Fi est la commande opt-in séparée |
| Intégration Shelly Cloud | OpenBridge est local-first ; un compte cloud n’est pas nécessaire |
| Réglage de la durée de vie de la pile | Le banc utilise l’alimentation USB-C ; le comportement sur pile est observé, pas optimisé |
| Sonder plus vite que l’intervalle de remontée | Cela renvoie des expirations, pas des données plus fraîches, et gaspille les fenêtres de réveil |

## Définition de terminé

Un élément est `done` quand tout ce qui suit est vrai :

1. Le changement est fusionné avec des tests qui échouent sans lui.
2. Le contrôle d’acceptation a tourné et sa sortie est liée ici.
3. Une affirmation matérielle réelle a un fichier de preuve et une entrée `DEVICE_EVIDENCE.json`.
4. Les guides anglais et français sont mis à jour dans le même changement.
5. Aucun secret, identifiant brut d’appareil ou adresse LAN privée n’apparaît dans un journal, un document ou un reçu.

## Documents liés

- [Guide d’intégration complet](README.fr.md)
- [Plan de banc Sawatell](../sawatell/BENCH_PLAN.fr.md)
- [Sawatell × OpenBridge](../SAWATELL.fr.md)
- [Registre des preuves](../../DEVICE_EVIDENCE.json)
