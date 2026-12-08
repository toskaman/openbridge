> **Français** · [English](PARTNER_LICENSE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Licence partenaire OpenBridge : term sheet

Ce document présente les grandes lignes de la licence commerciale proposée aux partenaires matériel et aux
entreprises qui ne veulent pas des obligations de la GNU AGPL-3.0, sous laquelle OpenBridge est autrement gratuit
pour tous. C’est une base de discussion, pas une licence en soi : les conditions contraignantes sont celles de
l’accord signé par les deux parties. Il doit être relu par un conseil juridique avant signature. [Résumé et contact](#version-française).

Avant un accord, une entreprise peut déjà installer, modifier et tester OpenBridge en interne gratuitement sous
l’[AGPL-3.0](../../LICENSE). Comparaison des formules : [Formules](PLANS.fr.md).

## 1. Parties et périmètre

- **Concédant :** l’auteur d’OpenBridge (contact : info@lepcpro.fr).
- **Licencié :** l’entreprise partenaire.
- **Logiciel sous licence :** le cœur d’OpenBridge, dans les versions publiées pendant la durée de l’accord, tel que
  décrit dans [LICENSING.md](../LICENSING.fr.md) (tout sauf le kit d’intégration Apache 2.0, qui ne nécessite aucune
  licence).
- **Intégration :** l’adaptateur, l’émulateur, l’entrée de graphe, les tests et les benchmarks pour les produits
  nommés du partenaire.

## 2. Droits accordés au partenaire

Non exclusifs, mondiaux, pour la durée de l’accord, pour l’intégration des produits nommés, en lieu et place de
l’AGPL-3.0 (aucune obligation de publier les modifications du partenaire ni le code source de ses produits) :

1. **Utiliser** le cœur en interne, commercialement, pour le développement, l’assurance qualité et l’intégration
   continue.
2. **Démontrer** le cœur avec l’intégration à des clients, distributeurs et journalistes.
3. **Modifier** le cœur pour les tests et les correctifs d’interopérabilité, et soumettre ces modifications à
   OpenBridge.
4. **Distribuer** le cœur, non modifié ou avec les modifications convenues, à l’intérieur des produits ou
   applications du partenaire (uniquement si cette option est retenue dans l’accord ; elle peut donner lieu à un
   forfait ou à un partage de revenus).

## 3. Ce qui reste à chaque partie

- Le firmware, les SDK, la documentation, les données de test, les marques et le code propre du partenaire restent
  au partenaire. OpenBridge ne reçoit que les droits nécessaires pour construire et tester l’intégration de ce
  partenaire.
- Le cœur, le nom et le logo d’OpenBridge restent au concédant. Aucun droit de marque n’est accordé sans accord
  écrit (par exemple « Works with OpenBridge »).
- Le code d’intégration généré par le kit est sous Apache 2.0 dans tous les cas ; le code écrit par le partenaire
  est sous la licence que le partenaire choisit.

## 4. Restrictions

- Aucune sous-licence, vente ou distribution du cœur en dehors des produits du partenaire.
- Aucune suppression des mentions de licence.
- Les politiques de sécurité (consentement, relecture de l’état, refus des serrures, portes de garage, portails et
  alarmes) ne sont pas retirées des versions distribuées.

## 5. Confidentialité, support, durée

- NDA mutuel disponible ; les éléments confidentiels restent hors du dépôt public.
- Niveau de support, délais de réponse et rapports de preuves (benchmarks, preuves d’appareil) selon accord.
- Durée fixée dans l’accord (proposition : 12 mois renouvelables). À la fin, l’usage interne cesse ; les unités déjà
  livrées conservent leur licence.
- Matériel prêté ou donné à OpenBridge : unités données ou prêt permanent, jamais un prêt à durée limitée.

## 6. Redevances

Fixées dans l’accord. Les droits de distribution (2.4) sont tarifés au cas par cas.

---

<a id="version-française"></a>

## Résumé et contact

- **Gratuit sans accord :** le kit d’intégration (`src/partner_kit.py`, les fichiers générés par
  `openbridge partner new`, le guide d’intégration) est sous **Apache 2.0**. Votre code reste sous la licence de
  votre choix (propriétaire, MIT, Apache, etc.).
- **Gratuit sans accord :** le cœur d’OpenBridge est sous **GNU AGPL-3.0** ; vous pouvez l’utiliser, le modifier et
  le tester gratuitement, y compris en entreprise ; si vous le diffusez, votre version reste ouverte.
- **Ce que la licence partenaire ajoute :** utiliser, modifier et livrer le cœur dans vos produits ou applications
  sans les obligations de l’AGPL (pas de publication de vos modifications), avec une intégration et un support
  convenus.
- **Ce qui reste à chacun :** vos firmwares, SDK, documents, données de test et marques restent à vous ; le cœur, le
  nom et le logo OpenBridge restent à l’auteur d’OpenBridge.
- **Interdits :** sous-licencier ou vendre le cœur hors de vos produits, retirer les mentions de licence ou les
  protections de sécurité.
- **Confidentialité :** NDA possible ; rien de confidentiel n’est publié.
- **Durée et prix :** fixés dans l’accord (proposition : 12 mois renouvelables). Matériel : don ou prêt permanent,
  jamais un prêt à durée limitée.

Contact : [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Licence%20partenaire)
