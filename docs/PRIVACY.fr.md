> **Français** · [English](PRIVACY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Note de confidentialité

**Version courte : par défaut, rien ne quitte votre réseau.** OpenBridge tourne sur votre propre machine, parle à vos appareils via votre réseau local, l’USB ou le Bluetooth, et conserve ses enregistrements sur votre disque.

## Ce qui reste local

| Donnée | Où elle réside |
|---|---|
| Vos demandes (saisies ou vocales) | Traitées sur votre PC par les modèles d’IA locaux. Les clips vocaux sont transcrits sur le PC. |
| L’inventaire des appareils (ce qui a été découvert et ce que chaque appareil peut faire) | Stocké sur votre PC. |
| Reçus, approbations et journaux de preuves | Stockés sur votre PC, dans le dossier de données OpenBridge. |
| Clés d’appairage des Companion téléphone, TV et montre | Sur votre PC et sur l’appareil appairé. Révoquer un appairage supprime la clé. |

OpenBridge ne contient **aucune télémétrie, aucun outil d’analyse et aucun rapport de crash**. Il ne contacte aucun serveur de l’éditeur.

Les **rapports qualité** sont la seule exception facultative à « rien n’est compté », et ils n’envoient toujours rien. Ils sont désactivés tant que vous n’exécutez pas `openbridge quality enable --consent ALLOW`. Ils comptent alors, par mois, par modèle d’appareil et par firmware, la fréquence de réussite de chaque action et sa durée. Aucun nom d’appareil, de pièce, d’identifiant, de valeur ni d’horodatage exact n’est conservé. Vous pouvez exporter un mois dans un fichier et choisir de le partager avec un fabricant ; vous pouvez désactiver les rapports et les effacer à tout moment (`openbridge quality disable --forget`). Voir [Rapports qualité](QUALITY_REPORTS.fr.md).

## Quand quelque chose quitte votre machine

Uniquement dans ces cas, et uniquement parce que vous l’avez demandé :

- **Vous connectez manuellement une IA ou une API distante** (par exemple OpenRouter, ou un serveur de modèles sur un autre ordinateur). Votre demande est alors envoyée à l’adresse que vous avez déclarée, et uniquement à cette adresse. OpenBridge demande votre consentement pour chaque demande envoyée à une IA qui n’est pas sur ce PC. Voir [Connecter votre propre IA](AI_PROVIDERS.fr.md).
- **Vous téléchargez vous-même des modèles ou des mises à jour**, depuis la source que vous choisissez.
- **Vous envoyez un fichier de rapport qualité** que vous avez exporté vous-même. OpenBridge ne l’envoie jamais.
- **Un appareil que vous contrôlez parle au cloud de son propre fabricant.** Cela concerne l’appareil et son fabricant ; OpenBridge privilégie les protocoles locaux chaque fois que l’appareil les propose.

## Partenaires et documents confidentiels

Lorsqu’un partenaire partage de la documentation, des SDK, des firmwares ou des données de test sous NDA, ces éléments restent **hors du dépôt public**. Seul ce que le partenaire approuve est publié : code d’adaptateur, résultats de test et rapport de compatibilité. Les données du partenaire ne servent jamais à autre chose que l’intégration pour laquelle elles ont été partagées.

## Le RGPD

Qui est responsable de quoi, quels fichiers contiennent quoi et comment les effacer : [Données personnelles et RGPD](GDPR.fr.md).

## Questions

Écrivez à **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Privacy)**. Les problèmes de sécurité suivent la [politique de sécurité](../.github/SECURITY.fr.md).
