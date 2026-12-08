> **Français** · [English](BENCHMARK.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Un benchmark d’interopérabilité neutre

Les fabricants d’appareils sont mesurés avec la même méthode, en public, et les résultats sont publiés tels que
mesurés. Personne ne paie pour un résultat, et personne ne peut l’opposer : un fabricant peut y répondre à côté des
chiffres et demander une nouvelle exécution après un correctif.

## Ce qui est mesuré

Par appareil, par action, sur du vrai matériel (une exécution sur émulateur est signalée séparément et jamais
classée) :

| Métrique | Méthode |
|---|---|
| **Réussite de la relecture** | part des actions que l’appareil a réellement effectuées, relues indépendamment (vérifiées / tentées) |
| **Latence** | p50 et p95, de la commande à la relecture qui la confirme |
| **Undo exact** | part des changements réversibles restaurés à l’état précédent exact |
| **Échec honnête** | un appareil qui acquitte mais n’agit pas doit être signalé comme non fait (jamais « fait ») |
| **Refus** | actions interdites (déverrouillage, firmware, alarmes…) refusées avant tout envoi : doit être 100 % |
| **Récupération** | comportement après un redémarrage de l’appareil, du réseau ou d’OpenBridge en cours d’action |
| **Soak** | la même chose sur une longue durée (des centaines de cycles), pour détecter dérives, fuites et limites de débit |

## Comment cela se déroule

- Appareils Home Assistant : `openbridge ha soak --cycles N --consent ALLOW --entity ...` modifie chaque appareil
  listé et annule chaque changement, en enregistrant les reçus ; `openbridge learn report` donne les latences.
- Appareils intégrés avec le kit : les tests générés tournent contre le vrai transport, puis le soak.
- Firmware dans le temps, sur plusieurs foyers : [rapports qualité](../QUALITY_REPORTS.fr.md), sur opt-in.

Chaque exécution enregistre le commit, l’appareil, le firmware, l’environnement et les reçus bruts. La méthode et
chaque résultat vivent dans ce dépôt, donc chacun peut les rejouer. Résultats existants : [benchmark/](../benchmark/STATUS.md)
pour les modèles de planification, [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json) pour les appareils.

## Ce qu’un fabricant reçoit

L’exécution sur son appareil, les données brutes, un court rapport et un droit de réponse. Avec une formule
partenaire, une exécution à chaque version ; en service seul, une exécution ponctuelle (voir [Formules](PLANS.fr.md)).
