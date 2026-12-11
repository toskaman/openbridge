> **Français** · [English](LICENSING.md)
> Version française d’information. En cas d’écart, la version anglaise fait foi.

# Licences d’OpenBridge

Depuis le 30 novembre 2026, OpenBridge est **open source sous GNU AGPL-3.0**. Les entreprises qui ne peuvent pas respecter l’AGPL peuvent opter pour une licence commerciale. Les versions publiées avant cette date conservent la licence sous laquelle elles ont été publiées.

| Quoi | Licence | Ce que vous pouvez faire |
|---|---|---|
| **Le cœur d’OpenBridge** : tout ce qui, dans ce dépôt, n’est pas listé à la ligne suivante (runtime, gate, adaptateurs, fabric, applications, interface, outils d’IA, documentation) | [GNU AGPL-3.0](../LICENSE) (`AGPL-3.0-only`) | L’utiliser, l’étudier, le modifier et le redistribuer, y compris commercialement. Si vous le distribuez, ou si vous laissez des personnes utiliser une version modifiée sur un réseau, vous partagez le code source de votre version sous l’AGPL. |
| **Le kit d’intégration** : [`src/partner_kit.py`](../src/partner_kit.py), tous les fichiers qu’il génère avec `openbridge partner new` (ils portent `SPDX-License-Identifier: Apache-2.0`), et le guide d’intégration [`INTEGRATE_YOUR_DEVICE.md`](INTEGRATE_YOUR_DEVICE.fr.md) | [Licence Apache 2.0](../LICENSES/Apache-2.0.txt) | L’utiliser, le modifier et le redistribuer, y compris commercialement, en conservant les mentions. |
| **Votre propre code** : micrologiciels, SDK, applications et code que vous écrivez dans les fichiers générés ou autour d’eux | **Le vôtre** | Votre licence : propriétaire, MIT, Apache 2.0… OpenBridge ne revendique aucun droit dessus. |
| **Une entreprise qui ne veut pas des obligations de l’AGPL** | Licence commerciale, accord écrit ([fiche de conditions](partners/PARTNER_LICENSE.fr.md)) | Livrer ou exploiter OpenBridge dans des produits et services fermés sans publier vos modifications. |

## Ce que cela signifie en pratique

- **À la maison, en laboratoire, en recherche :** utilisez-le librement. L’AGPL ne vous demande rien, sauf si vous distribuez OpenBridge ou proposez une version modifiée à d’autres personnes sur un réseau.
- **Une entreprise qui teste OpenBridge :** vous pouvez l’installer, l’exécuter, le modifier et le tester en interne, avec vos propres produits, laboratoires et CI, gratuitement et sans signature. L’usage interne n’est pas une distribution.
- **Le livrer :** si OpenBridge (modifié ou non) entre dans un produit, une application ou un service hébergé utilisé par d’autres, l’AGPL s’applique à cette version : son code source doit être mis à disposition de ces utilisateurs sous l’AGPL. Si vous ne pouvez pas le faire, une licence commerciale remplace l’AGPL pour vous.

## Ce que cela signifie pour un partenaire

- **Vous pouvez construire et publier votre intégration librement.** L’adaptateur, l’émulateur, l’entrée de graphe, les tests et la liste de contrôle générés par `openbridge partner new` sont sous Apache 2.0 ; ce que vous y écrivez vous appartient. Vous pouvez les conserver dans votre propre dépôt, sous votre propre licence.
- **Le cœur qu’ils importent est sous AGPL-3.0.** Un produit qui livre votre intégration avec le cœur d’OpenBridge constitue une œuvre combinée : soit il respecte l’AGPL, soit il est couvert par la [licence commerciale](partners/PARTNER_LICENSE.fr.md).
- **Contribuer en retour :** une intégration que vous envoyez à ce dépôt est acceptée sous Apache 2.0 pour les parties générées et exige le [CLA OpenBridge](CLA.fr.md) (ligne `Signed-off-by` + autorisation de relicenciement commercial, tandis que vous conservez le droit d’auteur) pour les contributions au cœur, afin que les licences AGPL-3.0 et commerciale restent juridiquement propres.

## Autres conditions et tiers

- Les dépendances, SDK, poids de modèles et services tiers conservent leurs propres conditions : voir l’[inventaire des tiers](THIRD_PARTY.fr.md). Les poids de modèles ne sont pas couverts par l’AGPL.
- Aucune licence ci-dessus n’accorde de droits de marque ou d’image sur le nom, le logo ou l’identité OpenBridge.
- « OpenBridge » est un nom de travail, pas le nom définitif ; le projet sera renommé plus tard.

## Les offres en un coup d’œil

Community (gratuit, AGPL, pour tout le monde), Partner et OEM (licence commerciale) : ce que chacune comprend est résumé sur une page, [Offres](partners/PLANS.fr.md).

## Licence commerciale

L’AGPL couvre toutes les personnes qui peuvent partager leurs modifications. Les entreprises qui veulent garder leur version fermée, ou qui veulent plus que le code, obtiennent une licence écrite séparée. La [fiche de conditions](partners/PARTNER_LICENSE.fr.md) indique ce qu’elle couvre :

- **Une licence commerciale à la place de l’AGPL.** Utiliser, modifier et livrer le cœur d’OpenBridge dans vos propres produits, applications ou services sans l’obligation AGPL de publier vos modifications.
- **Votre code et vos données restent les vôtres.** OpenBridge ne revendique aucun droit sur le micrologiciel, les SDK, la documentation, les données de test ou les marques d’un partenaire, et les utilise uniquement pour l’intégration de ce partenaire.
- **Confidentiel lorsque vous en avez besoin.** Le travail peut se dérouler sous le NDA du partenaire. Les éléments partagés confidentiellement restent hors du dépôt public ; seul ce que le partenaire approuve est publié.
- **D’autres usages commerciaux**, comme le co-développement d’une fonctionnalité, sont convenus au cas par cas.

Les conditions exactes figurent dans un accord écrit signé par les deux parties. Cette page décrit ce qu’un tel accord propose ; elle ne constitue pas en elle-même une concession de licence. Rien ici n’est un avis juridique.

Contact : **[info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20Commercial%20licensing)** ·
[Programme partenaire](partners/README.fr.md) · [Politique de sécurité](../.github/SECURITY.fr.md) · [Note de confidentialité](PRIVACY.fr.md)
