> **Français** · [English](HEADLESS_DEPLOYMENT.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Déploiement sans interface graphique

OpenBridge fonctionne sans écran, sans bureau et sans navigateur. La CLI et le
serveur n’ont besoin que de la bibliothèque standard de Python et de ce dépôt.

## Au premier plan

```bash
openbridge serve --headless --port 18765
openbridge agent start --port 9876
```

`openbridge serve` et `python -m src.server` démarrent le même serveur : les appairages Companion enregistrés, le consentement PC et les appareils adb Wi-Fi mémorisés (tous sous `%LOCALAPPDATA%/OpenBridge`, ou `~/.local/share/OpenBridge`) sont chargés par
les deux. La ligne de démarrage dit ce qui est réel : `real devices, owner-approved actions; N paired Companion(s); ...`. Définissez
`OPENBRIDGE_SERVE_EPHEMERAL=1` pour un serveur jetable sans état enregistré (tests, démonstrations).

Les deux gèrent SIGINT/SIGTERM (ou Ctrl+C / l’arrêt du service sous Windows) :
les requêtes HTTP en cours se terminent, les journaux sont vidés, les workers de modèles et les écouteurs d’agent
se ferment, aucun socket orphelin ne subsiste.

## Santé

- Le démarrage affiche l’adresse d’écoute sur stderr.
- `openbridge doctor` indique l’état de préparation de chaque fonctionnalité (`READY`, `MISSING`,
  `MODEL_NOT_FOUND`, `AUTH_REQUIRED`, `BLOCKED`, ...). L’état global `READY`
  n’apparaît que lorsque toutes les fonctionnalités sondées sont prêtes.
- `openbridge test smoke` est le contrôle de vivacité supervisé.

## Linux (systemd)

```ini
[Unit]
Description=OpenBridge headless server
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/opt/openbridge
ExecStart=/usr/bin/python3 -m src.cli serve --headless --port 18765
Restart=on-failure
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
```

Stockez `OPENBRIDGE_META_KEY` dans le magasin d’identifiants du gestionnaire de services
(`LoadCredential=`), jamais dans le fichier d’unité.

## Windows (tâche planifiée, sans interface)

Exécution à l’ouverture de session, sans fenêtre de console :

```powershell
$action = New-ScheduledTaskAction -Execute 'python.exe' `
  -Argument '-m src.cli serve --headless --port 18765' `
  -WorkingDirectory 'C:\OpenBridge'
$trigger = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -TaskName 'OpenBridge' -Action $action `
  -Trigger $trigger -RunLevel Highest
```

Arrêtez avec `Unregister-ScheduledTask` ou le Planificateur de tâches ; l’arrêt équivalent à SIGTERM
vide les journaux avant de quitter.

## Flux de travail SSH

```bash
ssh user@linux-node
openbridge doctor
openbridge agent start
```

Enrôlez le nœud depuis une autre machine uniquement via les transports enregistrés et
approuvés par le propriétaire (`devices discover`, `devices pair`). La CLI
ne suppose jamais un accès arbitraire à un shell distant.
