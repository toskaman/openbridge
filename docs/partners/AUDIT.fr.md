> **Français** · [English](AUDIT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Audit d’API et de SDK

Un rapport d’intégrateur sur l’API ou le SDK de votre appareil, écrit par quelqu’un qui vient de l’intégrer : ce qui
fonctionne, ce qui surprend, ce que la documentation ne dit pas, et comment reproduire chaque constat.

## Ce que cela couvre

- **Protocole et transport** : découverte, appairage, authentification, timeouts, limites de débit, reconnexion,
  chemins locaux ou cloud.
- **État et relecture** : chaque changement peut-il être relu ? À quelle vitesse ? Existe-t-il des états que l’API
  ne peut pas rapporter ?
- **Réversibilité** : quels réglages peuvent être restaurés exactement, quelles commandes sont irréversibles.
- **Sécurité et confidentialité** : ce qu’une intégration tierce peut faire alors qu’elle ne devrait pas
  (déverrouillage, firmware, identifiants), quelles données personnelles l’API expose.
- **Lacunes de documentation** : chaque endroit où l’intégrateur a dû deviner, avec la réponse trouvée.
- **Pièges de firmware** : comportements qui ont changé entre versions.
- **Expérience développeur** : temps jusqu’à la première commande, messages d’erreur, qualité du SDK, conditions de
  licence.

## Ce que vous recevez

Un rapport écrit (Markdown ou PDF), un cas de test reproductible par constat (script, émulateur ou trace
enregistrée), une liste de correctifs priorisée, et un émulateur de votre appareil utilisable par votre propre CI.
Les constats confidentiels restent sous NDA et hors du dépôt public (voir [Confidentialité](../PRIVACY.fr.md#partenaires-et-documents-confidentiels)).

## Un exemple

Le [dossier ENGO / ActiveLook](ENGO.fr.md) (19 documents : matériel, protocole BLE et opcodes, fonctionnalités HUD,
émulateur, plan d’intégration, benchmark ergonomique) a été produit ainsi, avant l’arrivée du matériel.

Demandez un devis : [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20API%20audit).
