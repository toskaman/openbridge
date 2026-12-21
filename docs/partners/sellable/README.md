# Dossier partenaire OpenBridge

**Version 1.0 — 8 décembre 2026**

> **Modèle commercial à faire relire par un juriste et, pour le DPA, par un DPO, avant signature.** Ce dossier n'est pas un avis juridique. Les prix et les engagements sont ceux de la version 1.0 ; ils deviennent contractuels après signature du bon de commande et de ses annexes.

Ce dossier permet à un fabricant, à un éditeur ou à une équipe d'achats de comprendre ce qu'il achète, de vérifier l'entité qui contracte, de choisir une formule et de préparer la signature sans échange informel préalable. Il est volontairement explicite sur les limites : OpenBridge est un logiciel local-first, l'activité est portée par une structure coopérative, et les engagements de sécurité sont décrits avec leurs preuves et leurs angles morts.

| Version | Date | Propriétaire | Prochaine revue |
|---|---|---|---|
| 1.0 | 8 décembre 2026 | Direction commerciale OpenBridge / CoopConnexion | Avant le premier envoi, puis revue trimestrielle |

## 1. L'offre en une page

OpenBridge relie les appareils compatibles d'un foyer ou d'une entreprise et permet à une IA locale de composer de nouveaux contrôles entre eux. Chaque action passe par un plan, une approbation du propriétaire, une exécution puis une relecture de l'appareil. Le cœur est open source sous **AGPL-3.0** ; le kit d'intégration est sous **Apache-2.0** ; une **licence commerciale** est disponible pour les usages qui ne peuvent pas respecter l'AGPL.

Un partenaire achète trois choses, selon la formule :

1. **un droit d'usage commercial** du cœur OpenBridge, en lieu et place de l'AGPL, dans le périmètre souscrit ;
2. **une intégration maintenue** de ses produits : adaptateur, émulateur, tests, benchmarks, rapport de compatibilité ;
3. **un niveau de support et de continuité** adapté à son usage, avec des délais et des limites écrits.

## 2. Les trois formules

| | **Pilote** | **Partenaire** | **OEM** |
|---|---|---|---|
| **Prix** | **7 500 € HT** | **14 900 € HT / an** | **39 900 € HT / an** |
| **Durée** | 4 semaines | 12 mois renouvelables | 12 mois renouvelables |
| **Périmètre** | 1 produit ou 1 famille | 1 famille, jusqu'à 3 produits / SKU | 1 ligne de produits, jusqu'à 25 000 unités / an |
| **Usage** | Évaluation et intégration | Usage commercial interne, QA, CI, démonstrations | Distribution mondiale dans les produits du partenaire |
| **Support** | Intégration P3 / P4 | P2 / P3 ; option P1 | P1 / P2 |
| **Distribution du cœur** | Non | Non | Oui, dans le périmètre OEM |
| **LTS** | Non | Non | Oui, 18 mois |

**Royalty OEM :** 0,40 € HT par unité au-delà de 25 000 unités par an.

**Crédit du Pilote :** le prix du Pilote est intégralement crédité sur la première facture Partenaire ou OEM signée dans les 60 jours suivant son acceptation.

**Option Support P1 pour Partenaire :** 2 500 € HT / an, avec canal d'urgence et délais P1.

Tous les prix sont en euros hors taxes. La TVA française de 20 % s'applique, sauf autoliquidation ou exonération justifiée. La grille est valable **90 jours** à compter du 8 décembre 2026. Les options, remises, frais exclus et exemples chiffrés sont dans [`PRICING.md`](PRICING.md).

**Périmètre standard et hors grille.** Cette grille est la référence pour les commandes standard. Les périmètres hors grille — plusieurs familles, modèle vocal dédié, packs de skills supplémentaires, revue trimestrielle pour un Partenaire — sont chiffrés sur devis après cadrage. Les prix « au cas par cas » de la page Offres restent réservés à ces périmètres et aux projets de co-développement.

### Conditions de souscription OEM

La formule OEM est signée avec l'**annexe 8 — Projet OEM** du [contrat](CONTRACT.md), qui fixe la ligne de produits, le volume, les territoires, le suppléant technique, l'escrow le cas échéant, les contacts d'escalade, la branche LTS et les tests d'acceptation. Sa souscription suppose en outre :

- un **suppléant technique** désigné, formé et lié par un accord de confidentialité ;
- une **attestation RC professionnelle** en cours de validité, annexée au bon de commande ;
- une **MFA documentée** sur les comptes critiques et une **revue des accès** formalisée ;
- un **opérateur d'escrow** désigné si l'option est souscrite ;
- une **branche LTS** identifiée et un plan de correctifs de sécurité accepté ;
- un **plan de sauvegarde hors site**, des **runbooks de crise**, un **premier exercice de table** et un **premier test de restauration documenté** ;
- un **contact téléphonique de secours** et une **adresse de secours** renseignés.

Le **scan de secrets** et la **revue externe** sont des objectifs de maturation planifiés, pas des conditions de signature. Si une condition n'est pas remplie, les parties peuvent commencer par un Pilote ou une formule Partenaire.

## 3. Comment acheter

1. **Cadrer le besoin.** Identifier le produit ou la famille, le volume, l'usage (interne ou distribution), les données personnelles éventuelles et le niveau de support souhaité.
2. **Choisir la formule.** Utiliser [`PRICING.md`](PRICING.md) et, si nécessaire, demander un devis à **info@lepcpro.fr**. Un échange technique préalable peut être organisé sous NDA.
3. **Vérifier l'entité.** Lire [`ENTITY.md`](ENTITY.md) et demander les pièces listées : Kbis, attestation URSSAF, attestation RC professionnelle, délégation de signature. L'entité qui signe et facture est **CoopConnexion**, qui porte l'activité **LE PC PRO** sous CAPE.
4. **Remplir le bon de commande.** Utiliser [`ORDER_FORM.md`](ORDER_FORM.md), cocher la formule et les options, indiquer les produits, les contacts et le volume. Le bon de commande incorpore le contrat, le DPA, le SLA, l'annexe de sécurité et le plan de continuité.
5. **Signer et démarrer.** Après signature et premier paiement, un kickoff fixe les contacts, le matériel, les accès, le calendrier et les critères d'acceptation. Les services démarrent à la date convenue.

**Délai de mise en route indicatif :** kickoff dans les 15 jours ouvrés suivant l'entrée en vigueur, sous réserve de la disponibilité du matériel et des accès. Le Pilote dure 4 semaines à compter du kickoff.

## 4. Les documents du dossier

| Document | Ce qu'il répond | À lire par |
|---|---|---|
| [`ENTITY.md`](ENTITY.md) | Qui signe, qui facture, à quel titre, quelles pièces demander | Achats, DAF, juriste |
| [`PRICING.md`](PRICING.md) | Combien, pour quoi, quelles options, quel paiement | Achats, DAF, fondateur |
| [`ORDER_FORM.md`](ORDER_FORM.md) | Comment formaliser la commande | Achats, juriste |
| [`CONTRACT.md`](CONTRACT.md) | Quelles sont les règles du contrat | Juriste, direction |
| [`DPA.md`](DPA.md) | Comment les données personnelles sont protégées | DPO, RSSI, juriste |
| [`SLA.md`](SLA.md) | Quels délais de support et de correctifs | Direction technique, RSSI |
| [`SECURITY.md`](SECURITY.md) | Quelles mesures de sécurité, quelles limites | RSSI, achats |
| [`CONTINUITY.md`](CONTINUITY.md) | Que se passe-t-il en cas de crise ou de sortie | Achats, direction, RSSI |

## 5. Ce que le partenaire fournit

Pour que l'intégration et le maintien soient possibles, le partenaire fournit :

- **un appareil de test** ou un accès permanent au produit concerné, ainsi que les outils de flash, de débogage ou de simulation nécessaires ;
- **l'accès aux API, SDK, documentations et environnements de test** utiles, avec l'autorisation de les utiliser pour l'intégration ;
- **deux contacts techniques** et un contact décisionnel, avec un canal de suivi ;
- **les informations de volume et de distribution** pour la formule OEM ;
- **les données de test nécessaires**, en évitant les données personnelles non indispensables.

Pour les formules **Partenaire** et **OEM**, le matériel est fourni à titre gratuit et définitif ou en prêt permanent : l'intégration est maintenue à chaque version, le banc de test doit rester disponible. Pour le **Pilote**, un prêt de durée limitée couvrant les 4 semaines et la période d'acceptation peut être convenu. Les modalités sont précisées au bon de commande.

## 6. Ce que le prix ne comprend pas

- La **distribution du cœur** dans un produit pour la formule Partenaire : elle relève de l'OEM ou d'un avenant écrit.
- Un **service hébergé** : OpenBridge est installé chez le client. Aucun service hébergé n'est fourni à la date du dossier ; un avenant séparé serait nécessaire.
- Les **certifications externes**, les audits de conformité, les tests de pénétration et les audits de sécurité commandés par le partenaire.
- Les **développements spécifiques** non listés au bon de commande, les licences tierces, le matériel et les certifications.
- Les **déplacements, hébergements et repas**, facturés au coût réel après accord écrit.
- Les **frais d'escrow** et de l'opérateur, lorsque l'option est souscrite.

## 7. Preuves, sécurité et transparence

OpenBridge applique un principe simple : **une capacité n'est annoncée comme vérifiée que si elle a été exécutée sur le matériel réel**. Le registre public distingue les exécutions sur matériel réel, les machines virtuelles et les émulateurs. À la date du dossier, le registre compte **62 entrées vérifiées : 52 sur matériel réel, 7 en machine virtuelle et 3 sur émulateur officiel** (mise à jour du 2026-12-21 : sessions Jour 2 Heltec et Kalea).

Les points suivants sont explicitement reconnus dans [`SECURITY.md`](SECURITY.md) et ne doivent pas être présentés comme acquis :

- **pas de certification ISO 27001 ni SOC 2** à la date du dossier ;
- **pas de test d'intrusion externe complet** à la date du dossier ;
- **pas d'assurance cyber spécifique connue** ; l'attestation RC professionnelle doit être obtenue et annexée avant signature, le montant et les garanties restant à confirmer ;
- **dépendance à une personne** pour le support et les correctifs, traitée dans le plan de continuité ;
- **logiciel local** : la sécurité dépend aussi du système, du réseau et des appareils du partenaire ;
- **pas de chiffrement applicatif au repos** : le partenaire doit chiffrer le disque et les sauvegardes ;
- **certains flux LAN ou industriels** peuvent utiliser HTTP en clair sur un réseau local maîtrisé ; ils ne doivent pas être exposés à Internet.

Ces limites ne sont pas des détails : elles permettent au partenaire de décider en connaissance de cause, et elles sont intégrées au contrat et au DPA.

## 8. Entité et continuité

L'entité contractante est **CoopConnexion**, SCIC-SAS à capital variable, 18 rue Victor Picard, 62300 Lens, France. Elle est immatriculée au RCS d'Arras sous le numéro **824 395 396**, avec le SIRET **824 395 396 00016** et la TVA **FR92 824 395 396**. L'activité **LE PC PRO**, qui porte OpenBridge, est exploitée sous **contrat d'appui au projet d'entreprise (CAPE)** au sein de CoopConnexion.

Le cœur OpenBridge est publié sous **AGPL-3.0** : le code source est déjà disponible, ce qui limite le risque de verrouillage. Le plan de continuité décrit les scénarios de crise, les objectifs de reprise, la suppléance, le plan de sortie à 90 jours pour Partenaire et OEM, et la sortie du Pilote à l'échéance des 4 semaines ou avec 7 jours de préavis. La désignation d'un suppléant technique et, le cas échéant, d'un opérateur d'escrow sont des conditions préalables à un engagement OEM de distribution à grande échelle.

## 9. Checklist avant signature

- [ ] Formule et options choisies ; périmètre produit, volume et usage vérifiés.
- [ ] Devis ou bon de commande émis avec un numéro unique.
- [ ] [`ENTITY.md`](ENTITY.md) lu ; Kbis, attestation URSSAF, attestation RC professionnelle et délégation de signature demandés.
- [ ] [`CONTRACT.md`](CONTRACT.md) relu par le juriste du partenaire ; plafonds et loi applicable validés.
- [ ] [`DPA.md`](DPA.md) signé si des données personnelles sont transmises ; annexe C vérifiée par le DPO.
- [ ] [`SLA.md`](SLA.md) et [`SECURITY.md`](SECURITY.md) acceptés par le RSSI ; limites connues.
- [ ] [`CONTINUITY.md`](CONTINUITY.md) lu ; suppléance et escrow traités pour un OEM.
- [ ] Matériel, accès, contacts et date de kickoff convenus.
- [ ] Coordonnées bancaires vérifiées par un canal séparé avant tout paiement.

## 9 bis. Correspondance avec les partenariats matériels existants (2026-12-21)

Ce dossier commercial est **générique** : il ne remplace pas les engagements nominatifs suivis dans
`docs/partners/partners.json` et `docs/partners/COMMITMENTS.md`. Correspondance des formes rencontrées :

| Forme pratiquée | Partenaires concernés | Lien avec ce dossier |
|---|---|---|
| Prêt longue durée R&D (matériel conservé au banc) | AirGradient ONE, ThermoCeram (prévu), SSK DK204 | Hors formules payantes : prêt gratuit contre intégration + preuves publiques ; les obligations de retour/assurance se négocient au cas par cas |
| Don définitif pour banc d'essai CI | Magedok (écran 16″, prévu) | Idem : don contre intégration, feedback et visibilité ; pas de redevance |
| Pool open-source sans obligation de retour | ELMICRO (CANUSB, prévu) | Idem |
| Matériel acheté / prêté v1 par l'équipe | Heltec, Elecrow, Kalea, Sawatell, ChinaPC | Achats ou prêts ponctuels ; les engagements pris (crédits, rapports, badges) sont ceux de `partners.json` |
| Retours clients non vérifiés à évaluer | RetroGear (Anbernic) | Évaluation sans engagement de résultat avant réception |

Les formules payantes (§2) s'appliquent aux futurs partenaires OEM/distributeurs ; elles ne rétro-modifient
aucun engagement listé dans `partners.json`.

## 10. Contact

**Commercial, devis, bon de commande :** [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20dossier%20partenaire)

**Support :** info@lepcpro.fr, objet `[SUPPORT] OpenBridge — <partenaire>`

**Sécurité :** info@lepcpro.fr, objet `[SECURITY] OpenBridge`

**Protection des données :** contact@coopconnexion.fr

---

**English summary.** This is a French-law partner package for OpenBridge: a paid pilot, an annual Partner licence and an OEM distribution licence, with an order form, contract, DPA, SLA, security annex and continuity plan. The contracting entity is CoopConnexion (SIREN 824 395 396), which hosts the LE PC PRO activity under a CAPE. An English translation can be prepared for information. If the parties sign an English version, that version will state its own language clause; the French version is the reference for this package.
