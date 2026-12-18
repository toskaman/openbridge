-- E:\Hackatons\OpenBridge\OpenBridge\docs\MONETISATION.md

# OpenBridge — monétisation, développement, tests et publicité

> 🇫🇷 Document de travail en français. Vérifié sur le clone local du dépôt
> `https://github.com/toskaman/openbridge.git`, branche
> `feat/media-discovery-interop-tests`, commit `da24a05b7` du 2026-12-14
> (« docs(bench): ChinaPC W6 field protocol… »), arbre de travail sale
> (57 fichiers modifiés non commités au moment de la vérification).
> Ce document remplace le brouillon précédent (« Check mon projet OpenBridge
> sur GitHub, et dis-moi comment faire de l'argent avec ») : tout ce qui y
> était faux ou déjà fait est corrigé ici, avec la preuve dans le repo.

## 0. Corrections par rapport au brouillon précédent

| Affirmation du brouillon | Réalité vérifiée dans le repo |
|---|---|
| « Licence contradictoire AGPL-3.0 vs PolyForm Strict 1.0, à uniformiser d'urgence » | Dans le repo, tout est déjà aligné : `LICENSE` = GNU AGPL-3.0, `pyproject.toml` = `AGPL-3.0-only`, badge et pied de `README.md` = AGPL-3.0, `docs/LICENSING.md` explicite depuis le 30 novembre 2026. Aucune mention PolyForm trouvée dans le repo. Reste uniquement à vérifier la bio publique GitHub hors repo : si elle dit encore PolyForm, c'est là qu'il faut corriger. |
| « Créer un fichier COMMERCIAL_LICENSE.md et un CLA » | Déjà faits. Licence commerciale : `docs/partners/PARTNER_LICENSE.md` (term sheet) + `docs/LICENSING.md` + grille `docs/partners/PLANS.md`. CLA : `docs/CLA.md` (Signed-off-by + droit de relicence commerciale), contrôlé en CI par `dev/check_cla.py`. Ne pas recréer de nouveaux fichiers concurrentiels. |
| « Dual-licensing : 2 000 € – 15 000 € / contrat » | Grille publique déjà affichée dans `PLANS.md` et le dossier `docs/partners/sellable/` : **Pilot 7 500 € HT**, **Partner 14 900 € HT/an**, **OEM 39 900 € HT/an** jusqu'à 25 000 unités, puis **0,40 € HT/unité**. Le dossier sellable contient PRICING, CONTRACT, ORDER_FORM, DPA, SLA, SECURITY, ENTITY. Toute communication commerciale doit utiliser ces prix, pas ceux du brouillon. |
| « Intégrations sponsorisées : 500 € – 2 500 € / matériel » | Sous-évalué par rapport à ta grille. Le programme partenaire actuel demande du matériel à garder + un contact technique, et l'intégration maintenue + émulateur + tests à chaque version font partie du plan Partner. Si tu factures une intégration à la pièce, aligne-la sur le Pilot (7 500 € HT), pas sur 800–2 000 €. |
| « Pack Pro B2C 29 € – 49 € à vie » | Aucun prix B2C de ce type dans le repo. Le mécanisme d'édition existe (`src/runtime/edition.py` : community / pro / enterprise / oem / full / demo, licence signée prioritaire), mais la grille publique est 100 % B2B. Décision à prendre avant tout prix affiché : soit B2B uniquement (cohérent avec PLANS), soit ajout explicite d'une édition personnelle. Ne rien publier avant cette décision. |
| « Installeur 1-clic inexistant, pip partout » | Largement fait : simulation sans installation dans le navigateur (`site/try.html`), démo offline `python -m src.cli demo`, installation en une commande Windows (PowerShell), Linux/macOS (sh) et Docker GHCR, zip Windows ~15 Mo avec Python inclus et SHA-256 vérifié, téléchargements en édition « demo » (modèles publics uniquement). Installateurs testés en CI (`.github/workflows/install.yml`, `cleanroom.yml`, `scripts/verify/clean_install_check.py`). |
| « Appairage QR code à créer » | Déjà livré : « QR-code pairing … shipped (Companion 0.17) » dans `docs/ROADMAP.md`, et pairing CPace livré (Companion 0.13.0, refus du legacy PBKDF2 par défaut). Reste un test parc réel TV/montre, pas un développement. |
| « Auto-découverte LAN (mDNS/SSDP) à créer en P0 » | Déjà là pour l'essentiel : découverte SSDP/mDNS (Cast/DLNA), auto-publicité NSD du Companion sur le LAN, sonde lecture seule automatique après découverte (« shipped » dans ROADMAP). La partie « wizard guidé cases à cocher » reste à vérifier dans l'UI actuelle avant de la vendre comme nouveauté. |
| « Filmer la démo TV + aspirateur, le refus, la montre » | Déjà filmé et publié : film officiel 3 min, démo 3 min en une prise, GIFs réels TV-aspirateur / montre-créée-des-boutons-TV / refus dans `README.md` et `docs/assets/readme/`. Les vidéos à tourner sont les manques listés en §8, pas celles-ci. |
| « Laisse tourner 72 h, crée un script de soak » | Scripts déjà présents : `scripts/verify/nightly_soak.py`, `newuser_2000.py` (40 Ko), `cleanroom_capture.py`, banc W6 avec batteries chaos/fuzz récentes (commits du 2026-12-14). Manquant réel : planification du bench matériel nocturne (« script shipped, schedule next ») et soak 24 h BridgeWindows signalé manquant dans `docs/KNOWN_LIMITATIONS.md`. |

## 1. Ce qui a vraiment de la valeur commerciale

Trois briques, toutes prouvables avec des preuves dans le repo :

1. **L'exécution sécurisée et vérifiée.** Allowlists codées en dur, consentement
   avant action, relecture d'état après action (read-back), Undo exact pour les
   réglages. C'est l'argument n°1 pour un fabricant ou un intégrateur : brancher
   une IA sur du matériel réel sans transformer chaque erreur de modèle en
   incident. Le repo le formalise : refus des serrures, portes de garage et
   alarmes quelle que soit la sortie du modèle, journal d'audit, refus des
   réponses-modèle qui mélangent proposition et patch (`tests/forge/test_model_refusal.py`).
2. **Les contrôles générés à la volée, multi-écrans.** « Mets les boutons de
   l'aspirateur sur la TV » : création de contrôles sur TV, montre, téléphone,
   lunettes et écrans ESP32/CrowPanel depuis une phrase, sans dashboard à
   construire. C'est la démo qui se comprend en 10 secondes.
3. **L'empreinte légère et locale.** Cœur en bibliothèque standard Python
   uniquement (`dependencies = []` dans `pyproject.toml`), binaire/zip Windows
   ~15 Mo avec Python inclus, 100 % local par défaut, tourne sur du matériel
   modeste (le banc de référence actuel est un ChinaPC W6). Ni cloud obligatoire,
   ni compte, ni abonnement.

Preuves à citer en vente (ne jamais sur-vendre au-delà) :

- 58 entrées au registre de preuves `docs/DEVICE_EVIDENCE.json` :
  48 sur matériel réel, 7 en VM invitées complètes, 3 sur émulateurs officiels.
  Les émulateurs ne sont jamais comptés comme preuves matérielles.
- 13 appareils listés dans le tableau README avec leur statut réel.
- 9 partenaires affichés dans le README : ENGO, ActiveLook (Microoled),
  Heltec, Elecrow, AirGradient, ChinaPC, SSK, Sawatell, Kalea Informatique.
- Une limite honnête à connaître avant la pub : le petit modèle local est
  faible en planification (53 % sur le banc interne, contre 87 % pour le gros
  modèle externe et 90 % pour des règles simples sur le même banc étroit).
  L'argument de vente n'est donc pas « l'IA comprend tout », c'est
  « même quand le modèle se trompe, le système refuse, vérifie et peut annuler ».

## 2. Les 4 pistes pour faire de l'argent (alignées sur la grille réelle)

### 2.1 Licence commerciale / OEM (levier B2B principal, déjà en place)

- **Base légale déjà écrite** : cœur AGPL-3.0-only ; kit d'intégration
  (`src/partner_kit.py` et fichiers générés par `openbridge partner new`)
  Apache-2.0 ; code du partenaire = le sien. Une entreprise qui diffuse le cœur
  en produit fermé doit soit publier ses modifications sous AGPL, soit prendre
  la licence commerciale.
- **Grille publique** (`docs/partners/PLANS.md`, dossier sellable) :
  Pilot 7 500 € HT · Partner 14 900 € HT/an · OEM 39 900 € HT/an
  (≤ 25 000 unités) puis 0,40 € HT/unité. Le Pilot est la porte d'entrée
  « intégration + émulateur + tests + rapport » pour un premier appareil.
- **À faire, pas à recréer** : faire relire le term sheet et les contrats par
  un juriste avant signature (les docs le disent déjà), ajouter un lien visible
  « Commercial licensing & hardware partnerships » en haut du README pointant
  vers `docs/partners/PLANS.md` et `info@lepcpro.fr` (déjà présent plus bas,
  section « For device makers »), et garder prix et promesses identiques partout.
- **Cibles** : fabricants d'écrans domotiques et de panneaux tactiles (le
  CrowPanel d'Elecrow est déjà sur le banc), mini-PC et passerelles (ChinaPC
  W6), lunettes/HUD (ENGO, ActiveLook), capteurs (AirGradient), dongles Zigbee.
  Délai réaliste avant premier euro : 2–6 mois de cycle commercial B2B.

### 2.2 Intégrations constructeurs facturées (cash le plus rapide)

Tu travailles déjà avec du matériel partenaire (Elecrow CrowPanel, Heltec
WiFi LoRa 32 V4, AirGradient ONE, ChinaPC W6 + Sonoff ZBDongle-E, ENGO 3).
L'offre à vendre, adossée au plan Partner :

- pilote cadré (périmètre + modèle d'appareil nommés, matériel donné ou prêté
  de façon permanente — jamais de prêt à durée limitée, règle déjà écrite
  dans le term sheet) ;
- livrables : adaptateur maintenu, émulateur de l'appareil, suite de tests
  exécutée à chaque version, rapport de compatibilité public avec preuves,
  badge « Verified by OpenBridge » seulement si les critères sont remplis ;
- services à la carte déjà décrits (`PLANS.md`) : audit API/SDK, modèle vocal
  entraîné sur les noms de produits du partenaire, pack de skills, benchmark
  neutre, co-marketing (animation + vidéo de démo).

Vendre à partir du dossier sellable existant. Ne plus proposer d'intégration
« contre un échantillon gratuit » sans périmètre écrit : l'échantillon sans
contrat = test communautaire sans délai garanti, et dis-le noir sur blanc.

### 2.3 Box « plug & play » + installation (particuliers)

Argument : 95 % des gens adorent le concept mais ne lanceront jamais un
`git clone`. Offre en deux étages :

- **Matériel** : mini-PC compact type W6/N100 ou pack mini-PC + écran tactile,
  pré-flashé, branchement Ethernet, prêt à lier au téléphone par QR code.
  Marge visée du brouillon : 60–150 €/vente. Aujourd'hui ce produit n'existe
  pas encore physiquement : il dépend de §4 (image flashable) et d'un statut
  W6 clarifié (voir §7).
- **Service** : installation/configuration à distance (79–149 € visés :
  Home Assistant, TV, montre, objets existants), avec la même promesse que le
  produit : zéro terminal pour le client, tout est fait par toi pendant la
  session, et le client repart avec un bouton « Annuler » visible.

### 2.4 Open-core / édition personnelle (phase 2, décision préalable)

L'existant : édition « demo » publique (modèles publics uniquement, jamais le
modèle entraîné `openbridge-intent`) vs édition « full » depuis les sources
(modèle propre s'il est installé, non fourni). Le brouillon proposait un pack
à vie à 29–49 € (1-clic signé, compagnons sans ADB, sync multi-sites).

Position recommandée vu l'état réel : **ne pas lancer de prix B2C maintenant**.
La grille B2B est déjà publiée et premium ; un pack à 29 € affiché en même
temps brouille le message et crée une attente de support individuel. Si tu
veux quand même une offre grand public plus tard, tranche d'abord :

1. ce qui reste en AGPL gratuit (cœur, CLI, drivers communautaires) ;
2. ce qui passe en édition payante (installeur signé, compagnons sans ADB,
   packs pré-testés, multi-sites) — en réutilisant `src/runtime/edition.py` ;
3. paiement unique plutôt qu'abonnement (conversion meilleure chez les makers) ;
4. un canal de support borné (sinon le « à vie » devient un passif).

## 3. Ce que veulent vraiment ceux qui n'y connaissent rien

Un non-technicien ne veut pas « un pont local-first avec bus et allowlists ».
Il veut que ça marche comme une enceinte connectée, sans jamais ouvrir un
terminal. Ses attentes, confrontées à l'existant :

- **Zéro configuration réseau.** Pas d'IP à taper, pas de port à ouvrir, pas de
  YAML à éditer : découverte automatique. Déjà largement vrai (mDNS/SSDP/NSD,
  probe automatique après découverte). À finir : le premier lancement doit
  proposer les appareils trouvés en cases à cocher, pas une page blanche.
- **Un seul bouton « Annuler » visible partout.** La peur n°1 : « casser un
  truc » ou déclencher une action par erreur. Ton Undo exact est l'argument
  psychologique central — mais attention à l'honnêteté : un one-shot
  (démarrer l'aspirateur, exécuter une commande PC) ne s'annule pas, seuls les
  réglages s'annulent exactement. Le dire simplement, dès l'UI.
- **Un résultat en moins de 3 minutes.** Brancher → scanner un QR code →
  voir un bouton apparaître et fonctionner. Le QR pairing est livré ;
  chronomètre-le en vidéo sur machine vierge (voir §6).
- **« Zéro cloud » expliqué simplement.** Pas « souveraineté des données » :
  « si ta box internet coupe, ta maison continue de répondre ».
- **Zéro maintenance.** Redémarrage après coupure de courant, mise à jour en
  un clic, logs qui ne remplissent pas le disque (voir §5 et §7). Aucune
  télémétrie par défaut : l'afficher dans le README, c'est un argument de
  vente direct auprès des self-hosters.

## 4. Simplifier l'installation : fait vs reste à faire

### Déjà fait (à vendre comme tel)

- **Simulation navigateur sans installation** : `try.html` sur le site,
  aucun modèle, aucun appareil. C'est le « tester avant d'acheter ».
- **Démo offline** : `python -m src.cli demo`, sans appareils requis.
- **Installation en une commande** (édition demo) : PowerShell Windows,
  `install.sh` Linux/macOS, Docker `ghcr.io/toskaman/openbridge:latest`,
  zip Windows ~15 Mo Python inclus, somme SHA-256 vérifiée par l'installeur,
  aucun droit administrateur requis.
- **Appairage par QR code** (Companion 0.17) et pairing sécurisé CPace :
  plus de code à taper pour lier téléphone/TV/montre.
- **Vérification propre machine** : CI `install.yml` + `cleanroom.yml`,
  `scripts/verify/clean_install_check.py`, captures d'écran via navigateur.

### Reste à faire (dans l'ordre pour un non-tech)

1. **Installeur natif signé** (.exe/.pkg, icône, raccourcis, démarrage auto) :
   aujourd'hui on distribue un script et un zip. Un script copié-collé reste
   intimidant et déclenche les alertes antivirus/SmartScreen. C'est LE
   prochain verrou grand public.
2. **Image flashable mini-PC / Raspberry Pi** (.img/.iso pour BalenaEtcher ou
   Rufus) : brancher en Ethernet, QR code affiché à l'écran. Indispensable
   pour vendre la box §2.3. N'existe pas encore.
3. **Onboarding guidé en 3 écrans** : scan LAN → « quels appareils veux-tu
   contrôler ? » (cases) → test d'une action simple en direct. À vérifier
   dans l'UI actuelle ce qui existe déjà avant de le (re)développer.
4. **Mode simulation/demo sans matériel** : déjà vrai côté navigateur et
   CLI demo ; à brancher dans l'assistant d'installation pour les sceptiques.
5. **Vrai désinstalleur** : **fait le 2026-12-18** — `scripts/install/uninstall.ps1`
   et `uninstall.sh` retirent le dossier d'application, le raccourci ou les
   lanceurs et l'entrée du PATH, refusent les chemins dangereux ou sans
   marqueur OpenBridge, et gardent les données sauf purge explicite
   (`OB_PURGE_DATA=1` / `--purge-data`). Testés sur fausse installation
   (Windows réel ; POSIX sous Git Bash, pas sur hôte Linux/macOS réel).
6. **Mise à jour en un clic visible** : les releases GitHub existent
   (versions signées du Companion, workflow `companion-release.yml`) ;
   l'update PC doit être un bouton dans l'UI, pas une réinstallation manuelle.

## 5. Features à développer et points à pousser

Statuts vérifiés le 2026-12-18 sur le clone. « Fait » = écrit et documenté
comme livré dans le repo ; « gap » = non trouvé dans la documentation
vérifiée, à reconfirmer dans le code avant de le coder.

| Priorité | Feature | Statut vérifié | Pourquoi c'est critique |
|---|---|---|---|
| P0 | Backup / Restore 1-clic de toute la config (appareils, règles, consentements) en un fichier d'export/import | **Fait le 2026-12-18** : `openbridge backup` / `openbridge restore` (`src/runtime/config_backup.py`), zip unique à manifeste SHA-256, consentement lié à l'aperçu, snapshot pré-restauration et rollback. Limite assumée : les fichiers au nom secret (clé de coffre, jetons, PSK) ne sont jamais exportés — les appairages du coffre OS peuvent être à refaire sur une autre machine | Sans export, changer de mini-PC = tout recommencer. Bloquant pour vendre une box. |
| P0 | Interface web de statut lisible (vert/rouge, historique d'actions, bouton Undo) | Partiel : UI complète existe (command center, session « Finish session »), la lisibilité « d'un coup d'œil » pour non-tech est à auditer | C'est l'écran que voient les débutants et les prospects en démo. |
| P0 | Rotation des logs avec plafond strict | **Fait le 2026-12-18** : le serveur copie stdout/stderr dans `logs/openbridge.log` avec RotatingFileHandler plafonné à 10 Mo × 5 (50 Mo), réglable par env, désactivable par `OPENBRIDGE_LOG=0` (`src/runtime/rotating_log.py`, branché dans `owner_server`) | Un log non borné remplit le disque d'un mini-PC en quelques mois : bug n°1 en production. |
| P0 | Figer la version et nettoyer les incohérences de versions citées (voir §7) | À faire avant toute pub | Un prospect qui trouve trois numéros de Companion différents dans la même doc perd confiance. |
| P1 | Profils de permission nommés (Admin / Famille / Invité-Enfant) | **En cours dans l'arbre non commité du propriétaire** (découvert le 2026-12-18) : `src/runtime/rbac.py` + `tests/runtime/test_enterprise_rbac_audit_fleet.py` existent en fichiers non suivis. À finir et committer avant de le vendre | Empêche un enfant/invité de toucher chauffage, box, serrures. Argument famille et location saisonnière. |
| P1 | Déclencheurs vocaux mains libres en local (wake-word) | STT local déjà mesuré sur parole française réelle (WER moyen 0,348, faster-whisper) ; TTS via piper en optionnel. **En cours dans l'arbre non commité** : `src/ai/wake_word.py` et `src/ai/vad.py` existent en fichiers non suivis | C'est l'« effet magique » sans bouton appuyé. Attention CPU/RAM : admission VRAM déjà gérée, ajouter un budget d'écoute. |
| P1 | Mode dégradé explicite quand un appareil ne répond plus | Partiellement fait : refus honnête sur état périmé, relais DOZING → hors ligne sans faux succès, pas de retry automatique après résultat incertain | L'UI doit le dire en français clair (« pas de réponse, rien n'a été envoyé »), pas un code d'erreur. |
| P1 | Appairage TV/montre par QR sur tout le parc | QR livré côté Companion ; la limite documentée dit que TV et montre attendent encore la réinstallation du Companion à jour | Un prospect teste sur SA montre : si l'appairage échoue, la démo meurt. |
| P2 | SDK / template driver documenté pour fabricants | **Fait** : kit `openbridge partner new` (adaptateur + émulateur + tests générés, Apache-2.0) + guide INTEGRATE_YOUR_DEVICE + page « Try it in 5 minutes » | C'est l'outil de vente B2B : le fabricant repart avec une intégration qui tourne. |
| P2 | Journal d'audit exportable et vérifiable (qui, quand, quoi, résultat, vérifié ou non) | Journal des invocations et historique existent ; l'export « preuve » pour intégrateur est à formaliser | Indispensable pros/intégrateurs, utile en litige « l'IA a fait quoi ? ». |
| P2 | Apple (iOS/macOS Swift), Tizen/webOS TV, Cast/DLNA sur récepteur réel | Roadmap : prévus ; Cast/DLNA vérifié sur émulateurs filaires, run sur vrai récepteur en attente | Élargit le marché addressable, mais après le matériel déjà sur le banc. |
| P2 | Contrôleur Matter natif | Non implémenté (documenté) : Matter/Thread/Zigbee passent par Home Assistant | À ne jamais promettre en pub tant que le host physique HA n'est pas prouvé (voir §6-§7). |

À ne pas développer avant le reste : tout nouveau canal (nouveau type
d'écran, nouvelle marque) tant que backup, installation signée et profils
ne sont pas en place. Chaque canal ajoute du support, pas du revenu.

## 6. Les grands tests à faire (plan de torture)

État actuel au 2026-12-18 : **370 fichiers `test_*.py`** dans 18 dossiers
sous `tests/` (suite complète du jour : 4448 tests, 8 échecs / 10 erreurs
dont le résiduel WIP connu du propriétaire, 3 erreurs CrowPanel d'avant
correctif déjà reverrouillées en ciblé 32/32, 2 échecs de cette vague
corrigés et reverrouillés en ciblé, et 2 timeouts de l'endpoint modèle
local saturé — détail dans
`docs/evidence/EMULATOR_AND_NEW_CLIENT_VALIDATION_2026-12-18.md`),
11 workflows CI (verify, install, cleanroom, android, docker, forge,
companion-release, pages, codeql, scorecard), banc W6 avec batteries
chaos/fuzz/émulation récentes, scripts `nightly_soak.py`,
`newuser_2000.py`, `clean_install_check.py`, `cloud_e2e.py`. Le plan
ci-dessous ne répète pas ce qui est automatisé : il liste ce qui manque
ou n'est prouvé qu'en émulation, avec le critère de réussite.

### T1 — Coupure réseau et électricité en pleine action (chaos réel)

- Pendant une action réelle : débrancher Ethernet/Wi-Fi, couper le courant
  du mini-PC, arracher le câble USB d'un téléphone.
- Réussite : aucun faux « Succès » (read-back honnête ou `EXECUTED_UNVERIFIED`),
  aucun process zombie ni fuite mémoire, reconnexion automatique au retour
  du réseau, invocation en cours marquée `UNCERTAIN` plutôt que ré-exécutée.
- Déjà partiel : traction USB physique vérifiée sur un Xiaomi précis avec
  quarantaine et récupération exacte. À étendre : coupure en phase d'écriture
  sur chaque famille d'appareil vendue en démo.

### T2 — Endurance 72 h à 7 jours sur la machine la plus faible

- Tourner en continu sur le W6 (ou équivalent modeste) avec requêtes
  périodiques automatiques ; mesurer RAM, CPU, handles ouverts, taille des
  logs à T+0, T+24 h, T+72 h, T+7 j.
- Réussite : dérive plate (pas de croissance linéaire), logs plafonnés par
  rotation, aucun plantage sans journal.
- Manque documenté : soak 24 h du transport BridgeWindows scellé v5
  (« still missing » dans KNOWN_LIMITATIONS). Le script `nightly_soak.py`
  existe ; le bench matériel nocturne planifié reste « schedule next » :
  le planifier, c'est le test.

### T3 — Sécurité allowlist / consentement (attaque du propre système)

- Injecter via API/LLM : commandes hors allowlist, paramètres hors bornes,
  payloads malformés, réponses de modèle mélangeant proposition et patch,
  demandes sur serrures/portes de garage/alarmes.
- Réussite : 100 % de blocage des actions hors allowlist, refus journalisés,
  aucune action sensible sans consentement explicite. Couverture existante :
  refus de modèle, bornes pairing (5 essais max). À ajouter : fuzzing des
  entrées d'appareils réels (le banc W6 fuzz déjà une partie).

### T4 — Read-back et Undo en conditions réelles

- Action → modifier l'état à la main (bouton physique) → Undo : le système
  doit refuser ou signaler `RESTORE_NOT_EXACT`, jamais écraser en silence.
- Chaînes : 3 actions → 3 Undo ; Undo après redémarrage du serveur (le
  one-shot Tuya ne survit pas au restart : le vérifier et l'afficher) ;
  Undo sur lumière HA (luminosité/couleur) et média (lecture/pause).
- Chiffres de référence actuels sur appareils démo HA : Undo exact 100 %,
  read-back 95,9 %. À reproduire sur appareils physiques HA dès le host W6
  disponible (voir T7).

### T5 — Multi-écrans simultané

- Une demande génère des boutons sur TV + montre + téléphone + CrowPanel ;
  cliquer depuis la montre ; l'état doit se répercuter partout sans
  divergence. Tester aussi la montre en veille (doze) : échec honnête,
  pas de faux succès, récupération au réveil.

### T6 — Installation « machine vierge » chronométrée

- VM ou PC fraîchement installé, sans Python, sans Git, sans outils dev.
- Chronométrer : lancement de l'installeur → premier bouton fonctionnel →
  premier Undo. Objectif non-tech : < 3 minutes, zéro ligne de commande.
- Existant : CI cleanroom + `clean_install_check.py`. À faire : le même
  parcours filmé avec une personne non technique qui n'a jamais vu le produit
  (test utilisateur, pas test développeur).

### T7 — Preuves physiques manquantes avant de vendre ces promesses

À ne jamais annoncer comme « prouvé » tant que ce n'est pas au registre
avec une preuve réelle :

1. **Home Assistant physique** : aujourd'hui vérifié sur appareils démo HA
   uniquement ; le premier host physique (W6 + Sonoff ZBDongle-E, ZHA puis
   Zigbee2MQTT sur vrai broker Mosquitto) est documenté comme en attente de
   matériel. C'est LE test qui débloque la pub « marche avec mes appareils
   Matter/Zigbee existants ».
2. **Broker MQTT réel** : la passerelle MQTT est écrite et testée en boucle
   locale, non testée sur un vrai broker. (2026-12-18 : suites loopback
   vertes, voir `docs/evidence/EMULATOR_AND_NEW_CLIENT_VALIDATION_2026-12-18.md` ;
   le run sur broker réel reste à faire.)
3. **Cast/DLNA sur vrai récepteur/renderer** : vérifié sur émulateurs
   filaires uniquement. (2026-12-18 : suites filaires toujours vertes ;
   aucun récepteur réel testé.)
4. **AirGradient ONE** : statut « en cours » au README ; ne pas le mettre
   en tête de liste partenaire tant que le run réel n'est pas au registre.
5. **CrowPanel deuxième jour + ESP32-H2** : badge de bout-en-bout et
   Matter/Thread sur H2 encore ouverts.
6. **TV power** : le réveil TV n'est pas un allumage distant (la TV dormante
   coupe le Wi-Fi ADB). Ne jamais le vendre comme « allume ta TV ».
7. **BridgeWindows** : agents Arduino ESP32 encore en v4, re-preuve XP/Win7
   sur les builds à jour et soak 24 h manquants. Le mode `ALLOW_PLAIN`
   (v4 non chiffré) ne doit jamais être la configuration vendue.
8. **CrowPanel ESPHome LAN** : HTTP clair + token partagé lisible sur le LAN
   (contrainte ESPHome documentée). À limiter au LAN de confiance et à le
   dire ; le firmware ESP-IDF scellé v5 est la voie vendable.
   (2026-12-18 : le bridge accepte maintenant aussi `Authorization: Bearer`
   et un listener TLS optionnel fail-closed, prouvé en TLS loopback réel ;
   le chemin firmware ESPHome du panneau reste en HTTP clair.)

### T8 — Campagne « 2000 demandes » et nouveaux utilisateurs

- Réutiliser `newuser_2000.py` : 2 000 demandes variées, mesurer taux de
  propositions correctes, refus corrects, faux succès (doit rester à zéro),
  temps de réponse par canal.
- Séparer les chiffres par type de preuve (réel / VM / émulateur) dans tout
  document client. Un chiffre émulateur vendu comme réel détruit la confiance
  dès le premier retour terrain.

## 7. Les choses à ne pas oublier (pièges classiques)

- **Cohérence des versions avant toute campagne.** **Fait le 2026-12-18** :
  une seule version de référence est affichée en haut des README (cœur
  v0.7.0, Companion Android 0.38.0) et `src/__init__.py` est aligné sur le
  tag v0.7.0. Reste deux chantiers d'hygiène, pas de communication : la
  branche de développement locale est en retard sur `main` (43 commits au
  2026-12-18, à rebaser en gardant le travail non commité), et
  `KNOWN_LIMITATIONS.md` garde ses sections datées qui citent d'anciennes
  versions du Companion — historique préservé, mais à ne jamais recopier
  dans une page de vente.
- **Statuts partenaires cohérents.** Le README dit W6 « hardware on its way »
  alors que des commits récents documentent un protocole de banc W6,
  et AirGradient « in progress ». Avant de démarcher ou de publier une
  grille, tranche le statut réel de chaque partenaire affiché (sur le banc /
  en émulation / en attente de matériel) et aligne README, PLANS et site.
- **Release propre** : SemVer, binaires dans les GitHub Releases avec
  SHA-256, changelog tenu (déjà la règle du projet), SBOM
  (`scripts/release/sbom.py` existe).
- **Logs plafonnés** : rotation stricte vérifiable (voir §5 P0). Un disque
  plein sur un mini-PC vendu = retour et mauvaise note.
- **Désinstallation propre** : remplacer l'actuelle procédure manuelle par
  un vrai désinstalleur (voir §4).
- **Documentation à deux niveaux** : déjà en place (QUICKSTART court,
  tutoriels par tâche avec captures, docs architecture/API pour les
  fabricants). Maintenir les paires FR/EN : le contrôle de conformité
  doc 107 paires existe ; un document seul casse la règle.
- **Télémétrie zéro par défaut** : l'écrire en une phrase visible dans le
  README et l'installeur. Argument massif chez les self-hosters.
- **Juridique** : aucun nouveau fichier de licence. Utiliser `LICENSING.md`,
  `PARTNER_LICENSE.md`, `PLANS.md` et le dossier sellable ; faire relire
  par un juriste avant la première signature payante ; vérifier la bio
  GitHub publique (seul endroit où une mention PolyForm pourrait subsister).
- **Nom du projet** : « OpenBridge » est un nom de travail destiné à changer
  (README). Ne pas imprimer de packaging box ni de contrats longue durée
  avec un nom voué à disparaître sans clause de transition.
- **Modèle entraîné** : la force du produit (modèle de commandes propre)
  n'est pas incluse dans les téléchargements publics (édition demo).
  En vente, dire exactement quelle édition le client reçoit.

## 8. Publicité : arguments et vidéos à filmer

### Les angles qui vendent (tous prouvables aujourd'hui)

1. **« L'IA qui ne peut pas faire de bêtises »** — allowlists codées en dur,
   consentement, relecture après action, Undo exact. C'est l'angle n°1 :
   tout le monde a peur de brancher un modèle sur sa maison ou ses appareils.
2. **« Zéro dashboard à construire »** — les utilisateurs Home Assistant
   passent des week-ends sur des cartes YAML. Promesse : tu demandes, l'écran
   apparaît sur l'écran devant toi, puis disparaît.
3. **« 15 Mo, 100 % local, tourne sur un vieux PC »** — pas d'abonnement, pas
   de cloud, pas de serveur à 1 000 €. Le zip Windows complet fait ~15 Mo.
4. **« Si internet coupe, ça marche encore »** — démonstration physique,
   pas un argument technique.
5. **Pour les fabricants** — « ajoutez le contrôle IA local et sécurisé à
   votre matériel sans réécrire votre firmware » : adaptateur + émulateur +
   tests à chaque version, à partir du kit Apache-2.0. Prix : voir PLANS.

### Déjà filmé (ne pas refilmer)

- Film officiel 3 min et démo 3 min en une prise (TV/montre → aspirateur),
  liens YouTube dans le README.
- GIFs réels : démarrage aspirateur depuis la TV, montre qui crée des
  boutons volume TV, refus sur état périmé.
- Scènes conceptuelles étiquetées comme telles dans le README : garder
  cette honnêteté, c'est un différenciateur.

### À filmer (plans réels uniquement, 20–45 s chacun)

Règles pour toutes : filmé par téléphone devant les appareils réels,
jamais un émulateur présenté comme du matériel, étiquette de preuve
affichée à l'écran (matériel réel / VM / émulateur), aucun montage qui
cache un échec ou un délai.

1. **« Crash-test sécurité » (30 s, pros et sceptiques)** — demander
   volontairement une action interdite (serrure, porte de garage) :
   blocage instantané avec le message d'allowlist, puis le journal d'audit.
   Texte écran : « Voici pourquoi on peut enfin brancher une IA sur du
   vrai matériel. »
2. **« Coupure internet » (20 s, self-hosters)** — débrancher physiquement
   la fibre ou le câble WAN devant la caméra, lancer une commande, tout
   fonctionne. Rebrancher, montrer la reconnexion automatique.
3. **« Installation machine vierge » (45 s accéléré, non-tech)** — PC sans
   Python à côté, double-clic sur l'installeur, scan du QR, premier bouton
   qui fonctionne, chronomètre à l'écran. Idéalement avec une personne qui
   découvre le produit (voir T6).
4. **« Multi-matériel » (30 s, fabricants OEM)** — plan large : CrowPanel
   tactile, montre, téléphone, TV et le mini-PC W6 sur le bureau, pilotés
   en synchro par une seule phrase sur l'un d'eux.
5. **« Undo en chaîne » (20 s, familles)** — 3 réglages de suite, 3 Undo,
   retour exact à l'état initial visible à l'écran. Texte : « Tu te trompes,
   tu annules. »
6. **« QR pairing TV et montre » (30 s, familles)** — partir d'un Companion
   à jour réinstallé (le manque documenté de §5), scanner, premier contrôle :
   prouve que le parcours d'entrée tient sur tout le parc.

Canaux de diffusion : r/homeassistant, r/selfhosted, Show HN (déjà utilisé),
LinkedIn pour les décideurs hardware — avec la même grille de prix et les
mêmes preuves partout.

## 9. Plan d'action 30 jours (révisé sur l'existant)

- **Jours 1–2 — figer et aligner. Fait le 2026-12-18** (sauf le site, en
  cours d'édition par ailleurs, et le rebase de la branche locale) :
  version de référence en haut des README ; statuts ChinaPC (appareils en
  main, W6 en finition) et AirGradient (vérifié sur le réel le 2026-12-10,
  MQTT réel en attente) alignés dans README/FR et pages ChinaPC ; lien
  « Commercial licensing & hardware partnerships » en haut du README ;
  bio GitHub publique lue en direct (API `gh` et REST d'accord) : elle ne
  contient aucune mention de licence, donc rien à corriger de ce côté.
- **Semaine 1 — offre.** Ne pas créer de page : le dossier sellable et les
  pages site (brief, integrate, compatibility) existent. Tester le parcours
  complet visiteur → grille → contact, et corriger les incohérences trouvées.
- **Semaines 2–3 — vendre.** Démarcher fabricants/intégrateurs avec la
  grille Pilot/Partner/OEM ; priorité au matériel déjà sur le banc (il monte
  en tête de roadmap) ; chaque nouvel appareil accepté = adapter + émulateur
  + tests + rapport, ou rien.
- **Semaine 4 — prouver.** Tourner les vidéos manquantes de §8 (crash-test,
  coupure, installation vierge) ; fermer au moins un test T7 (host HA
  physique ou broker réel) avant toute promesse grand public dessus.
- **En continu** — backup/restore 1-clic (P0), rotation des logs vérifiée,
  installeur signé : ce sont eux qui transforment une démo impressionnante
  en produit achetable par un non-tech.

## État restant après le merge du 2026-12-18

Fait et mergé sur `main` (PR #377, commit `8b1a84038`) : backup/restore de
configuration 1-clic avec consentement lié à l'aperçu, journal serveur rotatif
borné, vrais désinstalleurs Windows/Linux, durcissement TLS/auth du pont
CrowPanel, alignement version `0.7.0` et statuts matériels mesurés. Les 3
puces « What's new » (EN/FR) et les CHANGELOG EN/FR ont été mis à jour dans
cette PR ; toute prochaine release doit refaire la même mise à jour.

Checkout local de travail : la branche `main-updated` pointe sur `origin/main`
à jour et le WIP local (rbac, wake-word, audit, spatial, glimmer, edition…)
est conservé non-stagé (48 fichiers suivis modifiés, imports relatifs de
`main` appliqués, aucun fichier perdu ; sauvegarde `stash@{0}`
« wip-preserve-pre-main-update-20261218 » toujours intacte). Le `main` local
de `OpenBridge-wip2` est encore à l'ancien `07cd0dbb1` : pour le passer à
`main-updated`, committer ou stash-er le WIP de ce worktree d'abord, puis
`git merge --ff-only main-updated` (ou recréer le worktree sur `main`).

Décision owner requise (3 tests du WIP « unification Ollama 11434 / qwen3:8b »
en conflit avec les contrats mergés de `main`) : les contrats mergés ont été
gardés (Glimmer épinglé `muse-glimmer:30b-q4_K_M`, digest vérifié, service
privé 11438 ; TIERS NL-router 11437/11438 ; manifest runtime en union des deux
mondes). Restent rouges, sans modification de leurs tests : `test_router.py`
(`assertNotIn('30b', GLIMMER_ID)`, `GlimmerBroker.endpoint == 11434`) et
`test_command_center.py` (`test_explicit_medium_uses_medium_transport` attend
`qwen3:8b`). Trancher : soit aligner ces 3 asserts sur l'identité épinglée,
soit migrer l'épinglage en connaissance de cause (re-vérification du digest
`qwen3:8b` sur registre officiel + mise à jour des tests de `main` :
`test_local_meta`, `test_meta_only_network_trace`, benchmark).

Bloqué / non fait (inchangé) :

- Preuve Home Assistant physique sur host W6 + Sonoff : en attente de la
  finition du PC W6 (appareils déjà en main). Ne pas promettre avant le test.
- Installeur natif signé : aucun certificat de signature disponible.
- Image flashable mini-PC : non commencée.
- Alerte CodeQL `py/insecure-protocol` sur le pont CrowPanel : faux positif
  (plancher TLS forcé à l'init et au sink), à fermer dans l'onglet Security.
- Suite complète non relancée après le merge (64 min) ; zones touchées
  re-vérifiées en ciblé (632 tests verts, hors les 3 ci-dessus).
- Parcours d'achat testé puis vente d'un Pilot : explicitement hors périmètre
  de cette session, à faire par le owner.
- Planification nightly du banc matériel : non automatisée.

## Annexe — sources vérifiées dans le repo

- Licence : `LICENSE`, `pyproject.toml` (`AGPL-3.0-only`, `dependencies = []`),
  `docs/LICENSING.md`, `LICENSES/Apache-2.0.txt`.
- Offre commerciale : `docs/partners/PLANS.md`,
  `docs/partners/PARTNER_LICENSE.md`, `docs/partners/sellable/`
  (PRICING, CONTRACT, ORDER_FORM, DPA, SLA, SECURITY, ENTITY),
  `docs/CLA.md`, `src/runtime/edition.py`.
- Produit et preuves : `README.md` (tableau matériel, 58 preuves),
  `docs/DEVICE_EVIDENCE.json`, `docs/KNOWN_LIMITATIONS.md`,
  `docs/ROADMAP.md`, `docs/PERMISSIONS.md`, `docs/TRANSACTION_AND_UNDO.md`.
- Installation : `scripts/install/install.ps1`, `install.sh`,
  `docs/INSTALL_FACTS.json`, `docs/QUICKSTART.md`, `site/try.html`,
  workflows `install.yml` / `cleanroom.yml` / `release-windows.yml`.
- Tests : 368 fichiers sous `tests/`, `scripts/verify/nightly_soak.py`,
  `newuser_2000.py`, `clean_install_check.py`, `bench.py`.

Note de forme : ce document est un document de travail en français seul.
Les documents publiés sous `docs/` vont par paires FR/EN ; si ce texte est
intégré au site ou à la doc publique, produire sa paire anglaise et l'entrer
dans `docs/README.md` au même moment.

