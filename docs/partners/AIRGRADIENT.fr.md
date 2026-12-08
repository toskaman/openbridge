> **Français** · [English](AIRGRADIENT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# AirGradient × OpenBridge

<p align="center">
  <a href="https://www.airgradient.com"><img src="../assets/readme/partner-airgradient.svg" width="100%" alt="Partenaire matériel officiel : AirGradient, kit AirGradient ONE Indoor Monitor I-9PSL"></a>
</p>

**[AirGradient](https://www.airgradient.com)** est un partenaire matériel d’OpenBridge. AirGradient fabrique des capteurs de qualité de l’air open source : conceptions matérielles ouvertes, firmware ouvert et API locale documentée directement sur le capteur.

| Matériel | Rôle dans OpenBridge |
|---|---|
| **[AirGradient ONE Indoor Monitor I-9PSL (kit)](https://www.airgradient.com/shop/#!/AirGradient-ONE-Indoor-Monitor-I-9PSL-Kit/p/594725501)** | Capteur intérieur sur ESP32-C3 : PM1 / PM2,5 / PM10, indices CO₂, COV et NOx, température et humidité, avec écran OLED et barre LED. Objectif : faire de la qualité de l’air une source qu’OpenBridge lit sur le réseau local et transforme en alertes et automatisations approuvées par le propriétaire. |

## Ce que nous construisons

1. **Découverte et mesures.** Trouver le capteur sur le réseau local (il s’annonce en mDNS) et lire ses valeurs actuelles depuis son API locale (`/measures/current`), sans compte cloud.
2. **La qualité de l’air sur chaque écran.** Afficher les mesures sur la TV, la montre, le téléphone ou les lunettes ENGO, et sous forme de boutons ou de lignes d’état dans les [contrôles personnalisés](../CUSTOM_CONTROLS.fr.md).
3. **Alertes et automatisations, avec consentement.** Par exemple un rappel sur la montre quand le CO₂ monte, ou l’aspirateur robot et un purificateur programmés selon les particules fines. Chaque action passe toujours par l’approbation et la relecture.
4. **Lecture seule par défaut.** Modifier les réglages du capteur (barre LED, affichage, calibration) reste hors périmètre tant que ce n’est pas testé sur l’appareil réel et demandé.

## État

| Étape | État |
|---|---|
| Partenariat conclu | Fait, 25 novembre 2026 |
| AirGradient ONE (kit I-9PSL) reçu et assemblé | Prévu |
| Adaptateur d’API locale et dossier de preuve sur le capteur réel | Prévu |
| Entrée dans le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) | Inscrit comme partenaire ; les lignes de test ne sont ajoutées qu’une fois une exécution sur le capteur réel réussie |

Comme pour chaque appareil, rien n’est revendiqué avant d’être vérifié sur le matériel réel. Les valeurs d’exemple montrées dans les illustrations sont étiquetées comme exemples.

## Ce à quoi OpenBridge s’est engagé

Ces engagements sont suivis dans [partners.json](partners.json) et vérifiés en CI ([COMMITMENTS.md](COMMITMENTS.fr.md)), afin qu’ils ne puissent pas disparaître silencieusement.

1. **Crédit partenaire.** AirGradient est inscrit comme partenaire matériel dans la section partenaires du README, avec des liens vers airgradient.com et vers la page produit du kit AirGradient ONE I-9PSL.
2. **Crédit dans le dépôt et les rapports.** AirGradient est crédité dans le [README](../../README.fr.md), le [guide d’installation](../QUICKSTART.fr.md), le [rapport de compatibilité matérielle](../HARDWARE_TEST_MATRIX.md) et sur le site du projet.

## Contact

info@lepcpro.fr (anglais ou français).
