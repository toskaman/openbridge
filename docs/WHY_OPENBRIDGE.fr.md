> **Français** · [English](WHY_OPENBRIDGE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Pourquoi OpenBridge

[← Retour au README](../README.fr.md)

## L’idée, en 30 secondes

Chaque maison et chaque entreprise est remplie d’appareils qui **pourraient** s’entraider mais **ne le feront jamais**, parce que chaque marque vit dans sa propre application, son propre cloud, sa propre télécommande.

**OpenBridge est la couche manquante entre eux.** Voyez-le comme un traducteur universel doublé d’un assistant prudent :

- 🔎 Il **trouve** ce qui vous entoure et apprend ce que chaque appareil peut *réellement* faire.
- 🧠 Vous **demandez en langage naturel** (français ou anglais, à l’écrit ou à la voix) depuis n’importe quel écran.
- ✨ L’IA **invente le contrôle dont vous avez besoin**, même qu’aucun fabricant n’a jamais livré, comme les boutons de l’aspirateur sur une TV.
- 🛡️ Vous **approuvez**, il agit, puis il **vérifie sur l’appareil lui-même** que cela a vraiment fonctionné.

<p align="center">
  <img src="assets/readme/how-it-works.svg" alt="Comment ça marche : découvrir, comprendre, créer, approuver et vérifier" width="100%">
</p>

## Pourquoi c’est différent

<table>
  <tr>
    <td width="50%" valign="top">
      <h4>✨ L’IA crée, elle ne se contente pas de choisir</h4>
      La plupart des applications domotiques ne proposent que des intégrations préparées par quelqu’un. OpenBridge <b>compose de nouveaux contrôles</b> à partir de ce que vos appareils peuvent faire de manière vérifiable, et les place sur l’écran que vous choisissez : TV, montre, téléphone ou PC.
    </td>
    <td width="50%" valign="top">
      <h4>✅ « Fait » veut dire fait</h4>
      Envoyer une commande n’est pas une preuve. Après chaque action, OpenBridge <b>relit l’appareil</b> pour confirmer que le changement a réellement eu lieu. S’il ne peut pas confirmer, il indique <i>non vérifié</i>. Jamais de faux succès.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>🛡️ Vous gardez le contrôle</h4>
      Rien de privilégié ne s’exécute sans votre accord. Chaque contrôle peut être <b>révoqué instantanément</b>, les refus sont affichés avec une raison, et les actions éligibles peuvent être <b>annulées</b>. Les commandes entre appareils sont signées, expirent et sont protégées contre le rejeu.
    </td>
    <td valign="top">
      <h4>🔒 Privé par défaut</h4>
      L’IA tourne <b>localement sur votre propre machine</b>, gratuitement. Aucun modèle payant n’est intégré : si vous voulez une autre IA, <a href="AI_PROVIDERS.md">connectez votre propre IA ou API</a> à la main (LM Studio, Ollama, llama.cpp, OpenRouter…), utilisée uniquement avec votre consentement. Votre maison n’a pas besoin de quitter votre maison.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <h4>🔌 Fonctionne avec ce que vous possédez déjà</h4>
      Aucun nouveau hub à acheter. Un PC sans Bluetooth peut tout de même atteindre des appareils Bluetooth <b>via votre téléphone ou votre TV</b>. Même les machines Windows XP et Windows 7 peuvent rejoindre le réseau.
    </td>
    <td valign="top">
      <h4>🧾 Un reçu pour tout</h4>
      Chaque exécution se termine par un reçu : ce qui a été demandé, ce qui a été approuvé, ce qui a été fait, ce qui a été vérifié. Un plantage au milieu ? Il <b>ne relance jamais aveuglément</b> une action. Il vous dit exactement où il s’est arrêté.
    </td>
  </tr>
</table>

## Déjà construit, en attente de plus de matériel

Ces capacités sont **implémentées et couvertes par des tests automatisés**. Il leur manque désormais plus d’appareils réels pour être validées :

| Capacité | En une phrase |
|---|---|
| **Transplantation de capacité** | Donner à un appareil une fonction qu’il n’a jamais eue, puis la retirer proprement. |
| **Migration de contrôle** | Déplacer un contrôle actif de votre montre vers votre TV (et inversement) sans perdre les autorisations. |
| **Compositeur de workflows** | Enchaîner jusqu’à 8 étapes entre appareils. Chaque étape est rapportée honnêtement, les échecs ne sont jamais cachés. |
| **Routage adaptatif** | Si un chemin vers un appareil meurt, en utiliser un autre, sans jamais exécuter deux fois. |
| **Diagnostics d’appareils** | Demander *« pourquoi ça ne marche pas ? »* et obtenir une réponse fondée uniquement sur des faits observés. |
| **Tableaux de bord portables** | Exporter un ensemble de contrôles, le déplacer vers une autre maison et le réapprouver. Aucune autorisation n’est héritée. |

**Idée en développement (concept uniquement, non intégrée) :** [OpenBridge sans PC](concepts/PC_LESS_OPENBRIDGE.md) : les appareils s’utilisent directement entre eux grâce à un client sur mesure qui se met à jour tout seul et à un serveur OpenBridge sur Internet.

**Nouveau : [passerelle Home Assistant](HOME_ASSISTANT.fr.md).** Tout ce que votre Home Assistant connaît (lumières, prises, thermostats, stores, serrures, robots, y compris les appareils Matter, Zigbee et Thread) rejoint OpenBridge, avec en plus le consentement, la relecture et l’annulation exacte. OpenBridge ne déverrouille jamais une porte, ne bouge jamais une porte de garage et ne touche jamais à une alarme. Vérifié sur une vraie instance Home Assistant avec ses appareils de démonstration (13/13) ; les appareils physiques via Home Assistant ne sont pas encore testés.

**Nouveau : [des appareils qui apprennent et se parlent](DEVICE_LEARNING.fr.md).** OpenBridge apprend ce qui fonctionne réellement sur chaque appareil, suggère des fonctions inter-appareils construites uniquement à partir d’actions prouvées (mode Cinéma, Je quitte la maison…), et laisse un appareil en déclencher un autre une fois que vous l’avez approuvé. Testé en soak avec 1 480 actions réelles : 92,8 % vérifiées par relecture ([preuve](evidence/device-learning-soak-22nov.md)).

**Nouveau : parlez à votre maison.** `openbridge ha say "dim the kitchen lights to 30%"`, en français, en anglais américain ou britannique : le modèle local d’OpenBridge comprend, le gate vérifie, Home Assistant agit et le résultat est relu. 47 / 47 demandes vocales comprises sur un vrai Home Assistant ([comment il a été entraîné, et ses limites](AI_TRAINING.fr.md)).

**Nouveau : vos messages, la TV et l’aspirateur sur les lunettes ENGO.** Discord, Telegram et SMS glissent dans le champ de vision ; un geste traverse une télécommande TV, l’aspirateur et les commandes vocales prononcées dans le téléphone. Rien n’agit avant une autorisation unique sur le PC ([lunettes ENGO](GLASSES.fr.md)).

**Prochaines intégrations sur la feuille de route :** [lunettes ENGO / ActiveLook HUD](partners/ENGO.fr.md) (sur le banc depuis le 26 novembre 2026 ; [écrans industriels](INDUSTRIAL_HUD.fr.md)) · Matter natif · ESPHome · OpenWrt · FRITZ!Box · davantage de TV, d’objets portables, de robots et d’interfaces VE / automobile.

<details>
<summary><b>Plus de captures d’écran</b></summary>
<br>
<p align="center">
  <img src="assets/readme/tv-companion-quick-controls.png" width="90%" alt="Le companion OpenBridge sur une TV Android avec des contrôles rapides générés par l’IA"><br>
  <sub>Le companion OpenBridge sur une vraie TV Android, avec des contrôles rapides créés à la demande.</sub>
</p>
<p align="center">
  <img src="assets/readme/device-fabric.png" width="90%" alt="Device Fabric : ce qu’OpenBridge a découvert autour du PC"><br>
  <sub>Device Fabric : tout ce qui a été découvert autour du PC, et exactement ce que chaque appareil est autorisé à faire (observer, lire ou contrôler avec consentement).</sub>
</p>
</details>
