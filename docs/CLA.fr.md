> **Français** · [English](CLA.md)
> Version française d’information. En cas d’écart, la version anglaise fait foi.

# Contrat de licence de contributeur OpenBridge (CLA)

Pour préserver le modèle de double licence d’OpenBridge ([GNU AGPL-3.0](../LICENSE) pour la distribution open source et [licences commerciales / OEM](LICENSING.fr.md) pour les partenaires matériel qui ne peuvent pas distribuer de logiciel sous AGPL), toute contribution externe fusionnée dans le cœur d’OpenBridge exige ce contrat de licence de contributeur.

Remarque : les intégrations générées avec `openbridge partner new` (`src/partner_kit.py`, Apache 2.0) et conservées dans le dépôt d’un partenaire **ne nécessitent pas** la signature de ce CLA.

## 1. Définitions

- **« Vous »** désigne la personne physique ou morale qui soumet une contribution à OpenBridge.
- **« Mainteneur »** désigne le propriétaire du projet OpenBridge (Jordy Cuvelier, `info@lepcpro.fr`, ainsi que toute entité successeure ou cessionnaire du projet OpenBridge).
- **« Contribution »** désigne tout code source, documentation, adaptateur matériel, émulateur, schéma, test ou autre œuvre d’auteur que Vous soumettez intentionnellement pour inclusion dans le dépôt OpenBridge (par demande de fusion, correctif ou commit).

## 2. Cession des droits d’auteur et droit de relicenciement

Sous réserve des termes du présent contrat :

1. **Vous conservez la propriété** du droit d’auteur sur Votre contribution.
2. Vous accordez au Mainteneur une licence de droit d’auteur perpétuelle, mondiale, non exclusive, gratuite, sans redevance et irrévocable pour reproduire, préparer des œuvres dérivées, afficher publiquement, exécuter publiquement, sous-licencier et distribuer Votre contribution et ces œuvres dérivées sous :
   - la **GNU Affero General Public License v3.0 (`AGPL-3.0-only`)**,
   - la **Licence Apache 2.0** (lorsqu’elle s’applique aux composants `partner_kit`), **et**
   - des **licences commerciales ou propriétaires** proposées par le Mainteneur aux partenaires, aux OEM et aux entreprises sous licence (y compris le droit de transférer ou de céder ces droits de licence à un acquéreur ou à une entité successeure d’OpenBridge).

## 3. Cession de licence de brevet

Sous réserve des termes du présent contrat, Vous accordez au Mainteneur et aux destinataires des logiciels distribués par le Mainteneur une licence de brevet perpétuelle, mondiale, non exclusive, gratuite, sans redevance et irrévocable, portant sur Vos revendications essentielles (les revendications de brevet nécessairement contrefaites par Votre contribution seule ou en combinaison avec le projet OpenBridge), pour fabriquer, faire fabriquer, utiliser, offrir à la vente, vendre, importer et autrement transférer Votre contribution. Cette licence de brevet prend fin à l’égard de toute entité qui engage une action en contrefaçon de brevet alléguant qu’OpenBridge ou Votre contribution constitue une contrefaçon directe ou contributive.

## 4. Déclarations (certificat d’origine du développeur)

Vous déclarez que :

1. Votre contribution est Votre création originale, ou que Vous disposez des droits et pouvoirs suffisants pour accorder les licences ci-dessus (et, si elle est soumise pour le compte d’un employeur, que Vous êtes autorisé à le faire).
2. Vous n’avez pas connaissance d’une restriction de licence tierce (par exemple du code GPL/AGPL incompatible ou propriétaire non approuvé) qui entre en conflit avec ces cessions.
3. Chaque commit comprend une ligne `Signed-off-by: Nom <courriel>` confirmant l’accord avec ce CLA et le [Developer Certificate of Origin (DCO 1.1)](https://developercertificate.org/).

## 5. Absence de garantie

Sauf obligation légale applicable ou accord écrit, Vous fournissez Votre contribution **« EN L’ÉTAT »**, sans garantie d’aucune sorte.

## 6. Comment signer

Ajoutez la ligne `Signed-off-by: Nom complet <courriel>` à chaque commit (`git commit -s`, avec le même courriel que l’auteur du commit) et écrivez `I agree to the OpenBridge CLA (docs/CLA.md)` dans la description de chaque demande de fusion. La tâche CI `cla` ([dev/check_cla.py](../dev/check_cla.py)) vérifie les deux ; les demandes de fusion du mainteneur et des bots en sont exemptées.

*Ce texte est un projet standard de CLA open-core destiné à la préparation technique et à la gouvernance ; faites valider les détails de l’entité par un conseil juridique qualifié avant toute conclusion commerciale.*
