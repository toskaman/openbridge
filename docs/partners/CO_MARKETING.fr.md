> **Français** · [English](CO_MARKETING.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Co-marketing

Ce qu’OpenBridge et un partenaire peuvent montrer ensemble, et la règle qui le sous-tend : **chaque affirmation
vient d’une preuve**. Une démo qui tourne sur un émulateur, ou une fonctionnalité pas encore livrée, est signalée
comme telle à l’écran.

| Quoi | Description |
|---|---|
| **Animation** | Une scène animée avec votre appareil à côté d’autres marques, comme celle du [README](../../README.fr.md) (SVG, lisible sur GitHub et sur le web, 10 à 20 secondes). |
| **Vidéo de démonstration** | Filmée sur le vrai matériel, dans une vraie pièce, avec les reçus à l’écran, comme la [démo du projet](https://toskaman.github.io/openbridge/#demo). Une à trois minutes. |
| **Étude de cas** | Une page : le problème, l’intégration, les résultats mesurés (benchmark, exécutions de preuve), une citation de votre équipe. Publiée ici et réutilisable par vous. |
| **Démo de salon** | Un kit qui tourne hors ligne sur un ordinateur portable : votre appareil, deux ou trois autres marques, le pack de skills et la vue HUD ou TV. Présence assurée sur demande. |
| **Référencement** | Votre appareil sur la [page de compatibilité](https://toskaman.github.io/openbridge/compatibility.html), avec son niveau (vrai matériel, émulateur) et, lorsqu’il est obtenu, le label [Verified](VERIFIED.fr.md). |
| **Pack de skills** | Un [pack](../SKILL_PACKS.fr.md) mettant en valeur votre appareil avec d’autres, installable en une commande. |

Chaque élément est relu par les deux parties avant publication. Les logos et marques sont utilisés uniquement dans
les limites autorisées par chaque propriétaire. Avec une formule partenaire, une animation, une étude de cas et le
référencement sont inclus ; les vidéos et les salons sont convenus au cas par cas (voir [Formules](PLANS.fr.md)).

> **Checklists vidéo des partenaires actifs :** avant de publier une nouvelle vidéo de démo, suivez la checklist de chaque page partenaire (liens de suivi, logo dans la liste des partenaires, vraies séquences, clips finaux envoyés au partenaire). Reçus, donc filmables : **ThermoCeram** ([THERMOCERAM.fr.md](THERMOCERAM.fr.md), reçu le 2026-12-22, pas encore testé) et **Magedok** ([MAGEDOK.fr.md](MAGEDOK.fr.md), sur le banc). Pas encore reçus : **RetroGear** ([RETROGEAR.fr.md](RETROGEAR.fr.md), consoles Anbernic retournées, liens `?ref=openbridge-youtube`), **ELMICRO Computer** ([ELMICRO.fr.md](ELMICRO.fr.md), kit LAWICEL CANUSB) et **Orange Pi** ([ORANGEPI.fr.md](ORANGEPI.fr.md), Orange Pi 6 Plus, expédié le 2026-12-31). Ne montrez jamais un appareil comme fonctionnel avant de l’avoir testé. Le W6 de **ChinaPC** fait tourner OpenBridge et Zigbee2MQTT sous Windows 10 ; depuis le 2026-12-30, il fait aussi tourner Home Assistant OS dans une machine virtuelle, mais aucun appareil Zigbee ni aucune automatisation n’y a été testé, et un film ne doit pas le laisser entendre.

## Modèle de description YouTube & checklist de mise à jour vidéo

### Fichiers à mettre à jour lors de la publication d'une nouvelle vidéo de démo

À chaque mise en ligne d'une nouvelle vidéo de démo OpenBridge sur YouTube, mettez à jour l'URL de la vidéo dans l'ensemble des emplacements suivants :

- [ ] `README.md`
- [ ] `README.fr.md`
- [ ] `site/index.html`
- [ ] `site/brief.html`
- [ ] `docs/START_HERE.md`
- [ ] `docs/START_HERE.fr.md`
- [ ] `dev.js` et `dev.html` sur `lepcpro.fr`

### Modèle prêt à coller de description YouTube

Copiez et mettez à jour le bloc ci-dessous avant de publier une nouvelle vidéo de démo (ne modifiez une mention « pas encore reçu » qu'une fois le matériel vraiment arrivé ; la version anglaise prête à coller se trouve dans [CO_MARKETING.md](CO_MARKETING.md)) :

> OpenBridge est un pont multi-appareils open source et local-first reliant lunettes connectées HUD, capteurs, écrans, mini PC, consoles portables et actionneurs locaux sans dépendance à un cloud fermé.
>
> Liens :
> • Dépôt GitHub : https://github.com/toskaman/openbridge
> • Site du projet & documentation : https://toskaman.github.io/openbridge/
> • Portail développeur : https://lepcpro.fr/dev.html
>
> Licence : GNU AGPL-3.0
>
> Partenaires matériels officiels (14) :
> • ENGO, Lunettes connectées HUD ActiveLook
> • ActiveLook by Microoled, Plateforme optique HUD micro-OLED ouverte & protocole d'affichage BLE
> • Heltec Automation, Matériel ESP32, LoRa & Meshtastic
> • Elecrow, Écrans HMI ESP32 CrowPanel & matériel maker
> • AirGradient, Moniteurs de qualité de l'air open source
> • ChinaPC, mini PC SZBOX W6 et kit Zigbee (reçus ; OpenBridge et Zigbee2MQTT sous Windows 10)
> • SSK Technology, Stockage externe & connectique matérielle
> • Sawatell, domotique et IoT (capteur Shelly H&T Gen3)
> • Kalea Informatique, Partenaire matériel PC & interfaces
> • RetroGear, Spécialiste Circular Tech des consoles rétro & d'émulation (consoles Anbernic retournées, pas encore reçues) : https://retrogear.gg/?ref=openbridge-youtube
> • ThermoCeram, Radiateur électrique connecté à inertie sèche (prêt R&D longue durée, reçu le 2026-12-22, pas encore testé) : https://thermoceram.fr/
> • ELMICRO Computer, adaptateur USB vers CAN LAWICEL CANUSB (dotation Open-Source, pas encore reçu) : https://elmicro.com/ | https://www.canusb.com/
> • Magedok, Moniteur industriel 16 pouces 2K (reçu, tests d’affichage planifiés) : https://www.magedok.com/
> • Orange Pi, Ordinateur monocarte Orange Pi 6 Plus compatible Linux et Windows (expédié le 2026-12-31, pas encore reçu) : http://www.orangepi.org/ | http://www.orangepi.org/html/hardWare/computerAndMicrocontrollers/details/Orange-Pi-6-Plus.html
