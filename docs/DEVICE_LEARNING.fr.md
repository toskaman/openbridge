> **Français** · [English](DEVICE_LEARNING.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Des appareils qui apprennent et se parlent

OpenBridge apprend désormais de chaque action qu’il exécute, suggère de nouvelles fonctionnalités construites uniquement à partir de ce que votre maison a
prouvé, et permet à un appareil d’en déclencher un autre, via la même porte de consentement et de relecture que tout le reste.

## 1. Apprentissage : `openbridge learn report`

Chaque reçu (vérifié, bloqué, échoué, avec sa latence) est intégré à un profil par appareil :
taux de réussite, latence p50/p95, états observés, plages de valeurs. Une action est **prouvée** dès qu’elle a été exécutée au moins 3 fois
avec 80 % ou plus de relectures vérifiées. Les clés d’appareil sont dérivées des identifiants pseudonymisés, donc ce
qu’OpenBridge apprend survit aux redémarrages. Stocké localement dans `%LOCALAPPDATA%\OpenBridge\device_learning.json` ;
`openbridge learn reset --consent ALLOW` l’efface.

## 2. Nouvelles fonctionnalités : `openbridge create suggest`

OpenBridge combine des capacités prouvées en fonctionnalités multi-appareils (mode Cinéma, Entracte, Silence pendant
le nettoyage, Départ de la maison, Extinction des lumières…). Une suggestion est de confiance **élevée** lorsque l’état déclencheur a réellement été
observé sur cet appareil. Rien n’est créé automatiquement.

## 3. Liens : des appareils qui se parlent

```
openbridge links add --when media_player.living_room --state playing \
                     --then light.ceiling_lights --action set_brightness --value 20 --title "Cinema mode"
openbridge links approve LINK_ID --consent ALLOW
openbridge links watch --seconds 60
```

Un lien ne se déclenche que sur un vrai changement d’état (jamais sur le premier instantané), uniquement après approbation, et chaque déclenchement est
une action typée normale : consentement, liste d’autorisation, relecture, reçu. Garde-fous : temps de recharge par lien, plafond par heure, et
garde de chaîne (une action causée par un lien ne peut pas déclencher un autre lien pendant 10 s), donc deux liens ne peuvent jamais boucler.
Seules les primitives réversibles ou inoffensives sont autorisées (`ha_set`, `ha_command`, `tuya_command`, `tv_wake`,
`tv_sleep`) ; les politiques portes, garage et alarmes s’appliquent toujours.

## 4. Test long : `openbridge ha soak`

`openbridge ha soak --cycles 20 --consent ALLOW` exécute chaque action autorisée sur chaque appareil contrôlable, dans un
ordre aléatoire, plusieurs fois, et annule chaque changement. Les volets sont ignorés sauf avec `--include-covers`.

Résultats sur un vrai Home Assistant (appareils de démonstration), le 22 novembre 2026 : [preuve](evidence/device-learning-soak-22nov.md).
