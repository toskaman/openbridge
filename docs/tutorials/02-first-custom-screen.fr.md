> **Français** · [English](02-first-custom-screen.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# 2. Votre premier écran personnalisé

Vous allez placer des boutons, un interrupteur et un curseur de volume sur le téléphone, regroupés par appareil, en une minute, puis les ajuster.

## Le générer

1. Sur le PC, ouvrez **Custom controls** dans le menu de gauche et choisissez votre téléphone dans la liste des écrans.
2. Appuyez sur **Generate from my devices**. OpenBridge propose un écran avec une section par appareil trouvé, en utilisant uniquement
   des actions disponibles immédiatement (écran TV allumé/éteint, volume, applications ; démarrage/pause/retour à la base de l’aspirateur robot...).
3. Vérifiez la liste, puis **Create the profile**.
4. Appuyez sur **Send to the phone** et confirmez.

<p align="center"><img src="../evidence/frames-28nov-layout-v3/01-home-tab.jpg" width="320" alt="Un écran personnalisé sur le téléphone : onglets Home et TV, une section Phone avec un curseur de volume, des boutons Vol + et Vol - et un large bouton Open OpenBridge"></p>

## L’utiliser

- Chaque action demande un **appui long** : un simple tap n’envoie jamais rien (pas de pression accidentelle dans une poche).
- Un **interrupteur** allume ou éteint quelque chose ; il ne bouge qu’une fois que le PC a confirmé l’exécution de l’action.
- Un **curseur** : faites-le glisser (croix directionnelle gauche/droite sur une TV), puis maintenez **Set**.
- Un bouton **marqué en rouge** demande d’abord une confirmation.

La ligne sous les boutons indique ce qui s’est passé, dans la langue du téléphone : *Vol + : fait*, ou pourquoi l’action n’a pas été exécutée.

<p align="center"><img src="../evidence/frames-28nov-layout-v3/06-vol-plus-done.jpg" width="320" alt="Après un appui long sur Vol +, le téléphone affiche son panneau de volume et la ligne Vol +: done"></p>

## L’ajuster sur le PC

Dans le profil, chaque contrôle a un type (bouton, demande confirmation, interrupteur, curseur) et une apparence : page (onglet), section, icône,
couleur, pleine largeur. **Screen look** définit les colonnes (1 à 3) et le thème. Les développeurs peuvent appuyer sur **Edit as JSON** ou
**Files** pour travailler sur l’écran sous forme de fichier `*.obui.json` ([format](../CUSTOM_CONTROLS.fr.md#fichiers-dinterface-personnalisée)).

Suite : [Change your screen from the phone](03-edit-on-the-phone.fr.md).
