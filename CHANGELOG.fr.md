> **Français** · [English](CHANGELOG.md)
> Résumé de lecture. Le journal chronologique complet en anglais fait foi.

# Résumé du journal des modifications

Le [journal complet](CHANGELOG.md) est conservé en anglais : c’est un enregistrement chronologique de toutes les
versions, avec les liens et les références d’origine. Cette page donne aux lecteurs francophones les changements
récents et le chemin vers le détail, sans réécrire l’historique.

Le journal complet reste la source de vérité. Pour les changements de fond, consultez aussi le
[README français](README.fr.md), l’[index de la documentation](docs/README.fr.md) et la
[feuille de route](ROADMAP.fr.md).

## Décembre 2026

- `2026-12-10 20:03` **Qualité de l'air : d'autres plaintes familières sont comprises.** L'intention `stuffy` répond maintenant à « L'air est confiné », « Ça manque d'air », « Does it smell damp? » et « The room needs air », ainsi qu'aux mots damp, moist, mouldy et « needs air ». Avant, la question sur l'humidité recevait la réponse d'action (« rien à faire ») et la phrase sur le besoin d'air recevait la réponse d'état (« laissez la pièce comme elle est ») ; les deux disent maintenant ce que le capteur ne sent pas, donnent le niveau mesuré et conseillent d'aérer. Le corpus partagé passe de 96 à 100 formulations, avec un test ciblé des quatre nouvelles phrases. [Guide](docs/AIR_QUALITY.fr.md) · [Tests](tests/unit/test_airquality_qa.py)
- `2026-12-10 19:52` **Qualité de l'air : une odeur de gaz reçoit une consigne de sécurité.** Une nouvelle intention `gas` répond à « Ça sent le gaz », « Il y a une odeur de gaz », « Fuite de gaz », « I smell gas » ou « There is a gas leak » avant toute autre intention, même quand le capteur est hors ligne. La réponse dit de sortir, de ne pas toucher aux interrupteurs ni aux flammes et de ne pas téléphoner à l'intérieur, puis d'appeler les secours (18 ou 112) depuis dehors ; elle dit clairement que le capteur ne mesure pas le gaz et ne donne aucune mesure de l'air. Le corpus partagé passe de 88 à 96 formulations ; le banc accepte les numéros d'urgence pour cette seule intention. [Guide](docs/AIR_QUALITY.fr.md) · [Tests](tests/unit/test_airquality_qa.py)
- `2026-12-10 18:10` **Qualité de l'air : les plaintes familières sont comprises.** Une nouvelle intention `stuffy` répond à « Ça sent le renfermé », « On étouffe ici », « C'est étouffant », « Is the room stuffy? », « The room smells musty » ou « The air is stale ». Elle dit que le capteur ne mesure pas les odeurs, donne le niveau mesuré et conseille d'aérer ; en danger, elle dit de sortir prendre l'air. Une fumée de cigarette reste dans la réponse particules, qui ajoute désormais une réserve quand le capteur n'en voit pas. Le corpus partagé passe de 65 à 88 formulations. [Guide](docs/AIR_QUALITY.fr.md)

- `2026-12-10 17:30` **Qualité de l'air : une seule liste de questions pour le test et le banc en direct.** Les 68 questions vivent une seule fois dans `src/airquality_phrases.py` ; le test unitaire vérifie chaque intention et chaque réponse, et le banc en direct pose les mêmes phrases par l'API et vérifie aussi l'intention, donc les deux corpus ne peuvent plus diverger. [Corpus](src/airquality_phrases.py) · [Banc](scripts/verify/airquality_ask_bench.py)
- `2026-12-10 17:20` **Qualité de l'air : la voix coupée n'a qu'un seul écrivain et les noms de voix restent neutres.** Le bouton de la barre du haut n'écrit plus la clé stockée avant `setVoice()`, donc le choix gardé et l'audio ne peuvent plus se contredire ; les noms Piper perdent leur locale, donc la ligne d'état anglaise n'affiche plus "Siwis (français, France)" ; la ligne What's new de ce travail ne décrit que la fonction.
- `2026-12-10 16:56` **Qualité de l'air : une source pour les phrases, un propriétaire pour la langue.** `airquality.threshold_examples()` écrit les trois phrases d'exemple avec le même `evaluate()` qu'une alerte réelle ; `GET /api/airquality` les renvoie dans `examples` et la table de la page les affiche au lieu de recopier le texte. Le guide décrit les phrases en mots, et un test échoue si une phrase exacte y revient. La langue de la voix du PC est celle de l'interface (FR / EN en haut) : le serveur ne stocke plus `lang`, le téléphone reçoit `text_fr` et `text_en` et choisit la sienne. [Guide](docs/AIR_QUALITY.fr.md) · [Tests](tests/unit/test_airquality.py)
- `2026-12-10 16:36` **Qualité de l'air : bouton pour couper la voix et antispam de cinq minutes.** La page a un bouton **Couper la voix** au-dessus du bandeau, et la barre du haut montre le même bouton sur toutes les pages quand la voix est active : une pression coupe la voix du PC et arrête la phrase en cours, la suivante la rallume. `repeat_s` vaut 300 s par défaut et reste entre 300 et 3600 s, donc une alerte qui dure est dite au plus une fois toutes les cinq minutes ; le danger parle tout de suite. [Guide](docs/AIR_QUALITY.fr.md) · [Tests](tests/unit/test_airquality.py)
- 🔧 **Page Qualité de l'air : ses styles survivent à une reconstruction du thème.** Une reconstruction de `src/ui/theme/app.css` avait supprimé toutes les règles `.air-*` : le bandeau perdait sa boîte, les mesures leur grille et le champ de question rétrécissait ; les règles vivent maintenant dans la source du thème. Le bandeau garde son titre au-dessus de sa phrase et ne répète plus « alerte » ; un relevé partiel dit **Relevé partiel** au lieu d'un faux feu vert ; l'intervalle de lecture et les messages d'enregistrement sont en français sur la page française ; les tailles de voix s'écrivent en Mo en français et en MB en anglais. [Page](src/ui/airquality.js) · [Thème](src/ui/theme/app.css)
- `2026-12-10 16:30` **Qualité de l'air : des réponses en mots, en français et en anglais.** La page Air quality répond à des questions comme « Quelle est la qualité de l'air ? », « Y a-t-il des particules ? » ou « Faut-il aérer ? » par bon, moyen ou mauvais et l'action à faire, sans chiffres ; seule une question directe sur les seuils les donne. Compréhension locale et déterministe, sans modèle ni cloud ; 65 formulations sont testées dans `tests/unit/test_airquality_qa.py`, et la réponse est dite avec la même voix locale quand elle est active. Un banc en direct, [scripts/verify/airquality_ask_bench.py](scripts/verify/airquality_ask_bench.py), pose 24 questions par l'API locale et échoue sur un chiffre que la question ne demandait pas. [Guide](docs/AIR_QUALITY.fr.md)
- `2026-12-10 16:20` **Qualité de l'air dite à voix haute (AirGradient ONE).** La page Air quality lit l'AirGradient ONE sur le réseau local et dit une phrase au-delà de 500 µg/m³ de PM2.5, de 1500 ppm de CO2 et à partir de 1800 ppm de CO2 ; voix Piper locale (voix Windows en secours, voix du navigateur en dernier recours), curseur de volume, interrupteur sur le PC et dans le Companion 0.38.0. Lecture seule : rien ne part vers un cloud. [Guide](docs/AIR_QUALITY.fr.md)
- `2026-12-10 12:40` **AirGradient — AirGradient ONE (`I-9PSL-DE_kit`) : intégration locale native et preuve matérielle réelle.** Découverte mDNS `_airgradient._tcp`, adaptateur REST local `airgradient_one` (lecture seule par défaut, pseudonymisation du numéro de série, filtrage sentinelles `-1`/`-3`, `POLICY` stricte, réglages opt-in réversibles + Undo, parseur MQTT hors ligne), émulateur, ingest, primitives runtime, doc pinouts/optimisations et banc `airgradient_bench.py`. Vérifié sur matériel réel `I-9PSL-DE` (`fw 3.3.9`, `387/387` reqs HTTP `0` erreur p50 `23.7 ms`, UART passif `20` lignes, `led_bar_test` + Undo exact ; `SHT40`/`SGP41` absents du colis `#AG-ENRWY`). [Partenaire](docs/partners/AIRGRADIENT.fr.md) · [Preuves](docs/evidence/airgradient-one-10dec.md)
- `2026-12-09 13:25` **Heltec Automation — Heltec WiFi LoRa 32 V4R8 (LoRa 868 MHz + préréglage Meshtastic EU868).** Vérification matérielle réelle sur la [Heltec WiFi LoRa 32 V4](https://heltec.org/project/wifi-lora-32-v4/) (`V4R8`) de [Heltec Automation](https://heltec.cn/) en double transport USB (`COM13`) et Wi-Fi STA TCP `v5 sealed` (`X25519 + HKDF-SHA256 + XChaCha20-Poly1305`), avec contrôle radio 868 MHz `SX1262` + FEM `KCT8103L`, préréglage RF Meshtastic EU868 LongFast (`869.525 MHz SF11 BW250`, mot de synchro `0x24B4`) et utilitaires d’en-tête OTA 16 octets ; ajout de `heltec_lora_emulator`, `heltec_lora_ingest`, du tutoriel débutant `07` et de `TECHNICAL_FEEDBACK.md` pour la R&D Heltec. Statut : Jour 1 sur >=2 jours UTC vérifié sur matériel réel ; la réception OTA sur un second nœud 868 MHz attend l’extension du banc. [Partenaire](docs/partners/HELTEC.fr.md) · [Tutoriel 07](docs/tutorials/07-heltec-wifi-lora-v4.fr.md)
- **9 décembre — contrôle permanent du dossier partenaire.** `scripts/check_partner_pack.py` vérifie chaque fichier de `docs/partners/sellable/`, les liens et ancres Markdown, les prix et options canoniques, les compteurs de preuves 49/39/7/3, les 25 articles du contrat, les 15 articles du DPA et ses annexes A-D, ainsi que les mentions d’entité, de licence et de sécurité. Le test `tests/unit/test_partner_pack.py` et la CI Windows/Linux/macOS l’exécutent. [Contrôle](scripts/check_partner_pack.py) · [Test](tests/unit/test_partner_pack.py).
- **9 décembre — assets du site générés et vérifiés.** `scripts/site/build_assets.py` rend la plaquette PDF et l’image sociale depuis `site/brief.html` et `site/social.html`, puis marque chaque fichier avec l’empreinte SHA-256 de sa source. Les contrôles refusent aussi l’ancienne promesse « from other brands » et les autres promesses trop larges ; les tests PDF et image sociale sont dans `tests/unit/test_site.py`. La CI déploie les fichiers générés, pas les copies commitées. [Générateur PDF](scripts/site/build_brief.py) · [Générateur image](scripts/site/build_social.py) · [Contrôles](scripts/site/check_brief.py).
- **9 décembre — chiffres de preuve générés.** Le build du site remplit désormais les chiffres publics et la plaquette partenaire depuis `docs/DEVICE_EVIDENCE.json` ; la plaquette construite est rendue en PDF avec Playwright, sans recopie manuelle des chiffres.
- **9 décembre — tableau d’installation.** Les versions de Python et la présence du modèle entraîné viennent maintenant de `docs/INSTALL_FACTS.json` ; le build du site rend les cellules du tableau depuis cette source et un contrôle vérifie les blocs générés des deux README. [Source](docs/INSTALL_FACTS.json) · [Générateur](scripts/site/install_facts.py).
- **8 décembre — Tuya local.** Nouveau guide bilingue sur le profil DP actuel, la capture sûre d’un dump `status()`,
  les étapes d’ajout d’un modèle inconnu et les limites de compatibilité. [Guide](docs/TUYA_LOCAL.fr.md).
- **8 décembre — registre de preuves.** Les métriques publiques indiquent 49 entrées vérifiées : 39 en matériel réel,
  7 en VM et 3 en émulateurs officiels. Les limites connues EN/FR, le chiffre du site, la plaquette partenaire (HTML/PDF) et la matrice concordent ; la page compatibilité, la plaquette et la documentation partenaire ENGO présentent désormais la paire comme matériel réel et non comme matériel en attente, et la CI
  exécute désormais `python -m dev.device_registry --check` avant les tests.
- **8 décembre — documentation bilingue.** Un index français, une politique de langue, 99 paires
  anglais/français, un contrôle automatique des liens, des ancres, de l’encodage et des valeurs par défaut
  anglaises, et des guides de lecture pour la matrice matérielle et l’historique. [Index](docs/README.fr.md) ·
  [Politique](docs/LANGUAGE.fr.md).
- **7 décembre — SSK DK204.** Mesures Windows UASP et Linux `usbip` sur la station dual-bay réelle, audit
  SHA-256 et SCSI VPD/BOS ; les tests `uas` natifs, Gen 2 et le clonage hors ligne restent prévus.
- **6 décembre — sécurité et CrowPanel.** Liaison v5 chiffrée par défaut, pont Wi-Fi CrowPanel protégé par jeton,
  limitation des clients lents, contrôle CLA ; Companion 0.37 et audio PC vers le téléphone.
- **5 décembre — CrowPanel Advance 4.3.** Écran tactile OpenBridge sur matériel réel, jusqu’à 8 tuiles, liens
  USB et Wi-Fi, dialogue d’approbation et audio.
- **4 décembre — voix sans PC et interopérabilité.** NLU téléphone à 184/184 sur le test gelé, matrice de
  100 appareils simulés, et durcissement des transactions.

## Novembre 2026

- **30 novembre — licence GNU AGPL-3.0**, avec licence commerciale pour les entreprises qui ne peuvent pas
  suivre l’AGPL ; le kit d’intégration reste Apache 2.0.
- **28 novembre — Companion layout v3.** Pages, sections, thèmes, interrupteurs et curseurs ; édition sur le
  téléphone et mises à jour signées.
- **27 novembre — ENGO 3 sur Wear OS et liens téléphone**, avec les mesures de latence et les limites du firmware.
- **24–26 novembre — partenaires et lunettes.** Elecrow, Heltec, AirGradient, ENGO 3 réelle, écrans industriels
  et checklists de preuve.

## Plus ancien

Les versions 0.5.0 et antérieures, les résultats du hackathon Meta AI et les preuves d’origine sont dans le
[journal complet](CHANGELOG.md) et dans l’[historique du README](docs/archive/README_HISTORY.md) (anglais).

## Voir aussi

- [Nouveautés du README](README.fr.md#nouveautés) : les cinq entrées les plus récentes.
- [Journal complet en anglais](CHANGELOG.md) : la source de vérité, avec tous les liens.
- [Politique de langue](docs/LANGUAGE.fr.md) : pourquoi ce journal reste en anglais.
