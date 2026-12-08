> **Français** · [English](LANGUAGE.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Politique de langue de la documentation

**L’anglais est la langue par défaut et canonique du dépôt.** C’est la langue du code source, de la CLI, de l’API,
des tests, du suivi des problèmes, des messages de commit et de la documentation anglaise. Un lecteur qui ne
choisit pas de langue arrive donc sur l’anglais.

Le français est une langue de lecture de premier rang pour la documentation destinée aux utilisateurs. Chaque guide
actuel de premier niveau non généré possède une version française nommée `<page>.fr.md`, avec un bandeau qui renvoie
vers la page anglaise. L’[index français de la documentation](README.fr.md) est le point d’entrée pour les lecteurs
francophones. En cas de divergence, la page anglaise fait foi.

## Ce qui est traduit

Les versions françaises couvrent le parcours dont un utilisateur, un partenaire ou un contributeur a le plus
besoin :

- installation, démarrage rapide, plateformes, dépannage et référence CLI ;
- architecture, intégration d’un appareil et principaux guides d’appareils ;
- confidentialité, permissions, modèle de menaces, licences et support ;
- tous les tutoriels, toutes les pages d’accueil partenaires et les guides d’intégration générés.

Une page n’est considérée comme traduite que si elle possède un fichier `.fr.md` dans le même dossier, les mêmes
niveaux de titres, le même nombre de blocs de code, un bandeau français/anglais et aucun lien local cassé. Le
[manifeste de traduction](translations.json) est la liste lisible par machine ; `python -m dev.check_docs` la
vérifie.

## Ce qui reste en anglais

Certains contenus restent volontairement en anglais :

- **Données générées :** [HARDWARE_TEST_MATRIX.md](HARDWARE_TEST_MATRIX.md) est généré depuis le registre de
  preuves ; le traduire à la main casserait sa provenance. Son rôle est expliqué en français dans l’[index de la
  documentation](README.fr.md) et dans un [guide de lecture](HARDWARE_TEST_MATRIX_GUIDE.fr.md).
- **Historique des versions :** `CHANGELOG.md` est un enregistrement chronologique conservé en anglais ; `CHANGELOG.fr.md` en donne un résumé français des changements récents. Le journal complet reste la source de vérité.
- **Matériel historique et preuves :** archives, audits, reçus de benchmarks et registres de preuves conservent
  leurs octets et références d’origine. Ce sont des traces de provenance, pas des instructions actuelles.
- **Contrats lisibles par machine :** OpenAPI, schémas JSON et identifiants de protocole restent en anglais.
- **Dossiers techniques tiers et partenaires :** l’index des partenaires est traduit ; les dossiers techniques
  approfondis gardent leur langue et leurs liens d’origine.

Ces pages restent accessibles depuis l’index français avec une description en français. Si une page devient de la
documentation utilisateur actuelle, elle doit recevoir une version française dans le même changement.

## Règles pour une page nouvelle ou modifiée

1. Écrire d’abord la page anglaise ; c’est la source de vérité.
2. Ajouter ou mettre à jour le fichier `.fr.md` correspondant en conservant les mêmes niveaux de titres et le même
   nombre de blocs de code.
3. Placer ce bandeau en tête de la page française :

   ```text
   > **Français** · [English](PAGE.md)
   > Version française. En cas d’écart, la version anglaise fait foi.
   ```

4. Ajouter la page française à [translations.json](translations.json) et à l’index français lorsqu’il s’agit d’une
   nouvelle entrée.
5. Lancer :

   ```sh
   python -m dev.check_docs
   python -m unittest -v tests.unit.test_docs_bilingual
   ```

6. Ne pas traduire les commandes, options, noms de champs d’API, identifiants de code, noms de produits ou URL.
   Traduire l’explication autour.

## Textes juridiques

Les traductions françaises de [CLA](CLA.fr.md), [GDPR](GDPR.fr.md) et [LICENSING](LICENSING.fr.md) sont fournies
pour comprendre. Le texte anglais reste la version contraignante ; une traduction ne crée jamais un droit ou une
obligation juridique différente.

## Pourquoi l’anglais reste la langue par défaut

L’anglais maintient une source canonique unique pour la revue de code, les rapports de problèmes, les releases et
les contributeurs externes. Les lecteurs francophones disposent d’un point d’entrée complet et de la traduction
des guides qu’ils utilisent, sans diviser la vérité technique en deux versions concurrentes. C’est un choix
délibéré, et non une affirmation que le français serait secondaire pour les utilisateurs.
