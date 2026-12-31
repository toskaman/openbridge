> **Français** · [English](MAGEDOK.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Magedok × OpenBridge

<p align="center">
  <a href="https://www.magedok.com/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="../assets/partners/magedok-white.png">
      <source media="(prefers-color-scheme: light)" srcset="../assets/partners/magedok-black.png">
      <img alt="Logo Magedok" src="../assets/partners/magedok-black.png" height="48">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://www.magedok.com/"><img src="../assets/readme/partner-magedok.svg" width="100%" alt="Partenaire matériel officiel : Magedok, moniteur industriel 16 pouces 2K donné de façon permanente pour le banc de test CI/CD continu Windows et Linux"></a>
</p>

L’orchestration locale d’appareils gagne à s’appuyer sur des écrans dédiés et durables capables de rester actifs en continu sur plusieurs systèmes d’exploitation sans dépendre de tableaux de bord cloud. [Magedok](https://www.magedok.com/) conçoit des moniteurs portables et industriels pensés pour les postes de travail, les systèmes embarqués et les usages terrain soutenus. Magedok a fait don de façon permanente d’un **moniteur industriel 16 pouces 2K** destiné au banc de test CI/CD continu Windows et Linux d’OpenBridge.

[Découvrir les écrans Magedok](https://www.magedok.com/).

| Matériel | Rôle dans OpenBridge |
|---|---|
| **Moniteur industriel 16 pouces 2K** (don permanent pour le banc de test CI/CD continu Windows et Linux ; envoi suivi parti le 2026-12-17 ; sur le banc au plus tard le 2026-12-21, réception confirmée le 2026-12-22) | Écran de référence sur le banc de test CI/CD Windows et Linux d’OpenBridge pour l’automatisation d’affichage multi-OS, la projection locale de tableaux de bord et de HUD inter-appareils, ainsi que la validation continue de stabilité et de télémétrie CI. |

## Résumé

Moniteur industriel 16 pouces 2K donné de façon permanente pour l'automatisation d'affichage CI/CD Windows/Linux. Sur le banc au plus tard le 2026-12-21, réception confirmée le 2026-12-22. Il est branché au ChinaPC W6 ; son identité et ses modes d’affichage sont relevés ([preuve](../evidence/magedok-w6-21dec.md)). Le 2026-12-30, le changement de résolution, le passage en portrait et l’affichage du tableau de bord OpenBridge en plein écran ont été testés sur le vrai moniteur sous Windows. L’EDID du moniteur a été vérifié avec des outils Linux, et le tableau de bord affiché en 2560×1600 dans une machine virtuelle Linux ([relevé](../evidence/magedok-linux-vm-30dec.md)). Le 2026-12-31, son vrai tactile a fonctionné dans une machine virtuelle Linux, et le portrait, la cadence 120 Hz, la veille et le réveil ont réussi sur un écran virtuel qui utilise les données du moniteur ([relevé](../evidence/magedok-linux-vm-31dec.md)). L’image de la vraie dalle n’a pas encore été testée sous Linux.

## Statut

| Étape | Statut |
|---|---|
| Don matériel permanent convenu avec Magedok | Terminé |
| Envoi suivi | Reçu : parti le 2026-12-17, sur le banc au plus tard le 2026-12-21, réception confirmée le 2026-12-22 |
| Inspection sur banc : identité et modes d’affichage | Fait le 2026-12-21 sur le W6 ([preuve](../evidence/magedok-w6-21dec.md)) |
| Linux : contrôle de l’EDID réel du moniteur, et pile d’affichage en machine virtuelle | Fait le 2026-12-30 ([relevé](../evidence/magedok-linux-vm-30dec.md)) ; ce n’est pas un test du moniteur physique |
| Linux : vrai tactile, et portrait, cadences 60/100/120 Hz, mise en veille et reconnexion sur un écran virtuel | Fait le 2026-12-31 ([relevé](../evidence/magedok-linux-vm-31dec.md)) ; l’image de la vraie dalle n’a pas été testée |
| Résolution, rotation en portrait et tableau de bord plein écran sur le vrai moniteur, sous Windows | Fait le 2026-12-30 ([relevé](../evidence/magedok-linux-vm-30dec.md)) |
| Guide d’installation Linux | Brouillon ([guide, en anglais](magedok/LINUX_SETUP.md)) ; étapes sur le moniteur physique encore à faire |
| Image de la vraie dalle sous Linux, 120 Hz et veille/réveil sur la vraie dalle, vues de statut d’autres appareils et stabilité/télémétrie CI Windows et Linux | Planifié, pas encore exécuté |
| Retour technique pour l’équipe produit | Rédigé le 2026-12-30 ([retour, en anglais](magedok/TECHNICAL_FEEDBACK.md)) |
| Livrables open source MIT / Apache-2.0, guide d’installation final et vidéo de démonstration | Planifié après vérification physique sur le banc de test |

## Mesuré à ce jour, et périmètre prévu sur le banc

| Relevé sur le W6, 2026-12-21 | Résultat |
|---|---|
| Identité annoncée par le moniteur (EDID) | `RTK0081`, nom `MageCube-160B`, sans numéro de série |
| Mode préféré | 2560×1600 à 120 Hz |
| Mode utilisé ce jour-là | 2560×1600 à 59,94 Hz (mise à l’échelle Windows 150 %) ; aucun changement de mode appliqué |

Le relevé complet, avec ce qu’il ne couvre pas, est dans le [fichier de preuve](../evidence/magedok-w6-21dec.md). Une
version précédente de cette page citait l’identité d’un autre moniteur, branché à un autre PC ; c’était une erreur.

**La liste ci-dessous est le plan complet. Seules les parties marquées comme faites dans le tableau de statut ont été exécutées.** OpenBridge prévoit de tester et livrer :

- **Réception matérielle et inspection de référence :** documenter les interfaces d’entrée, le comportement d’alimentation et le montage physique (identité, EDID et modes d’affichage déjà relevés, voir ci-dessus).
- **Automatisation d’affichage multi-OS :** valider la détection automatique de l’écran, la configuration de résolution et de mise à l’échelle DPI, le changement d’orientation et le contrôle veille/réveil sous Windows et Linux.
- **Projection locale de tableaux de bord et HUD inter-appareils :** afficher des tableaux de bord de contrôle locaux OpenBridge et des vues de statut/HUD inter-appareils directement sur l’écran industriel 16 pouces 2K sans dépendance cloud.
- **Stabilité et télémétrie CI continues Windows et Linux :** intégrer le moniteur aux flux CI/CD continus Windows et Linux du banc pour mesurer la stabilité de reconnexion, la synchronisation d’état d’affichage et la télémétrie d’ingénierie longue durée, strictement à partir d’exécutions physiques.
- **Livrables open source MIT / Apache-2.0 :** publier des outils permissifs MIT / Apache-2.0 d’intégration et d’automatisation d’affichage accompagnés d’un guide d’installation reproductible et d’un rapport de retour technique.

## Ce à quoi OpenBridge s’est engagé

- Créditer Magedok comme partenaire matériel officiel, avec des liens vers [magedok.com](https://www.magedok.com/), dans le README, le rapport de compatibilité matérielle, les pages partenaires et le site du projet (vérifié en CI, voir [COMMITMENTS.fr.md](COMMITMENTS.fr.md)).
- Ne jamais publier ni revendiquer de résultats de test, de mesures ou de télémétrie qui n’ont pas été obtenus sur le vrai moniteur industriel 16 pouces 2K.
- Partager les retours d’ingénierie vérifiés, les liens de documentation et les liens des vidéos de démonstration finalisées avec Magedok pour une visibilité partenaire mutuelle.

## Checklist YouTube & vidéo de démo

Utiliser cette checklist lors du tournage de la prochaine vidéo de démo OpenBridge et de la mise à jour des liens vidéo avec le moniteur industriel 16 pouces 2K Magedok :

- [ ] **Logo dans la liste des partenaires :** ajouter le logo **Magedok** (`docs/assets/partners/magedok-white.png` sur fond sombre / `docs/assets/partners/magedok-black.png` sur fond clair) à la liste des partenaires du prochain film.
- [ ] **Séquences sur matériel réel :** filmer de vraies séquences sur le **moniteur industriel 16 pouces 2K**, montrant l’automatisation d’affichage multi-OS et la projection locale de tableaux de bord/HUD inter-appareils sur l’unité physique.
- [ ] **Mise à jour de la ligne de description YouTube :** inclure et mettre à jour la ligne de statut `Magedok` dans les partenaires matériels officiels (actuellement `• Magedok, Moniteur industriel 16 pouces 2K (reçu, tests d’affichage planifiés) : https://www.magedok.com/` dans [CO_MARKETING.fr.md](CO_MARKETING.fr.md), ou sa version anglaise dans [CO_MARKETING.md](CO_MARKETING.md) ; ne mettre cette mention à jour qu’après vérification et tournage).
- [ ] **Envoi du lien de la vidéo finale :** envoyer le lien de la vidéo de démonstration finalisée à Magedok.
- [ ] **Mise à jour des liens vidéo du dépôt et du site :** à chaque publication de la nouvelle vidéo YouTube, mettre à jour l’URL de la vidéo de démo dans `README.md`, `README.fr.md`, `site/index.html`, `site/brief.html`, `docs/START_HERE.md` et `docs/START_HERE.fr.md`.

## Médias (tournage du 22 décembre 2026)

De vraies séquences du moniteur Magedok 16 pouces reçu existent désormais et sont inventoriées dans [`docs/media-proofs-2026-12-22.md`](../media-proofs-2026-12-22.md) : navigation tactile sur le plan Holo UI (`holo-ui-plan_175607.mp4`, `holo-ui-views_175708.mp4`), tableau de bord Bridge Agent sur l’écran (`holo-ui-orb_175736.mp4`, `still-orb-red.jpg`), plus des images fixes preuves. Un jeu photo/vidéo partenaire dédié de la part du propriétaire reste en attente avant tout envoi externe.
