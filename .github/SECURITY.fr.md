> **Français** · [English](SECURITY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Politique de sécurité

OpenBridge agit sur de vrais appareils, dans de vrais logements et de vraies entreprises : les rapports de sécurité sont donc traités en priorité absolue.

## Signaler une vulnérabilité

**N’ouvrez pas de ticket ni de discussion publique pour un problème de sécurité.**

Écrivez à **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=%5BSECURITY%5D%20OpenBridge)** avec l’objet
`[SECURITY] OpenBridge`, et incluez :

- ce que vous avez trouvé et où (fichier, endpoint, message de protocole ou parcours d’appareil) ;
- les étapes pour le reproduire, ainsi que la version ou le commit testé ;
- l’impact que vous attendez (par exemple : une action exécutée sans consentement, un contournement d’appairage, des données qui quittent la machine) ;
- si vous souhaitez être crédité, et sous quel nom.

Ce qui se passe ensuite :

1. Vous recevez un accusé de réception, normalement sous **3 jours ouvrés**.
2. Le rapport est reproduit et évalué, et vous êtes tenu informé de son avancement.
3. Un correctif est préparé en privé, testé, puis publié. Les avis de sécurité sont publiés dès que les utilisateurs peuvent mettre à jour.
4. Avec votre permission, vous êtes crédité dans l’avis et le [changelog](../CHANGELOG.md).

Les rapports en anglais ou en français sont les bienvenus. Une recherche de bonne foi qui respecte les règles ci-dessous ne fera pas l’objet de poursuites.

## Périmètre

Sont dans le périmètre : tout ce qui se trouve dans ce dépôt, y compris le serveur PC, la CLI, l’interface web locale, le relais et
le protocole d’appairage, le Companion Android / Android TV / Wear OS, les adaptateurs d’appareils, les agents PC et le
pont ENGO / ActiveLook.

Hors périmètre : les produits et services tiers avec lesquels OpenBridge communique (signalez-les à leurs éditeurs ; si le
problème touche les utilisateurs d’OpenBridge, un court message nous aide aussi), et les dénis de service consistant à inonder un appareil de votre propre réseau.

## Règles pour les tests

- Testez uniquement sur des appareils et des comptes que vous possédez, ou pour lesquels vous avez une autorisation écrite.
- N’accédez pas aux données d’autrui, ne les modifiez pas et ne les supprimez pas.
- Laissez-nous un délai raisonnable pour publier un correctif avant toute divulgation publique.

## Contrôles automatisés

- **CodeQL** analyse le serveur Python, l’interface web et le Companion Android à chaque changement et chaque semaine.
- **OpenSSF Scorecard** publie une note indépendante des pratiques de sécurité du projet.
- **Commits et tags signés** par le mainteneur.
- **Le téléchargement Windows** est construit en CI, testé de fumée et publié avec la provenance de build Sigstore. Vérifiez un téléchargement
  avec `gh attestation verify OpenBridge-Windows-x64.zip --repo toskaman/openbridge`.

## Versions prises en charge

Les correctifs de sécurité arrivent d’abord sur la branche `main`, puis dans une version corrective des versions prises en charge listées dans la
[politique de support](../docs/SUPPORT.fr.md) (aujourd’hui : 0.8.x, 0.7.x jusqu’au 28 mars 2027 et 0.6.x jusqu’au 13 mars 2027 ; correctifs critiques pour 0.5.x jusqu’au 3 mars 2027 et pour 0.4.x jusqu’au 23 février 2027). Chaque téléchargement
de version est fourni avec une attestation de build Sigstore et un SBOM CycloneDX (`OpenBridge-Windows-x64.cdx.json`, également
attesté).

## Modèle de menaces et permissions

- [Modèle de menaces](../docs/THREAT_MODEL.fr.md) : actifs, frontières de confiance (interface web locale, relais Companion, flux de sites industriels,
  Bluetooth vers les lunettes, Home Assistant et MQTT, IA locale et connectée), ce qui protège chacun aujourd’hui, et les
  lacunes connues. Une revue de sécurité externe n’a pas encore été réalisée.
- [Permissions et approbations](../docs/PERMISSIONS.fr.md) : ce qu’OpenBridge peut faire, qui l’approuve, et comment désactiver chaque partie
  ou révoquer un appareil.

## Conception de sécurité, en bref

- **Le consentement d’abord :** les actions privilégiées nécessitent l’approbation explicite du propriétaire, et chaque autorisation peut être révoquée.
- **Résultats vérifiés :** l’appareil est relu après chaque action ; les résultats non confirmés sont étiquetés *non vérifiés*.
- **Messages de relais signés :** l’appairage utilise un code sur l’appareil ; les messages sont scellés (AEAD), expirent et sont protégés
  contre le rejeu.
- **Local par défaut :** l’IA tourne sur la machine du propriétaire et rien n’est envoyé à un cloud, sauf si le propriétaire connecte
  une IA distante à la main. Voir la [note de confidentialité](../docs/PRIVACY.fr.md).

Détails : [sécurité du relais](../docs/RELAY_SECURITY.fr.md) · [transactions et annulation](../docs/TRANSACTION_AND_UNDO.fr.md) ·
[limites connues](../docs/KNOWN_LIMITATIONS.fr.md).
