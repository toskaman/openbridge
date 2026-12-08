> **Français** · [English](README.md)
> Résumé de lecture. Les dossiers techniques complets restent en anglais et font foi.

# ENGO Eyewear × OpenBridge : hub R&D et intégration

Ce hub rassemble les spécifications matérielles, le protocole et les plans d’intégration des lunettes ENGO
(ENGO 1, ENGO 2, ENGO 3, ENGO 3 Titanium) dans OpenBridge. Les documents techniques détaillés sont en anglais ;
cette page donne l’essentiel en français et le chemin vers chaque dossier.

> [!IMPORTANT]
> **État de validation : émulateur + premières sessions sur matériel réel.** L’intégration a été construite et
> testée avec l’émulateur [HUD Studio](19_HUD_STUDIO_EMULATOR.md) et l’application ActiveLook officielle (build de
> développement) sur un téléphone Android. Depuis le 26 novembre 2026, la paire **ENGO 3 Photochromic** du
> propriétaire est disponible : la liaison Bluetooth portée par le téléphone, la calibration de l’écran, les cartes
> Oracle, la luminosité et la latence du tap ont été mesurées sur les vraies lunettes
> ([preuve de la liaison téléphone](../../evidence/engo3-phone-link-26nov.md),
> [preuve Oracle](../../evidence/engo3-oracle-push-27nov.md),
> [matrice de compatibilité](../../HARDWARE_TEST_MATRIX.md)).
> Le reste (banc optique, capteur de gestes, autonomie, dispositions du firmware « ALooK ») reste au stade de
> l’émulateur jusqu’à mesure.

## Par où commencer

| Besoin | Document |
|---|---|
| Comprendre le matériel et les modèles | [01 — Spécifications matérielles](01_HARDWARE_SPECS.md) |
| Protocole Bluetooth et trames | [02 — Référence du protocole BLE](02_BLE_PROTOCOL_REFERENCE.md) |
| Essayer sans lunettes | [19 — HUD Studio, émulateur et application officielle](19_HUD_STUDIO_EMULATOR.md) |
| Voir le plan d’intégration | [05 — Plan d’intégration OpenBridge](05_OPENBRIDGE_INTEGRATION_PLAN.md) |
| Préparer un envoi à ENGO / Microoled | [23 — Dossier d’implémentation fabricant](23_MANUFACTURER_IMPLEMENTATION_PACKAGE.md) |
| Vérifier les contrats de données | [24 — API et contrats de données](24_API_AND_DATA_CONTRACTS.md) |
| Connaître les versions compatibles | [25 — Versions et compatibilité](25_RELEASE_AND_COMPATIBILITY_MATRIX.md) |

## Ce que le hub contient

- **Matériel et optique :** démontage, comparaison ENGO 1 / 2 / 3 / Titanium, poids, autonomie, dalle MicroOLED
  10 000 nits, capteur de gestes infrarouge.
- **Protocole :** référence GATT complète, trames binaires `0xFF…0xAA`, table d’opcodes, contrôle de flux du
  tampon MCU, et le dossier complet des opcodes v4.x.
- **Fonctionnalités :** catalogue de fonctions HUD, ergonomie comparée aux montres, architecture téléphone /
  PC, et concepts de rupture (v2 à v8) clairement identifiés comme des propositions de conception.
- **Livraison :** plan d’intégration, spécification produit maître, matrice de traçabilité, rapport de validation
  matérielle, dossier fabricant, contrats de données et matrice de versions.
- **Preuves :** les mesures faites sur la paire réelle sont séparées des résultats d’émulateur ; les liens et les
  statuts sont conservés dans la [matrice matérielle](../../HARDWARE_TEST_MATRIX.md) et le
  [registre de preuves](../../evidence/EVIDENCE_LEDGER.md).

## Limites à garder en tête

- Les documents 11 à 18 sont des **concepts de conception** pour discuter avec ENGO : ils ne décrivent pas des
  fonctions livrées ou validées sur matériel.
- Les résultats d’émulateur ne sont jamais présentés comme des preuves matérielles.
- Certaines fonctions (banc optique, capteur de gestes, autonomie, dispositions firmware) restent non mesurées.
- Le firmware des lunettes est fermé : les corrections de latence ou de gestes passent par le service OTA signé
  d’ActiveLook, pas par OpenBridge.

## Voir aussi

- [Page partenaire ENGO × OpenBridge](../ENGO.fr.md) : l’étude de cas et les livrables.
- [Hub technique complet en anglais](README.md) : les 27 dossiers, leurs liens et leurs statuts d’origine.
- [Lunettes connectées](../../GLASSES.fr.md) : le guide utilisateur en français.
- [Politique de langue](../../LANGUAGE.fr.md) : pourquoi les dossiers techniques restent en anglais.
