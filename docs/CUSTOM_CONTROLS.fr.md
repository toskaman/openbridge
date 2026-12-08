> **Français** · [English](CUSTOM_CONTROLS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Contrôles personnalisés

Créez votre propre écran pour chaque appareil appairé avec OpenBridge : une TV, une montre ou un téléphone qui fait
tourner le Companion OpenBridge. Placez-y des boutons, des interrupteurs et des curseurs, regroupez-les en sections et
en pages (onglets), donnez-lui un thème, enregistrez-le sous forme de profils (« Soirée film », « Ménage ») et passez
de l’un à l’autre en un clic. Les développeurs peuvent écrire le même écran sous forme de fichier JSON.

<p align="center"><img src="assets/readme/custom-controls.webp" width="90%" alt="La page Contrôles : les écrans à gauche, les boutons du profil au milieu, un aperçu en direct de la montre à droite"></p>
<p align="center"><sub>La page Contrôles (capture prise sur des données de test).</sub></p>

## En quatre étapes

1. Ouvrez **Contrôles** dans le menu de gauche et choisissez l’écran que vous voulez personnaliser.
2. Créez un profil : partez de zéro, d’un ensemble prêt à l’emploi (télécommande TV, aspirateur robot) ou copiez ce
   qui se trouve actuellement sur l’écran, par exemple des boutons qu’OpenBridge a créés pour vous à partir d’une
   demande.
3. Ajoutez des boutons. Pour chacun : choisissez l’appareil qu’il pilote, ce qu’il fait, quelques options si
   nécessaire, et le texte affiché sur le bouton (une suggestion est préremplie). Choisissez ensuite son type et son
   apparence (ci-dessous).
4. Appuyez sur **Envoyer à la montre** (ou à la TV, ou au téléphone), vérifiez la liste, confirmez. Les boutons
   apparaissent sur l’écran.

Vous pouvez aussi appuyer sur **Générer depuis mes appareils** : OpenBridge propose un écran complet avec une section
par appareil trouvé (bouton d’écran, curseur de volume et applications pour une TV, démarrer / pause / retour à la
base pour un aspirateur robot…), en utilisant uniquement des actions prêtes à l’emploi à cet instant. Cela devient un
nouveau profil que vous pouvez modifier avant de l’envoyer.

<p align="center"><img src="assets/readme/custom-controls-editor.webp" width="60%" alt="Ajout d’un bouton : choisir l’appareil, l’action, les options et le texte"></p>

## Types et apparence

| Type | Ce qu’un appui fait |
|---|---|
| **Bouton** | Exécute son action une fois. |
| **Demande d’abord** | L’écran demande une confirmation avant de l’exécuter. |
| **Interrupteur** | La position activée exécute l’action, la position désactivée exécute une seconde action sur le même appareil (par exemple écran allumé / écran éteint). |
| **Curseur** | Déplace une option numérique de l’action (par exemple le volume de la TV) dans la plage que vous choisissez, par paliers. |

Chaque contrôle peut aussi avoir une **page** (un onglet sur le Companion), une **section** (un titre, généralement
le nom de l’appareil), une **icône**, une **couleur** et une **taille** (normale ou pleine largeur). Dans **Apparence
de l’écran**, vous choisissez le nombre de colonnes (1 à 3) et un thème : couleur d’accent, arrière-plan (sombre,
verre, uni, clair), rayon des coins et densité (compacte, normale, large). Une montre utilise toujours une seule
colonne.

Les pages, les sections, l’apparence, les interrupteurs, les curseurs et plus de 12 boutons (jusqu’à 32) nécessitent
un Companion qui prend en charge la disposition v3. Un Companion plus ancien reçoit encore des boutons simples :
l’apparence est omise, et un profil contenant des interrupteurs, des curseurs ou plus de 12 boutons vous demande de
mettre à jour le Companion avant l’envoi.

## Fichiers d’interface personnalisée

Chaque écran peut aussi être écrit sous forme d’un unique fichier JSON lisible, `<name>.obui.json` :

```json
{
  "$schema": "https://raw.githubusercontent.com/toskaman/openbridge/main/docs/schemas/openbridge-ui.schema.json",
  "openbridge_ui": 1,
  "name": "Living room",
  "theme": { "accent": "violet", "background": "glass", "radius": 18, "density": "normal" },
  "columns": 2,
  "pages": [
    { "name": "TV", "sections": [
      { "name": "Living room TV", "controls": [
        { "label": "Screen", "type": "switch", "action": "tv_wake", "off": { "action": "tv_sleep" }, "device": "Android TV" },
        { "label": "Volume", "type": "slider", "action": "tv_volume_set", "slide": "value", "min": 0, "max": 60, "step": 5, "device": "Android TV", "icon": "volume" },
        { "label": "Vol +", "action": "tv_volume_step", "options": { "direction": "up" }, "device": "Android TV", "icon": "plus" }
      ]}
    ]}
  ]
}
```

- `pages` contient des `sections`, qui contiennent des `controls`. Un fichier à page unique peut placer `sections`
  (ou même `controls`) au niveau supérieur à la place.
- Un contrôle est composé de `label`, `action` (une action OpenBridge, voir `GET /api/v2/skills`), `device` (son nom
  sur la page Appareils), `options`, et éventuellement `type` (`button`, `confirm`, `switch`, `slider`), `icon`,
  `color`, `size`. Un interrupteur ajoute `"off": {"action", "options"}` ; un curseur ajoute `slide` (l’option
  numérique qu’il déplace), `min`, `max`, `step`.
- Le [schéma JSON](schemas/openbridge-ui.schema.json) liste toutes les valeurs autorisées. Avec la ligne `$schema`,
  VS Code complète et vérifie le fichier pendant la saisie. Exemple complet :
  [living-room.obui.json](examples/custom-ui/living-room.obui.json).

Trois façons d’utiliser un fichier :

1. **Modifier en JSON** sur la page Contrôles : le profil actuel sous forme de JSON, vérifié par le serveur pendant la
   saisie. Appliquez-le, copiez-le, téléchargez-le ou ouvrez un fichier depuis le disque.
2. **Fichiers** : le dossier d’interface personnalisée sur ce PC (`custom-ui` à côté de `runtime-state.json`, ou le
   dossier indiqué par `OPENBRIDGE_CUSTOM_UI_DIR`). Chaque fichier `*.obui.json` qu’il contient est listé ;
   **Utiliser sur cet écran** transforme l’un d’eux en profil lié au fichier, et **Enregistrer dans un fichier** y
   écrit le profil actuel.
3. **Rechargement en direct** : sur un profil lié à un fichier, activez *Recharger en direct à l’enregistrement du
   fichier* (OpenBridge demande votre consentement une fois). À partir de là, chaque enregistrement du fichier met à
   jour le profil et, lorsque ce profil est celui affiché à l’écran, l’envoie à nouveau. Un fichier contenant une
   erreur est ignoré : le profil affiche l’erreur et l’écran conserve la dernière version valide.

Un fichier est une donnée, jamais un moyen de contourner les contrôles : il ne peut utiliser que des actions du
catalogue OpenBridge (`pc_run` jamais), et chaque contrôle est vérifié exactement comme un contrôle créé dans
l’éditeur.

## Sur le Companion

Les applications du téléphone, de la TV et de la montre affichent la disposition telle que vous l’avez construite :
onglets de pages en haut, un titre par section, une grille de 1 à 3 colonnes (une seule sur une montre), des icônes
et des couleurs, des contrôles pleine largeur et le thème. Un interrupteur affiche sa position et un curseur sa
valeur ; les deux ne changent qu’une fois que le PC a confirmé l’exécution de l’action. Chaque action nécessite
toujours un **appui long** (un simple tap n’envoie jamais rien) : maintenez un bouton ou un interrupteur, ou faites
glisser un curseur (gauche / droite avec la croix directionnelle sur une TV) puis maintenez **Définir**.

**Modifier depuis l’écran.** Appuyez sur **Modifier** sur le Companion, puis touchez un contrôle pour le déplacer,
changer son icône, sa couleur, sa taille, sa section ou sa page, ou le supprimer. **Ajouter** liste les contrôles
qu’OpenBridge peut créer à partir des appareils trouvés (le contrôle va sur l’onglet affiché), **Générer** reconstruit
l’écran à partir de ces appareils, et **Colonnes** modifie la grille. Chaque modification est envoyée au PC, vérifiée
comme n’importe quel autre changement et enregistrée dans le profil actif de l’écran, qui est ensuite renvoyé à
l’écran : la page Contrôles du PC affiche toujours ce que montre l’écran. Désactivez **Modifier depuis l’écran** sur
la page Contrôles pour empêcher un écran de modifier sa propre disposition. Le Companion ne reçoit jamais une action,
une cible ni une option, seulement des libellés et des identifiants.

## Bon à savoir

- **Enregistrer ne modifie jamais l’écran.** Chaque modification est enregistrée immédiatement sur ce PC ; l’écran ne
  change que lorsque vous appuyez sur Envoyer et confirmez.
- **Chaque appui exécute son action une fois,** avec les mêmes contrôles que le reste d’OpenBridge : le serveur
  revérifie chaque bouton lorsque vous envoyez un profil (action connue, options valides, appareil trouvé), et un
  appui passe par les circuits habituels d’approbation et de reçus.
- **Jusqu’à 32 contrôles par écran (12 sur un Companion plus ancien), 8 pages, 16 profils par écran.** Réorganisez
  les contrôles en les faisant glisser, ou avec les flèches.
- **Les appareils sont mémorisés par leur nom.** Si un appareil n’est pas trouvé lorsque vous envoyez un profil,
  OpenBridge vous indique lequel ; lancez Découvrir sur la page Appareils puis envoyez à nouveau.
- **Après un redémarrage** du PC ou du Companion, le dernier profil envoyé revient tout seul sur l’écran.
- **Retirer de l’écran** efface les boutons de l’appareil ; vos profils sont conservés.
- Les boutons issus d’un plan approuvé ou d’une compétence enregistrée peuvent apparaître dans « Sur la montre
  maintenant » mais ne peuvent pas être copiés dans un profil : créez-en un avec les mêmes actions à la place.
- L’exécution d’une commande sur un PC (`pc_run`) n’est jamais disponible comme bouton à un seul appui ; elle
  conserve sa propre étape d’approbation.

## Aucun écran appairé pour l’instant ?

La page propose **Essayer l’éditeur avec une montre de démonstration**. La démonstration est SIMULÉE : rien n’est
enregistré ni envoyé à un appareil.

## Pour les développeurs

| Route | Ce qu’elle fait |
|---|---|
| `GET /api/v2/control_profiles` | Profils par écran, ce que chaque écran affiche maintenant, limites |
| `POST /api/v2/control_profiles/save` | `{relay_id, profile_id?, name, buttons}` : crée ou met à jour, n’installe rien |
| `POST /api/v2/control_profiles/delete` | `{relay_id, profile_id}` |
| `POST /api/v2/control_profiles/apply` | `{relay_id, profile_id, consent: true}` : envoyer à l’écran |
| `POST /api/v2/control_profiles/capture` | `{relay_id, name}` : copier les boutons actuels de l’écran dans un nouveau profil |
| `POST /api/v2/control_profiles/clear` | `{relay_id, consent: true}` : retirer tous les boutons de l’écran |
| `POST /api/v2/control_profiles/generate` | `{relay_id, form_factor?, devices?, name?, save?}` : un écran complet à partir des appareils trouvés (enregistré uniquement avec `save: true`) |
| `POST /api/v2/control_profiles/device_edit` | `{relay_id, allowed}` : autoriser (ou empêcher) un écran en disposition v3 à modifier sa propre disposition |
| `POST /api/v2/control_profiles/live` | `{relay_id, profile_id, live, consent: true}` : rechargement en direct depuis le fichier lié |
| `GET /api/v2/custom_ui` | Le dossier d’interface personnalisée et ses fichiers (valides ou non, avec l’erreur) |
| `GET /api/v2/custom_ui/schema` | Le schéma JSON d’un fichier d’interface |
| `POST /api/v2/custom_ui/validate` | `{doc}` : vérification complète d’un document d’interface, renvoie les contrôles ou la première erreur |
| `POST /api/v2/custom_ui/import` | `{relay_id, file \| doc, profile_id?}` : un profil depuis un fichier (lié) ou un document collé |
| `POST /api/v2/custom_ui/export` | `{relay_id, profile_id, file?}` : écrire le profil sous forme de fichier dans le dossier |

Un bouton est `{label, skill_id, device, device_key, params}`, avec éventuellement `kind` (`confirm`, `toggle`,
`slider`), `page`, `section`, `icon`, `color`, `size`, `slider: {param, min, max, step}` et `off: {skill_id, params}` ;
un profil peut porter `layout: {columns, theme}`. Les profils sont stockés dans `runtime-state.json` sous
`control_profiles`.

Sur le protocole du relais, un Companion qui déclare la capacité `controls_v3` reçoit `set_controls` avec un objet
`layout` (`columns`, `theme`) et des contrôles qui peuvent porter `page`, `section`, `icon`, `color`, `size`, `min`,
`max`, `step` et `state` (types `toggle` et `slider` ajoutés). Il ne reçoit jamais une compétence, une cible ni un
paramètre. Un appui sur un interrupteur ou un curseur ajoute `value` (1/0, ou la position du curseur) ; le PC exécute
l’action « activée » ou « désactivée », ou place la position (dans la plage du propriétaire, sur un palier) dans
l’option du curseur, et refuse tout le reste. Le PC envoie aussi `set_palette`
(`{items: [{palette_id, label, section?, icon?, kind?}], editable}`, jusqu’à 48 éléments, sans action) : ce que
l’écran peut ajouter dans son propre éditeur (« Ajouter » choisit dans la dernière palette envoyée, plus l’onglet
affiché comme `page`). Une modification faite sur l’écran revient sous forme de commande typée
`__layout_edit__:{json}` (480 octets au maximum ; opérations `move`, `remove`, `look`, `add`, `generate`, `columns`)
et reçoit une réponse `report_command`. Code : [`src/runtime/control_profiles.py`](../src/runtime/control_profiles.py),
[`src/runtime/custom_ui.py`](../src/runtime/custom_ui.py),
[`src/ui/views/controls_view.js`](../src/ui/views/controls_view.js). Tests :
[`tests/runtime/test_control_profiles.py`](../tests/runtime/test_control_profiles.py),
[`tests/runtime/test_control_layout_v3.py`](../tests/runtime/test_control_layout_v3.py),
[`tests/runtime/test_custom_ui.py`](../tests/runtime/test_custom_ui.py). Après avoir modifié les constantes du
protocole, lancez `python -m src.runtime.custom_ui` pour rafraîchir le schéma JSON (un test le vérifie).
