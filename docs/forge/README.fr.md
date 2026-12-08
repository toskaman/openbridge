> **Français** · [English](README.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Capability Forge

Forge transforme des observations de relais approuvées en un service de lecture local soumis au consentement. La planification propose un chemin ; des contrôles déterministes de provenance, de fraîcheur, de permissions et de schéma décident s’il est utilisable. La publication vérifie la première lecture. La suppression reste disponible pendant une planification en attente ou des opérations de mémoire de modèle.

## Lancer localement

Lancez `python -m src.forge.demo_host`, puis ouvrez http://127.0.0.1:18766. Par défaut, il s’agit d’une fixture explicitement SIMULÉE, sans modèle configuré. Sélectionnez Rules pour dérouler le workflow hors ligne : rafraîchir la fixture, planifier, approuver la publication, construire, lire, inspecter le contrat, puis supprimer. Les preuves expirent après 120 secondes.

Pour le service isolé CPU Muse Glimmer v2, utilisez `python -m dev.forge_glimmer_cpu_service` et `python -m src.forge.demo_host --glimmer-cpu-v2`. La préparation/le lancement du modèle se trouvent sous **Local planner memory**. Aucune inférence ne démarre au chargement de la page, et il n’existe aucun repli automatique vers un modèle ou le cloud.

## Preuves et limites

- [Parcours TV physique](TV_GLIMMER_JOURNEY.md) : véritable proposition locale de Muse Glimmer, publication/lecture vérifiée, refus de révocation et suppression. Une preuve matérielle enregistrée n’implique pas que l’appareil soit disponible aujourd’hui.
- [Ablation du modèle d’origine](MODEL_ABLATION_RESULTS.md) : conservez les échecs sur tâches étroites et la référence des règles ; ne présentez pas les preuves de développement comme de nouveaux scores de benchmark.
- [Passation d’intégration historique](INTEGRATION_HANDOFF.md) : évolution de l’interface fournisseur. Utilisez [l’état de release actuel](../archive/RELEASE_STATUS.md) pour l’intégration livrée et les portes ouvertes.
- [Reçu du site Meta](meta-web-design-receipt.json) : Muse Wonder 1.0 a créé la base du thème actuel. Codex a réalisé l’adaptation du balisage, l’intégration et les contrôles. Les champs CSS complets ont été conservés ; la note explicative finale a été tronquée.

La fondation de Forge, la publication vérifiée et la preuve TV ont été fusionnées via les PR #1, #10 et #14. La refonte est suivie dans la PR #20. Les enregistrements historiques restent des artefacts historiques ; aucune nouvelle vidéo ne peut être créée sans une nouvelle demande explicite du propriétaire.

## Vérifier

`python -m unittest discover -s tests -q` a réussi 314 tests après la synchronisation de main le 27 octobre 2026 (compte historique ; le nombre actuel de la suite est dans [l’état de release](../archive/RELEASE_STATUS.md)). Les contrôles navigateur exigent les dépendances de développement épinglées et Chromium. Lancez les modules `tests.e2e.forge_*` pour le cycle de vie, la récupération après échec, l’expiration, les libellés de source injectée, la mémoire de modèle et la révocation concurrente. Ces tests contrôlés ne font aucune requête réelle au matériel ni au modèle.

Les sources du thème se trouvent dans `src/ui/theme/` ; lancez `python -m dev.build_web_theme` pour compiler les deux routes d’assets existantes, et `python -m dev.build_web_theme --check` pour détecter les dérives. La découverte principale des appareils et Forge partagent la fondation sans nouvelle route d’asset backend ni police externe.
