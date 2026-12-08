> **Français** · [English](SOURCES_AND_MODELS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Sources et points de terminaison des modèles

GET /api/devices utilise par défaut la fixture synthétique. Une source explicite source=android lit l’inventaire ADB ; source=freebox identifie la Freebox locale via son point de découverte public documenté. Aucune des deux sources n’est analysée automatiquement.

POST /api/inspect accepte source (demo, android ou freebox) et device_id. Les contrôles existants de Host, Origin, CSRF, taille d’entrée et JSON s’appliquent. Un échec de source physique ne renvoie jamais un succès simulé. Les handles Android sont des valeurs opaques locales au processus ; les réponses Freebox excluent son identifiant unique, son domaine privé et son nom personnalisé.

**Actuel :** GET /api/model-status rapporte l’état du modèle local (`inference_mode` local|blocked, `paid_models_built_in: false`, `connected_ai`). POST /api/recommend utilise uniquement le modèle local (409 lorsqu’il n’est pas démarré). GET /api/model-proof a été supprimé avec l’offre payante. Routes Connected-AI : voir [AI_PROVIDERS.fr.md](../AI_PROVIDERS.fr.md). Le reste de cette section est historique.

*Historique :* GET /api/model-status indiquait si une session supervisée était configurée. Les appels cloud automatiques restent désactivés. Une session configurée peut encore être refusée par les contrôles d’expiration ou de budget au moment de la requête.

POST /api/recommend accepte uniquement source=demo et device_id=demo-android. Le serveur fournit lui-même les faits de la fixture ; les appelants ne peuvent pas fournir de prompts, d’identifiants ou de données physiques arbitraires. Le broker Meta épingle muse-spark-1.3 et valide l’identité, le schéma et les références de preuve retournés. Une vérification de crédits gratuits absente ou expirée renvoie 409 sans appel de modèle. Les sources physiques renvoient 400.

GET /api/model-proof lit le reçu runtime public, assaini et figé. evidence_kind=RECORDED_RUNTIME_CORE_CALL et live_request=false distinguent une preuve historique d’une nouvelle réponse de modèle. Consulter cette preuve ne fait aucune requête au fournisseur et ne consomme aucun crédit.

Le vérificateur Windows one-shot exige PowerShell 7 (`pwsh`). Après avoir confirmé directement les crédits promotionnels en cours, un opérateur peut lancer `pwsh -File scripts/verify/meta_runtime_smoke.ps1 -ObservedAt <UTC-ISO-TIMESTAMP> -FreeCredits <BALANCE> -ObservationId <UNIQUE-ID>`. Il exige l’identifiant Windows chiffré pour l’utilisateur participant, stocké séparément. Ne jamais committer ce fichier ni placer la clé sur la ligne de commande. L’horodatage doit décrire l’observation réelle, pas être rafraîchi pour contourner l’expiration. Aucun nouvel essai automatique n’est effectué.

## Événements de connexion Android

GET /api/device-events?source=android est un flux d’événements local explicitement sélectionné. Il émet des événements d’inventaire JSON au format text/event-stream ; les charges utiles contiennent les appareils expurgés de l’adaptateur, jamais la sortie de suivi brute. Les trames en double sont supprimées. Un événement « indisponible » sûr indique au navigateur d’arrêter le suivi en direct et de conserver la liste manuelle comme solution de repli. La validation normale du Host s’applique ; aucun accès cross-origin n’est accordé.

Un seul sous-processus de suivi possédé est partagé entre les abonnés et fermé lors du nettoyage final de l’abonnement/serveur. Les heartbeats détectent les connexions navigateur fermées sans interroger les appareils. Aucun paramètre de point de terminaison ne peut choisir une commande, un hôte externe ou un modèle.
