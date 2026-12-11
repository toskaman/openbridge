# Fiche de référence du dossier partenaire

> **Document de travail interne.** Ne pas envoyer tel quel à un partenaire. Il fixe les faits, les prix et les définitions que tous les documents du dossier doivent respecter. Les documents destinés au partenaire sont listés dans `README.md`.

## 1. Entité contractante

| Élément | Valeur |
|---|---|
| Raison sociale | **CoopConnexion** |
| Forme | SCIC-SAS à capital variable (société coopérative d'intérêt collectif par actions simplifiée) |
| Siège | 18 rue Victor Picard, 62300 Lens, France |
| SIREN | 824 395 396 |
| SIRET | 824 395 396 00016 |
| RCS | Arras 824 395 396 |
| TVA intracommunautaire | FR92 824 395 396 |
| APE / NAF | 8299Z — autres activités de soutien aux entreprises n.c.a. |
| Président | Luc MARONI |
| Activité concernée | **LE PC PRO**, marque et activité économique exploitée dans le cadre d'un contrat d'appui au projet d'entreprise (CAPE) au sein de CoopConnexion |
| Produit | **OpenBridge** |
| Contact commercial | info@lepcpro.fr |
| Contact RGPD / DPO | contact@coopconnexion.fr — DPO CoopConnexion, 18 rue Victor Picard, 62300 Lens |
| Hébergeur du site | OVH SAS, 2 rue Kellermann, 59100 Roubaix, France |

**Source vérifiée le 8 décembre 2026 :** mentions légales de `https://www.lepcpro.fr/mentions-legales.html` et politique RGPD de `https://www.lepcpro.fr/rgpd.html`.

**Point de vigilance.** La société **LPC PRO** (SIREN 991 455 791, 10 rue des Alouettes, 77410 Charny, APE 43.22A) est une entité distincte. Aucun lien avec OpenBridge n'est établi par les mentions légales. Ne jamais l'utiliser comme cocontractante, adresse de facturation ou référence de TVA.

**Signature.** CoopConnexion est représentée par son Président, Luc MARONI, ou par tout mandataire habilité par une délégation écrite. La personne qui signe côté partenaire doit justifier de ses pouvoirs.

**Coordonnées bancaires.** Communiquées sur la facture et confirmées par un canal séparé avant tout paiement. Ne jamais les faire figurer dans un document public.

**Assurance.** Responsabilité civile professionnelle : condition de signature ; l'attestation doit être obtenue et annexée avant signature, le montant et les garanties restent à confirmer. Ne pas inventer de numéro de police ni de plafond.

## 2. Documents du dossier

| Fichier | Objet | Public |
|---|---|---|
| `README.md` | Index, parcours d'achat, résumé de l'offre | Partenaire |
| `ENTITY.md` | Fiche d'identité et de vérification de l'entité | Partenaire / achats |
| `PRICING.md` | Grille tarifaire, options, remises, facturation | Partenaire |
| `ORDER_FORM.md` | Bon de commande type | Partenaire |
| `CONTRACT.md` | Contrat type de licence et de services | Partenaire |
| `DPA.md` | Accord de sous-traitance des données personnelles (art. 28) | Partenaire / DPO |
| `SLA.md` | Niveaux de service, support et correctifs | Partenaire |
| `SECURITY.md` | Annexe de sécurité et réponses aux questions fréquentes | Partenaire / RSSI |
| `CONTINUITY.md` | Plan de continuité et de sortie | Partenaire / achats |
| `_FACTS.md` | Fiche interne de cohérence | Interne |
| `_REVIEW.md` | Note de revue juridique et DPO, pièces à obtenir et questions à trancher | Interne |

Tous les documents publics portent une mention de revue juridique et de version. La version française fait foi. Une version anglaise peut être établie pour information ; toute version anglaise signée précisera sa propre clause de langue.

## 3. Offre et prix

Prix en euros hors taxes, TVA française de 20 % applicable. Grille valable **90 jours à compter du 8 décembre 2026**. Les prix sont fermes pendant la durée initiale du bon de commande.

### 3.1 Formules

| Formule | Prix | Durée | Périmètre |
|---|---:|---|---|
| **Pilote** | **7 500 € HT** | 4 semaines, sans reconduction | Un produit ou une famille de produits ; intégration, émulateur, suite de tests, rapport de compatibilité ; préavis de résiliation 7 jours |
| **Partenaire** | **14 900 € HT / an** | 12 mois renouvelables | Une famille de produits, jusqu'à 3 produits ou SKU ; usage commercial interne, démonstrations, intégration maintenue, émulateur, CI, rapport public, 1 pack de skills, rapports qualité mensuels, support P2/P3 |
| **OEM** | **39 900 € HT / an** | 12 mois renouvelables | Une ligne de produits ; distribution mondiale dans les produits du partenaire, jusqu'à 25 000 unités/an ; branche LTS, support P1/P2, correctifs de sécurité, revue trimestrielle, co-marketing |

**Droits de distribution.** La formule Partenaire ne comprend pas le droit de distribuer le cœur OpenBridge dans un produit. Ce droit est réservé à la formule OEM ou à un avenant écrit. Les unités déjà livrées conservent leur licence après la fin du contrat.

**Royalty OEM.** Au-delà de 25 000 unités par an : **0,40 € HT par unité**. La royalty est déclarée trimestriellement, sur la base des unités expédiées, avec un droit d'audit limité aux registres de production et de vente.

**Paiement.** Pilote : 50 % à la commande, 50 % à l'acceptation. Partenaire et OEM : annuel d'avance, à 30 jours date de facture. Un échéancier trimestriel peut être accordé à l'OEM sur demande, avec un premier versement de 25 %. Le prix du Pilote est intégralement crédité sur la première facture Partenaire ou OEM signée dans les 60 jours suivant son acceptation.

### 3.2 Options et services

| Option | Prix | Conditions |
|---|---:|---|
| Famille de produits supplémentaire | 7 500 € HT / an | Même périmètre que la famille initiale |
| Branche LTS supplémentaire (OEM uniquement) | 5 000 € HT / an | 18 mois de maintenance par branche |
| Support P1 pour Partenaire | 2 500 € HT / an | Canal d'urgence et délais P1 ; la formule Partenaire standard reste P2/P3 |
| Modèle vocal partenaire | Sur devis | Modèle entraîné sur les noms, commandes et langues du produit ; jeu de test tenu à l'écart |
| Pack de skills supplémentaire | Sur devis | Au-delà du pack inclus dans la formule Partenaire |
| Revue trimestrielle Partenaire | Sur devis | Quatre revues par an ; non incluse dans la formule standard |
| Jour d'intégration supplémentaire | 1 200 € HT / jour | Au-delà du forfait de la formule |
| Audit d'API / SDK | 5 500 € HT | 5 jours ouvrés, rapport écrit |
| Benchmark appareil | 4 500 € HT / appareil | Méthode publique, résultats publiés tels que mesurés |
| Co-marketing (au-delà de la campagne OEM incluse) | 3 500 € HT / campagne | Vidéo, étude de cas ou démonstration commune |
| Intervention sur site | 1 500 € HT / jour | Frais de déplacement et d'hébergement en sus, sur devis |
| Escrow du code d'intégration spécifique | Sur devis | Après désignation de l'opérateur et signature de la convention ; frais de l'opérateur en sus ; le cœur AGPL reste public |

**Remises.** Paiement de deux années d'avance : **−5 %** sur la formule. Startup de moins de 3 ans ou association : **−20 %** sur la formule Partenaire, sur justificatif et dans la limite d'une famille de produits. Aucune remise cumulative, aucune remise sur les options, la TVA ou les frais.

**Frais exclus.** Déplacements, matériel, licences tierces, certifications externes, frais d'escrow, taxes et impôts. Les déplacements sont pré-approuvés par écrit et facturés au coût réel.

**Retard de paiement.** Intérêts au taux de refinancement de la BCE majoré de 10 points, indemnité forfaitaire de recouvrement de 40 €, suspension des services après 15 jours de mise en demeure restée sans effet.

### 3.3 Ce que le prix ne promet pas

- Pas de disponibilité d'un service hébergé : OpenBridge est un logiciel installé chez le client.
- Pas de certification ISO 27001, SOC 2 ou équivalent à la date du dossier.
- Pas de pentest externe complet à la date du dossier.
- Pas de support d'une version non listée dans la politique de support.
- Pas de garantie sur les environnements, réseaux, appareils ou clouds tiers du partenaire.

## 4. Support et niveaux de service

### 4.1 Horaires et canaux

- **Heures ouvrables :** lundi à vendredi, 09 h 00 – 18 h 00, heure de Paris, hors jours fériés français.
- **Canal principal :** info@lepcpro.fr avec l'objet `[SUPPORT] OpenBridge — <partenaire>`.
- **Urgence P1 :** numéro communiqué au kickoff. Inclus dans la formule OEM ; disponible pour la formule Partenaire avec l'option Support P1 à 2 500 € HT/an.
- **Langues :** français et anglais.

### 4.2 Priorités et délais

| Priorité | Définition | Première réponse | Contournement ou plan d'action |
|---|---|---:|---:|
| **P1** | Production arrêtée, incident de sécurité avéré, aucune solution de contournement | 4 heures ouvrées | 1 jour ouvré |
| **P2** | Fonction majeure dégradée, impact significatif, contournement possible | 1 jour ouvré | 3 jours ouvrés |
| **P3** | Fonction mineure dégradée, impact limité | 3 jours ouvrés | Version corrective planifiée |
| **P4** | Question, documentation, demande d'évolution | 5 jours ouvrés | Réponse ou inscription au backlog |

**Couverture par formule :** Pilote P3/P4 ; Partenaire P2/P3, avec option P1 ; OEM P1/P2. Un incident de sécurité avéré est toujours qualifié et traité en priorité, indépendamment de l'option commerciale.

Les délais courent à compter de la réception d'un signalement complet et reproductible. Le partenaire fournit version, journaux, étapes de reproduction et environnement.

### 4.3 Versions et correctifs

- **Partenaire :** dernière version publiée et version mineure précédente, pendant 12 mois après leur remplacement.
- **OEM :** branche LTS maintenue **18 mois** à compter de sa publication, correctifs de sécurité inclus.
- **Correctifs de sécurité :** critique sous **7 jours** ; élevé sous **30 jours** ; moyen sous **90 jours** ; faible dans la prochaine version planifiée.
- **Fin de support :** préavis de 6 mois pour une version, sauf vulnérabilité critique imposant une mise à jour immédiate.

### 4.4 Services hébergés

À la date du dossier, **aucun service hébergé n'est fourni** dans le périmètre des formules. Si un service hébergé est ajouté, il fera l'objet d'un avenant séparé avec disponibilité, crédits et plan de reprise dédiés. Le SLA de disponibilité ne s'applique donc pas au logiciel installé chez le client.

### 4.5 Crédits de service (services hébergés uniquement)

| Disponibilité mensuelle | Crédit |
|---:|---:|
| < 99,5 % | 5 % |
| < 99,0 % | 10 % |
| < 98,0 % | 20 % |
| < 95,0 % | 30 % |

Le crédit est calculé sur la redevance mensuelle du service concerné, plafonné à 30 %, et constitue le remède exclusif. Réclamation sous 30 jours. Exclusions : maintenance planifiée (4 heures/mois, préavis 48 heures), force majeure, environnement du client, réseau, appareils ou tiers.

## 5. Sécurité, données et continuité

### 5.1 Faits de sécurité

- OpenBridge est **local-first** : aucune télémétrie, aucun compte obligatoire, aucun envoi par défaut vers un serveur de l'éditeur.
- **CodeQL** et **OpenSSF Scorecard** tournent en CI ; commits et tags signés ; build Windows avec provenance Sigstore et SBOM CycloneDX.
- Appairage **CPace** requis par défaut ; messages de relais scellés (AEAD), expirants et protégés contre le rejeu.
- Coffre de secrets du système d'exploitation ; secrets jamais journalisés.
- **Pas de certification ISO 27001 / SOC 2.** **Pas de pentest externe complet.** Ces limites sont écrites noir sur blanc dans `SECURITY.md`.
- **Pas d'assurance Cyber spécifique connue.** L'attestation RC professionnelle doit être obtenue et annexée avant signature ; le montant et les garanties restent à confirmer.

### 5.2 Données personnelles

- Le partenaire est **responsable de traitement** pour les données qu'il traite dans son installation OpenBridge.
- CoopConnexion est **sous-traitant** uniquement pour les données personnelles qu'un partenaire lui transmet dans le cadre du support, de l'intégration ou d'un incident.
- Le DPA couvre : données de contact, tickets, journaux techniques, données de test. Pas de catégories particulières (art. 9 RGPD) sans avenant.
- Notification de violation : **48 heures** après confirmation, sans préjudice de l'assistance à la notification RGPD sous 72 heures.
- Transferts hors UE : clauses contractuelles types 2021/914, module 2, et mesures complémentaires le cas échéant.

### 5.3 Continuité

- Le cœur est publié sous **AGPL-3.0** : le code source est déjà disponible, ce qui limite le risque de verrouillage.
- Le risque principal est la **dépendance à une personne** pour le support, les correctifs et les intégrations spécifiques.
- RTO support : **5 jours ouvrés** pour reprendre une activité de support nominale. RPO documents et contrats : **24 heures**.
- Scénarios couverts : incapacité du responsable, cyberattaque, panne OVH/GitHub, perte de matériel, cessation d'activité, litige.
- Plan de sortie : 90 jours pour Partenaire et OEM ; Pilote : fin à 4 semaines (ou à la fin de la période d'acceptation) ou préavis de 7 jours, remise des livrables, révocation des accès et suppression des données sous 30 jours.
- Un suppléant technique et un opérateur d'escrow sont **à désigner avant tout engagement OEM**. Ne pas inventer de nom.

## 6. Contrat

- **Droit applicable :** droit français.
- **Juridiction :** tribunal de commerce d'Arras, sous réserve des règles d'ordre public.
- **Durée :** 12 mois à compter de la date d'entrée en vigueur, renouvellement par tacite reconduction de 12 mois, préavis de 60 jours. **Pilote :** 4 semaines, sans reconduction, préavis de résiliation de 7 jours.
- **Résiliation pour convenance :** 90 jours de préavis pendant la durée initiale pour Partenaire et OEM, frais de la période de préavis dus ; **Pilote : 7 jours**, prestations réalisées dues.
- **Résiliation pour manquement :** 30 jours pour remédier après notification écrite ; résiliation immédiate en cas d'insolvabilité, d'usage non autorisé ou d'atteinte grave à la sécurité.
- **Plafond de responsabilité :** 100 % des sommes payées au cours des 12 mois précédant la réclamation. Sous-plafond de 200 % pour les manquements à la confidentialité, à la protection des données et la garantie d'éviction, dans la limite de 100 000 €. Exclusions : dommages indirects, perte de chiffre d'affaires, de bénéfices, de clientèle ou d'image.
- **Garantie d'éviction :** CoopConnexion défend le partenaire contre une réclamation tierce établissant que le cœur OpenBridge, utilisé conformément au contrat, viole un droit de propriété intellectuelle. Exclusions : modifications du partenaire, combinaison avec des composants tiers, usage non conforme.
- **Assurance :** RC professionnelle, condition de signature ; attestation à obtenir et annexer ; montant à compléter avant signature.
- **Ordre de priorité :** DPA (données personnelles) > bon de commande (périmètre et prix) > contrat > SLA > annexe sécurité > plan de continuité > grille tarifaire.

## 7. Règles de rédaction pour les agents

1. Lire cette fiche avant d'écrire. Ne pas contredire un chiffre, une définition ou une limite.
2. Écrire en français juridique clair, sans jargon inutile. Les termes définis sont en **gras** à leur première occurrence.
3. Chaque document commence par un titre, un bloc « Version 1.0 — 8 décembre 2026 », et un avertissement : *« Modèle à faire relire par un juriste et, pour le DPA, par un DPO, avant signature. »*
4. Ne pas inventer : pas de certification, pas de client référence, pas de numéro d'assurance, pas de nom de suppléant, pas de partenaire fictif, pas de statut de conformité non prouvé.
5. Les seuls champs à compléter sont : `[À COMPLÉTER : ...]` pour l'assurance, le suppléant, l'opérateur d'escrow, les coordonnées bancaires et les mentions propres à un partenaire dans le bon de commande. Le reste doit être utilisable tel quel.
6. Utiliser des tableaux pour les prix, délais, responsabilités et mesures. Numéroter les articles du contrat et du DPA pour permettre les renvois.
7. Les liens internes sont relatifs (`PRICING.md`, `DPA.md`, etc.). Ne pas inventer d'URL externe.
8. Ne pas promettre de disponibilité pour le logiciel local. Ne pas transformer le support en SLA d'uptime.
9. Ne pas présenter CoopConnexion comme certifiée, auditée ou conforme à un référentiel non prouvé.
10. Rester dans le périmètre du fichier assigné. Ne pas modifier `_FACTS.md`, `README.md` ni les fichiers d'un autre agent.

## 8. Sources internes à réutiliser

- `../PLANS.fr.md` — positionnement des formules.
- `../PARTNER_LICENSE.fr.md` — term sheet de la licence commerciale.
- `../../LICENSING.fr.md` — AGPL-3.0, kit Apache-2.0, licence commerciale.
- `../../PRIVACY.fr.md` et `../../GDPR.fr.md` — données locales, rôles RGPD.
- `../../../.github/SECURITY.fr.md` — politique de sécurité, versions supportées, limites.
- `../../RISK_REGISTER.fr.md` — risques et atténuations.
- `../../THREAT_MODEL.fr.md` — frontières de confiance.
- `../../../docs/SUPPORT.fr.md` — politique de support.
