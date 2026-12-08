> **Français** · [English](COMPOSER.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Compositeur de workflows multi-appareils

Dites ce que vous voulez en langage courant (« rendre le salon silencieux »). Un modèle Meta local propose un workflow multi-appareils borné à partir des capacités réelles de vos appareils, le composeur déterministe autorise ou refuse chaque étape, et le moteur DAG existant exécute ce que le composeur admet.

## Les trois étapes

1. **Proposer (modèle d’IA, non fiable).** Le modèle ne voit que les libellés, les catégories et les skills candidates des appareils — jamais leurs clés — et répond avec 1 à 8 étapes.
2. **Composer (déterministe).** Chaque étape est vérifiée contre le graphe en direct : une primitive typée, un appareil vérifié (lien actif requis), une route autorisée, l’autorisation nécessaire, un effet attendu déclaré, une méthode de vérification indépendante et une stratégie en cas d’échec. Les skills inconnues, les appareils non vérifiés, les routes non autorisées et les paramètres invalides sont refusés ouvertement avec une raison. Tout refus bloque la compilation jusqu’à ce que vous révisiez la demande.
3. **Exécuter (moteur DAG).** Les étapes autorisées sont compilées en un workflow normal, avec une approbation par étape pour tout ce qui n’est pas en lecture seule.

## Résultats d’une étape

| Résultat | Signification |
|---|---|
| Exécutée et vérifiée | Une relecture indépendante de l’appareil a confirmé l’effet. |
| Exécutée mais non vérifiée indépendamment | L’appareil a agi ; rien ne l’a encore confirmé. |
| Refusée | Le moteur déterministe n’a pas exécuté cette étape. |
| Échouée | L’étape a été exécutée et a échoué. |
| Inconnue | Résultat inconnu — l’appareil a peut-être agi. Vérifiez la récupération avant de réessayer. |
| État réversible restauré | L’état réversible a été restauré et relu. |

## Règle de retour arrière

**Les actes physiques ne sont jamais annulés de façon atomique** : chaque étape indique ce que son appareil a confirmé, et seul un état dont la relecture a été vérifiée est marqué comme restauré. Les étapes exactement réversibles proposent une restauration par étape via la primitive d’annulation, jamais un retour arrière multi-appareils atomique.

## Interfaces

- HTTP : `GET /api/v2/composer/catalog`, `POST /api/v2/composer/compose`
  (essai à blanc, aucun consentement nécessaire), `GET /api/v2/composer/summary?workflow_id=…`.
- CLI : `workflows compose "…"`, `workflows summary <id>`.
