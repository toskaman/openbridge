# Bon de commande partenaire OpenBridge

**Version 1.0 — 8 décembre 2026**

> Modèle à faire relire par un juriste avant signature.

**Bon de commande n° :** `OB-2026-______`

**Validité des prix :** 90 jours à compter du 8 décembre 2026. Les prix sont en euros hors taxes ; la TVA de 20 % s'applique selon le régime fiscal du Client.

Le présent bon de commande vaut **commande ferme** après signature des deux parties. Il incorpore par référence le [contrat](CONTRACT.md), le [DPA](DPA.md) lorsqu'il s'applique, le [SLA](SLA.md), l'[annexe de sécurité](SECURITY.md), le [plan de continuité](CONTINUITY.md) et la [grille tarifaire](PRICING.md). En cas de conflit, l'ordre de priorité de l'article 11 s'applique.

## 1. Parties

### 1.1 Fournisseur

| Élément | Valeur |
|---|---|
| Raison sociale | **CoopConnexion** |
| Forme | SCIC-SAS à capital variable |
| Siège | 18 rue Victor Picard, 62300 Lens, France |
| SIREN / SIRET | 824 395 396 / 824 395 396 00016 |
| RCS | Arras 824 395 396 |
| TVA | FR92 824 395 396 |
| Représentant | Luc MARONI, Président, ou mandataire avec délégation écrite |
| Contact | info@lepcpro.fr |

### 1.2 Client

| Élément | À compléter |
|---|---|
| Raison sociale | |
| Forme juridique | |
| Siège social | |
| SIREN / SIRET | |
| RCS | |
| TVA intracommunautaire | |
| Pays | |
| Représentant légal | |
| Fonction | |
| Adresse de facturation (si différente) | |
| Numéro de bon de commande interne | |
| Contact commercial (nom, fonction, courriel) | |
| Contact facturation (nom, fonction, courriel) | |
| Contact support 1 (nom, fonction, courriel, téléphone) | |
| Contact support 2 (nom, fonction, courriel, téléphone) | |
| Contact décisionnel (nom, fonction, courriel) | |

Le **Client** désigné ci-dessus est le **Partenaire** au sens du [contrat](CONTRACT.md). Le **Fournisseur** est CoopConnexion.

Le Client déclare disposer du pouvoir de signer le présent bon de commande et, le cas échéant, joint une délégation.

## 2. Formule commandée

Cocher **une seule** formule.

- [ ] **Pilote** — 7 500 € HT — 4 semaines — 1 produit ou 1 famille de produits
- [ ] **Partenaire** — 14 900 € HT / an — 12 mois renouvelables — 1 famille, jusqu'à 3 produits ou SKU
- [ ] **OEM** — 39 900 € HT / an — 12 mois renouvelables — 1 ligne de produits, jusqu'à 25 000 unités / an

**Date de kickoff souhaitée :** `____ / ____ / ________`

**Date d'entrée en vigueur :** date de signature par les deux parties, ou date indiquée ci-dessous si elle est postérieure : `____ / ____ / ________`

## 3. Produits, SKU et périmètre

### 3.1 Produits couverts par la formule

| # | Famille de produits | Produit / SKU | Version ou firmware | Usage prévu |
|---|---|---|---|---|
| 1 | | | | |
| 2 | | | | |
| 3 | | | | |

Pour la formule OEM, indiquer la ligne de produits et le volume annuel prévisionnel :

| Ligne de produits | Volume annuel prévisionnel (unités) | Marchés de distribution |
|---|---|---|
| | | |

### 3.2 Matériel et accès fournis par le Client

| Élément | Quantité | Prêt / don | Date de mise à disposition |
|---|---:|---|---|
| Appareil de test | | | |
| Accès API / SDK | — | — | |
| Documentation technique | — | — | |
| Compte de test | — | — | |

Le matériel est fourni conformément au contrat. Pour le **Pilote**, un prêt limité à la durée du pilote et à la période d'acceptation est possible. Pour les formules **Partenaire** et **OEM**, le contrat prévoit un don ou un prêt permanent, car l'intégration est maintenue à chaque version.

### 3.3 Projet OEM et conditions de souscription

À remplir si la formule **OEM** est cochée. La formule OEM ne produit ses effets qu'avec l'**annexe 8 — Projet OEM** du [contrat](CONTRACT.md) signée.

| Élément | Valeur |
|---|---|
| Ligne de produits | |
| Marques, modèles et SKU | |
| Versions de firmware concernées | |
| Volume annuel prévisionnel (unités) | |
| Territoires de distribution | |
| Branche LTS retenue | |
| Environnements de test | |
| Jeux de test et données | |
| Critères d'acceptation | |
| Suppléant technique (nom, société, fonction, courriel) | |
| Accord de confidentialité du suppléant | [ ] signé |
| Opérateur d'escrow (si option) | |
| Contact P1 / sécurité | |
| Date de recette | |

**Conditions de souscription OEM :**

- [ ] Suppléant technique désigné, formé et lié par un accord de confidentialité.
- [ ] Attestation RC professionnelle du Fournisseur annexée.
- [ ] MFA documentée sur les comptes critiques et revue des accès formalisée.
- [ ] Scan de secrets et revue externe planifiés (objectifs de maturation, pas conditions de signature).
- [ ] Opérateur d'escrow désigné, si l'option est cochée.
- [ ] Branche LTS identifiée et plan de correctifs de sécurité accepté.
- [ ] Plan de sauvegarde hors site, runbooks de crise, premier exercice de table et premier test de restauration documenté planifiés.
- [ ] Contact téléphonique de secours et adresse de secours renseignés.

Si une condition n'est pas remplie, les parties peuvent signer un Pilote ou une formule Partenaire en attendant.

## 4. Options et services

Cocher les options commandées et indiquer la quantité.

| Option | Cocher | Quantité | Prix unitaire HT | Total HT |
|---|---|---:|---:|---:|
| Famille de produits supplémentaire | [ ] | | 7 500,00 € / an | |
| Branche LTS supplémentaire (OEM uniquement) | [ ] | | 5 000,00 € / an | |
| Support P1 pour Partenaire (option) | [ ] | | 2 500,00 € / an | |
| Modèle vocal partenaire | [ ] | | Sur devis | |
| Pack de skills supplémentaire | [ ] | | Sur devis | |
| Revue trimestrielle Partenaire | [ ] | | Sur devis | |
| Jour d'intégration supplémentaire | [ ] | | 1 200,00 € / jour | |
| Audit d'API / SDK | [ ] | | 5 500,00 € | |
| Benchmark appareil | [ ] | | 4 500,00 € / appareil | |
| Co-marketing (au-delà de la campagne OEM incluse) | [ ] | | 3 500,00 € / campagne | |
| Intervention sur site | [ ] | | 1 500,00 € / jour | |
| Escrow du code d'intégration spécifique | [ ] | | Sur devis | |

**Déplacements et hébergement :** en sus, au coût réel, après accord écrit. Estimation préalable : `________________________ € HT`.

**Opérateur d'escrow (si option cochée) :** `[À COMPLÉTER : nom de l'opérateur, pays, frais annuels]` — l'option n'est disponible qu'après désignation de l'opérateur et signature de la convention.

## 5. Prix et échéancier

### 5.1 Récapitulatif

| Ligne | Montant HT |
|---|---:|
| Formule commandée | |
| Options | |
| Royalty prévisionnelle (le cas échéant) | |
| Sous-total | |
| Crédit Pilote (le cas échéant, plafonné au prix du Pilote, hors options) | |
| Remise (le cas échéant) | |
| **Total HT** | |
| TVA 20 % (ou autoliquidation / exonération selon le cas) | |
| **Total TTC** | |

**Devise :** EUR. **TVA :** 20 % en France ; autoliquidation si le Client fournit un numéro de TVA intracommunautaire valide ; exonération de TVA pour les prestations B2B hors UE, sur justificatifs.

### 5.2 Échéancier de paiement

| Échéance | Date | Montant HT | Montant TTC | Statut |
|---|---|---:|---:|---|
| Premier paiement | | | | [ ] reçu |
| Deuxième paiement | | | | [ ] reçu |
| Troisième paiement | | | | [ ] reçu |
| Quatrième paiement | | | | [ ] reçu |

**Conditions de paiement :** 30 jours date de facture, sauf mention contraire ci-dessous.

**Conditions particulières de paiement :**  
`______________________________________________________________________________`  
`______________________________________________________________________________`

### 5.3 Royalty OEM (le cas échéant)

| Élément | Valeur |
|---|---|
| Seuil annuel inclus | 25 000 unités |
| Taux au-delà du seuil | 0,40 € HT / unité |
| Périodicité de déclaration | Trimestrielle |
| Date de déclaration | 30 jours après la fin du trimestre |
| Audit | Une fois par an, préavis 30 jours, registres de production et de vente |

La royalty est estimée dans le récapitulatif uniquement si le Client souhaite un forfait prévisionnel. Elle est en tout état de cause facturée sur les unités réellement expédiées.

## 6. Durée, renouvellement et résiliation

| Élément | Valeur |
|---|---|
| Durée initiale | 12 mois pour Partenaire et OEM ; 4 semaines pour le Pilote |
| Renouvellement | Tacite reconduction de 12 mois pour Partenaire et OEM ; **aucun renouvellement pour le Pilote** |
| Préavis de non-renouvellement | 60 jours avant l'échéance pour Partenaire et OEM ; sans objet pour le Pilote |
| Résiliation pour convenance | 90 jours de préavis pendant la durée initiale pour Partenaire et OEM ; **7 jours pour le Pilote**, prestations réalisées dues |
| Résiliation pour manquement | 30 jours pour remédier après notification écrite |
| Sortie | Plan de continuité et de sortie de [`CONTINUITY.md`](CONTINUITY.md) ; sortie du Pilote section 9.0 (fin à 4 semaines ou à la fin de la période d'acceptation, ou préavis de 7 jours) |

**Date d'échéance initiale :** `____ / ____ / ________`

**Pilote :** fin automatique à l'issue des 4 semaines, sans tacite reconduction. Préavis de résiliation pour convenance : 7 jours ; les prestations réalisées restent dues. Voir l'article 17.7 du [contrat](CONTRACT.md).

## 7. Données personnelles

Le DPA s'applique-t-il ?

- [ ] **Oui** — le Client transmettra au Fournisseur des données personnelles dans le cadre du support, de l'intégration ou d'un incident. Le [DPA](DPA.md) est signé et annexé.
- [ ] **Non** — aucune donnée personnelle ne sera transmise au Fournisseur. Le DPA est joint pour mémoire et ne s'applique qu'en cas de transmission ultérieure.

**Catégories de données (si Oui) :**

- [ ] Données de contact professionnel
- [ ] Tickets et échanges de support
- [ ] Journaux techniques
- [ ] Données de test
- [ ] Autres : `____________________________`

**Durée du traitement :** durée du contrat, puis suppression ou restitution selon le DPA.

**Point de contact RGPD du Client :** `____________________________`

## 8. Documents contractuels acceptés

Le Client déclare avoir lu et accepté les documents suivants, dans leur version 1.0 du 8 décembre 2026 :

- [ ] [Contrat de licence et de services](CONTRACT.md)
- [ ] [Accord de sous-traitance des données personnelles (DPA)](DPA.md)
- [ ] [Niveaux de service (SLA)](SLA.md)
- [ ] [Annexe de sécurité](SECURITY.md)
- [ ] [Plan de continuité et de sortie](CONTINUITY.md)
- [ ] [Grille tarifaire](PRICING.md)

**Documents de référence consultés :**

- [ ] [Fiche d'identité de l'entité](ENTITY.md)

**Documents complémentaires joints :**

- [ ] Kbis du Fournisseur de moins de 3 mois
- [ ] Attestation de vigilance URSSAF
- [ ] Attestation de responsabilité civile professionnelle
- [ ] Délégation de signature du Fournisseur
- [ ] Attestation de TVA du Client
- [ ] Délégation de signature du Client
- [ ] Autre : `____________________________`

## 9. Conditions particulières

Les conditions particulières ne peuvent pas contredire le DPA, le contrat ou le SLA. En cas de contradiction, l'ordre de priorité de l'article 11 s'applique.

`______________________________________________________________________________`  
`______________________________________________________________________________`  
`______________________________________________________________________________`  
`______________________________________________________________________________`  
`______________________________________________________________________________`

## 10. Engagements du Client

Le Client s'engage à :

- fournir le matériel, les accès, la documentation et les contacts techniques nécessaires ;
- ne pas utiliser OpenBridge hors du périmètre et des droits accordés ;
- ne pas retirer les mentions de licence, les protections de sécurité ou les mécanismes de consentement ;
- signaler sans délai tout incident de sécurité ou toute vulnérabilité ;
- respecter les obligations qui lui incombent au titre du RGPD ;
- payer selon l'échéancier.

## 11. Ordre de priorité des documents

En cas de conflit, les documents prévalent dans l'ordre suivant :

1. le [DPA](DPA.md), pour les données personnelles ;
2. le présent bon de commande, pour le périmètre, les volumes et les prix ;
3. le [contrat](CONTRACT.md) ;
4. le [SLA](SLA.md) ;
5. l'[annexe de sécurité](SECURITY.md) ;
6. le [plan de continuité](CONTINUITY.md) ;
7. la [grille tarifaire](PRICING.md).

## 12. Signature

Le présent bon de commande est établi en deux exemplaires originaux, ou en version électronique signée. Chaque partie reconnaît avoir lu et accepté l'ensemble des documents de l'article 8.

### 12.1 Pour le Client

| Élément | Valeur |
|---|---|
| Nom et prénom | |
| Fonction | |
| Lieu et date | |
| Signature | |
| Cachet | |

**Lu et approuvé :** `________________________________________________`

### 12.2 Pour le Fournisseur

| Élément | Valeur |
|---|---|
| Nom et prénom | Luc MARONI, ou mandataire |
| Fonction | Président de CoopConnexion, ou mandataire |
| Lieu et date | |
| Signature | |
| Cachet | |

**Lu et approuvé :** `________________________________________________`

La signature du Fournisseur vaut acceptation de la commande. Une commande non signée par le Fournisseur ne produit pas d'effet.

## 13. Mentions

- **Droit applicable :** droit français.
- **Juridiction :** tribunal de commerce d'Arras, sous réserve des règles d'ordre public.
- **Logiciel local :** le Client reconnaît qu'OpenBridge est un logiciel local-first ; la disponibilité du logiciel dépend de son environnement, de son réseau et de ses appareils. Le SLA couvre le support et les correctifs, pas une disponibilité du logiciel.
- **Langue :** la version française fait foi. Une version anglaise peut être établie pour information ou signature séparée.
- **Signature électronique :** acceptée si elle identifie les signataires et garantit l'intégrité du document.
- **Coordonnées bancaires :** communiquées sur facture et confirmées par un canal séparé. Ne jamais payer sur la base d'un simple courriel.
- **Confidentialité :** le présent bon de commande et ses annexes peuvent contenir des informations confidentielles ; ils ne sont pas destinés à publication.

## 14. Contrôle de cohérence

- [ ] Le numéro de bon de commande est unique et reporté sur la facture.
- [ ] Une seule formule est cochée ; les prix correspondent à [`PRICING.md`](PRICING.md).
- [ ] Le total HT, la TVA et le total TTC sont cohérents avec l'échéancier.
- [ ] Le DPA est signé si des données personnelles sont transmises.
- [ ] Les documents contractuels et leurs versions sont cochés.
- [ ] Les deux signatures et les pouvoirs sont présents.
