# Grille tarifaire et conditions commerciales

**Version 1.0 — 8 décembre 2026**

> Modèle à faire relire par un juriste avant signature.

**Langue :** la version française fait foi. Une version anglaise peut être établie et signée séparément ; en cas d'écart, la version française prévaut.

Cette grille permet de choisir une formule, d'ajouter des options et de calculer directement le montant d'un bon de commande. Les prix sont exprimés en **euros hors taxes (EUR HT)**. La TVA française de **20 %** s'ajoute au taux en vigueur à la date de facturation.

## 1. Principes

- **Prix publics.** Les prix ci-dessous sont les prix de référence pour une commande signée dans les 90 jours suivant le 8 décembre 2026.
- **Prix fermes pendant la durée initiale.** Le prix de la formule et des options commandées est ferme pendant la durée initiale du bon de commande.
- **Pas de frais cachés.** Les seuls frais en sus sont ceux expressément listés à l'article 4 et les déplacements pré-approuvés.
- **Une formule = un périmètre.** Le nombre de produits, de SKU, de lignes de produits et d'unités est plafonné par formule. Tout dépassement fait l'objet d'un avenant ou d'une option.
- **La formule Partenaire ne donne pas le droit de distribuer** le cœur OpenBridge dans un produit. Ce droit est réservé à la formule OEM ou à un avenant écrit.

## 2. Les trois formules

| | **Pilote** | **Partenaire** | **OEM** |
|---|---|---|---|
| **Prix** | **7 500 € HT** | **14 900 € HT / an** | **39 900 € HT / an** |
| **Durée** | 4 semaines | 12 mois renouvelables | 12 mois renouvelables |
| **Périmètre produit** | 1 produit ou 1 famille de produits | 1 famille de produits, jusqu'à 3 produits ou SKU | 1 ligne de produits |
| **Usage** | Évaluation et intégration | Usage commercial interne, QA, CI, démonstrations | Distribution mondiale dans les produits du partenaire |
| **Volume** | — | Jusqu'à 3 produits ou SKU | Jusqu'à 25 000 unités / an, puis royalty |
| **Support** | Support d'intégration, jours ouvrés (P3 / P4) | P2 / P3 | P1 / P2 |
| **Engagement minimum** | Aucun au-delà du pilote | 12 mois | 12 mois |

Les priorités et délais de support sont définis dans le [SLA](SLA.md). En cas d'écart entre la présente grille et le SLA, le SLA prévaut.

### 2.1 Pilote — 7 500 € HT

Le **Pilote** est destiné à un fabricant qui veut vérifier la faisabilité et la qualité de l'intégration avant de s'engager sur un an. C'est une prestation payante, pas un essai gratuit, et elle n'autorise pas la distribution du cœur dans un produit.

Il comprend :

- un atelier de cadrage de 2 heures et un plan d'intégration écrit ;
- l'écriture de l'**adaptateur** pour un produit ou une famille de produits ;
- un **émulateur** du produit, utilisable par les équipes du partenaire ;
- une **suite de tests** dédiée, exécutée sur le matériel fourni par le partenaire ;
- un **rapport de compatibilité** avec les résultats, les limites et les preuves ;
- une démonstration de 45 minutes en fin de pilote ;
- le support d'intégration pendant les 4 semaines, les jours ouvrés, selon les priorités P3 / P4.

Le pilote démarre à la **date de kickoff**, après réception du premier paiement et du matériel. La durée de 4 semaines est calendaire ; les retards imputables au partenaire (matériel, accès, validation) prolongent la date de fin d'autant. Pour le Pilote, un prêt de matériel limité à la durée du pilote et à la période d'acceptation peut être convenu ; le don ou le prêt permanent est réservé aux formules Partenaire et OEM. Le Pilote prend fin automatiquement à l'issue des 4 semaines, ou à la fin de la période d'acceptation si elle est prévue au bon de commande, et ne se renouvelle pas par tacite reconduction ; le partenaire peut y mettre fin à tout moment avec un préavis écrit de 7 jours, les prestations réalisées et les sommes dues au titre de la période écoulée restant dues. La sortie du Pilote est décrite à la section 9.0 du plan de continuité.

**Crédit du Pilote.** Le prix du Pilote est **intégralement crédité** sur la première facture Partenaire ou OEM signée dans les **60 jours** suivant l'acceptation du pilote. Le crédit n'est pas remboursable en espèces et ne s'applique pas aux options.

### 2.2 Partenaire — 14 900 € HT / an

La formule **Partenaire** est destinée à un fabricant qui intègre OpenBridge dans ses propres opérations, sans distribuer le cœur dans un produit.

Elle comprend :

- la **licence commerciale** du cœur OpenBridge pour un usage interne commercial, le développement, la QA, la CI et les démonstrations ;
- le droit de **modifier le cœur** pour les tests et les correctifs d'interopérabilité, les modifications étant soumises à OpenBridge ;
- l'**intégration maintenue** d'une famille de produits, jusqu'à 3 produits ou SKU ;
- l'**émulateur** des produits concernés ;
- la **suite de tests et de benchmarks** exécutée à chaque version ;
- le **rapport de compatibilité public** avec preuves, sous réserve de l'accord écrit du partenaire sur les éléments publiés ;
- **1 pack de skills** mettant en valeur les produits concernés ;
- des **rapports qualité mensuels**, établis à partir des installations ayant accepté le partage ;
- le **support P2 / P3** dans les délais du [SLA](SLA.md) ;
- **deux contacts nommés** côté partenaire et un **canal de suivi dédié** ;
- une revue de service annuelle.

**Ce que la formule Partenaire ne comprend pas :** le droit de livrer le cœur OpenBridge dans un produit vendu à des tiers, la distribution, la sous-licence, la branche LTS et le support P1. Ces droits relèvent de la formule OEM ou d'un avenant écrit. Le support P1 peut être ajouté à la formule Partenaire par l'option **Support P1 à 2 500 € HT/an**, qui ouvre le canal d'urgence et les délais P1.

### 2.3 OEM — 39 900 € HT / an

La formule **OEM** est destinée à un fabricant qui livre OpenBridge, ou une version intégrée convenue, dans ses produits ou applications.

Elle comprend :

- la **licence de distribution mondiale** du cœur OpenBridge, inchangé ou avec les modifications convenues, dans une ligne de produits, jusqu'à **25 000 unités par an** ;
- l'**intégration maintenue** de la ligne de produits ;
- l'**émulateur** et la **suite de tests** de la ligne de produits ;
- une **branche LTS** maintenue **18 mois** à compter de sa publication, correctifs de sécurité inclus ;
- le **support P1 / P2** dans les délais du [SLA](SLA.md) ;
- les **correctifs de sécurité** selon les délais de l'annexe de sécurité ;
- une **revue trimestrielle** de service et de sécurité ;
- **deux contacts nommés** côté partenaire ;
- **1 campagne de co-marketing par an**, au périmètre convenu ;
- le **rapport de compatibilité public** avec preuves, sous réserve de l'accord écrit du partenaire.

**Royalty.** Au-delà de 25 000 unités par an, une royalty de **0,40 € HT par unité** s'applique (article 5).

**Limite de distribution.** La distribution est limitée aux Produits nommés au bon de commande. La revente du cœur comme produit autonome, la sous-licence et la distribution hors du périmètre OEM sont interdites.

**Conditions de souscription OEM.** La formule OEM suppose la signature de l'**annexe 8 — Projet OEM** du [contrat](CONTRACT.md), un **suppléant technique** désigné et formé, une **attestation RC professionnelle**, une **MFA documentée** sur les comptes critiques, une **revue des accès** formalisée, un **opérateur d'escrow** si l'option est souscrite, une **branche LTS** identifiée, un **plan de sauvegarde hors site**, des **runbooks de crise**, un **premier exercice de table**, un **premier test de restauration documenté** et des **contacts de secours**. Le **scan de secrets** et la **revue externe** sont des objectifs de maturation planifiés, pas des conditions de signature. Si une condition manque, un Pilote ou une formule Partenaire peut être signé en attendant.

## 3. Comparaison rapide

| Besoin | Pilote | Partenaire | OEM |
|---|:---:|:---:|:---:|
| Vérifier la faisabilité sur un produit | ✅ | — | — |
| Utiliser OpenBridge en interne, en commercial | — | ✅ | ✅ |
| Démontrer à des clients ou distributeurs | — | ✅ | ✅ |
| Livrer OpenBridge dans un produit vendu | — | — | ✅ |
| Branche LTS 18 mois | — | — | ✅ |
| Support P1 | — | Option | ✅ |
| Royalty au-delà de 25 000 unités | — | — | ✅ |
| Co-marketing annuel | — | — | ✅ |

## 4. Options et services

Les options sont commandées en même temps que la formule ou par avenant. Elles sont facturées d'avance, sauf mention contraire.

| Option | Prix | Ce que cela ajoute | Conditions |
|---|---:|---|---|
| **Famille de produits supplémentaire** | **7 500 € HT / an** | Une famille de produits supplémentaire, jusqu'à 3 produits ou SKU | Même périmètre que la famille initiale |
| **Branche LTS supplémentaire** | **5 000 € HT / an** | Une branche LTS supplémentaire, maintenue 18 mois | Réservée à la formule OEM |
| **Support P1 pour Partenaire** | **2 500 € HT / an** | Canal d'urgence P1 et délais P1 | Avenant écrit ; non inclus dans la formule Partenaire standard |
| **Modèle vocal partenaire** | **Sur devis** | Modèle de commandes entraîné sur les noms, commandes et langues du produit ; évaluation sur un jeu de test tenu à l'écart | Périmètre, données et propriété définis avant le devis |
| **Pack de skills supplémentaire** | **Sur devis** | Un pack de skills mettant en valeur le produit, relu et épinglé par checksum | Au-delà du pack inclus dans la formule Partenaire |
| **Revue trimestrielle Partenaire** | **Sur devis** | Quatre revues de service, de sécurité et de qualité par an | Non incluse dans la formule Partenaire standard |
| **Jour d'intégration supplémentaire** | **1 200 € HT / jour** | Un jour d'ingénierie au-delà du forfait | Sur bon de commande ou avenant |
| **Audit d'API / SDK** | **5 500 € HT** | 5 jours ouvrés, rapport écrit, cas de test reproductibles | Périmètre et accès définis avant l'audit |
| **Benchmark appareil** | **4 500 € HT / appareil** | Mesure selon la méthode publique, résultats publiés tels que mesurés | Matériel fourni par le partenaire |
| **Co-marketing** | **3 500 € HT / campagne** | Vidéo, étude de cas ou démonstration commune | Au-delà de la campagne OEM incluse |
| **Intervention sur site** | **1 500 € HT / jour** | Présence sur site du partenaire | Déplacements et hébergement en sus, sur devis |
| **Escrow du code d'intégration spécifique** | **Sur devis** | Dépôt du code d'intégration spécifique chez un opérateur d'escrow | Disponible après désignation de l'opérateur et signature de la convention ; frais de l'opérateur en sus ; le cœur AGPL reste public |

**Frais exclus.** Les prix ne comprennent pas :

- les déplacements, l'hébergement et les repas, facturés au coût réel après accord écrit ;
- le matériel, les appareils, les cartes, les licences tierces et les certificats ;
- les certifications externes, les audits de conformité et les tests de pénétration demandés par le partenaire ;
- les frais de l'opérateur d'escrow ;
- les taxes, impôts et retenues à la source ;
- les prestations non listées, qui font l'objet d'un devis séparé.

## 5. Royalty OEM

La royalty ne s'applique qu'à la formule OEM, au-delà de **25 000 unités par an**.

| Élément | Règle |
|---|---|
| Assiette | Unités expédiées par le partenaire ou par ses contractants, portant OpenBridge ou une version intégrée convenue |
| Seuil | 25 000 unités par période de 12 mois |
| Taux | **0,40 € HT par unité** au-delà du seuil |
| Déclaration | Trimestrielle, dans les 30 jours suivant la fin du trimestre |
| Justificatif | État des unités expédiées, par produit et par trimestre |
| Audit | Une fois par an, sur préavis de 30 jours, limité aux registres de production et de vente du partenaire |
| Paiement | À 30 jours date de facture de la royalty |
| Correction | En cas d'écart de bonne foi, régularisation sur la déclaration suivante ; en cas d'écart significatif, intérêts de retard |

Les unités offertes, les prototypes, les échantillons de test et les unités remplacées sous garantie ne sont pas comptés, à condition qu'ils soient identifiés dans la déclaration.

## 6. Remises

| Remise | Montant | Conditions |
|---|---:|---|
| Paiement de deux années d'avance | **−5 %** sur la formule | Deuxième année payée à la commande ; remise appliquée à la formule, pas aux options |
| Startup de moins de 3 ans | **−20 %** sur la formule Partenaire | Justificatif de création ; une seule famille de produits ; pas cumulable avec la remise biennale |
| Association | **−20 %** sur la formule Partenaire | Justificatif d'intérêt général ou d'objet non lucratif ; une seule famille de produits ; pas cumulable |

Les remises ne s'appliquent ni aux options, ni à la TVA, ni aux frais. Elles ne sont pas rétroactives. Une remise accordée pour une année n'est pas acquise pour les renouvellements suivants.

## 7. Paiement, facturation et TVA

### 7.1 Échéancier

| Formule | Premier paiement | Solde |
|---|---|---|
| **Pilote** | 50 % à la commande | 50 % à l'acceptation |
| **Partenaire** | 100 % facturé à la commande, payable à 30 jours date de facture | — |
| **OEM** | 100 % facturé à la commande, payable à 30 jours date de facture | — |
| **OEM avec échéancier** | 25 % à la commande | 3 versements trimestriels égaux, sur demande et accord écrit |

Les services commencent après réception du premier paiement, sauf accord écrit. Les factures sont émises par **CoopConnexion**. Les coordonnées bancaires sont confirmées par un canal séparé avant paiement.

### 7.2 TVA

- **France :** TVA française de **20 %**.
- **Union européenne, partenaire assujetti :** autoliquidation si le partenaire fournit un numéro de TVA intracommunautaire valide et une attestation de son statut.
- **Hors Union européenne :** exonération de TVA pour les prestations B2B, sous réserve des justificatifs exigés par la réglementation.
- **Retenue à la source :** si une retenue est due dans le pays du partenaire, elle est supportée en sus du prix HT et le partenaire fournit le justificatif de versement.

Le partenaire communique les informations nécessaires à la facturation (raison sociale, adresse, numéro de TVA, numéro de bon de commande, contact de facturation). Une facture erronée pour cause d'information incomplète peut être refaite ; les frais bancaires restent à la charge du partenaire.

### 7.3 Retard de paiement

En cas de retard :

- des intérêts courent au taux de refinancement de la **Banque centrale européenne majoré de 10 points** ;
- une indemnité forfaitaire de recouvrement de **40 €** est due ;
- après **15 jours** de mise en demeure restée sans effet, CoopConnexion peut suspendre les services et l'accès à la licence, sans préjudice de la résiliation ;
- les frais bancaires, de change et de recouvrement raisonnables restent à la charge du partenaire.

Aucune compensation ne peut être opérée sans accord écrit, sauf créance certaine, liquide et exigible reconnue par les deux parties.

## 8. Révision des prix

- Les prix sont **fermés pendant la durée initiale** du bon de commande.
- À chaque renouvellement annuel, CoopConnexion peut réviser les prix avec un **préavis écrit de 60 jours**.
- La variation est plafonnée à **+5 % par renouvellement**, sauf modification du périmètre, des volumes ou des obligations légales convenues par écrit entre les parties.
- Si le partenaire refuse la révision, il peut résilier à l'échéance sans pénalité, par notification écrite avant la date de renouvellement.
- Les options commandées en cours d'année sont facturées au prix de la grille en vigueur à leur date de commande.
- Un paiement de deux années d'avance verrouille le prix de la formule pour les deux années concernées.
- Une hausse ne s'applique pas rétroactivement aux prestations déjà réalisées.

## 9. Exemples chiffrés

Les exemples ci-dessous sont **fictifs** et servent uniquement à vérifier le calcul. Ils ne désignent aucun partenaire réel.

### 9.1 Partenaire avec une famille supplémentaire

Un fabricant commande la formule Partenaire et une famille de produits supplémentaire pour la première année.

| Ligne | Quantité | Prix unitaire HT | Total HT |
|---|---:|---:|---:|
| Formule Partenaire, 12 mois | 1 | 14 900,00 € | 14 900,00 € |
| Famille de produits supplémentaire, 12 mois | 1 | 7 500,00 € | 7 500,00 € |
| **Total HT** | | | **22 400,00 €** |
| TVA 20 % | | | 4 480,00 € |
| **Total TTC** | | | **26 880,00 €** |

Paiement : 22 400,00 € HT à la commande, à 30 jours date de facture.

### 9.2 OEM avec 35 000 unités

Un fabricant commande la formule OEM pour une ligne de produits et prévoit 35 000 unités sur l'année.

| Ligne | Quantité | Prix unitaire HT | Total HT |
|---|---:|---:|---:|
| Formule OEM, 12 mois, jusqu'à 25 000 unités | 1 | 39 900,00 € | 39 900,00 € |
| Royalty au-delà de 25 000 unités | 10 000 | 0,40 € | 4 000,00 € |
| **Total HT** | | | **43 900,00 €** |
| TVA 20 % | | | 8 780,00 € |
| **Total TTC** | | | **52 680,00 €** |

La royalty est déclarée et facturée trimestriellement, sur les unités réellement expédiées. L'exemple ci-dessus suppose que les 35 000 unités sont expédiées sur la période de 12 mois.

### 9.3 Pilote puis Partenaire

Un fabricant paie le Pilote 7 500 € HT, puis signe la formule Partenaire dans les 60 jours suivant l'acceptation.

| Ligne | Total HT |
|---|---:|
| Formule Partenaire, 12 mois | 14 900,00 € |
| Crédit du Pilote | −7 500,00 € |
| **Total HT après crédit** | **7 400,00 €** |
| TVA 20 % | 1 480,00 € |
| **Total TTC** | **8 880,00 €** |

Le crédit s'applique sur la première facture Partenaire ou OEM, pas sur les options. Le Pilote reste dû selon son propre échéancier (50 % à la commande, 50 % à l'acceptation).

## 10. Comment commander

1. **Cadrer le besoin** : produit, famille, volume, usage interne ou distribution, données personnelles éventuelles.
2. **Choisir la formule** et les options dans la présente grille.
3. **Demander un devis** à info@lepcpro.fr, ou remplir directement le [bon de commande](ORDER_FORM.md).
4. **Signer** le bon de commande et les documents contractuels : [contrat](CONTRACT.md), [DPA](DPA.md) si des données personnelles sont traitées, [SLA](SLA.md), [annexe sécurité](SECURITY.md) et [plan de continuité](CONTINUITY.md).
5. **Payer** selon l'échéancier. Les services démarrent après réception du premier paiement.
6. **Kickoff** : nomination des contacts, accès, matériel, plan d'intégration et calendrier.

Le bon de commande n'est valable qu'après acceptation et signature par CoopConnexion. Un devis non signé ne vaut pas commande.

## 11. Contrôle de cohérence

- [ ] Les prix Pilote, Partenaire, OEM et la royalty correspondent à la fiche de référence interne du dossier.
- [ ] La TVA de 20 % est appliquée aux exemples et distinguée du HT.
- [ ] La formule Partenaire exclut explicitement la distribution du cœur.
- [ ] Les options, remises et frais exclus sont identiques à ceux du [bon de commande](ORDER_FORM.md).
- [ ] Le crédit du Pilote est limité à 60 jours et ne s'applique pas aux options.
- [ ] Les liens vers le contrat, le DPA, le SLA, la sécurité et la continuité sont valides.
