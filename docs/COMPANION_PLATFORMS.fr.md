> **Français** · [English](COMPANION_PLATFORMS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Plateformes Companion : où OpenBridge peut tourner ensuite

Ce que fait aujourd’hui le Companion Android (`companion/android`, Java, aucune bibliothèque tierce) et ce qu’il
faudrait pour apporter la même coopération — et l’IA — à d’autres systèmes d’exploitation. L’état du monde
extérieur a été vérifié en novembre 2026 ; les règles des stores et du sideloading évoluent vite, vérifiez-les à
nouveau avant de vous engager.

## Ce qu’un companion doit faire

Les companions complets (téléphone, TV, montre) implémentent tout ce qui suit ; les clients légers n’en
implémentent qu’une partie :

| Besoin | Android aujourd’hui | Ailleurs |
|---|---|---|
| Serveur LAN | TCP 47800, `POST /ob`, limite de 16 Ko | Sockets TCP en écoute sur le LAN |
| JSON canonique | `sort_keys`, sans espaces | Les mêmes règles d’octets (les tests les figent) |
| Cryptographie | Canal AEAD, appairage CPace/X25519, HMAC | X25519 + ChaCha20-Poly1305 + HKDF (ou un portage du code Java pur) |
| Découverte | Annonce NSD/mDNS | Annonce mDNS (ou s’appuyer sur le scan du PC) |
| Relais BLE | Scans au premier plan sur demande signée | Rôle central BLE + autorisation en arrière-plan |
| Boutons | Interface de télécommande, pressions renvoyées | N’importe quelle interface + requêtes HTTPS vers le PC |
| Voix | Micro transmis au PC (chemin `ha say`) | Micro + streaming ou envoi de fichier |
| Notifications | Listener (modèle du hub ENGO) | API de notifications du système |
| Persistance | Service de premier plan | Tout mécanisme qui maintient un socket en vie |

Trois niveaux : **relais complet** (serveur + BLE + arrière-plan), **client léger** (interroge le PC, affiche
les boutons, envoie la voix ; pas de serveur, pas de BLE), **affichage seul** (affiche l’état ou des images). Un
client léger est toujours possible dès qu’il y a HTTPS et une minuterie.

## Verdicts par plateforme

Classés par ordre de construction recommandé, pas par ordre alphabétique.

### 1. Bureau Linux — le moins cher (surtout de l’empaquetage)

Toute la pile tourne déjà sous Linux. Un « companion » est un petit client de zone de notification qui réutilise
`src/` : boutons via l’API locale, micro via le chemin STT existant, mDNS via `src/fabric/mdns.py`. À livrer sous
forme de paquet natif et de Flatpak. Effort : quelques jours. Couvre aussi ChromeOS (qui exécute directement
l’APK Android) et, sans effort, Windows-on-ARM et les machines virtuelles Linux.

### 2. Kit Web TV : Tizen (Samsung) + webOS (LG) — une base de code, deux stores

Les deux font tourner des applications TV HTML5/JS avec accès au LAN et ont besoin de la même chose que le
companion Android TV : afficher les boutons créés par l’IA, renvoyer les pressions, navigation avec la croix
directionnelle. À écrire une fois comme application web hébergée, avec une fine enveloppe par store (Tizen
Studio / webOS TV SDK), en parlant le même canal signé (WebCrypto fournit tout sauf X25519 — embarquez le petit
portage JS ou démarrez ces TV en mode client léger). À publier dans les deux stores TV ; les deux autorisent le
sideloading développeur pour les tests. Effort : quelques semaines. Ignorez les *montres* Tizen (héritage depuis
le passage des Galaxy Watch 4 à Wear OS).

### 3. iOS + iPadOS, avec macOS presque gratuit — la plus grande base d’utilisateurs, de vraies contraintes

Faisable, avec priorité au premier plan. Swift + Network framework (un listener TCP fonctionne tant que
l’application tourne), CryptoKit (X25519, ChaCha20-Poly1305 et HKDF sont tous présents), rôle central BLE autorisé
avec des limites, transmission du micro sans problème. Ce qu’iOS interdit : un serveur TCP persistant en
arrière-plan et le travail silencieux en arrière-plan — le companion iOS s’appaire et relaie donc pendant qu’il
est ouvert (le Companion Android, lui, peut tourner en arrière-plan depuis la 0.32) et se dégrade en client léger
en arrière-plan. Distribution : App Store / TestFlight dans le monde entier ; places de marché alternatives et
distribution web dans l’UE, au Japon et au Brésil (AltStore PAL et autres, d’après la documentation d’assistance
Apple d’octobre 2026) ; auto-signature ailleurs. Le même cœur Swift construit presque gratuitement un companion
macOS dans la barre de menus (sockets complets, notarisé). Effort : 1 à 2 mois pour les deux.

### 4. Android Automotive (AAOS) — variante peu coûteuse, grande scène

AAOS exécute les applications Android : l’APK existant est réutilisable à environ 90 % (gabarits d’interface
automobile pour l’usage à l’arrêt, gabarit média pendant la conduite, revue Play-for-cars). La voiture devient un
point de contrôle : « lance l’aspirateur quand je pars » depuis le tableau de bord. Effort : quelques semaines
après l’application téléphone. Tesla et les interfaces embarquées fermées : aucune voie tierce, à ignorer.

### 5. Playdate — la version ludique

SDK officiel Lua/C, Wi-Fi et sideloading autorisé (pas de bataille avec un store). Un companion Lua qui interroge
le PC, affiche deux boutons et une ligne d’état, et envoie la position de la manivelle comme variateur ou bouton
rotatif : prototype de week-end et excellente démo. Déjà une cible du catalogue P1 dans les
[limitations](KNOWN_LIMITATIONS.fr.md). Effort : quelques jours pour le client léger ; la preuve complète d’un agent
natif reste le niveau exigé par le catalogue.

### 6. Pebble (renaissante) + Garmin — via le téléphone Android

Ce sont deux montres dépendantes du téléphone (pas de LAN direct). Le modèle du hub de lunettes ENGO résout déjà
ce problème : le Companion Android relaie images, notifications et voix vers le périphérique. PebbleOS est open
source avec du nouveau matériel (Core 2 Duo / Core Time 2 annoncés en 2025) ; une watchapp Pebble (SDK C) plus un
point de relais dans notre application Android revient peu cher. Garmin Connect IQ (Monkey C) suit la même forme
avec plus de friction (dépendance à Connect Mobile, budget d’interface minuscule). Verdict : Pebble une fois
l’application téléphone solide ; Garmin uniquement à la demande.

### 7. KaiOS — client léger uniquement, priorité basse

Toujours vivant (4.0 en mai 2025, maintenance jusqu’en 2027–2029, base historique immense) mais en déclin : peu de
nouvelles applications, mode développeur plus difficile sur 3.x+, HMD disparu. Les applications sont en HTML5/JS
via KaiStore (processus partenaire) ; les sockets TCP serveur bruts exigent des API privilégiées que les
applications ordinaires n’obtiennent pas. Un companion KaiOS ne peut être qu’un client léger par interrogation
(boutons + état, pas de relais BLE, pas de serveur). À construire seulement si un partenaire apporte des
appareils et un emplacement KaiStore.

### 8. HarmonyOS NEXT — bloqué pour les téléphones, les montres sont l’exception

Pas de sideloading (AppGallery uniquement) et, selon la documentation développeur de Huawei elle-même (mai 2026),
les applications natives téléphone/tablette ne sont disponibles qu’en Chine continentale — les applications NEXT
mondiales pour téléphone se limitent aux montres. Une réécriture DevEco/ArkTS (empaquetage HAP, aucune
réutilisation Android) pour un companion téléphone réservé à la Chine ne vaut pas le coup aujourd’hui. À
reconsidérer si : un partenaire en a besoin, ou l’ouverture annoncée du sideloading en 2026 (d’abord sur PC)
atteint les téléphones. La *montre* NEXT mondiale reste un client léger théorique via AppGallery.

### 9. watchOS, tvOS, visionOS — après iOS, si un jour

watchOS interdit les sockets en écoute (WatchConnectivity + URLSession uniquement) : il ne peut être qu’un client
léger via l’iPhone appairé, donc il attend le §3. tvOS est techniquement facile (même cœur Swift, interface
focus) avec une base d’utilisateurs minuscule. visionOS de même. Verdict : tvOS comme objectif extension du cœur
Swift ; le reste à la demande.

### 10. Expérience companion Windows — l’agent existe, l’interface manque

BridgeWindows est un agent RPC (sans interface utilisateur). Une *façade* companion (icône de zone de
notification, boutons, micro, QR d’appairage) sous Windows est une petite application séparée ; à construire
seulement une fois que les §1–§3 ont défini le langage visuel commun, pour que tous les companions ressemblent à
un seul produit.

## Ce que les porteurs doivent implémenter (liste de contrôle)

1. Règles d’octets du JSON canonique + limite de 16 Ko (copiez les tests de vecteurs, ne les redérivez pas).
2. Appairage X25519 + CPace + canal AEAD + HKDF, vérifiés contre les vecteurs Python de `tests/fabric/`
   (générez d’abord les mêmes vecteurs figés dans le nouveau langage).
3. Verbes `POST /ob` dont le niveau a besoin (complet : tout ; léger : interrogation + pression + voix).
4. Surfaces de consentement : le propriétaire active explicitement les scans et la voix ; « Supprimer
   l’appairage » révoque.
5. Annonce mDNS là où le système l’autorise ; sinon, documentez une découverte limitée au scan du PC.
6. Aucune nouvelle permission réseau au-delà du LAN ; rien ne quitte le foyer sans une action du propriétaire.

## Ordre suggéré

1. Companion de zone de notification Linux (§1) — quelques jours, prouve la forme de l’API client léger.
2. Kit Web TV (§2) — quelques semaines, double la présence TV.
3. Cœur Swift : iOS + macOS (§3), extension tvOS (§9).
4. Variante AAOS (§4) + prototype Playdate (§5).
5. Montres relayées par téléphone (§6) une fois le point de relais Android existant.
6. KaiOS / HarmonyOS / watchOS uniquement à la demande d’un partenaire (§7–§9).
