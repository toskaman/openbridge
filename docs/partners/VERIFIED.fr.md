> **Français** · [English](VERIFIED.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Verified by OpenBridge

![Verified by OpenBridge, exemple](../assets/badges/verified-tv-companion-01.svg)

Un label qu’un appareil **gagne à partir de preuves publiques**. Il n’est jamais vendu, jamais accordé à la main, et
il expire : une formule partenaire paie le travail d’intégration et de test qui produit les preuves, pas le label.

## La règle

`python scripts/verify/verified_label.py` lit [DEVICE_EVIDENCE.json](../DEVICE_EVIDENCE.json) et accorde le label à
un appareil lorsque :

1. au moins **3 exécutions** sont enregistrées avec le statut `VERIFIED` sur du **vrai matériel** (les émulateurs et
   machines virtuelles ne comptent jamais),
2. sur au moins **2 jours différents**,
3. couvrant au moins **5 opérations distinctes**,
4. chaque exécution nomme un **oracle indépendant** (comment le résultat a été vérifié sans faire confiance à
   OpenBridge : capture d’écran, application du fabricant, wattmètre, second appareil) et ses **fichiers de preuve
   existent** dans le dépôt ou à une URL publique,
5. la dernière exécution date de **moins de 180 jours**. Une nouvelle exécution renouvelle le label ; un appareil que
   personne ne reteste le perd.

Un relecteur vérifie aussi, sur les mêmes exécutions, ce qu’un script ne peut pas juger seul : que les refus
interviennent avant tout envoi, que l’Undo restaure exactement l’état précédent, qu’un appareil qui ignore une
commande n’est jamais annoncé comme ayant réussi, et que les limites sont écrites. Un échec est enregistré comme tel ;
il n’est jamais effacé.

## Aujourd’hui

| Appareil | Statut |
|---|---|
| Android TV avec l’application Companion (`tv-companion-01`) | ![](../assets/badges/verified-tv-companion-01.svg) |
| Téléphone Android avec l’application Companion (`phone-companion-01`) | ![](../assets/badges/verified-phone-companion-01.svg) |
| Galaxy Watch (`watch-sm-l310-01`) | ![](../assets/badges/verified-watch-sm-l310-01.svg) |
| Aspirateur robot Tuya (`vacuum-tuya-01`) | ![](../assets/badges/verified-vacuum-tuya-01.svg) (2 exécutions sur 3) |
| Heltec WiFi LoRa 32 V4R8 (`heltec-v4r8-01`) | ![](../assets/badges/verified-heltec-v4r8-01.svg) (obtenu le 2026-12-21 ; pas de photo de l’écran du deuxième jour, voir note) |
| Hub Kalea VL822 (`kalea-vl822-hub-01`) | ![](../assets/badges/verified-kalea-vl822-hub-01.svg) (obtenu le 2026-12-21) |
| Elecrow CrowPanel 43 (`elecrow-crowpanel43-01`) | ![](../assets/badges/verified-elecrow-crowpanel43-01.svg) (obtenu) |

**Note sur Heltec.** Le script compte la session du 2026-12-21 comme deuxième jour. Ses contrôles sont une session
chiffrée côté PC, des relectures exactes et le compteur d’émission de la carte ; le texte affiché sur l’OLED n’a pas été
photographié et son heure est notée `HH:MM` dans le relevé. Elle respecte la règle telle que le script l’applique, mais
c’est le contrôle de deuxième jour le plus faible de cette liste ([preuve](../evidence/heltec-v4r8-21dec.md)) ; une
session photographiée devrait la remplacer.

Les badges sont régénérés avec `--device ID --badge FILE` ; la sortie du script fait foi, pas l’image.

## Utiliser le label

Un partenaire dont l’appareil détient le label peut afficher le badge sur sa page produit et son emballage **avec la
date** (« Verified by OpenBridge, jusqu’au 2027-04-30 ») et un lien vers les preuves de l’appareil. Le label dit :
*cet appareil, avec cette intégration, a fait ce qui a été enregistré, vérifié indépendamment*. Il ne dit rien sur
une certification de sécurité, la conformité réglementaire ou d’autres versions de firmware. « OpenBridge » est aussi
une marque d’autres entreprises dans d’autres domaines ; le label n’est utilisé que sous la forme « Verified by
OpenBridge », avec le lien.
