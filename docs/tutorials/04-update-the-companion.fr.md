> **Français** · [English](04-update-the-companion.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# 4. Garder le Companion à jour

Les nouvelles fonctionnalités d’OpenBridge ont souvent besoin de la nouvelle application Companion. OpenBridge garde tout seul chaque Companion appairé à jour.

1. Connectez le téléphone au PC (USB ou débogage Wi-Fi). Le serveur vérifie chaque minute ; **Devices > Discover** n’est
   utile que si vous voulez voir l’appareil tout de suite.
2. Quand un écran utilise une version plus ancienne et qu’il est branché, le PC installe l’APK signé automatiquement
   par USB (`adb install -r`). L’application redémarre une fois.
3. **Controls** garde **Update now** pour une reprise manuelle.

L’appairage et vos écrans sont conservés. Cette mise à jour de maintenance est la seule installation que le PC lance
sans nouvelle confirmation. Un Companion antérieur à 0.16 n’indique pas sa version : il est affiché comme « an older
version » et n’est pas mis à jour automatiquement, car le PC ne peut pas savoir s’il est en retard ; utilisez **Update now**.

Si vous compilez OpenBridge vous-même : `python -m dev.build_companion` construit l’APK et écrit sa version à côté ;
c’est ce que le PC propose.
