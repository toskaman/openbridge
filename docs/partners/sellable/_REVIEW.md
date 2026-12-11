# Note de revue juridique et DPO — dossier partenaire OpenBridge

**À l'attention de :** juriste conseil de CoopConnexion et DPO de CoopConnexion  
**Copie :** direction de CoopConnexion ; direction commerciale OpenBridge  
**Objet :** validation du dossier partenaire OpenBridge avant premier envoi et signature  
**Version examinée :** 1.0 — 8 décembre 2026  
**Date de la note :** 9 décembre 2026  
**Classification :** confidentiel — document de travail à envoyer au juriste et au DPO, pas au partenaire  
**Réponse souhaitée :** sous dix (10) jours ouvrés, avant le premier envoi au partenaire

> **But.** Obtenir un avis motivé sur les points juridiques et sur la protection des données, confirmer les pièces à obtenir et répondre aux questions précises de la section 5. Cette note ne remplace ni une consultation juridique complète ni la revue du DPA par le DPO du partenaire.

## Message d'accompagnement

**Objet du message :** Revue juridique et DPO — dossier partenaire OpenBridge v1.0

Bonjour,

Vous trouverez ci-joint la note de revue du dossier partenaire OpenBridge, version 1.0 du 8 décembre 2026. Le dossier comprend neuf documents destinés au partenaire et deux documents internes. Le contrat compte 25 articles + annexe 8 OEM. Le DPA compte 15 articles et les annexes A-D.

Je vous demande de répondre aux questions J1 à J14 et D1 à D13, dans la colonne « Réponse / condition » des tableaux. Les questions C1 à C6 sont des décisions de direction : elles figurent dans l'annexe A et n'appellent un avis juridique que si elles modifient le contrat.

Les points marqués **« bloquant »** doivent être levés avant l'étape indiquée. Le dossier est un modèle commercial : il ne doit pas être présenté comme un avis juridique ni comme une certification.

Merci de renvoyer la note annotée et les pièces disponibles.

## 1. Synthèse et décision demandée

### 1.1 Trois risques principaux

1. **Capacité et droits.** Le contrat promet une licence commerciale mondiale au nom de CoopConnexion. Avant l'envoi, il faut prouver le pouvoir de contracter dans le cadre du CAPE et la titularité des droits sur le cœur, le kit et les contributions.
2. **Assurance et plafonds.** La RC professionnelle conditionne la signature. L'attestation doit préciser les garanties et les exclusions, et le sous-plafond de 100 000 euros doit être couvert. Sans attestation, ne pas signer.
3. **DPA et transferts.** Le DPA prévoit le module 2 des CCT, mais les transferts ultérieurs et les sous-traitants Google et GitHub doivent être documentés. Les mesures MFA, revue des accès et test de restauration sont des cibles dans le DPA, alors que l'annexe 8 OEM en fait des conditions. Cette contradiction doit être tranchée.

### 1.2 Décisions attendues

| Sujet | Décision attendue | Échéance |
|---|---|---|
| Capacité, propriété intellectuelle et marques | Avis motivé et pièces de la section 4 | Avant envoi |
| DPA, transferts et sous-traitants | Avis du DPO et corrections du DPA | Avant envoi du DPA |
| Assurance et plafonds de responsabilité | Avis juridique et attestation RC professionnelle | Avant signature |
| Conditions préalables OEM | Liste ferme des conditions et des preuves | Avant signature OEM |

**Avis global demandé :**

- [ ] Avis favorable, sans réserve.
- [ ] Avis favorable sous les conditions et réserves notées ci-dessous.
- [ ] Avis défavorable en l'état ; le dossier ne doit pas être envoyé.

**Réserves principales :**

______________________________________________________________________________

______________________________________________________________________________

## 2. Périmètre, faits et documents

### 2.1 Documents examinés

| Ensemble | Documents | Point de contrôle |
|---|---|---|
| Documents publics | `README.md`, `ENTITY.md`, `PRICING.md`, `ORDER_FORM.md`, `CONTRACT.md`, `DPA.md`, `SLA.md`, `SECURITY.md`, `CONTINUITY.md` | Neuf documents, version 1.0 |
| Documents internes | `_FACTS.md`, `_REVIEW.md` | Fiche de référence et présente note |
| Contrat | `CONTRACT.md` | 25 articles + annexe 8 OEM |
| DPA | `DPA.md` | 15 articles et annexes A-D |

La version française fait foi. Le contrat est régi par le droit français et prévoit le tribunal de commerce d'Arras, sous réserve des règles d'ordre public.

### 2.2 Faits constants

| Élément | Valeur retenue |
|---|---|
| Entité contractante | **CoopConnexion**, SCIC-SAS à capital variable, 18 rue Victor Picard, 62300 Lens, France |
| Immatriculation | SIREN 824 395 396 ; SIRET 824 395 396 00016 ; RCS Arras 824 395 396 ; TVA FR92 824 395 396 |
| Représentation | Luc MARONI, Président, ou mandataire muni d'une délégation écrite |
| Activité concernée | **LE PC PRO**, activité économique exploitée sous contrat d'appui au projet d'entreprise (CAPE) au sein de CoopConnexion |
| Produit | **OpenBridge** |
| Contact RGPD / DPO | contact@coopconnexion.fr — DPO CoopConnexion, 18 rue Victor Picard, 62300 Lens |
| Preuves de compatibilité | 54 entrées, 44 matériel réel, 7 VM, 3 émulateurs |
| Langue | Français ; une version anglaise signée devra avoir sa propre clause de langue |
| Droit et juridiction | Droit français ; tribunal de commerce d'Arras, sous réserve des règles impératives |

**Point de vigilance sur l'entité.** La société **LPC PRO** (SIREN 991 455 791, 10 rue des Alouettes, 77410 Charny) est une entité distincte. Aucun lien avec OpenBridge n'est établi par les mentions légales. Elle ne doit jamais être présentée comme cocontractante, adresse de facturation ou référence de TVA. Voir `ENTITY.md`, section 7.

### 2.3 Limites du périmètre

Cette note ne couvre pas la fiscalité directe du partenaire, le droit du travail, le droit de la consommation, la commande publique, le contrôle des exportations au-delà de la question J14, ni la réglementation sectorielle propre au produit du partenaire. Ces sujets demandent un avis séparé si le partenaire ou le territoire le justifie. Les prix et décisions commerciales sont dans l'annexe A.

## 3. Points à valider

| ID | Point à valider | Clause ou source | Questions | Preuve ou pièce | Priorité |
|---|---|---|---|---|---|
| P1 | Capacité et gouvernance de CoopConnexion | Contrat, préambule ; CAPE ; statuts | J1 | CAPE, statuts, délégation | Bloquant avant envoi |
| P2 | Chaîne de droits sur le cœur et le kit | Contrat, art. 3 et 7.4 ; `LICENSING.fr.md` ; CLA | J2-J4 | Cessions, CLA, SBOM | Bloquant avant envoi |
| P3 | Marques et risque de confusion | Contrat, art. 11.4 ; `ENTITY.md` | J5-J6 | Titres, recherche d'antériorité | Bloquant avant envoi |
| P4 | Assurance et plafonds | Contrat, art. 15-16 ; DPA, art. 12 | J7-J8 | Attestation, police, avis | Bloquant avant signature |
| P5 | DPA : rôles et données | DPA, art. 2, 5 et annexes A-B | D1-D2 | ROPA, cartographie | Bloquant avant envoi du DPA |
| P6 | DPA : transferts et sous-traitants | DPA, art. 6-7 ; annexe C (liste) et annexe D (CCT) | D3-D6 | CCT, analyse de transfert, DPAs | Bloquant avant envoi du DPA |
| P7 | DPA : sécurité, incident, audit et sortie | DPA, art. 5.3, 8-11 | D7-D13 | Procédure, preuves, registre | Élevé avant signature |
| P8 | Contrat : garantie, priorité, résiliation et matériel | Contrat, art. 2.2, 3.6, 14, 17, 19 et 25 | J9-J12 | Clauses corrigées | Élevé avant signature |
| P9 | Fiscalité, export et droit étranger | Contrat, art. 5, 23 et 24.7 | J13-J14 | Avis fiscal et export | Moyen avant partenaire étranger |
| P10 | Décisions commerciales et cohérence | `README.md`, `PRICING.md`, `ORDER_FORM.md` | C1-C6 | Annexe A | Avant envoi |

**Lecture de la matrice.** Une priorité « bloquante » signifie que le dossier ne doit pas être envoyé ou signé avant la réponse. Une priorité « élevée » peut être traitée pendant la négociation, mais doit être fermée avant la signature. Les questions J, D et C sont détaillées ci-dessous et dans l'annexe A.

## 4. Pièces à obtenir

Les pièces sont à joindre au dossier de revue. Elles ne doivent pas être envoyées au partenaire sans vérification. Les données personnelles inutiles doivent être retirées ou masquées.

### 4.1 Entité, pouvoirs et assurance

| Pièce | Pourquoi | À obtenir auprès de | Échéance | État |
|---|---|---|---|---|
| Kbis de moins de 3 mois | Vérifier l'existence, le siège et les pouvoirs inscrits | Greffe / CoopConnexion | Avant envoi | À obtenir |
| Statuts à jour et extrait des décisions pertinentes | Vérifier l'objet social et la délégation | CoopConnexion | Avant envoi | À obtenir |
| CAPE et annexes, ou extrait pertinent | Vérifier le cadre de LE PC PRO | CoopConnexion | Avant envoi | À obtenir |
| Délégation de signature | Vérifier la capacité du signataire | CoopConnexion | Avant envoi | À obtenir |
| Attestation URSSAF de moins de 6 mois | Vérifier la situation sociale | CoopConnexion | Avant signature | À obtenir |
| Attestation de TVA intracommunautaire | Vérifier le numéro et le régime | CoopConnexion | Avant signature | À obtenir |
| Attestation RC professionnelle en cours de validité | Vérifier l'assurance et les garanties | Assureur / courtier | Avant signature | À obtenir |
| Conditions générales ou extrait de police | Vérifier les exclusions, la territorialité et les plafonds | Assureur / courtier | Avant signature | À obtenir |
| Attestation d'assurance cyber, si elle existe | Éviter de promettre une couverture inexistante | Assureur / courtier | Avant signature | À obtenir |
| Coordonnées bancaires confirmées par un canal séparé | Éviter la fraude au faux fournisseur | CoopConnexion / banque | Avant paiement | À obtenir |

### 4.2 Propriété intellectuelle et open source

| Pièce | Pourquoi | À obtenir auprès de | Échéance | État |
|---|---|---|---|---|
| Preuve de dépôt ou d'usage des marques « LE PC PRO » et « OpenBridge » | Vérifier le droit d'usage | INPI / CoopConnexion | Avant envoi | À obtenir |
| Recherche d'antériorité et avis sur LPC PRO | Écarter le risque de confusion | Conseil en propriété industrielle | Avant envoi | À obtenir |
| Contrats de cession de droits ou clauses de propriété intellectuelle | Vérifier la titularité du cœur et du kit | CoopConnexion / auteurs | Avant envoi | À obtenir |
| CLA signé et liste des contributeurs | Vérifier le droit de concéder la licence commerciale | Projet OpenBridge | Avant envoi | À obtenir |
| Inventaire des composants tiers et licences | Vérifier la compatibilité AGPL, Apache et OEM | Projet OpenBridge | Avant envoi | À obtenir |
| SBOM et notices de licences | Vérifier les obligations d'attribution et de redistribution | Projet OpenBridge | Avant signature | À obtenir |
| Texte de la licence commerciale et articulation avec l'AGPL-3.0 | Vérifier la validité du double modèle | Juriste / CoopConnexion | Avant envoi | À obtenir |

### 4.3 Données personnelles

| Pièce | Pourquoi | À obtenir auprès de | Échéance | État |
|---|---|---|---|---|
| Extrait du registre des activités de traitement (art. 30 RGPD) | Vérifier les finalités, catégories et durées | DPO CoopConnexion | Avant envoi du DPA | À obtenir |
| Cartographie des flux et des données de support | Vérifier le rôle de sous-traitant et la minimisation | DPO / support | Avant envoi du DPA | À obtenir |
| Liste à jour des sous-traitants ultérieurs | Vérifier l'annexe C | DPO / achats | Avant envoi du DPA | À obtenir |
| Contrats ou DPAs avec OVH, Google et GitHub | Vérifier les obligations de sécurité et de transfert | DPO / achats | Avant envoi du DPA | À obtenir |
| CCT 2021/914, module 2 et, si nécessaire, module 3 | Vérifier la base des transferts | DPO / juriste | Avant envoi du DPA | À obtenir |
| Analyse des transferts, mesures supplémentaires et DPF | Vérifier les garanties réelles | DPO / juriste | Avant envoi du DPA | À obtenir |
| Preuve de désignation du DPO et coordonnées publiées | Vérifier le contact et l'organisation | CoopConnexion | Avant envoi | À obtenir |
| Procédure de gestion des incidents et des violations | Vérifier le délai de 48 heures et les rôles | DPO / sécurité | Avant signature | À obtenir |
| Registre des incidents et des demandes de droits | Vérifier la traçabilité | DPO | Avant signature | À obtenir |
| Politique de conservation et attestation de suppression | Vérifier les articles 11 et 30 du RGPD | DPO | Avant signature | À obtenir |

### 4.4 Sécurité, OEM et partenaire

| Pièce | Pourquoi | À obtenir auprès de | Échéance | État |
|---|---|---|---|---|
| Preuve de couverture MFA | Vérifier la condition OEM et le DPA | Sécurité / CoopConnexion | Avant signature OEM | À obtenir |
| Revue des accès datée et documentée | Vérifier la mesure annoncée | Sécurité / CoopConnexion | Avant signature OEM | À obtenir |
| Résultat du scan de secrets et politique de dépendances | Vérifier les contrôles annoncés | Sécurité / CI | Avant signature OEM | À obtenir |
| Plan de test d'intrusion ou rapport, si disponible | Ne pas présenter un test non réalisé comme acquis | Sécurité / direction | Avant envoi | À obtenir |
| Preuve de sauvegarde hors site et test de restauration | Vérifier la continuité et le DPA | Sécurité / direction | Avant signature OEM | À obtenir |
| Runbooks de crise et exercice de table | Vérifier la capacité de reprise | Direction / sécurité | Avant signature OEM | À obtenir |
| Identité du suppléant technique, NDA et formation | Vérifier la condition OEM | Direction | Avant signature OEM | À obtenir |
| Convention d'escrow, si l'option est souscrite | Vérifier la sortie et la continuité | Direction / opérateur | Avant signature OEM | À obtenir |
| Annexe 8 OEM complétée | Vérifier la ligne, le volume, le territoire et les contacts | Commercial / partenaire | Avant signature OEM | À obtenir |
| Extrait d'immatriculation et TVA du partenaire | Vérifier l'identité et le régime fiscal | Partenaire | Avant signature | À obtenir |
| Pouvoirs du signataire du partenaire | Vérifier la capacité de signer | Partenaire | Avant signature | À obtenir |
| DPA signé et questionnaire sécurité du partenaire | Vérifier le fondement et les attentes | Partenaire | Avant signature | À obtenir |
| Catégories de données et volume prévisionnel | Vérifier l'annexe A du DPA | Partenaire | Avant signature | À obtenir |
| Contacts d'escalade et contact de secours | Vérifier le support et la continuité | Partenaire | Avant signature | À obtenir |

**Règle de collecte.** Ne pas demander ni conserver de données personnelles qui ne sont pas nécessaires à la revue. Les exemples, jeux de test et journaux doivent être pseudonymisés ou minimisés avant transmission.

## 5. Questions précises

Pour chaque question, répondre par **accord**, **accord sous condition** ou **refus**, puis indiquer la clause ou la pièce qui le justifie.

### 5.1 Questions au juriste

| ID | Question | Clause | Priorité | Réponse / condition |
|---|---|---|---|---|
| J1 | Le CAPE, les statuts et les délégations donnent-ils à CoopConnexion le pouvoir de signer le contrat, de facturer les prix et de concéder une licence commerciale mondiale, y compris pour la distribution OEM ? | Contrat, préambule ; CAPE | Avant envoi |  |
| J2 | Qui détient les droits patrimoniaux sur le cœur OpenBridge, le kit d'intégration et les contributions ? Une cession écrite couvre-t-elle tous les droits nécessaires à la licence commerciale ? | Contrat, art. 3 et 7.4 | Avant envoi |  |
| J3 | Le CLA et les contrats des contributeurs permettent-ils de concéder la licence commerciale et de distribuer le cœur dans des produits OEM, sans accord supplémentaire de chaque contributeur ? | CLA ; `LICENSING.fr.md` | Avant envoi |  |
| J4 | Les composants tiers et leurs licences sont-ils compatibles avec l'AGPL-3.0, la licence commerciale, l'Apache-2.0 et la distribution OEM ? | SBOM ; inventaire des licences | Avant envoi |  |
| J5 | Les marques « LE PC PRO » et « OpenBridge » peuvent-elles être employées dans le contrat, le bon de commande et les documents publics ? Existe-t-il un dépôt, une licence ou une autorisation écrite ? | Contrat, art. 11.4 ; `ENTITY.md` | Avant envoi |  |
| J6 | Le risque de confusion avec la société LPC PRO (SIREN 991 455 791) est-il écarté dans les documents, les signatures et la facturation ? | `ENTITY.md`, section 7 | Avant envoi |  |
| J7 | L'attestation RC professionnelle couvre-t-elle les dommages immatériels, les violations de données, la garantie d'éviction et la distribution mondiale ? Quels sont les plafonds, exclusions et dates de validité ? | Contrat, art. 16 | Avant signature |  |
| J8 | Les plafonds du contrat — 100 % des Prix sur 12 mois et sous-plafond de 200 % plafonné à 100 000 euros — sont-ils opposables et compatibles avec les règles impératives, notamment l'article 82 du RGPD ? | Contrat, art. 15 ; DPA, art. 12 | Avant signature |  |
| J9 | La garantie d'éviction de l'article 14 est-elle opposable et suffisamment encadrée ? Les exclusions de l'article 14.4 — modifications, combinaison, usage non conforme, version non supportée, composant tiers, usage AGPL hors périmètre — couvrent-elles les risques réels ? Le sous-plafond de 200 % s'applique-t-il à cette garantie ? | Contrat, art. 14 | Avant signature |  |
| J10 | L'ordre de priorité des documents et la résiliation pour convenance de 90 jours sont-ils opposables à un partenaire professionnel ? Le Pilote doit-il conserver sa dérogation de 7 jours ? | Contrat, art. 2.2, 17 | Avant signature |  |
| J11 | Le choix du tribunal de commerce d'Arras et la clause de langue française sont-ils adaptés à un partenaire étranger ? Faut-il une clause d'arbitrage ou une version anglaise signée ? | Contrat, art. 23 | Avant partenaire étranger |  |
| J12 | Le matériel fourni pour l'intégration doit-il être qualifié de don, de prêt à usage ou de mise à disposition ? Qui supporte l'assurance, l'usure et le retour ? | Contrat, art. 3.6 | Avant signature |  |
| J13 | Le traitement de la TVA, de l'autoliquidation et de la retenue à la source sur la royalty est-il correct pour un partenaire établi hors de France ? | Contrat, art. 5 | Avant partenaire étranger |  |
| J14 | Une clause de contrôle des exportations et de sanctions est-elle nécessaire pour la distribution mondiale de l'OEM ? | Contrat, art. 24.7 | Avant signature OEM |  |

### 5.2 Questions au DPO

| ID | Question | Clause | Priorité | Réponse / condition |
|---|---|---|---|---|
| D1 | Confirmez-vous que le partenaire est responsable de traitement et que CoopConnexion est sous-traitant pour le support, l'intégration et les tests, les incidents et le suivi qualité convenu au Bon de commande ? | DPA, art. 2 et annexe A | Avant envoi du DPA |  |
| D2 | Les catégories de données de l'annexe A sont-elles complètes et limitées au nécessaire ? Les journaux, reçus et tickets peuvent-ils contenir des données de santé ou d'autres données de l'article 9 ? | DPA, annexe A | Avant envoi du DPA |  |
| D3 | Les CCT 2021/914 module 2 suffisent-elles pour les transferts vers Google et GitHub, ou faut-il ajouter le module 3 pour les transferts ultérieurs des sous-traitants ? | DPA, art. 7 et annexe D | Avant envoi du DPA |  |
| D4 | Les analyses de transfert et les mesures supplémentaires pour Google et GitHub sont-elles documentées ? Le Data Privacy Framework est-il invoqué à bon droit ? | DPA, art. 7.3 ; annexe C | Avant envoi du DPA |  |
| D5 | Les DPAs ou contrats de sous-traitance avec OVH, Google et GitHub imposent-ils les mêmes obligations que le DPA principal, et la liste de l'annexe C est-elle à jour ? | DPA, art. 6 et annexe C | Avant envoi du DPA |  |
| D6 | Le préavis de 30 jours et le droit d'opposition de 15 jours des articles 6.2 et 6.3 sont-ils compatibles avec les opérations ? Que se passe-t-il si le partenaire s'oppose à un sous-traitant indispensable ? | DPA, art. 6.2-6.3 | Avant envoi du DPA |  |
| D7 | Le délai de notification des violations de 48 heures après confirmation est-il tenable ? Le délai de 72 heures du RGPD laisse au plus 24 heures de marge si la confirmation coïncide avec la prise de connaissance, et parfois aucune. | DPA, art. 9 | Avant signature |  |
| D8 | Les mesures MFA, revue des accès et test de restauration sont-elles des mesures en place ou des cibles ? Comment le DPA et son annexe B peuvent-ils les présenter comme des cibles alors que l'annexe 8 OEM en fait des conditions ? | DPA, art. 5.3 et annexe B | Avant signature |  |
| D9 | Le DPA affirme un chiffrement au repos « lorsque approprié », alors que `SECURITY.md` indique que le logiciel ne chiffre pas lui-même les données. Qui chiffre quoi, et comment reformuler sans ambiguïté ? | DPA, art. 5.3 ; `SECURITY.md` | Avant signature |  |
| D10 | Le droit d'audit — une fois par 12 mois, préavis de 30 jours, à distance ou sur site lorsqu'il est justifié — satisfait-il l'article 28.3.h du RGPD ? Les coûts et le périmètre sont-ils acceptables ? | DPA, art. 10 | Avant signature |  |
| D11 | Le délai de 10 jours ouvrés pour transmettre au responsable les informations et mesures disponibles est-il tenable ? Il ne s'agit pas de la réponse finale au responsable, qui reste soumis à son propre délai. | DPA, art. 8.1 | Avant signature |  |
| D12 | La suppression des données actives sous 30 jours et des sauvegardes sous 90 jours peut-elle être attestée, y compris chez les sous-traitants ultérieurs ? | DPA, art. 11 | Avant signature |  |
| D13 | Le registre de l'article 30, la liste des personnes autorisées, la formation, le registre des incidents et, si nécessaire, l'AIPD sont-ils à jour et disponibles ? | DPA, art. 4, 5 et 8 ; RGPD, art. 35 | Avant signature |  |

## 6. Points de cohérence à corriger

Cette table recense les corrections de forme et les points à renvoyer au juriste ou au DPO. Elle ne tranche pas les questions juridiques, qui restent dans la section 5.

| Point | Documents | Correction proposée | Type | Responsable |
|---|---|---|---|---|
| MFA, revue des accès et test de restauration présentés comme cibles dans le DPA et son annexe B, mais comme conditions OEM dans l'annexe 8 | `DPA.md`, `CONTRACT.md`, `README.md` | Choisir une seule catégorie et joindre une date ou une preuve | Gouvernance | DPO / juriste |
| Chiffrement au repos présenté comme une mesure du DPA alors que le logiciel ne le fournit pas | `DPA.md`, `SECURITY.md` | Préciser que le chiffrement du disque et des sauvegardes incombe au partenaire | Rédaction | DPO / RSSI |
| Module 2 des CCT prévu sans module 3 pour les transferts ultérieurs | `DPA.md`, `SECURITY.md` | Faire trancher D3 et compléter l'annexe D si nécessaire | Juridique | Juriste / DPO |
| Clause de responsabilité du DPA renvoyée aux plafonds du contrat | `DPA.md`, `CONTRACT.md` | Vérifier l'articulation avec l'article 82 du RGPD | Juridique | Juriste |
| « LE PC PRO » employé sans preuve d'un droit d'usage | `CONTRACT.md`, `ENTITY.md`, `README.md` | Joindre le titre d'usage ou retirer la mention | Juridique | Juriste |
| Version anglaise annoncée comme possible sans texte ni clause de langue | `README.md`, contrat | Ne pas promettre une version anglaise signée avant sa rédaction | Rédaction | Direction |

## 7. Ordre de traitement

1. **Capacité et droits.** Le juriste traite J1 à J6. La direction rassemble le CAPE, les statuts, les cessions, le CLA et les preuves de marque.
2. **Données.** Le DPO traite D1 à D6 et prépare la cartographie, les CCT, les DPAs et l'analyse des transferts.
3. **Assurance et contrat.** Le juriste traite J7 à J12. La direction obtient l'attestation RC professionnelle et confirme les conditions OEM.
4. **Corrections et contrôle.** Les corrections de la section 6 sont reportées dans tous les documents. `python scripts/check_partner_pack.py` doit passer.
5. **Envoi et signature.** Le dossier ne part pas avec un point bloquant ouvert. Avant signature, joindre l'attestation RC professionnelle, le DPA complété et l'annexe 8 OEM.

## 8. Sources internes

- `../PLANS.fr.md` — positionnement des formules.
- `../PARTNER_LICENSE.fr.md` — term sheet de la licence commerciale.
- `../../LICENSING.fr.md` — AGPL-3.0, kit Apache-2.0 et licence commerciale.
- `../../PRIVACY.fr.md` et `../../GDPR.fr.md` — données locales et rôles RGPD.
- `../../../.github/SECURITY.fr.md` — politique de sécurité, versions supportées et limites.
- `../../RISK_REGISTER.fr.md` — registre des risques.
- `../../THREAT_MODEL.fr.md` — frontières de confiance.
- `../../../docs/SUPPORT.fr.md` — politique de support.
- `docs/DEVICE_EVIDENCE.json` — registre public des preuves : 54 entrées, 44 matériel réel, 7 VM, 3 émulateurs.

**Rappel.** La société LPC PRO (SIREN 991 455 791) est une entité distincte. Ne pas la confondre avec CoopConnexion, ne pas l'utiliser comme cocontractante et ne pas la citer comme référence de TVA.

## 9. Signatures et avis

| Revue | Nom | Date | Avis | Réserves |
|---|---|---|---|---|
| Juriste |  |  |  |  |
| DPO |  |  |  |  |
| Direction |  |  |  |  |

**Décision finale :**

- [ ] Envoyer le dossier en l'état.
- [ ] Envoyer après correction des points indiqués.
- [ ] Ne pas envoyer ; réexamen nécessaire.

**Commentaire final :**

______________________________________________________________________________

______________________________________________________________________________

## Annexe A — Décisions de direction

Cette annexe est destinée à la direction commerciale. Elle ne fait pas partie de la demande d'avis juridique ou DPO, sauf si une décision modifie le contrat.

### A.1 Prix et conditions examinés

| Élément | Valeur proposée |
|---|---|
| Pilote | 7 500 € HT ; 4 semaines ; crédit intégral sous 60 jours |
| Partenaire | 14 900 € HT / an |
| OEM | 39 900 € HT / an ; 25 000 unités incluses |
| Royalty OEM | 0,40 € HT / unité au-delà de 25 000 unités |
| Option Support P1 | 2 500 € HT / an |
| Validité de la grille | 90 jours à compter du 8 décembre 2026 |
| Remise biennale | −5 % |
| Remise startup / association | −20 % sur la formule Partenaire |
| Révision annuelle | +5 % maximum, préavis de 60 jours |
| Paiement | 30 jours date de facture ; annuel d'avance |
| Déplacements | Coût réel, après accord écrit |

### A.2 Questions à la direction

| ID | Question | Priorité | Décision |
|---|---|---|---|
| C1 | Le Pilote doit-il être limité à un seul produit, ou à une famille de produits ? Les critères d'acceptation et la fin à 4 semaines sont-ils fermes ? | Avant envoi |  |
| C2 | L'option P1 au prix de la grille couvre-t-elle réellement la charge d'astreinte ? Faut-il ajuster le prix, le délai ou retirer l'option ? | Avant envoi |  |
| C3 | Le seuil de 25 000 unités et la royalty au prix de la grille sont-ils adaptés au marché visé ? Un forfait illimité doit-il être proposé ? | Avant envoi |  |
| C4 | Les conditions OEM — assurance, MFA, revue des accès, sauvegarde, test de restauration, suppléant — sont-elles des conditions de signature ou des objectifs ? L'escrow reste-t-il une option souscrite séparément ? | Avant signature OEM |  |
| C5 | Les remises, la validité de 90 jours, le crédit du Pilote sous 60 jours, le paiement à 30 jours et les déplacements au coût réel sont-ils valables pour toutes les formules et tous les territoires ? | Avant envoi |  |
| C6 | Les documents publics peuvent-ils affirmer l'absence de certification ISO 27001, de pentest externe complet et d'assurance cyber spécifique ? | Avant envoi |  |
