> **Français** · [English](RETROGEAR.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# RetroGear × OpenBridge

<p align="center">
  <a href="https://retrogear.gg/?ref=openbridge-github"><img src="../assets/readme/partner-retrogear.svg" width="100%" alt="Partenaire matériel officiel : RetroGear, spécialiste européen des consoles portables envoyant des consoles d’émulation Anbernic reconditionnées au banc de test OpenBridge"></a>
</p>

Le bon matériel mérite plus d’une vie. Chaque appareil technologique n’a pas besoin d’être remplacé dès qu’un modèle plus récent apparaît. Parfois, il lui suffit d’un peu d’attention, d’une mise à niveau ou de quelqu’un prêt à lui donner une seconde chance. C’est toute l’idée derrière [RetroGear](https://retrogear.gg/?ref=openbridge-github). Basé aux Pays-Bas, RetroGear est spécialisé dans les consoles portables rétro, des consoles d’émulation modernes de marques comme Anbernic, Miyoo et TrimUI jusqu’aux Game Boy reconditionnées et modifiées sur mesure. Ce qui les rend particulièrement intéressants, c’est leur approche Circular Tech : ils reconditionnent, réparent, améliorent et modifient les appareils, et proposent même un programme de reprise afin que les anciennes consoles trouvent un nouveau propriétaire plutôt que de dormir oubliées dans un tiroir. Moins de gaspillage. Plus de jeu.

[Découvrir leur collection de consoles portables](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github).

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Consoles portables d’émulation Anbernic retournées** (retours clients non vérifiés, en attente de réception) | Consoles portables de référence sur le banc de test français d’OpenBridge pour l’audit des configurations OS, l’interopérabilité USB HID / Bluetooth / Wi-Fi, le routage de contrôles inter-appareils et la validation de connecteurs open source. |

## Résumé

Spécialiste néerlandais tech circulaire rétrogaming envoyant des consoles Anbernic retournées (PostNL `LA081128279NL` créé le 2026-12-21). En attente de réception ; aucun résultat revendiqué avant réception.

## Statut

| Étape | Statut |
|---|---|
| Partenariat confirmé par RetroGear (Pays-Bas, CTO Jorne) | Terminé |
| Lot initial de consoles portables Anbernic retournées (retours clients non vérifiés) | Envoi créé le 2026-12-21 (PostNL `LA081128279NL`, en attente de réception ; contact support `support@retrogear.gg` ; aucun résultat revendiqué avant réception) |
| Évaluation sur banc et guides d’intégration (OS Linux/Android, HID/BLE/Wi-Fi, connecteurs MIT/Apache-2.0) | Planifié (démarrage dès l’arrivée des unités Anbernic sur le banc de test français) |
| Extension future de la collaboration (Miyoo, TrimUI et consoles portables Android) | Planifié si ce premier lot Anbernic est concluant pour les deux parties |

## Périmètre prévu sur le banc de test (en attente de réception du matériel)

Les consoles portables Anbernic retournées sont en cours d’acheminement vers notre banc de test français OpenBridge. **Aucun résultat de test n’est revendiqué avant l’arrivée effective du matériel.** Dès réception des appareils, notre évaluation portera sur :

- **Réception matérielle et audit des configurations OS :** démarrer et diagnostiquer chaque unité Anbernic retournée, en documentant les systèmes Linux ou Android d’origine et communautaires, les modes USB gadget, les accès ADB/SSH et les révisions matérielles.
- **Interopérabilité Linux, Android, HID, BLE et Wi-Fi :** vérifier l’énumération USB HID des manettes et entrées, l’appairage et la télémétrie Bluetooth Low Energy (BLE), ainsi que le transport réseau Wi-Fi local.
- **Contrôles inter-appareils et routage OpenBridge :** relier les entrées et la télémétrie des consoles portables à la fabrique multi-appareils OpenBridge afin de piloter ou synchroniser d’autres équipements du banc.
- **Guides d’intégration et connecteurs open source :** publier des guides reproductibles et des connecteurs sous licence permissive (MIT / Apache-2.0) accompagnés d’une télémétrie CI publique.
- **Vidéo de démonstration produit 2D/3D optionnelle :** produire une vidéo de démonstration 2D/3D une fois les essais sur matériel réel validés sur le banc.
- **Perspectives de collaboration future :** étendre la couverture aux consoles Miyoo, TrimUI et aux modèles portables sous Android si ce premier lot Anbernic fonctionne bien pour les deux parties.

## Ce à quoi OpenBridge s’est engagé

- Créditer RetroGear comme partenaire matériel, avec des liens vers [retrogear.gg](https://retrogear.gg/?ref=openbridge-github) et la [collection de consoles d’émulation RetroGear](https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-github), dans le README, le rapport de compatibilité matérielle, la page partenaire et le site du projet (vérifié en CI, voir [COMMITMENTS.fr.md](COMMITMENTS.fr.md)).
- Ne jamais publier ni revendiquer de résultats de test qui n’ont pas été mesurés sur le vrai matériel après réception sur le banc de test.

## Checklist YouTube & vidéo de démo (à réception des Anbernic)

Utiliser cette checklist avant de mettre en ligne ou publier la nouvelle vidéo de démo OpenBridge dès réception des consoles portables Anbernic retournées sur le banc de test français :

- [ ] **Lien de suivi dans la description vidéo :** inclure `https://retrogear.gg/?ref=openbridge-youtube` (et en option `https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-youtube`) dans la description YouTube des vidéos de démo OpenBridge.
- [ ] **Retourner / finaliser la vidéo de démo :** le film YouTube actuel (`https://youtu.be/EU9ymzJjFwE`) est antérieur à la réception du matériel Anbernic physique. Une fois les unités Anbernic retournées reçues et intégrées sur le banc, ajouter le logo **RetroGear** à la liste des partenaires du film puis tourner et publier la vidéo de démo OpenBridge mise à jour montrant le vrai matériel portable en action.
- [ ] **Clips 2D/3D et partage média :** envoyer les liens finaux des vidéos et clips 2D/3D à RetroGear (`Jorne`) afin qu'ils puissent les réutiliser sur leur site web et leurs réseaux sociaux.

**Extrait prêt à coller pour la description YouTube :**

> Partenaire matériel : RetroGear (spécialiste européen des consoles portables rétro et Circular Tech)
> Boutique : https://retrogear.gg/?ref=openbridge-youtube
> Collection de consoles d'émulation : https://retrogear.gg/en/collections/emulation-handhelds?ref=openbridge-youtube
