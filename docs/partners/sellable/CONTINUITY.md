# Plan de continuité et de sortie

> **Version 1.0 — 8 décembre 2026**
>
> Modèle à faire relire par un juriste avant signature. Ce plan décrit des objectifs de continuité et des mesures de bonne foi. Il ne constitue pas une garantie de reprise sans interruption ni une assurance. La version française fait foi.

## 1. Objet et périmètre

Le présent plan couvre la continuité des activités nécessaires aux engagements partenaires d'OpenBridge :

- le support des formules **Pilote**, **Partenaire** et **OEM** ;
- les correctifs de sécurité et les versions supportées ;
- la maintenance des intégrations et des émulateurs ;
- la facturation, les contrats et la communication ;
- la sortie de contrat et la transition vers le partenaire ou un repreneur.

Il ne couvre pas la continuité de l'installation OpenBridge chez le partenaire, de son réseau, de ses appareils, de ses clouds ou de ses fournisseurs d'IA. Ces éléments relèvent de la responsabilité du partenaire.

**Hypothèse structurante.** OpenBridge est porté par une activité indépendante au sein de CoopConnexion. La continuité repose sur une personne principale, des documents publics, un code source ouvert et des fournisseurs tiers. Le risque de dépendance à une personne est donc le risque central de ce plan.

## 2. Analyse d'impact sur l'activité (BIA)

### 2.1 Définitions

- **MTD (Maximum Tolerable Downtime)** : durée maximale pendant laquelle l'activité peut être interrompue sans conséquence inacceptable pour le partenaire.
- **RTO (Recovery Time Objective)** : délai cible de reprise de l'activité.
- **RPO (Recovery Point Objective)** : perte de données maximale acceptable, exprimée en durée.
- Les délais sont exprimés en **jours ouvrés** sauf mention contraire.

### 2.2 Activités critiques

| Activité | Impact si interrompue | MTD | RTO | RPO | Dépendances principales |
|---|---|---:|---:|---:|---|
| Support partenaire (P2/P3) et OEM (P1/P2) | Partenaire bloqué, production dégradée | 5 jours ouvrés | 5 jours ouvrés | 24 h | Personne principale, messagerie, accès aux documents |
| Correctifs de sécurité critiques | Vulnérabilité exposée, confiance atteinte | 7 jours | 7 jours | 24 h | Personne principale, dépôt, CI, matériel de test |
| Maintenance des intégrations | Régression non corrigée, compatibilité menacée | 20 jours ouvrés | 10 jours ouvrés | 7 jours | Personne principale, matériel partenaire, documentation |
| Facturation et contrats | Retard de paiement, litige, rupture de service | 30 jours | 10 jours ouvrés | 7 jours | CoopConnexion, banque, stockage documentaire |
| Communication de crise | Partenaire non informé, rumeur, perte de confiance | 2 jours ouvrés | 1 jour ouvré | 24 h | Messagerie, contacts d'escalade, GitHub |
| Site vitrine et documentation publique | Information indisponible, image dégradée | 7 jours | 48 h | 24 h | GitHub Pages, OVH (site institutionnel), DNS |

**Condition de tenue des RTO.** Les RTO de support et de correctifs supposent la suppléance technique activée. En l'absence de suppléant désigné, ces délais ne peuvent pas être garantis : la désignation d'un suppléant est une condition préalable à la formule OEM.

### 2.3 Chaîne de dépendance

1. **Personne principale** : support, correctifs, intégrations, relation partenaire.
2. **CoopConnexion** : entité contractante, facturation, continuité institutionnelle, DPO.
3. **GitHub** : code, CI, releases, documentation.
4. **OVH** : site institutionnel `lepcpro.fr`.
5. **Google** : messagerie et outils collaboratifs.
6. **Matériel de test** : appareils partenaires, bancs, émulateurs.
7. **Opérateur d'escrow** : optionnel, pour le code d'intégration spécifique.

## 3. Rôles et suppléance

| Rôle | Titulaire | Suppléance |
|---|---|---|
| Responsable du plan | Responsable de l'activité OpenBridge (LE PC PRO / CoopConnexion) | Président de CoopConnexion pour les actes institutionnels |
| Support technique | Responsable de l'activité | Suppléant désigné à l'annexe 8 — Projet OEM (condition préalable) |
| Correctifs et releases | Responsable de l'activité | Suppléant désigné à l'annexe 8 — Projet OEM (condition préalable) |
| Relation partenaire | Responsable de l'activité | Président de CoopConnexion |
| Protection des données | DPO CoopConnexion | Contact RGPD CoopConnexion |
| Communication de crise | Responsable de l'activité | Président de CoopConnexion |

**Règle.** Le suppléant technique doit avoir accès aux procédures, aux contacts, aux dépôts et aux outils nécessaires avant tout engagement OEM. Son identité, son accord de confidentialité et ses modalités d'intervention sont annexés au contrat OEM. La désignation du suppléant est une **condition préalable à la formule OEM** ; elle n'est pas présumée dans ce document.

## 4. Scénarios et réponses

### 4.1 Incapacité ou absence du responsable

| Élément | Description |
|---|---|
| Déclencheur | Arrêt de travail, hospitalisation, absence prolongée, indisponibilité > 5 jours ouvrés |
| Impact | Support et correctifs ralentis ou suspendus |
| Mesures | Activation du suppléant ; accès aux runbooks ; reprise des P1/P2 ; information des partenaires |
| RTO | 5 jours ouvrés pour le support nominal |
| Prévention | Documentation à jour, accès délégués, suppléant désigné, contacts de secours |

### 4.2 Cyberattaque ou compromission

| Élément | Description |
|---|---|
| Déclencheur | Compromission de compte, rançongiciel, fuite de secret, accès non autorisé |
| Impact | Indisponibilité, perte de données, atteinte à la confidentialité |
| Mesures | Isolement des systèmes, révocation des accès, rotation des secrets, analyse, restauration, notification |
| RTO | 5 jours ouvrés pour le support ; 7 jours pour un correctif critique |
| Prévention | MFA, moindre privilège, sauvegardes hors ligne, journalisation, procédure d'incident |

### 4.3 Panne OVH, GitHub Pages ou Google

| Élément | Description |
|---|---|
| Déclencheur | Indisponibilité de l'hébergement du site institutionnel, du site OpenBridge/GitHub Pages ou de la messagerie |
| Impact | Site vitrine indisponible, support par email perturbé |
| Mesures | Bascule vers un canal alternatif (téléphone, GitHub), information des partenaires, suivi de l'incident du fournisseur |
| RTO | 48 h pour le site ; 1 jour ouvré pour un canal de support alternatif |
| Prévention | Contacts OVH, GitHub et Google, sauvegarde du site, adresse de secours, accès DNS |

### 4.4 Panne GitHub

| Élément | Description |
|---|---|
| Déclencheur | Indisponibilité de GitHub, de la CI ou des releases |
| Impact | CI interrompue, releases retardées, documentation indisponible |
| Mesures | Clones locaux, build local, publication différée, communication |
| RTO | 24 h pour le code et les builds locaux ; 48 h pour les releases |
| Prévention | Clones locaux, scripts de build versionnés, artefacts conservés |

### 4.5 Perte de matériel ou de sauvegardes

| Élément | Description |
|---|---|
| Déclencheur | Vol, panne, incendie, corruption, perte d'un poste |
| Impact | Perte de documents, de configurations ou de preuves |
| Mesures | Restauration depuis sauvegarde, remplacement du matériel, rotation des secrets |
| RTO | 5 jours ouvrés pour le support ; 10 jours ouvrés pour les documents |
| Prévention | Sauvegardes chiffrées, copies hors site, test de restauration |

### 4.6 Cessation d'activité ou dissolution

| Élément | Description |
|---|---|
| Déclencheur | Décision de cessation, dissolution de CoopConnexion, impossibilité durable d'exercer |
| Impact | Fin du support et des correctifs |
| Mesures | Préavis, plan de sortie, transition, maintien de la licence des unités livrées, libération de l'escrow |
| RTO | Non applicable ; préavis de 90 jours |
| Prévention | Code AGPL public, documentation, escrow optionnel, plan de reprise |

### 4.7 Litige ou conflit contractuel

| Élément | Description |
|---|---|
| Déclencheur | Désaccord sur le périmètre, la facturation, la responsabilité ou la résiliation |
| Impact | Blocage de la relation, risque juridique |
| Mesures | Escalade, tentative de règlement amiable, médiation, poursuite des obligations non contestées |
| RTO | 30 jours pour une position écrite |
| Prévention | Contrat clair, bon de commande signé, suivi des engagements |

### 4.8 Défaillance d'un fournisseur d'IA ou de cloud choisi par le partenaire

| Élément | Description |
|---|---|
| Déclencheur | Indisponibilité, changement de conditions, fin de service |
| Impact | Fonctionnalités dépendantes de ce fournisseur indisponibles |
| Mesures | Retour aux modèles locaux, désactivation du fournisseur, information du partenaire |
| RTO | Dépend du partenaire ; OpenBridge reste utilisable sans IA |
| Prévention | Local-first, aucun fournisseur IA obligatoire, documentation des alternatives |

## 5. Stratégies de continuité

### 5.1 Documentation et runbooks

Les procédures critiques sont documentées dans le dépôt et dans un dossier interne :

- installation, configuration et restauration ;
- gestion des releases et des correctifs ;
- réponse à incident et notification ;
- contacts partenaires et escalade ;
- facturation et gestion des contrats ;
- procédure de sortie.

**État :** partiellement en place. Les documents techniques sont publics ; les runbooks internes de crise et de facturation restent à formaliser.

### 5.2 Code source et builds

- Le cœur est publié sous **AGPL-3.0** : le code est disponible publiquement.
- Les intégrations spécifiques peuvent rester privées ; un escrow optionnel est proposé.
- Les builds Windows sont construits par les scripts versionnés du dépôt et attestés par Sigstore.
- Les artefacts de release sont conservés avec leur empreinte SHA-256 et leur SBOM.

**État :** en place pour le cœur et les releases Windows. L'escrow des intégrations spécifiques n'est pas encore opérationnel.

### 5.3 Sauvegardes

| Actif | Fréquence | Emplacement | Rétention | Chiffrement | Test |
|---|---|---|---|---|---|
| Code source | À chaque push | GitHub + clone local | Historique Git | Oui (HTTPS) | Clone de restauration trimestriel (cible, à formaliser) |
| Site vitrine | À chaque version | GitHub + copie locale | 12 mois | Oui | Restauration trimestrielle (cible, à formaliser) |
| Contrats et factures | À chaque émission | Stockage interne ; copie hors site chiffrée **à formaliser** | 10 ans (obligation comptable) | Oui | Contrôle annuel (à formaliser) |
| Documents de support | À chaque ticket | Messagerie / stockage interne | 30 jours après clôture, sauf obligation légale ; données personnelles selon le DPA | Oui | Contrôle annuel |
| Secrets et accès | À chaque rotation | Gestionnaire de secrets + codes de secours hors ligne | Durée de vie | Oui | Revue annuelle |
| Configurations et runbooks | À chaque changement | Dépôt privé + copie locale pour les runbooks techniques ; runbooks de crise et de facturation à formaliser | 12 mois | Oui | Revue annuelle (à formaliser pour les runbooks de crise) |

**Objectif 3-2-1 :** trois copies, deux supports, une copie hors site. **État actuel :** partiel. Le code et le site sont répliqués ; les contrats, factures et runbooks doivent être couverts par une sauvegarde chiffrée hors site testée.

### 5.4 Restauration

Procédure cible :

1. Identifier l'actif et la dernière sauvegarde valide.
2. Restaurer dans un environnement isolé.
3. Vérifier l'intégrité (hash, signature, version).
4. Vérifier l'absence de secret exposé.
5. Remettre en service et consigner l'incident.
6. Mettre à jour le registre des sauvegardes.

**Test :** restauration trimestrielle d'un dépôt, d'un document contractuel et d'un artefact de release. Le résultat est consigné avec la date, l'actif, le résultat et les actions correctives.

### 5.5 Suppléance et transfert de connaissances

- Le suppléant technique est désigné avant tout engagement OEM.
- Il signe un accord de confidentialité et reçoit une formation aux procédures.
- Il dispose d'un accès de secours aux dépôts, aux runbooks et aux contacts.
- Une passation documentée est organisée au moins une fois par an.
- En cas d'absence, le suppléant reprend les P1/P2 et les correctifs critiques.

**État :** la désignation du suppléant est une condition préalable à la formule OEM. À défaut, les RTO de support et de correctifs ne sont pas garantis.

### 5.6 Continuité institutionnelle

- CoopConnexion est l'entité contractante ; sa gouvernance assure la continuité des contrats et de la facturation.
- En cas de cessation de l'activité LE PC PRO, CoopConnexion organise la transition et l'information des partenaires.
- Les contrats, licences et obligations de confidentialité survivent selon leurs termes.
- Le DPO de CoopConnexion reste le point de contact pour les données personnelles pendant la période de sortie.

### 5.7 Escrow

- Le cœur AGPL n'a pas besoin d'escrow : le code est public.
- L'escrow porte sur le **code d'intégration spécifique** et les documents nécessaires à sa maintenance.
- L'opérateur d'escrow, le contenu exact, les conditions de libération et les frais sont définis dans un avenant.
- **État :** option tarifée, opérateur non désigné. À mettre en place avant un engagement OEM significatif.

## 6. Communication

### 6.1 Canaux

| Situation | Canal | Délai |
|---|---|---|
| Incident P1/P2 | Email aux contacts d'escalade + appel si nécessaire | 4 heures ouvrées |
| Incident de sécurité | Email sécurisé + canal convenu | 48 heures après confirmation |
| Maintenance planifiée | Email | 48 heures avant |
| Fin de version | Email + journal des modifications | 6 mois avant |
| Crise majeure | Email + appel + GitHub | 24 heures |

**Page de statut publique :** absente à la date du document. Elle est à créer avant tout service hébergé. En attendant, la communication passe par email et par le dépôt GitHub.

### 6.2 Contenu minimal d'une communication de crise

- nature de l'incident ;
- services ou données concernés ;
- mesures prises ;
- mesures recommandées au partenaire ;
- prochaine mise à jour et point de contact ;
- caractère confirmé ou provisoire de l'information.

### 6.3 Contacts

Les contacts d'escalade sont annexés au bon de commande. Ils sont vérifiés au kickoff et à chaque revue annuelle. Un contact de secours est conservé hors ligne.

## 7. Activation et seuils

Le plan est activé lorsque l'un des seuils suivants est atteint :

- absence ou incapacité du responsable **> 5 jours ouvrés** ;
- incident de sécurité **P1** confirmé ou suspecté ;
- indisponibilité d'un service fourni **> 4 heures** ;
- perte de données ou de sauvegarde affectant les contrats, les secrets ou les preuves ;
- panne GitHub ou OVH **> 24 heures** avec impact partenaire ;
- cessation d'activité, dissolution ou décision de retrait ;
- demande écrite d'un partenaire OEM justifiée par un risque majeur.

**Décision d'activation :** responsable du plan ou, à défaut, président de CoopConnexion. La décision est consignée avec l'heure, le motif et les mesures engagées.

## 8. Tests et exercices

| Exercice | Fréquence | Contenu | Preuve |
|---|---|---|---|
| Restauration de sauvegarde | Trimestrielle | Restaurer un dépôt, un contrat, un artefact | Compte rendu daté |
| Revue des contacts | Semestrielle | Vérifier les contacts partenaires et internes | Fiche de contacts à jour |
| Exercice de table | Annuelle | Simuler une incapacité, une cyberattaque ou une cessation | Compte rendu et actions |
| Revue du plan | Annuelle | Mettre à jour les rôles, seuils et dépendances | Version datée |
| Test de build | À chaque release | Construire depuis un clone propre | Journal CI |

**État :** les tests de build existent en CI. Les exercices de restauration, de table et la revue annuelle du plan restent à formaliser.

## 9. Plan de sortie

### 9.0 Sortie du Pilote

Le Pilote ne suit pas le calendrier J-90. Il prend fin automatiquement à l'issue des quatre (4) semaines, ou à la fin de la période d'acceptation si elle est prévue au Bon de commande, ou à la date de résiliation notifiée avec un préavis de sept (7) jours. Dans les quinze (15) jours suivant la fin :

- remise des livrables du Pilote (adaptateur, émulateur, suite de tests, rapport de compatibilité) ;
- révocation des accès et des comptes de test ;
- restitution du matériel prêté, le cas échéant ;
- restitution ou suppression des données personnelles sous trente (30) jours, selon le [DPA.md](DPA.md) ;
- maintien des obligations de confidentialité et de la licence des unités déjà livrées, le cas échéant.

### 9.1 Préavis et transition

| Étape | Délai | Actions |
|---|---|---|
| Notification | J-90 | Information écrite du partenaire, motif, périmètre, calendrier |
| Cadrage | J-75 | Réunion de transition, inventaire des actifs, désignation des responsables |
| Transfert | J-60 à J-15 | Remise de la documentation, des runbooks, des contacts et des éléments d'intégration |
| Vérification | J-15 | Revue de conformité, tests de reprise, validation des accès |
| Clôture | J-0 | Fin des services, révocation des accès, facturation finale |
| Sortie des données | J+30 | Restitution ou suppression selon le [DPA.md](DPA.md), attestation écrite |

Ce calendrier s'applique aux formules **Partenaire** et **OEM**. Le **Pilote** suit la section 9.0.

### 9.2 Ce qui est remis

- documentation d'intégration et d'exploitation ;
- procédures de build, de test et de release ;
- liste des dépendances et des fournisseurs ;
- état des versions et des correctifs ;
- contacts techniques et partenaires ;
- éléments d'escrow libérés, le cas échéant ;
- attestation de suppression ou de restitution des données.

### 9.3 Sort des licences

- Les unités déjà livrées conservent leur licence dans les conditions du [CONTRACT.md](CONTRACT.md).
- Le droit d'utiliser le cœur pour de nouvelles unités cesse à la fin du contrat, sauf avenant.
- Le code AGPL reste disponible sous AGPL.
- Les marques et le logo OpenBridge ne sont pas transférés.

### 9.4 Sort des données

- Les données personnelles détenues pour le support sont restituées ou supprimées sous 30 jours pour les données actives ; les sauvegardes suivent le délai prévu au [DPA.md](DPA.md).
- Les données comptables sont conservées pendant la durée légale.
- Les secrets et accès sont révoqués à la date de clôture.
- Une attestation de suppression est fournie sur demande.

## 10. Ce qui est en place / ce qui reste à faire

| Élément | État | Avant engagement OEM |
|---|---|---|
| Code source public AGPL | En place | — |
| Documentation technique | En place | — |
| Builds CI et releases attestées | En place | — |
| Registre des risques | En place | — |
| Procédure d'incident | En place, non testée en exercice | Exercice annuel |
| Sauvegarde du code et du site | Partielle | Sauvegarde chiffrée hors site testée |
| Sauvegarde des contrats et factures | À formaliser | Copie hors site chiffrée |
| Suppléant technique | Condition préalable OEM | Nom, accord de confidentialité, formation |
| Escrow du code spécifique | Option sur devis, non opérationnelle | Opérateur et convention |
| Page de statut | Absente | Créer avant service hébergé |
| Exercice de continuité | À faire | Exercice de table annuel |
| Revue annuelle du plan | À faire | Procédure et preuve |

## 11. Annexe contacts

| Rôle | Titulaire | Coordonnées | Suppléance |
|---|---|---|---|
| Responsable du plan | Responsable de l'activité OpenBridge | info@lepcpro.fr | Président de CoopConnexion |
| Support technique | Responsable de l'activité OpenBridge | info@lepcpro.fr | Suppléant désigné à l'annexe 8 — Projet OEM |
| Relation partenaire | Responsable de l'activité OpenBridge | info@lepcpro.fr | Président de CoopConnexion |
| DPO CoopConnexion | DPO CoopConnexion | contact@coopconnexion.fr | Contact RGPD CoopConnexion |
| Président CoopConnexion | Luc MARONI | info@lepcpro.fr | — |
| Hébergeur OVH (site institutionnel) | OVH SAS | Support OVH | — |
| Dépôt GitHub et GitHub Pages | GitHub, Inc. | Support GitHub | — |
| Messagerie Google | Google Ireland Limited | Support Google | — |

Les numéros personnels et les contacts d'escalade ne sont pas publiés dans le dossier ; ils sont annexés au bon de commande et mis à jour à chaque revue.

## 12. Conditions préalables avant engagement OEM

Les éléments suivants sont des conditions à remplir avant la signature d'une formule OEM de distribution à grande échelle. Ils ne remettent pas en cause les formules Pilote et Partenaire, pour lesquelles la sortie Pilote de la section 9.0, le plan de sortie Partenaire et le code AGPL public s'appliquent.

- **Suppléant technique** : désigner, former et documenter la suppléance avant signature.
- **Sauvegardes** : formaliser une copie hors site chiffrée des contrats, factures et runbooks, puis tester la restauration.
- **Escrow** : si l'option est souscrite, désigner l'opérateur et finaliser la convention avant une distribution OEM significative.
- **Exercices** : planifier le premier exercice de table et le premier test de restauration documenté.
- **Runbooks de crise** : formaliser les procédures internes de crise, de facturation et de sortie.
- **Communication** : ajouter un contact téléphonique de secours et une adresse de secours aux contacts d'escalade.
- **Sécurité** : MFA documentée et revue des accès formalisées avant signature. Le scan de secrets et la revue externe sont des objectifs de maturation planifiés, pas des conditions de signature.

La page de statut publique n'est requise qu'en cas de service hébergé ; elle n'est pas nécessaire pour le logiciel local.
