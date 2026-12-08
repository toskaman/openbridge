> **Français** · [English](OFFLINE_DEMO.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Démonstration hors ligne d’OpenBridge (sans matériel)

La démonstration hors ligne prouve que l’installation fonctionne de bout en bout sans aucun appareil,
modèle ni accès réseau. C’est le même contrôle que le laboratoire clean-room exécute sur
chaque plateforme.

## Lancer la démonstration

```sh
python -m src.cli demo
```

La sortie attendue se termine par `DEMO_COMPLETE` avec les comptes de préparation
(`Ready for the offline demo: n/n required checks passed`). Si un contrôle requis
échoue, vous obtenez `DEMO_BLOCKED` avec le nom des contrôles en échec — corrigez-les
et relancez. Rien n’est ignoré silencieusement.

`python -m src.cli judge demo` est l’ancien nom de la même commande et fonctionne toujours.

## Ce que la démonstration exerce

- La séparation de préparation de la CLI (contrôles requis vs facultatifs)
- Des flux d’appareils adossés à des fixtures (aucun matériel réel touché)
- Des diagnostics qui signalent explicitement les éléments manquants au lieu d’échouer silencieusement
- Un arrêt propre sans processus orphelin

## Contrôles Companion

```sh
python -m src.cli test smoke   # fast offline smoke
python -m src.cli test jury    # older jury test path, kept for history
python -m unittest discover -s tests  # full controlled suite, no hardware needed
```

## Notes

- La démonstration est étiquetée comme telle partout où elle apparaît ; elle reproduit uniquement le sous-ensemble
  sûr. Le comportement sur appareil réel est couvert séparément par les lignes de preuve vérifiées
  ([DEVICE_EVIDENCE.json](DEVICE_EVIDENCE.json),
  [HARDWARE_TEST_MATRIX.md](HARDWARE_TEST_MATRIX.md)).
- Les visites guidées scriptées de l’interface (`tour-*.webm` dans le paquet média) montrent les mêmes flux
  dans un navigateur ; elles sont étiquetées EMULATOR et ne constituent pas des preuves matérielles.
