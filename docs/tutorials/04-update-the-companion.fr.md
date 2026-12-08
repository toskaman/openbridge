> **Français** · [English](04-update-the-companion.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# 4. Garder le Companion à jour

Les nouvelles fonctionnalités d’OpenBridge ont souvent besoin de la nouvelle application Companion. Le PC vous prévient quand un écran
est en retard et installe la mise à jour pour vous.

1. Connectez le téléphone au PC (USB ou débogage Wi-Fi) et appuyez sur **Devices > Discover**.
2. Sur **Home**, **Update the Companion to 0.16.0** apparaît quand un écran utilise une version plus ancienne. Dans **Custom
   controls**, le même écran affiche **Companion 0.16.0 is ready** avec **Update now**.
3. Appuyez sur **Update now**, confirmez. L’application est installée par USB (`adb install -r`) et redémarre une fois.

L’appairage et vos écrans sont conservés. Un Companion antérieur à 0.16 n’indique pas sa version : il est affiché comme
« an older version » et peut être mis à jour de la même façon.

Si vous compilez OpenBridge vous-même : `python -m dev.build_companion` construit l’APK et écrit sa version à côté ;
c’est ce que le PC propose.
