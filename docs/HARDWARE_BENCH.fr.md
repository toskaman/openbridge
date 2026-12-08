> **Français** · [English](HARDWARE_BENCH.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Banc matériel (Companion sur un vrai téléphone)

`dev/companion_bench.py` exécute les mêmes contrôles qu’une personne, sur un vrai téléphone relié au PC, et indique PASS ou
FAIL pour chaque étape. Utilisez-le avant une version, après une modification du Companion, ou chaque nuit sur un PC de banc.

```
python -m src.server                                   # in another terminal
python -m dev.companion_bench --serial <adb serial> --relay <relay id> --generate --press "Vol +" --out artifacts/bench
```

| Option | Effet |
|---|---|
| `--install path.apk` | exécute d’abord `adb install -r` (l’appairage est conservé) |
| `--generate` | lance « Générer depuis mes appareils », enregistre puis envoie le profil au téléphone |
| `--profile p-xxxx` | envoie un profil existant à la place |
| `--press "Label"` | trouve le contrôle par son texte, le maintient 1,2 s, puis vérifie la ligne de résultat du téléphone **et** l’enregistrement du PC (répétable) |

Sortie : `artifacts/bench/<time>/report.json` et des captures d’écran. Le code de sortie vaut 0 seulement si toutes les étapes ont réussi.

Le banc désactive les animations Android pendant l’exécution (le lecteur d’écran qu’il utilise a besoin d’un écran fixe ; le
Companion respecte « Supprimer les animations ») et restaure le réglage du propriétaire ensuite. Les pressions par défaut ne touchent que le volume du téléphone,
ses applications et le Companion ; appuyer sur un contrôle de TV agit sur la vraie TV.

Une exécution ne compte comme preuve REAL_HARDWARE que pour ce téléphone et les actions pressées. Première exécution :
[preuve](evidence/companion-bench-28nov.md).

## Chaque nuit

`python -m dev.nightly_bench` exécute le banc sans surveillance : il trouve le seul téléphone sur adb et son Companion appairé,
démarre le serveur OpenBridge s’il n’en tourne aucun (puis l’arrête ensuite), presse des contrôles déjà présents à l’écran du téléphone
(par défaut « Open OpenBridge », qui ne fait qu’amener le Companion au premier plan ; il ne génère jamais une nouvelle disposition),
puis écrit `artifacts/bench/latest.json` et ajoute une ligne à `artifacts/bench/history.jsonl`. Code de sortie 0 = PASS.

Planificateur de tâches Windows, chaque nuit à 03:17 :

```
schtasks /Create /SC DAILY /ST 03:17 /TN "OpenBridge nightly bench" /TR "cmd /c cd /d C:\path\to\openbridge && python -m dev.nightly_bench"
```

Supprimez-la avec `schtasks /Delete /TN "OpenBridge nightly bench" /F`.
