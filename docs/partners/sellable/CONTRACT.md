# Contrat type de licence commerciale et de services OpenBridge

**Version 1.0 — 8 décembre 2026**

> **Modèle à faire relire par un juriste avant signature.** Ce document n'est pas un conseil juridique. Les champs entre crochets `[...]` doivent être renseignés ou supprimés avant signature. La version française fait foi.

## Entre les soussignés

**CoopConnexion**, société coopérative d'intérêt collectif par actions simplifiée à capital variable (SCIC-SAS), dont le siège social est situé 18 rue Victor Picard, 62300 Lens, France, immatriculée au registre du commerce et des sociétés d'Arras sous le numéro 824 395 396, titulaire du SIRET 824 395 396 00016 et du numéro de TVA intracommunautaire FR92 824 395 396, représentée par Luc MARONI, en sa qualité de Président, dûment habilité,

agissant dans le cadre de l'activité **LE PC PRO**, exploitée sous contrat d'appui au projet d'entreprise (CAPE) au sein de CoopConnexion, et ci-après désignée **« le Fournisseur »**,

**et**

**[Raison sociale du partenaire]**, société de droit **[pays]**, dont le siège social est situé **[adresse]**, immatriculée sous le numéro **[numéro d'immatriculation]**, titulaire du numéro de TVA **[TVA]**, représentée par **[nom, prénom, fonction]**, dûment habilité,

ci-après désignée **« le Partenaire »**.

Le Fournisseur et le Partenaire sont ci-après désignés ensemble **« les Parties »** et individuellement **« une Partie »**.

## Préambule

Le Fournisseur développe et publie **OpenBridge**, une couche logicielle locale-first qui découvre des appareils, apprend leurs capacités et compose des contrôles entre eux. Le cœur d'OpenBridge est publié sous licence GNU Affero General Public License version 3.0 (AGPL-3.0). Le kit d'intégration est publié sous licence Apache 2.0.

Le Partenaire souhaite intégrer OpenBridge à ses produits, l'utiliser commercialement en interne ou le distribuer dans ses produits, et bénéficier de prestations d'intégration, de support et de maintenance. Le Fournisseur est disposé à lui concéder une licence commerciale et à lui fournir ces prestations aux conditions ci-après.

Les Parties reconnaissent que le présent Contrat ne transfère aucune propriété intellectuelle sur le cœur d'OpenBridge et qu'il ne modifie pas les droits dont bénéficient les tiers au titre de l'AGPL-3.0 ou de la licence Apache 2.0.

## Article 1 — Définitions

Pour l'application du Contrat, les termes suivants ont la signification ci-dessous.

**« Affilié »** désigne toute entité qui contrôle le Partenaire, est contrôlée par lui ou se trouve sous contrôle commun avec lui, le contrôle s'entendant de la détention directe ou indirecte de plus de cinquante pour cent (50 %) des droits de vote ou de la capacité à nommer la majorité des dirigeants.

**« Bon de commande »** désigne le document signé par les Parties, conforme au modèle `ORDER_FORM.md`, qui précise la Formule, le périmètre, les Produits, les Prix, la durée, les options et les conditions particulières. Il vaut annexe au Contrat.

**« Cœur »** désigne le logiciel OpenBridge, dans les versions publiées pendant la durée du Contrat, à l'exclusion du kit d'intégration, des composants tiers et des Produits du Partenaire.

**« Code d'intégration »** désigne les adaptateurs, émulateurs, entrées de graphe, tests, benchmarks et documentation générés ou écrits pour l'intégration des Produits du Partenaire, y compris ceux produits par le kit d'intégration.

**« Contrat »** désigne le présent document, ses annexes et tout avenant signé par les Parties.

**« Données personnelles »** désigne toute information se rapportant à une personne physique identifiée ou identifiable, au sens de l'article 4 du RGPD.

**« Formule »** désigne l'une des trois offres décrites à l'article 3 : **Pilote**, **Partenaire** ou **OEM**.

**« Livrables »** désigne les documents, rapports, adaptateurs, émulateurs, suites de tests et autres éléments expressément listés au Bon de commande comme livrables des Prestations.

**« Logiciel »** désigne le Cœur et, le cas échéant, les Livrables logiciels fournis au titre des Prestations.

**« Prix »** désigne les sommes hors taxes dues par le Partenaire au titre du Contrat, telles que fixées au Bon de commande et dans la grille `PRICING.md`.

**« Produits »** désigne les produits, services ou applications du Partenaire nommés au Bon de commande, dans lesquels le Cœur peut être intégré ou distribué selon la Formule retenue.

**« RGPD »** désigne le règlement (UE) 2016/679 du Parlement européen et du Conseil du 27 avril 2016, ensemble les textes français d'application.

**« Services »** ou **« Prestations »** désigne les prestations d'intégration, de support, de maintenance, d'audit, de benchmark, de co-marketing et toute autre prestation décrite au Bon de commande.

**« SLA »** désigne l'annexe de niveaux de service `SLA.md`, incorporée au Contrat par référence.

**« Territoire »** désigne le monde entier, sauf restriction expresse du Bon de commande.

**« Unité »** désigne une copie du Cœur incorporée dans un Produit et expédiée, téléchargée ou mise à disposition d'un utilisateur final par le Partenaire ou un Affilié.

## Article 2 — Objet et documents contractuels

### 2.1 Objet

Le Contrat a pour objet :

1. de concéder au Partenaire une licence commerciale d'utilisation du Cœur, dans les limites de la Formule retenue ;
2. de définir les conditions dans lesquelles le Partenaire peut intégrer, démontrer et, le cas échéant, distribuer le Cœur dans ses Produits ;
3. de fixer les conditions des Prestations fournies par le Fournisseur, notamment l'intégration, le support, la maintenance et les correctifs de sécurité ;
4. d'encadrer la protection des données personnelles, la sécurité et la continuité des services.

### 2.2 Documents contractuels

Le Contrat comprend :

- le présent document ;
- le Bon de commande signé ;
- l'accord de sous-traitance des données personnelles `DPA.md`, lorsqu'il s'applique ;
- l'annexe de niveaux de service `SLA.md` ;
- l'annexe de sécurité `SECURITY.md` ;
- le plan de continuité `CONTINUITY.md`, qui s'applique à toutes les Formules ; la sortie du Pilote est régie par sa section 9.0 ;
- la grille tarifaire `PRICING.md`, pour les Prix et options non repris au Bon de commande ;
- tout accord de confidentialité signé séparément, le cas échéant ;
- tout avenant signé par les Parties.

### 2.3 Ordre de priorité

En cas de contradiction entre les documents contractuels, l'ordre de priorité suivant s'applique :

1. le `DPA.md`, pour les questions relatives aux données personnelles ;
2. le Bon de commande, pour le périmètre, les Produits, les Prix et les conditions particulières ;
3. le présent Contrat ;
4. le `SLA.md` ;
5. le `SECURITY.md` ;
6. le `CONTINUITY.md` ;
7. le `PRICING.md`.

Pour les transferts hors de l'Espace économique européen, les clauses contractuelles types mentionnées au `DPA.md` prévalent sur le Contrat et le DPA en cas de conflit.

### 2.4 Entrée en vigueur

Le Contrat entre en vigueur à la date de signature du Bon de commande par les deux Parties, ou à la date expressément indiquée au Bon de commande si elle est postérieure. Les Prestations commencent à la date de kickoff convenue au Bon de commande.

## Article 3 — Licence

### 3.1 Concession

Sous réserve du paiement des Prix et du respect du Contrat, le Fournisseur concède au Partenaire, pour la durée du Contrat, un droit **non exclusif, non cessible, non sous-licenciable et mondial** d'utiliser le Cœur dans le Territoire, pour les besoins définis à la Formule retenue. La cession du Contrat autorisée à l'article 21 emporte celle de la licence.

La licence est consentie **en lieu et place de l'AGPL-3.0** pour les usages couverts par le Contrat. Elle ne modifie pas les droits que le Partenaire ou des tiers tiennent de l'AGPL-3.0 pour les usages non couverts, ni les droits relatifs au kit d'intégration sous Apache 2.0.

### 3.2 Périmètre par Formule

**Pilote.** La licence autorise l'utilisation du Cœur pour l'évaluation, l'intégration, les tests et la démonstration interne d'un Produit ou d'une famille de Produits, pendant la durée du Pilote. Elle n'autorise ni la distribution du Cœur dans un Produit, ni son utilisation en production au-delà de la phase de pilote, sauf Bon de commande contraire.

**Partenaire.** La licence autorise l'utilisation commerciale du Cœur en interne, pour le développement, l'assurance qualité, l'intégration continue, les démonstrations clients et les tests avec les Produits d'une famille de Produits, dans la limite de trois (3) Produits ou SKU nommés au Bon de commande. Elle n'autorise pas la distribution du Cœur dans les Produits ; cette distribution relève de la Formule OEM ou d'un avenant écrit.

**OEM.** La licence autorise la distribution du Cœur, non modifié ou avec les modifications écrites convenues, dans les Produits nommés au Bon de commande, dans le Territoire, dans la limite du volume annuel et de la royalty fixés au Bon de commande et dans `PRICING.md`. Les Unités déjà livrées conservent leur licence après la fin du Contrat, dans les conditions de l'article 17.6.

### 3.3 Open source et code du Partenaire

Le Partenaire reconnaît que :

1. le Cœur est publié sous AGPL-3.0 et reste disponible gratuitement sous cette licence ;
2. le kit d'intégration et les fichiers générés par `openbridge partner new` sont publiés sous Apache 2.0 ;
3. le code écrit par le Partenaire, ses micrologiciels, SDK, applications et données restent sa propriété ;
4. le Contrat ne lui accorde aucun droit sur le nom, le logo ou les marques du Fournisseur, sous réserve de l'article 11.4.

Si le Partenaire choisit d'utiliser le Cœur sous AGPL-3.0 plutôt que sous le présent Contrat, il doit respecter l'AGPL-3.0, notamment l'obligation de mettre à disposition le code source de sa version dans les cas prévus par cette licence.

### 3.4 Restrictions

Le Partenaire ne peut pas, et ne peut pas autoriser un tiers à :

1. sous-licencier, vendre, louer, prêter ou mettre à disposition le Cœur comme produit autonome, hors des Produits et du périmètre du Bon de commande ;
2. distribuer le Cœur en dehors des Produits nommés au Bon de commande ou au-delà du volume autorisé ;
3. supprimer ou modifier les mentions de licence, de propriété, de version ou de sécurité ;
4. contourner, désactiver ou retirer les mécanismes de consentement, d'approbation, de vérification, de journalisation ou de sécurité du Cœur ;
5. utiliser le Cœur pour porter atteinte à des personnes, à des biens ou à des systèmes, ou pour contourner une mesure de sécurité ;
6. présenter le Fournisseur comme garantissant la conformité du Partenaire à une réglementation ou à un référentiel, sans accord écrit ;
7. utiliser les marques du Fournisseur sans autorisation écrite.

Les restrictions ci-dessus ne s'appliquent pas aux droits impératifs dont le Partenaire bénéficierait en vertu de la loi applicable, notamment en matière d'ingénierie inverse autorisée.

### 3.5 Copies de sauvegarde

Le Partenaire peut réaliser les copies de sauvegarde et copies de travail raisonnablement nécessaires à l'exercice de ses droits, à condition qu'elles restent confidentielles et soient détruites à la fin du Contrat, sous réserve des obligations légales de conservation.

### 3.6 Matériel du Partenaire

Lorsque le Bon de commande prévoit la fourniture d'un appareil pour l'intégration et les tests, le Partenaire le fournit à titre gratuit et définitif ou en prêt permanent pour les formules Partenaire et OEM. Pour le Pilote, un prêt de durée limitée couvrant le pilote et la période d'acceptation peut être convenu. Les modalités de propriété, de retour, d'assurance et d'usure normale sont précisées au Bon de commande. Le Fournisseur n'acquiert aucun droit de propriété intellectuelle sur le matériel.

## Article 4 — Commandes et acceptation

### 4.1 Bon de commande

Toute commande fait l'objet d'un Bon de commande signé par les deux Parties. Le Bon de commande précise au minimum : la Formule, les Produits, le périmètre des Prestations, les Prix, la durée, les options, les contacts, le volume OEM et, le cas échéant, les conditions particulières.

Le Bon de commande ne peut déroger au Contrat que par une mention écrite expresse et signée par les deux Parties.

### 4.2 Acceptation de la commande

Le Fournisseur accepte la commande en signant le Bon de commande ou en adressant au Partenaire une confirmation écrite dans les dix (10) jours ouvrés. Une commande n'engage le Fournisseur qu'après cette acceptation.

### 4.3 Kickoff

Sauf mention contraire, les Parties tiennent une réunion de kickoff dans les quinze (15) jours ouvrés suivant l'entrée en vigueur. Cette réunion fixe les contacts, le calendrier, les environnements, les critères d'acceptation et les modalités d'accès au matériel et aux API du Partenaire.

### 4.4 Modification du périmètre

Toute modification du périmètre, des Produits, du volume ou des Prix fait l'objet d'un avenant écrit ou d'un nouveau Bon de commande. Les Prestations supplémentaires demandées en cours de projet sont facturées aux tarifs de `PRICING.md`, après accord écrit du Partenaire.

## Article 5 — Prix, facturation et paiement

### 5.1 Prix

Les Prix sont exprimés en euros hors taxes. La TVA française au taux de 20 % est applicable, sauf autoliquidation ou exonération justifiée par le Partenaire. Les Prix comprennent les Prestations décrites au Bon de commande, à l'exclusion des frais expressément exclus à l'article 5.6.

En cas de contradiction entre le Bon de commande et `PRICING.md`, le Bon de commande prévaut pour le périmètre et les Prix de la commande.

### 5.2 Échéancier

Sauf mention contraire au Bon de commande :

- **Pilote :** 50 % à la commande, 50 % à l'acceptation des Livrables ;
- **Partenaire et OEM :** facturation annuelle d'avance, payable à trente (30) jours date de facture ;
- **OEM :** un échéancier trimestriel peut être accordé, avec un premier versement de 25 % à la commande.

Le prix du Pilote est intégralement crédité sur la première facture Partenaire ou OEM signée dans les soixante (60) jours suivant l'acceptation du Pilote.

### 5.3 Factures

Les factures sont adressées par courrier électronique au contact de facturation désigné au Bon de commande. Elles mentionnent le numéro de Bon de commande, la période, les Prestations et la TVA applicable. Le Partenaire signale toute contestation dans les quinze (15) jours suivant la réception ; les sommes non contestées restent dues.

### 5.4 Retard de paiement

Tout retard entraîne de plein droit :

1. des intérêts au taux de refinancement de la Banque centrale européenne majoré de dix (10) points, calculés sur le montant dû ;
2. une indemnité forfaitaire de recouvrement de quarante (40) euros ;
3. la suspension des Prestations après une mise en demeure écrite restée sans effet pendant quinze (15) jours.

Ces pénalités s'appliquent sans préjudice de tous autres droits du Fournisseur.

### 5.5 Révision des Prix

Pendant la durée initiale du Bon de commande, les Prix sont fermes. À chaque renouvellement, le Fournisseur peut réviser les Prix dans la limite de cinq pour cent (5 %) par an, avec un préavis écrit de soixante (60) jours. Cette limite ne s'applique pas aux modifications de périmètre, de volume ou d'obligations légales convenues par écrit entre les Parties. Si le Partenaire refuse la révision, il peut résilier le Contrat à l'échéance sans pénalité, par notification écrite avant la date de renouvellement.

### 5.6 Frais exclus

Ne sont pas compris dans les Prix : les frais de déplacement, d'hébergement et de restauration, le matériel, les licences tierces, les certifications externes, les frais d'escrow, les taxes et impôts. Les déplacements sont pré-approuvés par écrit et facturés au coût réel sur justificatifs.

### 5.7 Retenue à la source

Si une retenue à la source est due, le Partenaire en informe le Fournisseur avant paiement et lui fournit les justificatifs correspondants. Les Parties se concertent pour éviter une double imposition.

## Article 6 — Obligations du Partenaire

### 6.1 Coopération

Le Partenaire s'engage à :

1. désigner un contact technique et un contact commercial habilités ;
2. fournir, dans les délais convenus, les informations, accès, API, SDK, documentation, environnements de test et comptes nécessaires à l'exécution des Prestations ;
3. répondre aux demandes du Fournisseur dans un délai raisonnable ;
4. signaler sans délai tout incident de sécurité susceptible d'affecter le Cœur, les Prestations ou les données personnelles ;
5. tester les Livrables et fournir des retours reproductibles.

### 6.2 Matériel et accès

Le Partenaire fournit le matériel prévu au Bon de commande et les accès nécessaires aux API, SDK, firmwares et environnements de test. Il garantit qu'il dispose des droits nécessaires pour autoriser ces accès et pour permettre au Fournisseur d'utiliser les documents et données de test fournis.

### 6.3 Conformité et usage

Le Partenaire est seul responsable :

1. de la conformité de ses Produits, de ses contenus et de ses services aux lois et règlements applicables ;
2. de l'information et du consentement de ses utilisateurs finaux ;
3. de la sécurité de son environnement, de ses réseaux, de ses appareils et de ses comptes ;
4. de l'usage qu'il fait du Cœur et des Livrables ;
5. du respect des licences des composants tiers qu'il utilise.

Le Partenaire ne doit pas utiliser le Cœur pour surveiller des personnes sans base légale, pour contourner une mesure de sécurité, pour porter atteinte à des systèmes ou pour fabriquer un produit illicite.

### 6.4 Données personnelles

Le Partenaire est responsable de traitement pour les données personnelles qu'il traite dans son installation OpenBridge et dans ses Produits. Lorsqu'il transmet des données personnelles au Fournisseur dans le cadre du support, de l'intégration ou d'un incident, il le fait conformément au `DPA.md` et ne transmet pas de données sensibles au sens de l'article 9 du RGPD sans avenant écrit.

### 6.5 Sécurité

Le Partenaire met en œuvre les mesures de sécurité raisonnables pour protéger ses accès, ses clés, ses environnements et les données qu'il traite. Il applique les recommandations du `SECURITY.md` et signale sans délai toute vulnérabilité ou tout incident affectant le Cœur.

## Article 7 — Prestations d'intégration et Livrables

### 7.1 Périmètre

Les Prestations d'intégration comprennent, selon le Bon de commande : l'analyse de l'API ou du SDK du Partenaire, le développement de l'adaptateur, l'émulateur, l'entrée de graphe, les tests automatisés, les benchmarks, la documentation et le rapport de compatibilité.

Le périmètre, le calendrier, les responsabilités et les critères d'acceptation sont précisés dans le Bon de commande ou dans une annexe de projet signée par les Parties.

### 7.2 Livraison et acceptation

Le Fournisseur livre les Livrables par dépôt dans le dépôt du Partenaire, par courrier électronique ou par tout autre moyen convenu. Le Partenaire dispose de dix (10) jours ouvrés à compter de la livraison pour :

1. accepter les Livrables par écrit ; ou
2. refuser les Livrables par écrit, en décrivant de manière reproductible les défauts bloquants au regard des critères d'acceptation.

À défaut de réponse dans ce délai, les Livrables sont réputés acceptés. Les défauts non bloquants sont corrigés dans la prochaine version ou planifiés d'un commun accord.

### 7.3 Correction des défauts

Le Fournisseur corrige les défauts bloquants signalés pendant la période d'acceptation dans un délai de dix (10) jours ouvrés, ou selon le calendrier convenu. Le Partenaire dispose d'un nouveau délai de cinq (5) jours ouvrés pour accepter ou refuser les Livrables corrigés.

### 7.4 Propriété des Livrables

Sauf mention contraire au Bon de commande, les adaptateurs, émulateurs, tests et documents créés spécifiquement par le Fournisseur pour le Partenaire, et qui ne constituent pas une œuvre dérivée du Cœur, sont mis à disposition du Partenaire sous licence Apache 2.0. Le Partenaire peut les utiliser, les modifier et les distribuer, y compris commercialement, en conservant les mentions de licence.

Les œuvres dérivées du Cœur restent soumises à l'AGPL-3.0 ou à la licence commerciale du Contrat, selon l'usage. Les composants préexistants du Fournisseur, le Cœur, les marques, les méthodes, les savoir-faire génériques et les composants tiers restent la propriété de leurs titulaires respectifs. Le Fournisseur conserve le droit de réutiliser les savoir-faire génériques acquis dans le cadre des Prestations, sans divulguer les informations confidentielles du Partenaire.

### 7.5 Matériel fourni

Le matériel fourni par le Partenaire reste sa propriété. Le Fournisseur le conserve sur son banc de test pendant la durée de l'intégration et de son maintien, dans les conditions du Bon de commande. Il ne le prête pas, ne le vend pas et ne l'utilise pas à d'autres fins que l'intégration, les tests et les benchmarks convenus.

## Article 8 — Support, maintenance et niveaux de service

### 8.1 Support inclus

La Formule retenue détermine le niveau de support :

- **Pilote :** support P3/P4 pendant la durée du Pilote ;
- **Partenaire :** support P2/P3, deux contacts nommés, rapports qualité mensuels ; le support P1 peut être ajouté par l'option prévue au Bon de commande ;
- **OEM :** support P1/P2, deux contacts nommés, revue trimestrielle, branche LTS.

Les priorités, horaires, délais de réponse et exclusions sont définis dans `SLA.md`.

### 8.2 Maintenance et correctifs

Le Fournisseur maintient le Cœur et fournit les correctifs de sécurité selon les délais et la politique de versions de `SLA.md`. Les évolutions fonctionnelles sont fournies dans les versions publiées, sans engagement de calendrier, sauf engagement écrit au Bon de commande.

### 8.3 Versions supportées

Le Fournisseur supporte les versions listées dans `SLA.md` et dans la politique de support du dépôt. Les versions plus anciennes peuvent être supportées sur devis. Le Fournisseur peut mettre fin au support d'une version avec un préavis de six (6) mois, sauf vulnérabilité critique imposant une mise à jour immédiate.

### 8.4 Absence de disponibilité pour le logiciel local

Le Cœur est installé et exploité dans l'environnement du Partenaire. Le Fournisseur ne fournit pas d'infrastructure hébergée et ne garantit pas la disponibilité, la performance ou la sécurité de l'environnement du Partenaire. Le SLA de disponibilité ne s'applique qu'à un service hébergé expressément ajouté par avenant.

### 8.5 Exclusions

Le support ne couvre pas : les environnements non supportés, les versions modifiées par le Partenaire, les composants tiers, les réseaux et appareils du Partenaire, les erreurs d'utilisation, les demandes de développement spécifique non commandées et les cas de force majeure.

## Article 9 — Données personnelles

### 9.1 Rôles

Le Partenaire est responsable de traitement pour les données personnelles traitées dans son installation OpenBridge et dans ses Produits. Le Fournisseur agit en qualité de sous-traitant uniquement pour les données personnelles que le Partenaire lui transmet dans le cadre des Prestations.

### 9.2 DPA

Lorsque le Fournisseur traite des données personnelles pour le compte du Partenaire, le `DPA.md` s'applique et est incorporé au Contrat par référence. Il précise les instructions, les catégories de données, les personnes concernées, les sous-traitants ultérieurs, les transferts hors UE, les mesures de sécurité, la notification des violations et les modalités d'audit.

### 9.3 Absence de données personnelles

Si le Bon de commande constate qu'aucune donnée personnelle n'est traitée par le Fournisseur pour le compte du Partenaire, le `DPA.md` ne s'applique pas. Les Parties signent alors le constat prévu à cet effet dans le Bon de commande.

### 9.4 Notification

Le Fournisseur notifie au Partenaire toute violation de données personnelles dans les quarante-huit (48) heures suivant sa confirmation, conformément au `DPA.md`, et lui fournit l'assistance nécessaire pour ses obligations de notification et d'information.

## Article 10 — Sécurité

### 10.1 Annexe de sécurité

Le `SECURITY.md` décrit les mesures techniques et organisationnelles mises en œuvre par le Fournisseur, les limites connues, les contrôles automatisés et les réponses aux questions fréquentes. Il est incorporé au Contrat par référence.

### 10.2 Obligations du Fournisseur

Le Fournisseur met en œuvre des mesures appropriées au regard des risques, conformément au `SECURITY.md` et au `DPA.md`. Il maintient les contrôles pendant la durée du Contrat et ne les réduit pas de manière significative sans information préalable du Partenaire.

### 10.3 Limites

Le Partenaire reconnaît que :

1. le Fournisseur n'est pas certifié ISO 27001, SOC 2 ou équivalent à la date du Contrat ;
2. aucune revue de sécurité externe complète n'a été réalisée à la date du Contrat ;
3. le Cœur peut interagir avec des appareils, réseaux et services tiers dont la sécurité ne dépend pas du Fournisseur ;
4. l'installation locale reste sous la responsabilité du Partenaire, notamment la gestion des accès, des sauvegardes et des mises à jour.

### 10.4 Incident de sécurité

Chaque Partie notifie sans délai à l'autre tout incident de sécurité susceptible d'affecter le Cœur, les Prestations ou les données personnelles. Les Parties coopèrent de bonne foi pour contenir l'incident, remédier et communiquer.

## Article 11 — Propriété intellectuelle

### 11.1 Propriété du Fournisseur

Le Fournisseur conserve la propriété de l'ensemble des droits de propriété intellectuelle sur le Cœur, ses versions antérieures et futures, sa documentation, ses marques, ses logos, ses méthodes, ses savoir-faire et les composants qu'il a développés avant le Contrat ou indépendamment des Prestations.

Le Contrat ne confère au Partenaire qu'un droit d'utilisation limité aux termes de l'article 3. Aucun droit n'est cédé au Partenaire, à l'exception des droits expressément prévus à l'article 7.4.

### 11.2 Propriété du Partenaire

Le Partenaire conserve la propriété de ses Produits, micrologiciels, SDK, applications, documents, données, marques, logos et de tout code qu'il écrit ou fait écrire indépendamment des Prestations.

Le Partenaire accorde au Fournisseur, pendant la durée du Contrat, un droit non exclusif et gratuit d'utiliser ses documents, API, SDK, données de test et marques aux seules fins de l'exécution des Prestations et de la publication approuvée du rapport de compatibilité.

### 11.3 Retours du Partenaire

Si le Partenaire transmet au Fournisseur des suggestions, idées, rapports de défauts ou propositions d'amélioration concernant le Cœur, le Fournisseur peut les utiliser librement pour améliorer OpenBridge, sans obligation de rémunération, de publication ou de mention, et sans divulguer les informations confidentielles du Partenaire.

Le Partenaire conserve la propriété de ses données, de son code et de ses informations confidentielles. Le Fournisseur ne peut pas publier le code propriétaire du Partenaire sans son accord écrit.

### 11.4 Marques et références

Aucun droit d'utilisation des marques, noms commerciaux, logos ou signes distinctifs du Fournisseur n'est accordé au Partenaire, sauf autorisation écrite. Le Partenaire ne peut pas utiliser « OpenBridge », « LE PC PRO » ou un signe similaire d'une manière susceptible de créer une confusion.

Le Partenaire peut mentionner qu'il est partenaire OpenBridge et utiliser le label « Works with OpenBridge » uniquement dans les conditions du programme partenaire et après validation écrite. Le Fournisseur peut citer le Partenaire comme référence, avec son accord écrit préalable, dans ses supports commerciaux.

### 11.5 Composants tiers

Les composants tiers intégrés au Cœur ou aux Livrables restent soumis à leurs licences respectives. Le Fournisseur fournit au Partenaire la liste des composants tiers et de leurs licences dans la documentation ou le SBOM. Le Partenaire est responsable du respect de ces licences dans ses Produits.

### 11.6 Contributions

Toute contribution du Partenaire au Cœur est soumise au contrat de licence de contribution (CLA) d'OpenBridge et à la licence Apache 2.0 pour les parties générées, dans les conditions publiées dans le dépôt. Le Partenaire ne contribue pas de code propriétaire sans accord écrit préalable.

## Article 12 — Confidentialité

### 12.1 Informations confidentielles

Sont **confidentielles** toutes les informations, sous quelque forme que ce soit, communiquées par une Partie à l'autre et désignées comme confidentielles ou dont la nature ou les circonstances de communication font raisonnablement comprendre qu'elles sont confidentielles, notamment les secrets d'affaires, les plans produits, les API et SDK non publics, les données de test, les rapports de sécurité, les conditions commerciales et les informations relatives aux personnes.

Ne sont pas confidentielles les informations :

1. publiques au moment de leur communication ou devenues publiques sans manquement ;
2. déjà connues de la Partie réceptrice avant la communication, avec preuve écrite ;
3. reçues licitement d'un tiers autorisé ;
4. développées indépendamment, sans utilisation des informations confidentielles ;
5. dont la divulgation est imposée par la loi ou une autorité compétente, sous réserve d'en informer l'autre Partie lorsque cela est permis.

### 12.2 Obligations

La Partie réceptrice :

1. utilise les informations confidentielles uniquement pour l'exécution du Contrat ;
2. ne les divulgue qu'aux membres de son personnel et à ses conseils qui ont besoin d'en connaître et sont soumis à une obligation de confidentialité ;
3. protège les informations avec au moins le même niveau de soin que ses propres informations confidentielles, et au minimum avec un niveau raisonnable ;
4. ne les copie pas au-delà de ce qui est nécessaire ;
5. restitue ou détruit les informations à la fin du Contrat, sous réserve des obligations légales de conservation et des sauvegardes.

### 12.3 Durée

Les obligations de confidentialité s'appliquent pendant la durée du Contrat et pendant trois (3) ans après son expiration ou sa résiliation. Pour les secrets d'affaires, elles s'appliquent aussi longtemps que l'information reste secrète au sens de la loi applicable.

### 12.4 Mesures conservatoires

En cas de manquement ou de menace de manquement, la Partie lésée peut demander toutes mesures conservatoires ou injonctions utiles, sans préjudice de dommages et intérêts. Les obligations de confidentialité ne limitent pas les droits de la Partie lésée à agir en justice.

## Article 13 — Garanties

### 13.1 Garanties du Fournisseur

Le Fournisseur garantit :

1. qu'il dispose du pouvoir et des droits nécessaires pour conclure le Contrat et concéder la licence ;
2. que le Cœur, tel que fourni et utilisé conformément à la documentation, est conforme à sa documentation technique en vigueur à la date de livraison ;
3. qu'il met en œuvre les mesures de sécurité identifiées comme **en place** dans `SECURITY.md` à la date de livraison, et applique le plan de maturation de la section 15 pour les mesures qui y sont décrites comme cibles ;
4. qu'à sa connaissance, le Cœur ne contient pas de code malveillant introduit intentionnellement par le Fournisseur.

### 13.2 Limites des garanties

Le Fournisseur ne garantit pas :

1. que le Cœur fonctionnera sans interruption ou sans erreur ;
2. que le Cœur sera compatible avec tous les environnements, appareils, réseaux, firmwares ou services tiers ;
3. que les résultats produits par l'IA seront exacts, complets ou adaptés à un usage particulier ;
4. que le Cœur ou les Livrables permettront au Partenaire d'atteindre un résultat commercial ou de se conformer à une réglementation spécifique ;
5. la conformité des Produits du Partenaire à une norme, un référentiel ou une certification.

Le Partenaire est responsable de la validation des résultats, des tests d'acceptation et de la conformité de ses Produits.

### 13.3 Garanties du Partenaire

Le Partenaire garantit :

1. qu'il dispose des droits nécessaires sur les Produits, API, SDK, documents, données et marques qu'il fournit ;
2. que ses Produits et son usage du Cœur respectent les lois et règlements applicables ;
3. qu'il a obtenu les autorisations et consentements nécessaires pour les données et les accès qu'il transmet ;
4. qu'il ne fournit pas de code malveillant ni de contenu illicite.

### 13.4 Effet des garanties

Les garanties ci-dessus sont exclusives de toute autre garantie, expresse ou implicite, dans les limites permises par la loi. Les garanties légales impératives, notamment celles relatives aux vices cachés et à la conformité, ne sont pas exclues.

## Article 14 — Garantie d'éviction

### 14.1 Défense

Le Fournisseur défend le Partenaire et l'indemnise contre toute réclamation, action ou procédure engagée par un tiers alléguant que le Cœur, utilisé conformément au Contrat et à sa documentation, porte atteinte à un brevet, un droit d'auteur, un secret d'affaires ou une marque de ce tiers.

### 14.2 Conditions

L'indemnisation est subordonnée à :

1. une notification écrite prompte du Partenaire au Fournisseur, dès connaissance de la réclamation ;
2. la remise au Fournisseur de la conduite de la défense et des négociations, le Partenaire pouvant participer à ses frais ;
3. la coopération raisonnable du Partenaire, notamment la fourniture des documents et informations nécessaires ;
4. l'absence de reconnaissance de responsabilité ou de règlement par le Partenaire sans accord écrit du Fournisseur.

### 14.3 Remèdes

Si une réclamation est établie ou raisonnablement susceptible de l'être, le Fournisseur peut, à son choix et à ses frais :

1. obtenir pour le Partenaire le droit de continuer à utiliser le Cœur ;
2. modifier le Cœur pour qu'il ne porte plus atteinte aux droits du tiers, tout en conservant substantiellement ses fonctionnalités ;
3. remplacer le Cœur par une solution équivalente ;
4. rembourser au Partenaire les Prix payés pour la période non utilisée et résilier le Contrat pour la partie concernée.

### 14.4 Exclusions

La garantie d'éviction ne s'applique pas si la réclamation résulte :

1. de modifications du Cœur non réalisées ou non autorisées par écrit par le Fournisseur ;
2. d'une combinaison du Cœur avec des Produits, composants ou services du Partenaire ou d'un tiers ;
3. d'un usage non conforme au Contrat ou à la documentation ;
4. d'une version du Cœur qui n'est plus supportée ;
5. d'un composant tiers, d'une licence open source ou d'un contenu fourni par le Partenaire ;
6. d'un usage du Cœur sous AGPL-3.0 en dehors du périmètre du Contrat.

### 14.5 Garantie du Partenaire

Le Partenaire défend le Fournisseur et l'indemnise contre toute réclamation d'un tiers relative à ses Produits, ses contenus, ses données, ses marques ou à l'usage qu'il fait du Cœur, dans les mêmes conditions de notification, de conduite de la défense et de coopération.

## Article 15 — Responsabilité

### 15.1 Plafond général

La responsabilité totale de chaque Partie au titre du Contrat, tous chefs de préjudice confondus, est limitée au montant total des Prix effectivement payés par le Partenaire au titre du Contrat au cours des douze (12) mois précédant l'événement générateur de responsabilité.

Pour un Pilote, le plafond est limité au montant total des Prix payés au titre du Pilote.

### 15.2 Sous-plafond

Pour les manquements à la confidentialité, à la protection des données personnelles et à la garantie d'éviction, le plafond est porté à deux cents pour cent (200 %) des Prix payés au cours des douze (12) mois précédant l'événement, dans la limite de cent mille (100 000) euros.

Le sous-plafond de l'article 15.2 se substitue au plafond général de l'article 15.1 pour les manquements qu'il vise, sans s'y ajouter.

### 15.3 Exclusions

Aucune Partie n'est responsable des dommages indirects, notamment la perte de chiffre d'affaires, de bénéfices, de clientèle, d'image, d'opportunités commerciales ou l'interruption d'activité, même si ces dommages étaient prévisibles.

### 15.4 Exceptions

Les limitations ci-dessus ne s'appliquent pas :

1. en cas de dol ou de faute lourde ;
2. en cas d'atteinte à la vie, à l'intégrité physique ou à la santé ;
3. en cas de manquement à une obligation légale impérative ;
4. aux amendes, sanctions ou pénalités administratives, qui ne peuvent être plafonnées par contrat ; chaque Partie supporte celles qui résultent de son propre manquement ;
5. aux sommes dues au titre des Prix et des remboursements.

### 15.5 Atténuation

La Partie lésée doit prendre des mesures raisonnables pour atténuer son préjudice et documenter les pertes. Elle ne peut pas aggraver le dommage par son fait.

## Article 16 — Assurance

Le Fournisseur maintient, ou souscrit avant la signature du Bon de commande, une assurance responsabilité civile professionnelle auprès d'un assureur notoirement solvable, couvrant les dommages corporels, matériels et immatériels causés dans le cadre de ses activités. Une attestation en cours de validité, précisant le montant des garanties, est annexée au Bon de commande avant signature. Le Partenaire peut en demander une copie à tout moment.

Le Partenaire maintient une assurance responsabilité civile professionnelle et, le cas échéant, une assurance cyber couvrant ses activités et ses Produits. Il communique son attestation sur demande raisonnable.

Les assurances ne se substituent pas aux obligations du Contrat. Une insuffisance de couverture n'exonère pas la Partie responsable de ses obligations.

## Article 17 — Durée, renouvellement et résiliation

### 17.1 Durée

Le Contrat est conclu pour une durée initiale de douze (12) mois à compter de sa date d'entrée en vigueur, sauf durée différente au Bon de commande.

### 17.2 Renouvellement

À l'expiration de la période initiale, le Contrat se renouvelle par tacite reconduction pour des périodes successives de douze (12) mois, sauf dénonciation par l'une des Parties par notification écrite soixante (60) jours avant l'échéance.

### 17.3 Résiliation pour manquement

En cas de manquement grave ou répété d'une Partie à ses obligations, l'autre Partie peut résilier le Contrat après une mise en demeure écrite précisant le manquement et restée sans effet pendant trente (30) jours. La résiliation prend effet à l'expiration de ce délai si le manquement n'a pas été corrigé.

### 17.4 Résiliation immédiate

Une Partie peut résilier le Contrat immédiatement, par notification écrite, en cas de :

1. procédure collective, liquidation, redressement judiciaire, cessation d'activité ou insolvabilité de l'autre Partie ;
2. usage non autorisé du Cœur, distribution hors périmètre ou atteinte grave à la sécurité ;
3. manquement grave à la confidentialité ou à la protection des données personnelles ;
4. sanction internationale ou mesure gouvernementale empêchant l'exécution du Contrat.

### 17.5 Résiliation pour convenance

Pendant la période initiale, le Partenaire peut résilier le Contrat pour convenance moyennant un préavis écrit de quatre-vingt-dix (90) jours. Les Prix correspondant à la période de préavis restent dus, ainsi que les Prestations réalisées. Le Fournisseur peut refuser le renouvellement à l'échéance dans les conditions de l'article 17.2, sans indemnité.

### 17.6 Effets de la résiliation ou de l'expiration

À la date de résiliation ou d'expiration :

1. le Partenaire cesse d'utiliser le Cœur et les Livrables, sauf pour les Unités déjà livrées dans le cadre d'un OEM, qui conservent leur licence ;
2. le Partenaire restitue ou détruit les informations confidentielles du Fournisseur, sous réserve des obligations légales et des sauvegardes ;
3. le Fournisseur restitue ou détruit les données et matériels du Partenaire, selon le `DPA.md` et le Bon de commande ;
4. les sommes dues deviennent exigibles ;
5. en cas de résiliation pour manquement du Fournisseur, celui-ci rembourse au prorata les Prix payés d'avance pour la période non exécutée.

### 17.7 Dérogation Pilote

Par dérogation aux articles 17.1, 17.2 et 17.5, lorsque le Bon de commande retient la formule Pilote :

1. le Contrat prend fin automatiquement à l'issue des quatre (4) semaines à compter du kickoff, sous réserve de la période d'acceptation prévue au Bon de commande ;
2. il ne se renouvelle pas par tacite reconduction et aucun préavis de non-renouvellement n'est dû ;
3. le Partenaire peut y mettre fin à tout moment par notification écrite avec un préavis de sept (7) jours ; les Prestations réalisées et les sommes dues au titre de la période écoulée restent dues ;
4. les effets de l'article 17.6 s'appliquent à l'expiration ;
5. les autres articles, notamment 17.3, 17.4 et 17.8, restent applicables.

### 17.8 Survie

Les articles relatifs à la propriété intellectuelle, à la confidentialité, à la garantie d'éviction, à la responsabilité, au paiement, à l'audit, à la protection des données et au droit applicable survivent à la résiliation ou à l'expiration.

## Article 18 — Force majeure

Aucune Partie n'est responsable d'un manquement résultant d'un événement de force majeure au sens de l'article 1218 du Code civil, à condition d'en notifier l'autre Partie dans les cinq (5) jours ouvrés et de prendre des mesures raisonnables pour limiter les effets.

Si l'événement de force majeure dure plus de trente (30) jours, chaque Partie peut résilier le Contrat par notification écrite, sans indemnité, les sommes dues au titre des Prestations déjà réalisées restant exigibles.

Ne constituent pas des cas de force majeure : le manque de moyens financiers, une grève interne, une défaillance d'un sous-traitant non imprévisible ou une erreur d'organisation.

## Article 19 — Audit

### 19.1 Audit d'usage et de royalty

Le Fournisseur peut faire auditer, au plus une fois par période de douze (12) mois, les registres du Partenaire nécessaires à la vérification du respect du périmètre de licence et, pour la Formule OEM, du nombre d'Unités et des royalties dues.

L'audit est réalisé par un auditeur indépendant, lié par une obligation de confidentialité, pendant les heures ouvrables, après un préavis écrit de trente (30) jours. Il porte uniquement sur les registres concernés et ne donne pas accès aux données personnelles, au code propriétaire ou aux secrets d'affaires du Partenaire.

Les frais d'audit sont supportés par le Fournisseur, sauf si l'audit révèle un sous-paiement supérieur à cinq pour cent (5 %) ou un usage non autorisé, auquel cas le Partenaire supporte les frais raisonnables d'audit et régularise les sommes dues avec intérêts.

### 19.2 Audit de sécurité et de données

Les audits relatifs aux données personnelles et à la sécurité sont régis par le `DPA.md` et le `SECURITY.md`. Ils sont réalisés à distance, sur documentation et entretiens, sauf nécessité d'un accès sur site justifiée.

## Article 20 — Sous-traitance

Le Fournisseur peut confier tout ou partie des Prestations à des sous-traitants, à condition d'en informer préalablement le Partenaire et de rester responsable de leur exécution. Les sous-traitants sont liés par des obligations de confidentialité et de sécurité au moins équivalentes à celles du Contrat.

Pour les données personnelles, les sous-traitants ultérieurs sont régis par le `DPA.md`, qui prévoit leur liste, les modalités d'information et le droit d'opposition du Partenaire.

## Article 21 — Cession

Le Partenaire ne peut céder ou transférer le Contrat, en tout ou partie, sans l'accord écrit préalable du Fournisseur, à l'exception d'une cession à un Affilié ou dans le cadre d'une opération de fusion, d'acquisition ou de cession d'actifs, à condition que le cessionnaire reprenne l'ensemble des obligations et que le Fournisseur en soit informé par écrit.

Le Fournisseur peut céder le Contrat dans le cadre d'une restructuration, d'une fusion ou d'une cession de son activité OpenBridge, à condition que le cessionnaire reprenne les obligations et que le Partenaire en soit informé par écrit. Cette cession ne peut pas réduire les droits acquis par le Partenaire pour les Unités déjà livrées.

## Article 22 — Notifications

Toute notification au titre du Contrat est valable si elle est adressée par courrier électronique avec accusé de réception, ou par lettre recommandée avec accusé de réception, aux coordonnées suivantes :

**Pour le Fournisseur :**
CoopConnexion — LE PC PRO / OpenBridge
18 rue Victor Picard, 62300 Lens, France
Courriel : info@lepcpro.fr

**Pour le Partenaire :**
[Raison sociale]
[Adresse]
À l'attention de : [nom, fonction]
Courriel : [adresse]

Les notifications relatives à une mise en demeure, une résiliation, un litige ou une violation de données doivent être adressées par lettre recommandée avec accusé de réception, en plus du courriel. Les coordonnées peuvent être modifiées par notification écrite.

## Article 23 — Droit applicable et juridiction

Le Contrat est régi par le droit français, à l'exclusion de la Convention des Nations unies sur les contrats de vente internationale de marchandises (CVIM).

Les Parties recherchent d'abord une solution amiable pendant trente (30) jours à compter de la notification du différend. À défaut d'accord, le différend est soumis à la compétence exclusive du tribunal de commerce d'Arras, sous réserve des règles d'ordre public applicables et des compétences impératives en matière de protection des données personnelles.

La langue du Contrat est le français. Toute traduction est fournie à titre d'information ; en cas d'écart, la version française fait foi.

## Article 24 — Dispositions générales

### 24.1 Intégralité

Le Contrat, ses annexes et les Bon de commande signés constituent l'intégralité de l'accord des Parties et remplacent tous accords, propositions ou communications antérieurs relatifs à son objet.

### 24.2 Avenants

Toute modification du Contrat doit être faite par écrit et signée par les représentants habilités des deux Parties. Un courriel peut valoir acceptation d'un avenant si les deux Parties y consentent expressément.

### 24.3 Divisibilité

Si une clause du Contrat est déclarée nulle ou inapplicable, les autres clauses restent en vigueur. Les Parties remplacent la clause nulle par une clause valable ayant un effet économique équivalent.

### 24.4 Renonciation

Le fait pour une Partie de ne pas exercer un droit ou de tolérer un manquement ne constitue pas une renonciation à ce droit ou à ce manquement.

### 24.5 Indépendance

Les Parties sont des contractants indépendants. Le Contrat ne crée ni société, ni mandat, ni relation de travail, ni exclusivité entre elles.

### 24.6 Publicité

Aucune Partie ne peut publier un communiqué, une étude de cas ou une référence commerciale relative à l'autre Partie sans son accord écrit préalable. Le Fournisseur peut mentionner le Partenaire dans sa liste de partenaires avec son accord.

### 24.7 Lutte contre la corruption et sanctions

Chaque Partie respecte les lois applicables en matière de lutte contre la corruption, de trafic d'influence et de sanctions internationales. Elle déclare ne pas faire l'objet d'une sanction empêchant l'exécution du Contrat. En cas de violation, l'autre Partie peut résilier immédiatement.

### 24.8 Exemplaires et signature électronique

Le Contrat peut être signé en plusieurs exemplaires, y compris par signature électronique conforme au règlement (UE) n° 910/2014, chacun valant original.

### 24.9 Survie des obligations

Les obligations qui, par leur nature ou leur libellé, doivent survivre à la fin du Contrat survivent à son expiration ou à sa résiliation, notamment la confidentialité, la propriété intellectuelle, la responsabilité, le paiement et le droit applicable.

## Article 25 — Annexes

Les annexes suivantes font partie intégrante du Contrat :

1. **Annexe 1 — Bon de commande** : `ORDER_FORM.md`, complété et signé ;
2. **Annexe 2 — Accord de sous-traitance des données personnelles** : `DPA.md`, lorsqu'il s'applique ;
3. **Annexe 3 — Niveaux de service** : `SLA.md` ;
4. **Annexe 4 — Sécurité** : `SECURITY.md` ;
5. **Annexe 5 — Continuité et sortie** : `CONTINUITY.md` ;
6. **Annexe 6 — Grille tarifaire** : `PRICING.md` ;
7. **Annexe 7 — Accord de confidentialité** : le cas échéant, l'accord de confidentialité signé séparément par les Parties ;
8. **Annexe 8 — Projet OEM** : obligatoire pour la formule OEM, complétée et signée selon le modèle ci-dessous.

### Annexe 8 — Projet OEM

Cette annexe est obligatoire pour toute formule **OEM**. Elle précise :

| Élément | Contenu |
|---|---|
| Ligne de produits | Marques, modèles, versions de firmware et SKU concernés |
| Volume annuel | Unités prévues, seuil de 25 000 unités et modalités de déclaration |
| Territoires | Pays ou zones de distribution |
| Suppléant technique | Nom, société, fonction, accord de confidentialité, date de formation et accès accordés |
| Escrow | Opérateur, contenu déposé, conditions de libération et frais, si l'option est souscrite |
| Contacts d'escalade | Contact P1, contact sécurité, contact commercial et suppléants |
| Conditions de sécurité | MFA documentée et revue des accès formalisées (conditions) ; scan de secrets et revue externe (objectifs de maturation, avec dates) |
| Assurance | Attestation RC professionnelle annexée, montant et validité |
| LTS | Branche retenue, date de publication et fin de maintenance |
| Continuité | Plan de sauvegarde hors site, runbooks de crise, premier exercice de table, premier test de restauration documenté et contacts de secours |
| Tests d'acceptation | Environnements, jeux de test, critères et date de recette |

**Condition de souscription.** La formule OEM ne produit ses effets qu'après signature de la présente annexe et réception des pièces qui y sont listées. Si une condition n'est pas remplie, les Parties peuvent convenir d'un Pilote ou d'une formule Partenaire en attendant.

## Signatures

Fait à **[lieu]**, le **[date]**, en deux exemplaires originaux.

**Pour le Fournisseur — CoopConnexion**

Nom : Luc MARONI
Fonction : Président
Signature : ______________________________

**Pour le Partenaire — [Raison sociale]**

Nom : [nom, prénom]
Fonction : [fonction]
Signature : ______________________________

