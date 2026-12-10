# Niveaux de service (SLA)

> **Version 1.0 — 8 décembre 2026**
>
> Modèle à faire relire par un juriste avant signature. Ce document devient contractuel lorsqu'il est annexé à un bon de commande signé. Il ne constitue pas, à lui seul, un engagement de disponibilité du logiciel OpenBridge installé chez le partenaire. La version française fait foi.

## 1. Objet

Le présent SLA définit :

- les canaux et horaires de support ;
- les priorités d'incident et les délais de première réponse ;
- les versions prises en charge et les délais de correctifs de sécurité ;
- les crédits applicables aux éventuels services hébergés ;
- les obligations réciproques et les exclusions.

Il s'applique aux formules **Pilote**, **Partenaire** et **OEM** décrites dans [PRICING.md](PRICING.md), dans les limites de la formule souscrite.

## 2. Périmètre : logiciel local et services hébergés

OpenBridge est un **logiciel local-first** installé sur les machines du partenaire. Le partenaire contrôle son environnement, ses réseaux, ses appareils, ses modèles d'IA et ses accès. Le présent SLA ne peut donc pas garantir une disponibilité du logiciel lui-même.

| Composant | Engagement | Remarque |
|---|---|---|
| Cœur OpenBridge installé chez le partenaire | **Support et correctifs**, pas de disponibilité | La disponibilité dépend du système, du réseau et des appareils du partenaire |
| Intégration spécifique et émulateur | Support selon la formule | Les délais de correction dépendent de la complexité et du matériel |
| Site vitrine, dépôt GitHub, messagerie | Hors SLA | GitHub Pages, GitHub et Google ; site institutionnel OVH ; indisponibilités traitées au mieux |
| Service hébergé par CoopConnexion | **Aucun service de ce type à la date du présent SLA** | Si un service hébergé est ajouté, il fera l'objet d'un avenant écrit distinct |
| Matériel, firmware, SDK, cloud ou IA tierce | Hors SLA | Relève du partenaire ou de son fournisseur |

**Règle d'interprétation.** Une indisponibilité du logiciel local, de l'environnement du partenaire, d'un appareil ou d'un réseau ne constitue pas un manquement au SLA. Seuls les délais de support et de correction définis ci-dessous sont opposables.

## 3. Horaires et canaux

### 3.1 Horaires

- **Jours ouvrables :** lundi à vendredi.
- **Heures :** 09 h 00 – 18 h 00, heure de Paris.
- **Jours exclus :** jours fériés français.
- **Hors horaires :** les demandes sont enregistrées et traitées au prochain jour ouvrable. Aucun support 24 h/24 ni 7 j/7 n'est inclus dans les formules.

### 3.2 Canaux

| Canal | Usage | Formulaire |
|---|---|---|
| `info@lepcpro.fr`, objet `[SUPPORT] OpenBridge — <partenaire>` | Canal principal pour tous les incidents et questions | Toutes formules |
| Numéro d'urgence communiqué au kickoff | P1 uniquement, pendant les heures ouvrables | **OEM** ; **Partenaire** avec l'option Support P1 (2 500 € HT/an) |
| Revue trimestrielle | Suivi des incidents, des versions et des engagements | OEM ; option pour Partenaire, sur devis |
| Dépôt GitHub | Bogues publics, documentation, versions | Communauté ; ne pas y mettre de données confidentielles |

Le partenaire désigne **deux contacts support** au kickoff, avec leur rôle et leurs coordonnées. Les changements de contact sont notifiés par écrit.

### 3.3 Langues

Français et anglais. Les échanges techniques peuvent se tenir dans la langue du partenaire lorsque le contact désigné la maîtrise.

## 4. Priorités et délais

### 4.1 Définitions

| Priorité | Définition | Exemples |
|---|---|---|
| **P1 — Critique** | Production arrêtée, incident de sécurité avéré, aucune solution de contournement | Action impossible sur un appareil en production ; contournement d'appairage ; fuite de secret confirmée |
| **P2 — Majeur** | Fonction majeure dégradée, impact significatif, contournement possible | Une famille de commandes ne fonctionne plus ; erreur reproductible sur un adaptateur majeur |
| **P3 — Mineur** | Fonction mineure dégradée, impact limité | Libellé incorrect, cas limite, défaut esthétique sans impact fonctionnel |
| **P4 — Question** | Demande d'information, de documentation ou d'évolution | Question d'installation, demande de fonctionnalité |

La priorité est proposée par le partenaire et confirmée par CoopConnexion après qualification. En cas de désaccord, CoopConnexion applique la priorité qu'elle peut justifier au regard de l'impact réel ; le partenaire peut demander une revue.

**Couverture par formule.** La formule **Partenaire** standard couvre P2 et P3 ; le support P1 est inclus dans la formule **OEM** ou disponible pour Partenaire par l'option **Support P1 à 2 500 € HT/an**. Le Pilote couvre le support d'intégration P3/P4, sans engagement P1. Voir [PRICING.md](PRICING.md).

**Incident de sécurité.** Indépendamment de l'option P1 commerciale, tout incident de sécurité avéré est qualifié et traité en priorité selon les obligations du [SECURITY.md](SECURITY.md).

### 4.2 Délais

| Priorité | Première réponse | Contournement ou plan d'action | Cible de correction |
|---|---:|---:|---|
| **P1** | 4 heures ouvrées | 1 jour ouvré | Correctif ou contournement validé dès que possible ; point de situation au moins une fois par jour ouvré |
| **P2** | 1 jour ouvré | 3 jours ouvrés | Correctif dans la prochaine version corrective, ou date annoncée |
| **P3** | 3 jours ouvrés | — | Version corrective planifiée |
| **P4** | 5 jours ouvrés | — | Réponse, documentation ou inscription au backlog |

**Point de départ.** Les délais courent à compter de la réception d'un signalement **complet et reproductible**. Si le partenaire ne fournit pas les éléments demandés, le délai est suspendu jusqu'à leur réception ; CoopConnexion le notifie par écrit.

**Éléments attendus :** version exacte, système d'exploitation, appareil ou adaptateur concerné, commande exécutée, étapes de reproduction, résultat attendu, résultat observé, journaux ou reçu d'action, et niveau d'urgence métier.

### 4.3 Ce que le SLA ne garantit pas

- Un délai de correction ferme pour un défaut dont la cause est externe (firmware, SDK, cloud, réseau, matériel).
- La reproduction d'un environnement que CoopConnexion ne peut pas installer ou simuler.
- Une correction dans une version que le partenaire a modifiée ou qui n'est plus supportée.
- Une intervention sur site, qui relève d'un devis séparé.

## 5. Obligations du partenaire

Le partenaire s'engage à :

1. désigner deux contacts support et un contact décisionnel ;
2. fournir un signalement reproductible et les journaux utiles, sans secrets ni données personnelles non nécessaires ;
3. maintenir un environnement de test ou un appareil de reproduction lorsque l'incident l'exige ;
4. appliquer les versions correctives dans un délai raisonnable, en particulier pour les correctifs de sécurité ;
5. ne pas exposer l'interface locale d'OpenBridge sur un réseau non maîtrisé ;
6. respecter les limites d'usage et les restrictions de licence du [CONTRACT.md](CONTRACT.md) ;
7. signaler sans délai tout incident de sécurité susceptible d'affecter OpenBridge ou d'autres utilisateurs ;
8. ne pas solliciter le support pour une action que le partenaire sait interdite par la politique de sécurité.

## 6. Versions prises en charge

### 6.1 Partenaire

- Dernière version publiée.
- Version mineure précédente, pendant **12 mois** après son remplacement.
- Les versions antérieures ne reçoivent plus de correctifs, sauf vulnérabilité critique à impact majeur.

### 6.2 OEM

- Branche **LTS** maintenue **18 mois** à compter de sa publication.
- Correctifs de sécurité inclus pendant toute la durée de la branche.
- Une branche LTS supplémentaire peut être souscrite (voir [PRICING.md](PRICING.md)).
- La fin d'une branche LTS est annoncée **6 mois** à l'avance, sauf vulnérabilité critique imposant une mise à jour immédiate.

### 6.3 Correctifs de sécurité

| Sévérité | Délai cible de correctif | Communication |
|---|---:|---|
| **Critique** | 7 jours | Avis de sécurité et correctif dès que disponible |
| **Élevée** | 30 jours | Avis ou note de version |
| **Moyenne** | 90 jours | Note de version |
| **Faible** | Prochaine version planifiée | Journal des modifications |

La sévérité est appréciée selon la gravité, l'exploitabilité et l'impact réel sur les utilisateurs. Un correctif peut être livré sous forme de contournement documenté lorsqu'une correction de code n'est pas immédiatement disponible.

## 7. Crédits de service

### 7.1 Principe

Les crédits ne s'appliquent qu'à un **service hébergé** faisant l'objet d'un avenant séparé. Ils ne s'appliquent pas au logiciel local, au support, aux intégrations ou aux services tiers.

### 7.2 Barème

| Disponibilité mensuelle | Crédit sur la redevance mensuelle du service |
|---:|---:|
| < 99,5 % | 5 % |
| < 99,0 % | 10 % |
| < 98,0 % | 20 % |
| < 95,0 % | 30 % |

- Le crédit est plafonné à **30 %** de la redevance mensuelle du service concerné.
- La disponibilité est mesurée sur le mois civil, hors exclusions.
- Le crédit constitue le **remède exclusif** de l'indisponibilité.
- La réclamation doit être envoyée sous **30 jours** après la fin du mois concerné, avec les éléments de mesure.
- Le crédit est appliqué sur la facture suivante ou remboursé, au choix de CoopConnexion.

### 7.3 Exclusions

- Maintenance planifiée : **4 heures par mois**, annoncée **48 heures** à l'avance.
- Force majeure, guerre, catastrophe, panne générale d'Internet ou d'électricité.
- Réseau, matériel, système, configuration ou appareils du partenaire.
- Utilisation non conforme au contrat ou à la documentation.
- Services tiers (OVH, GitHub, Google, fournisseur d'IA, cloud du partenaire).
- Période de gratuité, de test ou de pilote.
- Indisponibilité demandée par le partenaire ou causée par ses utilisateurs.

### 7.4 Exemple de calcul

Un service hébergé facturé **1 000 € HT par mois** connaît une indisponibilité de 12 heures dans un mois de 30 jours, soit une disponibilité de 98,3 %. Le barème applique un crédit de **20 %**, soit **200 € HT**. Si la disponibilité tombe à 94,5 %, le crédit est de **30 %**, soit **300 € HT**, plafond atteint. Le partenaire adresse sa réclamation dans les 30 jours avec le relevé de disponibilité ; le crédit est déduit de la facture suivante.

## 8. Gouvernance et escalade

### 8.1 Revue

| Formule | Revue | Contenu |
|---|---|---|
| Pilote | À la fin du pilote | Résultats, incidents, décision de suite |
| Partenaire | Annuelle | Incidents, versions, engagements, améliorations |
| OEM | Trimestrielle | Incidents P1/P2, feuille de route, sécurité, continuité, qualité |

### 8.2 Escalade

1. **Niveau 1 — Support :** traitement du ticket par le canal convenu.
2. **Niveau 2 — Responsable technique :** pour un P1 non résolu dans le délai de contournement, ou un désaccord de priorité.
3. **Niveau 3 — Direction :** pour un blocage contractuel, un incident de sécurité majeur ou une réclamation.

Les coordonnées d'escalade sont communiquées au kickoff. Elles ne remplacent pas le canal support pour le suivi courant.

### 8.3 Indicateurs

CoopConnexion suit, pour les formules Partenaire et OEM :

- nombre de tickets par priorité ;
- respect des délais de première réponse ;
- nombre de P1 et durée de résolution ;
- nombre de correctifs de sécurité livrés dans les délais ;
- incidents récurrents et actions préventives.

Ces indicateurs sont partagés lors de la revue. Ils ne constituent pas une certification externe.

## 9. Fin de support et transition

- **Préavis :** 6 mois avant la fin d'une version ou d'une branche LTS, sauf vulnérabilité critique.
- **Transition :** pendant les 90 jours suivant la fin du contrat, CoopConnexion fournit la documentation d'intégration et les informations nécessaires à la reprise.
- **Unités livrées :** les unités déjà distribuées conservent leur licence dans les conditions du [CONTRACT.md](CONTRACT.md).
- **Données :** restitution ou suppression selon le [DPA.md](DPA.md).
- **Assistance de sortie :** incluse dans la limite de 5 jours ouvrés pour une formule Partenaire, 10 jours pour une formule OEM, sauf accord contraire.

## 10. Tableau récapitulatif : couvert / non couvert

| Sujet | Couvert | Non couvert |
|---|---|---|
| Première réponse aux incidents | Oui, selon la priorité | Réponse instantanée 24 h/24 |
| Contournement ou plan d'action | Oui pour les priorités couvertes par la formule | Correction garantie dans un délai ferme pour toute cause |
| Correctifs de sécurité | Oui, selon la sévérité | Prise en charge d'une version non supportée |
| Versions | Dernière + précédente ; LTS OEM | Toutes les versions historiques |
| Disponibilité du logiciel local | Non | Le partenaire contrôle son environnement |
| Disponibilité d'un service hébergé | Uniquement par avenant | Aucun service hébergé à la date du SLA |
| Matériel, firmware, SDK, cloud | Non | Relève du partenaire ou de son fournisseur |
| Support sur site | Non, sauf devis | Déplacements inclus |
| Formation | Non incluse | Peut être ajoutée sur devis |
| Audit de sécurité | Non inclus | Prestation séparée |

## 11. Limites de service

- **Aucun service hébergé** n'existe à la date du SLA : le barème de crédits est prêt mais ne s'applique pas encore.
- **Page de statut publique :** absente à la date du document. La communication passe par email et GitHub ; une page dédiée sera créée avant tout service hébergé.
- **Astreinte P1 :** limitée aux heures ouvrables ; une astreinte élargie ferait l'objet d'un avenant payant.
- **Support 24/7 :** non proposé, y compris en OEM.
- **Capacité de support :** dépend d'une personne principale ; le plan de continuité [CONTINUITY.md](CONTINUITY.md) décrit la suppléance, qui est une condition préalable à la formule OEM.
- **Mesure des délais :** les indicateurs de revue sont établis à partir du suivi des tickets ; aucun outil de mesure externe n'est certifié.
