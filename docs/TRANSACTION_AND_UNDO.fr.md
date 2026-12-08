> **Français** · [English](TRANSACTION_AND_UNDO.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Transactions et annulation

Moteur : src/core/transactions.py (SQLite, instantané durable avant écriture, ressource active unique, états compare-and-set PREPARED -> VERIFIED_BACKUP -> EXECUTING -> VERIFIED -> REVERTING -> REVERTED, QUARANTINED en cas d’ambiguïté ; les changements externes ne sont jamais écrasés).
Adaptateur physique : src/adapters/android_package.py — une application facultative figurant sur la liste d’autorisation, utilisateur Android 0 uniquement (utilisateur actif vérifié), code exact de l’état activé (0 par défaut / 1 activé / 3 désactivé pour l’utilisateur) lu depuis dumpsys et recoupé avec les listes pm ; l’identité (autorisation USB + empreinte de build) est revérifiée avant chaque lecture/écriture. Le moteur refuse avant d’écrire lorsque la restauration exacte est impossible (`can_restore` : état par défaut avant Android 9). Écritures routeur/box : aucune (lecture seule par politique).
Flux de l’agent : OBSERVE -> META PLAN -> GATE déterministe -> CONSENTEMENT du propriétaire -> SNAPSHOT/EXECUTE -> READ-BACK indépendant -> Undo ou RECOVERY du journal après un plantage (la planification est bloquée tant qu’un changement est en attente).
Preuves réelles : physical-package-receipt.json, agent-loop-receipt.json, crash-recovery-receipt.json.

## Restauration de session (« Terminer la session »)
Les changements effectués hors du moteur de transactions sont enregistrés dans un journal de session avec leur état d’origine (src/fabric/session.py) : Companion installé, connexion ADB Wi-Fi, application système réactivée, Bluetooth activé, autorisation de l’application Freebox. Avant de terminer, l’interface les liste (tous présélectionnés) et demande au propriétaire lesquels restaurer ; les restaurations utilisent des commandes fixes et sont vérifiées (par exemple paquet revenu à enabled=3, Companion absent). Les éléments sans inverse programmatique sont signalés comme MANUAL avec les étapes exactes.
