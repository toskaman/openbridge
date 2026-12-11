> **Français** · [English](PERMISSIONS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Permissions et approbations d’OpenBridge

Ce guide explique ce qu’OpenBridge est autorisé à faire, qui approuve chaque action et comment désactiver chaque fonction. Chaque affirmation ci-dessous correspond au code et à la documentation actuels du dépôt.

## 1. Consentement et approbations avant les actions

**Ce qu’il peut faire**
- Exécuter des primitives typées autorisées, des workflows, des liens entre appareils, des compétences enregistrées et des tâches PC après approbation explicite du propriétaire ([src/cli.py](../src/cli.py), [safety/BOUNDARIES.md](safety/BOUNDARIES.md)).
- Lier les actions de la CLI à `--consent ALLOW` ou à un hash d’aperçu (`--consent <hash>`) afin que `--yes` ne puisse pas contourner l’approbation ([src/cli.py](../src/cli.py)).
- Lier chaque case de consentement de l’interface web à une commande et à un shell exacts, en consommant le consentement avant l’envoi ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)).
- Activer le contrôle profond du PC Windows uniquement si le propriétaire l’autorise PC par PC ([src/fabric/pc_consent.py](../src/fabric/pc_consent.py)).

**Ce qu’il ne peut pas faire**
- Exécuter une proposition d’IA sans l’approbation du propriétaire ([safety/BOUNDARIES.md](safety/BOUNDARIES.md)).
- Réutiliser une case de consentement pour deux commandes, ou après modification de la commande ou du shell ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)).
- Écrire dans les routeurs ou les box FAI ; ils sont en lecture seule par politique ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md)).
- Exécuter des compétences ou des liens entre appareils nouvellement enregistrés ou importés avant leur approbation par le propriétaire ([src/cli.py](../src/cli.py)).

**Comment le désactiver**
- Refusez les approbations en attente avec `openbridge approvals deny`, révoquez les capacités avec `openbridge capabilities revoke <capability_id>`, ou supprimez les liens et les compétences (`openbridge links remove ID`, `openbridge skills remove ID`) ([src/cli.py](../src/cli.py), [GDPR.md](GDPR.fr.md)).
- Laissez le contrôle complet PC par PC désactivé (il l’est par défaut ; stocké dans `pc_full_control.json`, [src/server.py](../src/server.py)).

## 2. Relecture et annulation

**Ce qu’il peut faire**
- Enregistrer un instantané SQLite durable avant l’écriture, relire l’état réel de l’appareil après l’écriture, et annuler vers l’état d’origine exact ou récupérer après un plantage ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md), [src/core/transactions.py](../src/core/transactions.py)).
- Enregistrer les changements d’environnement effectués hors du moteur de transaction (installation du Companion, ADB Wi-Fi, application réactivée, Bluetooth, authentification Freebox) et restaurer les éléments choisis lors de « Terminer la session » ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md), [src/fabric/session.py](../src/fabric/session.py)).

**Ce qu’il ne peut pas faire**
- Écrire lorsque la restauration exacte est impossible (`can_restore` échoue en mode fermé) ou écraser des changements externes ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md)).
- Détourner Undo en changeant une liste déroulante de l’interface après un changement vérifié ([release/CONTROL_CONSENT_REVIEW.md](release/CONTROL_CONSENT_REVIEW.md)).
- Marquer comme vérifié un résultat non confirmé ; les écritures non confirmées sont étiquetées comme non vérifiées ([SECURITY.md](../.github/SECURITY.fr.md)).
- Annuler automatiquement des éléments sans inverse programmatique ; ceux-ci sont affichés comme `MANUAL` avec les étapes exactes ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md)).

**Comment le désactiver**
- L’instantané, la relecture et les gardes en mode fermé sont intégrés au runtime et ne peuvent pas être désactivés pour les écritures physiques ([safety/BOUNDARIES.md](safety/BOUNDARIES.md)).
- Annulez une action de session avec `openbridge sessions undo` (nécessite `--consent`) ou utilisez la liste de restauration « Terminer la session » ([src/cli.py](../src/cli.py), [TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md)).

## 3. Companion sur téléphone, TV ou montre

**Ce qu’il peut faire**
- Effectuer des scans BLE bornés lorsque le PC le demande, et renvoyer des résultats en lecture seule ([BLUETOOTH_LOCAL_AND_REMOTE.md](BLUETOOTH_LOCAL_AND_REMOTE.fr.md), [RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Afficher les boutons autorisés par le propriétaire (`{control_id, label}`), mettre en file une seule demande d’appui long à la fois et afficher le résultat signé du PC ([RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Mettre en file des commandes saisies pour le PC et relayer la liaison BLE des lunettes ENGO ([src/runtime/companion_commands.py](../src/runtime/companion_commands.py), [src/glasses/phone_feed.py](../src/glasses/phone_feed.py)).
- Signaler le consentement permanent de contrôle complet de l’appareil s’il est activé sur cet appareil ([src/runtime/remote_controls.py](../src/runtime/remote_controls.py)).

**Ce qu’il ne peut pas faire**
- Choisir la compétence, la cible ou les paramètres d’un contrôle ; inventer des identifiants inconnus ; ou lier `pc_run` à un bouton ([RELAY_SECURITY.md](RELAY_SECURITY.fr.md), [src/runtime/control_profiles.py](../src/runtime/control_profiles.py)).
- Répéter un identifiant de requête ou envoyer une action sur un simple tap (l’envoi par maintien est obligatoire, [RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Ouvrir seul une connexion vers le PC ; le PC interroge le Companion sur le canal relais signé ([RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Déclencher des actions à partir des seules observations BLE ([RISK_REGISTER.md](RISK_REGISTER.fr.md)).

**Comment le désactiver**
- Révoquez tous les contrôles d’un relais avec `openbridge dashboards revoke --relay <RID> --consent <hash>` ou effacez les contrôles dans l’interface du PC ([src/cli.py](../src/cli.py), [src/runtime/control_profiles.py](../src/runtime/control_profiles.py)).
- Fermez l’application Companion sur l’appareil pour arrêter les scans et l’interrogation active du relais ([BLUETOOTH_LOCAL_AND_REMOTE.md](BLUETOOTH_LOCAL_AND_REMOTE.fr.md)).

## 4. Lunettes connectées (ENGO / ActiveLook)

**Ce qu’il peut faire**
- Afficher des menus, des notifications du téléphone, des contrôles TV/aspirateur, les réponses du VoiceAI Oracle et des écrans HUD industriels (alarmes, proximité de véhicules, procédures, messages du site) ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md), [src/glasses/hub.py](../src/glasses/hub.py)).
- Renvoyer les réponses du porteur par double-tap (`acked`, `seen`, `step_done`, `procedure_finished`, `info_seen`) à OpenBridge et aux flux de site connectés ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).

**Ce qu’il ne peut pas faire**
- Remplacer les protections, les arrêts d’urgence, l’anti-collision certifié ou les systèmes de détection de personnes ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).
- Signaler les simples taps sur les ENGO 3 ; les double-taps arrivent environ 2 s en retard et les polices du firmware omettent les accents ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).
- Afficher comme dégagé un véhicule silencieux et proche ; il affiche `NO SIGNAL` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).

**Comment le désactiver**
- Arrêtez `openbridge glasses run`, ou révoquez l’autorisation du hub des lunettes avec `openbridge glasses` ([src/glasses/cli.py](../src/glasses/cli.py)).
- Omettez `--site` pour garder les écrans HUD industriels désactivés ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).

## 5. Exposition réseau et écouteurs par défaut

**Ce qu’il peut faire**
- Lier le serveur principal et l’interface web au seul loopback `127.0.0.1` (par exemple `openbridge serve --headless --port 18765`, [src/server.py](../src/server.py), [HEADLESS_DEPLOYMENT.md](HEADLESS_DEPLOYMENT.fr.md)). `--host 0.0.0.0` n’existe que pour l’image Docker : publiez le port sur le loopback de l’hôte (`docker run -p 127.0.0.1:18765:18765 ...`) ; les requêtes ne reçoivent quand même une réponse que si elles sont adressées à `127.0.0.1:18765`.
- Lier le webhook HUD industriel à `127.0.0.1:8795` par défaut ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Ouvrir des écouteurs LAN facultatifs uniquement lorsqu’ils sont démarrés explicitement : agent BridgeWindows (`--windows-bridge` sur une adresse LAN précise, [src/server.py](../src/server.py), [RISK_REGISTER.md](RISK_REGISTER.fr.md)), agent headless (`openbridge agent start --port 9876`, [HEADLESS_DEPLOYMENT.md](HEADLESS_DEPLOYMENT.fr.md)), et portail LAN limité dans le temps pour l’installation/l’APK ([src/fabric/apk_portal.py](../src/fabric/apk_portal.py)).
- Exécuter le serveur MCP en lecture seule sur stdio, sans socket d’écoute ([src/mcp/server.py](../src/mcp/server.py)).

**Ce qu’il ne peut pas faire**
- Exposer l’interface web principale sur les interfaces LAN par défaut ([src/server.py](../src/server.py)).
- Écouter sur le PC pour des connexions Companion entrantes ([RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Envoyer de la télémétrie, des analyses ou des rapports de plantage ([PRIVACY.md](PRIVACY.fr.md)).

**Comment le désactiver**
- Arrêtez le serveur ou l’agent avec Ctrl+C, SIGTERM ou l’arrêt du service ; l’arrêt vide les requêtes, vide les journaux et ferme les écouteurs ([HEADLESS_DEPLOYMENT.md](HEADLESS_DEPLOYMENT.fr.md)).
- Omettez `--windows-bridge` et `--webhook-host` pour garder les écouteurs HTTP sur le loopback uniquement.

## 6. Webhook et jetons du HUD industriel

**Ce qu’il peut faire**
- Accepter des charges JSON `POST /hud` (`openbridge.hud/1`, jusqu’à 16 Kio et 50 messages) et servir `GET /hud/state` et `GET /hud/events?after=N` ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md), [src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Envoyer facultativement chaque réponse du porteur en JSON à `--webhook-callback URL`. L’URL doit être sur le réseau local (refusée au démarrage sinon) ; elle est appelée sans proxy ni redirection ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).

**Ce qu’il ne peut pas faire**
- Se lier à une adresse autre que `127.0.0.1`, `localhost` ou `::1` sans `--webhook-token` ; le démarrage lève `ValueError` ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Accepter des requêtes avec un en-tête `Authorization: Bearer <token>` absent ou incorrect lorsqu’un jeton est défini (vérifié avec `hmac.compare_digest`, [src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Appliquer des charges malformées ou surdimensionnées ; elles échouent avec HTTP 400 ou 413 ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).

**Comment le désactiver**
- Omettez `--webhook` au démarrage de `openbridge glasses run`, omettez `--webhook-callback` pour arrêter les POST sortants, ou arrêtez le hub des lunettes ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).

## 7. Poller Modbus TCP en lecture seule

**Ce qu’il peut faire**
- Interroger les registres de maintien d’un automate LAN avec la fonction 3 de Modbus TCP (`1..125` registres par lecture) et lever ou effacer les alarmes du HUD à partir de seuils avec hystérésis ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py), [INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).

**Ce qu’il ne peut pas faire**
- Écrire des registres, écrire des bobines ou modifier l’état de l’automate ; seule la fonction 3 est implémentée ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).
- Interroger une adresse IP non locale ou publique ; `netguard.local_host` lève `PermissionError` ([src/glasses/industrial_feed.py](../src/glasses/industrial_feed.py)).

**Comment le désactiver**
- Omettez `--modbus` et `--modbus-rules` lors de l’exécution de `openbridge glasses run`, ou arrêtez le hub des lunettes ([INDUSTRIAL_HUD.md](INDUSTRIAL_HUD.fr.md)).

## 8. Modèles d’IA (locaux et connectés par le propriétaire)

**Ce qu’il peut faire**
- Exécuter par défaut les modèles Meta locaux épinglés sur Ollama en loopback (Fast : Llama 3.2 3B ; Smart : Muse Glimmer 30B) et la transcription vocale locale sans trafic cloud ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md), [src/ai/stt_local.py](../src/ai/stt_local.py)).
- Appeler une API compatible OpenAI ou Ollama ajoutée par le propriétaire uniquement après configuration manuelle et consentement explicite pour chaque requête non loopback ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).

**Ce qu’il ne peut pas faire**
- Livrer ou appeler un modèle cloud payant intégré ([safety/BOUNDARIES.md](safety/BOUNDARIES.md), [AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).
- Appeler un point de terminaison non listé, suivre des redirections HTTP, utiliser les proxys système ou stocker `api_key` dans `ai_providers.json` ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).
- Utiliser du simple `http://` hors loopback et réseau local privé ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).
- Ignorer l’aperçu, le consentement ou la vérification par relecture lorsqu’il propose une action ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).

**Édition démo :** les téléchargements publics (zip Windows, image Docker, installeurs en une commande) utilisent uniquement des modèles publics : le Llama 3.2 3B épinglé lorsqu’il est installé dans Ollama, sinon aucun modèle. Le modèle de commandes propre à OpenBridge n’y est jamais utilisé ([src/runtime/edition.py](../src/runtime/edition.py)).

**Comment le désactiver**
- Supprimez un fournisseur et sa clé stockée avec `python -m src.cli ai remove <name>`, ou désactivez-le dans Réglages -> IA connectée ou via `POST /api/v2/ai/providers/activate` avec `{"name": null}` ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).
- Les appareils restent pleinement utilisables sans aucun modèle d’IA en cours d’exécution ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md)).

## 9. Comment révoquer un appareil

**Ce qu’il peut faire**
- Révoquer immédiatement tous les boutons d’un Companion appairé avec `openbridge dashboards revoke --relay <RID> --consent <hash>` ([src/cli.py](../src/cli.py)), ou révoquer l’appairage depuis le PC afin que la clé d’appairage soit supprimée et que toutes les autorisations de ce relais cessent ([PRIVACY.md](PRIVACY.fr.md), [RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Un nouvel appairage d’un Companion invalide aussi les autorisations précédentes, car les autorisations sont liées à l’empreinte de la clé du relais ([RELAY_SECURITY.md](RELAY_SECURITY.fr.md)).
- Effacer les données locales d’intégration avec `openbridge ai remove <name>`, `openbridge learn reset --consent ALLOW`, `openbridge quality disable --forget`, `openbridge skills remove ID`, `openbridge links remove ID`, ou en supprimant le dossier de données (`%LOCALAPPDATA%\OpenBridge` ou `~/.local/share/OpenBridge`) ([AI_PROVIDERS.md](AI_PROVIDERS.fr.md), [GDPR.md](GDPR.fr.md)).

**Ce qu’il ne peut pas faire**
- Annuler physiquement une opération déjà admise avant une révocation ou un arrêt, ni rappeler des octets d’observation déjà livrés ([RELAY_SECURITY.md](RELAY_SECURITY.fr.md), [release/THREAT_REVIEW.md](release/THREAT_REVIEW.md)).
- Dissocier un Companion via une sous-commande CLI documentée : une commande CLI de dissociation dédiée n’est pas encore documentée dans les fichiers joints.

**Comment le désactiver**
- Révoquez les contrôles et l’appairage du relais depuis le PC, arrêtez le serveur OpenBridge (`server_close` arrête l’interrogation et les nouvelles admissions de dispatch, [RELAY_SECURITY.md](RELAY_SECURITY.fr.md)), puis lancez la restauration « Terminer la session » ou supprimez le dossier de données ([TRANSACTION_AND_UNDO.md](TRANSACTION_AND_UNDO.fr.md), [GDPR.md](GDPR.fr.md)).
