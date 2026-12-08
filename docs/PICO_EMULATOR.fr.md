> **Français** · [English](PICO_EMULATOR.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Tester sur l’émulateur PICO

L’[émulateur PICO officiel](https://developer.picoxr.com/document/spatial-toolkit/install-pico-emulator/)
exécute PICO OS 6 (Android 16, x86_64) sur un PC. OpenBridge l’utilise pour tester l’application Companion sur un
casque PICO sans en posséder un. Dernière exécution : 24 novembre 2026, PICO Emulator 6.2.1, PICO OS 6.2.0.
[Preuve](evidence/pico-emulator-24nov.md)

## L’installer (Windows)

1. Installez le CLI PICO (nécessite Node.js 18+) et désactivez sa télémétrie :

   ```powershell
   npm install -g @picoxr/pico-cli
   setx PICO_CLI_NO_TELEMETRY 1
   setx ANDROID_HOME D:\Android\Sdk
   setx PICO_HOME D:\PICO
   ```

2. Installez les composants du SDK Android dont l’émulateur a besoin. Le lanceur `.bat` découpe les arguments sur
   `;`, passez-les donc dans un fichier :

   ```powershell
   "platforms;android-35`nsources;android-35" | Set-Content sdk35.txt
   & $env:ANDROID_HOME\cmdline-tools\latest\bin\sdkmanager.bat --package_file=sdk35.txt
   ```

3. Installez l’émulateur, créez un AVD et démarrez-le :

   ```powershell
   pico-cli doctor --fix
   pico-cli emulator install
   pico-cli emulator create          # we named ours OpenBridge_PICO
   pico-cli emulator start --avd OpenBridge_PICO
   pico-cli emulator status
   ```

   Remarque : `pico-cli doctor --fix` installe aussi le « knowledge runtime » de PICO (uv et graphify) pour ses
   fonctions d’assistant IA. OpenBridge ne l’utilise pas.

4. Vérifiez avec `adb devices` : l’émulateur apparaît comme `emulator-5554` ou `emulator-5556`.

## Lancer le test d’appairage de bout en bout

L’image x86_64 de l’émulateur fait planter les applications accélérées par le matériel (voir ci-dessous),
construisez donc le Companion avec le rendu logiciel pour ce test uniquement :

```powershell
python -m dev.build_companion --software-rendering
$env:ANDROID_SERIAL = 'emulator-5556'      # the PICO emulator, if several devices are connected
python scripts\verify\cloud_e2e.py --apk artifacts\companion\openbridge-companion-software-rendering.apk --out D:\PICO\e2e
```

`cloud_e2e.py` installe l’APK, l’appaire avec un code lu à l’écran du casque, envoie une commande signée, la
vérifie avec un oracle indépendant (le service Android et le forward adb), puis révoque le relais et vérifie que
celui-ci est refusé. Le verdict se trouve dans `D:\PICO\e2e\verdict.json`.

Ne livrez jamais l’APK en rendu logiciel : les vrais casques utilisent la construction normale.

## Ce que nous avons constaté (pour PICO)

- **Les applications accélérées par le matériel plantent sur l’émulateur.** Environ 2 secondes après le
  lancement, le support spatial de HWUI charge
  `SpatialRuntimeService.apk!/lib/arm64-v8a/libspatial_client.so` et abandonne (`SIGABRT`) parce que la
  bibliothèque est compilée pour `EM_AARCH64`, pas `EM_X86_64`. Cela arrive à toute application avec
  l’accélération matérielle activée (le comportement par défaut), pas seulement à OpenBridge. Les vrais casques
  PICO sont en arm64 et ne sont pas touchés. Contournement : `android:hardwareAccelerated="false"` dans les
  constructions de test.
- **Le casque a plusieurs écrans.** `dumpsys window` liste un `mCurrentFocus` par écran ; le test accepte toute
  ligne qui nomme le Companion.
- **Les boîtes de dialogue système prennent le focus.** La boîte « Activer le Bluetooth ? » s’affiche au-dessus
  du Companion ; le test appuie sur son bouton d’autorisation via `uiautomator dump`.
- **Le Bluetooth est désactivé sur l’émulateur**, donc un scan Bluetooth est refusé avec une erreur signée. Cela
  prouve tout de même l’aller-retour signé.

## Limites

- C’est un émulateur, pas un casque : il compte comme émulateur officiel de plateforme, jamais comme matériel
  testé.
- OpenBridge voit le casque comme un téléphone (catégorie `phone`). Une catégorie casque distincte est un
  travail futur.
