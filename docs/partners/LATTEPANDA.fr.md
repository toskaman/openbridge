> **Français** · [English](LATTEPANDA.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# LattePanda by DFRobot × OpenBridge

<p align="center">
  <a href="https://www.lattepanda.com/"><img src="../assets/readme/partner-lattepanda.svg" width="100%" alt="Partenaire matériel officiel : LattePanda by DFRobot, ordinateur monocarte x86 LattePanda 3 Delta pour le banc de test OpenBridge"></a>
</p>

**[LattePanda](https://www.lattepanda.com/)** fabrique des ordinateurs monocartes x86 qui exécutent Windows ou Linux complet, avec un coprocesseur Arduino sur la carte. LattePanda est une marque de **[DFRobot](https://www.dfrobot.com/)** (Shanghai), qui conçoit du matériel open source pour les makers, l’éducation et l’industrie depuis 2008. L’équipe LattePanda sponsorise OpenBridge avec une **[LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta)**, destinée à rester sur le banc de test.

| Matériel | Caractéristiques principales |
|---|---|
| **[LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta)** | Intel Celeron N5105 (4 cœurs, jusqu’à 2,9 GHz), 8 Go LPDDR4, 64 Go eMMC, emplacements M.2, Intel Wi-Fi 6 + Bluetooth 5.2, Gigabit Ethernet, HDMI 2.0b et DisplayPort via USB-C, coprocesseur ATmega32U4 (compatible Arduino Leonardo), 125 × 78 × 16 mm, Windows 10/11 ou Ubuntu |

Caractéristiques issues de la [documentation officielle LattePanda](https://docs.lattepanda.com/content/3rd_delta_edition/specification/).

## Ce qu’elle fera dans OpenBridge

Prévu ; rien de ce qui suit n’a encore été mesuré :

- **Les lunettes ENGO via le Bluetooth de la carte.** Le PC du banc n’a pas de Bluetooth, donc la liaison ENGO 3 passe aujourd’hui par le Companion Android. Le Bluetooth 5.2 de la 3 Delta permet à OpenBridge de tenir la liaison directement (`openbridge glasses run`), puis de comparer les deux chemins (latence, délai au tap, reconnexion).
- **Une petite passerelle de site pour le [HUD industriel](../INDUSTRIAL_HUD.fr.md).** OpenBridge, son broker MQTT, le webhook HTTP et le poller Modbus TCP sur une seule carte x86, comme une usine l’exploiterait : un boîtier sur la ligne, pas un ordinateur portable.
- **De vraies entrées sur les broches Arduino.** L’ATmega32U4 peut lire un bouton d’acquittement physique, un contact de porte ou un capteur, et les transmettre à OpenBridge comme événements de site.
- **Un guide d’installation reproductible** pour la carte (OS, installation d’OpenBridge, Bluetooth, démarrage au boot) et une campagne de benchmark à côté des autres machines du banc.

## Statut

| Étape | Statut |
|---|---|
| Sponsorisation proposée par l’équipe LattePanda (DFRobot) | Terminé, 3 déc. 2026 |
| LattePanda 3 Delta reçue | Prévu / en attente de livraison du matériel |
| Liaison ENGO via le Bluetooth de la carte | Prévu |
| Passerelle HUD industriel sur la carte | Prévu |
| Guide d’installation et benchmark | Prévu, publié une fois mesuré |

## Ce à quoi OpenBridge s’est engagé

- Créditer LattePanda by DFRobot comme partenaire matériel, avec des liens vers [lattepanda.com](https://www.lattepanda.com/) et la page [LattePanda 3 Delta](https://www.lattepanda.com/lattepanda-3-delta), dans le README, le rapport de compatibilité matérielle et le site du projet (vérifié en CI, voir [COMMITMENTS.md](COMMITMENTS.fr.md)).
- Aider en retour avec des applications concrètes, des tests, de la documentation et des expériences reproductibles sur la carte.
- Ne jamais publier de résultats qui n’ont pas été mesurés sur la vraie carte. « Prévu » reste « prévu ».

## Contact

Partenariat matériel : [info@lepcpro.fr](mailto:info@lepcpro.fr).
