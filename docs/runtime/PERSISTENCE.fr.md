> **Français** · [English](PERSISTENCE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Persistance et récupération du runtime

Cette intégration corrige PR56 tout en conservant son historique. L’état vit à côté du journal de session dans `runtime-state.json`. Un fichier absent au premier lancement est valide. Un état existant corrompu, illisible, d’une version non prise en charge ou mal formé n’est pas réinitialisé : la récupération affiche `STATE_UNREADABLE`, les opérations de changement sont bloquées et la sélection/armement/invocation de route renvoie une erreur d’état 503 explicite. L’inspection de récupération en lecture seule reste disponible. Conservez le fichier et résolvez la cause sous-jacente avant de redémarrer ; aucun point de terminaison de réinitialisation automatique n’est fourni.

## Ordre des mises à jour et comportement en cas d’échec

Chaque instance StateStore participante utilise le même verrou de thread limité au chemin plus un verrou de fichier du système d’exploitation (verrou d’octet Windows ou flock Unix). La lecture-modification-écriture conserve ce verrou pendant toute l’opération. Les fichiers temporaires ont des noms uniques, sont vidés et fsyncés, puis remplacés atomiquement ; Unix synchronise aussi le répertoire conteneur. Ces garanties dépendent du système de fichiers local et du comportement du système d’exploitation, pas de partages réseau arbitraires ni de garanties physiques en cas de coupure de courant.

Les politiques mettent à jour une skill à la fois, en préservant les skills des autres écrivains et les champs de reçu. Elles ne sont publiées en mémoire qu’après une sauvegarde réussie. Un échec renvoie `STATE_WRITE_FAILED` et bloque le routage suivant dans ce processus au lieu de revendiquer un succès. L’évaluation de route actualise les changements de politique stockés et invalide le consentement armé lorsque la politique concernée change.

La persistance de l’Executor sérialise la création d’instantanés avec la sauvegarde. Les reçus non résolus fusionnent par ID de transaction ; un acquittement explicite supprime le reçu sauvegardé seulement après une persistance réussie. Les pierres tombales d’acquittement conservées empêchent des pairs obsolètes ou des instantanés retardés de le ressusciter. Un échec de sauvegarde conserve le backlog en mémoire, renvoie l’erreur de durabilité dans le résultat et bloque les changements suivants. Un acquittement échoué renvoie HTTP503 avec l’état de récupération, pas un faux succès ni un résultat « introuvable » trompeur. Une erreur d’état reste verrouillée jusqu’à ce que le problème de fichier/stockage sous-jacent soit examiné et le processus redémarré.

## Portée exacte

- Les résultats de changement non résolus terminés (FAILED, PARTIAL, UNKNOWN_TIMEOUT) survivent à une sauvegarde et à un redémarrage réussis. Les reçus résolus ne constituent pas un historique durable des transactions.
- Les IDs d’invocation sont journalisés avant la répartition (revendication atomique EXECUTING) et marqués DONE ensuite. Un crash laisse une ligne EXECUTING qui refuse toute réexécution de cet ID comme UNCERTAIN après redémarrage ; une ligne DONE refuse comme doublon. Les reçus non résolus sont quand même sauvegardés après le résultat : une panne du processus avant la sauvegarde du reçu peut perdre cet enregistrement de résultat, mais l’invocation elle-même n’est jamais réexécutée à l’aveugle.
- Les verrous de fichier coordonnent les mises à jour d’état et l’admission des IDs d’invocation (un ID revendiqué dans un processus est refusé dans un autre), mais pas l’ordre d’exécution des appareils entre processus ni un plafond d’admission global. Exécutez un seul propriétaire d’exécution d’appareil par session.
- Les pierres tombales d’acquittement sont conservées sans purge automatique. L’état a une limite de 16 Mio ; la dépasser échoue visiblement au lieu de jeter des informations de récupération. L’archivage/compactage exige une conception sûre distincte.
- Ce changement ne rejoue, n’acquitte, n’annule et n’exécute automatiquement rien au démarrage. Il ne restaure pas les autorisations de télécommande.

## Vérification

Les tests de fichiers temporaires couvrent un état invalide/mal formé, les échecs d’écriture de politique, les échecs de reçu/acquittement, quatre écrivains de processus indépendants, des propriétaires indépendants de politique/reçu et des instantanés obsolètes. La régression API vérifie qu’un acquittement échoué renvoie HTTP503. Les tests de journal couvrent l’exclusivité de revendication, l’enregistrement DONE, les lignes mal formées, le refus de redémarrage pour les IDs terminés, le refus d’incertitude après crash, les lacunes de purge mémoire et les seconds écrivains de forme inter-processus. Le matériel et les modèles hébergés ne sont pas impliqués. Une coupure physique de courant sort du périmètre de cette preuve ; la récupération après crash refuse la réexécution et ne rejoue jamais.
