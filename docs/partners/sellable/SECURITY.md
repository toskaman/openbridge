# Annexe de sécurité

> **Version 1.0 — 8 décembre 2026**
>
> Modèle à faire relire par un juriste avant signature. Cette annexe décrit les mesures en place à la date indiquée et les limites connues. Elle ne constitue ni une certification, ni une garantie de conformité à un référentiel, ni un avis juridique. La version française fait foi.

## 1. Objet et périmètre

La présente annexe couvre :

- le cœur OpenBridge, ses adaptateurs, son interface locale, sa CLI et ses composants de relais ;
- les intégrations et émulateurs livrés dans le cadre d'une formule **Pilote**, **Partenaire** ou **OEM** ;
- les services de support, de correction et de distribution assurés par CoopConnexion ;
- les sous-traitants et hébergeurs utilisés pour ces services.

Elle ne couvre pas :

- l'environnement du partenaire, ses réseaux, ses appareils, ses modèles d'IA et ses clouds ;
- les produits, firmwares, SDK et services tiers ;
- les usages industriels critiques nécessitant une certification de sûreté ;
- les installations modifiées par le partenaire sans validation écrite.

Le document de référence du projet reste la [politique de sécurité du projet](../../../.github/SECURITY.fr.md). En cas d'écart, la présente annexe prévaut pour les engagements contractuels souscrits par le partenaire.

## 2. Responsabilités partagées

| Activité | CoopConnexion | Partenaire |
|---|---|---|
| Sécurité du cœur et des intégrations livrées | Conception, correctifs, tests, avis | Application des versions, signalement |
| Sécurité du système d'exploitation et du matériel | Recommandations | Durcissement, mises à jour, chiffrement du disque |
| Réseau local, Wi-Fi, Bluetooth, pare-feu | Documentation des ports et des gardes | Segmentation, contrôle d'accès, surveillance |
| Comptes, jetons et secrets du partenaire | Non détenus par défaut | Gestion, rotation, révocation |
| Données traitées dans l'installation | Non reçues par défaut | Responsabilité de traitement |
| Données transmises au support | Sous-traitance limitée au support | Minimisation, base légale, information |
| Appareils et firmwares tiers | Compatibilité documentée | Mises à jour et configuration |
| Cloud et IA distante choisis par le partenaire | Aucun accès par défaut | Évaluation, contrat, consentement |

**Principe.** OpenBridge est local-first : CoopConnexion n'a pas d'accès distant permanent à l'installation du partenaire et ne reçoit aucune télémétrie. Toute transmission de données au support est initiée par le partenaire.

## 3. Gouvernance de la sécurité

| Élément | État au 8 décembre 2026 |
|---|---|
| Responsable de la sécurité | Le responsable de l'activité OpenBridge, au sein de LE PC PRO / CoopConnexion |
| Contact sécurité | `info@lepcpro.fr`, objet `[SECURITY] OpenBridge` |
| Revue des risques | Registre de risques public, mis à jour à chaque changement majeur |
| Modèle de menaces | Document public couvrant sept frontières de confiance |
| Comité sécurité formel | Non constitué |
| RSSI dédié à temps plein | Non |
| Revue de direction annuelle | À formaliser |

La gouvernance est **proportionnée à une activité indépendante** : elle s'appuie sur des documents publics, des contrôles automatisés et une revue par le mainteneur, pas sur une organisation sécurité de grande entreprise. Ce choix est assumé et décrit dans les limites du présent document.

## 4. Contrôle d'accès et gestion des secrets

### 4.1 Comptes et privilèges

- Les comptes sont **nominatifs** ; les comptes partagés ne sont pas utilisés pour l'administration.
- Le principe du **moindre privilège** s'applique aux dépôts, à la CI, à l'hébergement et à la messagerie.
- Les droits d'administration sont limités au mainteneur et, le cas échéant, au président de CoopConnexion pour les actes institutionnels.
- Les accès sont révoqués au départ d'une personne ou à la fin d'une mission.
- Les clés de signature de release et les secrets de CI ne sont pas stockés dans le dépôt.

### 4.2 Authentification

- La **MFA** est la règle interne sur les comptes critiques (GitHub, messagerie, hébergeur, gestionnaire de secrets) ; son activation effective doit être documentée avant tout engagement OEM.
- Les mots de passe sont uniques, générés et conservés dans un gestionnaire de secrets.
- Lorsque la MFA est activée, les codes de récupération sont conservés hors ligne, dans un lieu distinct des appareils principaux.
- Aucun mot de passe, jeton ou clé privée ne doit être transmis par email ou chat.

### 4.3 Secrets applicatifs

- Sous Windows, les secrets sont conservés dans le **coffre DPAPI** du système.
- Hors Windows, l'intégration à un coffre système n'est pas encore disponible : les secrets reposent sur des variables d'environnement ou la mémoire du processus.
- Les secrets ne sont **jamais journalisés** ni servis au navigateur.
- Les jetons d'accès de longue durée doivent être limités au strict nécessaire et révoqués après usage.
- Le partenaire ne doit jamais placer de secret dans un ticket, un journal, une capture d'écran ou un dépôt public.

### 4.4 Revue des accès

Une revue des accès doit être réalisée **au moins une fois par an** et après tout changement de rôle. Elle vérifie les comptes GitHub, la messagerie, l'hébergement, le gestionnaire de secrets et les éventuels prestataires. Le résultat est consigné dans un document interne. **État :** exigence interne à formaliser avant le premier engagement OEM.

## 5. Développement sécurisé et intégration continue

### 5.1 Contrôles en place

| Contrôle | Mise en œuvre | Preuve |
|---|---|---|
| Analyse statique | **CodeQL** sur Python, JavaScript/TypeScript et Java/Kotlin, requêtes `security-extended`, à chaque push et chaque semaine | `.github/workflows/codeql.yml` |
| Score de sécurité externe | **OpenSSF Scorecard**, publication des résultats | `.github/workflows/scorecard.yml` |
| Tests automatisés | Suite de tests du dépôt exécutée en CI | `.github/workflows/verify.yml` |
| Commits et tags signés | Signature par le mainteneur | Politique de sécurité |
| Provenance de build | **Sigstore** sur le paquet Windows | `.github/workflows/release-windows.yml` |
| SBOM | **CycloneDX** pour le paquet Windows ; SBOM du conteneur | `release-windows.yml`, `docker.yml` |
| Attestation du SBOM | Attestation Sigstore du SBOM Windows | `release-windows.yml` |
| Tests d'installation | Installations Linux, macOS, Windows et Docker | `install.yml` |
| Tests Android | Émulateur téléphone, TV et Wear OS | `android.yml` |
| Environnement propre | Installation en salle blanche | `cleanroom.yml` |

### 5.2 Pratiques de développement

- Revue du code par le mainteneur avant fusion ; la revue à quatre yeux formalisée n'est pas garantie sur tous les changements.
- Les dépendances sont inventoriées dans [THIRD_PARTY.md](../../THIRD_PARTY.md) et vérifiées lors des mises à jour.
- Les fonctionnalités sensibles (consentement, appairage, relais, transactions) font l'objet de tests dédiés et de documents de conception.
- Les secrets sont exclus du dépôt ; les workflows utilisent les secrets GitHub.
- Les releases Windows sont construites en CI, testées au démarrage et publiées avec leur empreinte SHA-256.

### 5.3 Ce qui n'est pas en place

- Pas de **DAST** automatisé sur une instance exposée.
- Pas de **scan de secrets dédié** documenté (GitHub peut fournir une alerte, mais aucun contrôle maison n'est prouvé).
- Pas de **bot de mise à jour des dépendances** documenté.
- Pas de **test d'intrusion externe complet**.
- Pas de **revue de code obligatoire par une seconde personne** sur chaque changement.
- Pas de **programme de bug bounty**.
- Pas de **certification ISO 27001, SOC 2 ou équivalent**.

## 6. Cryptographie, appairage et réseau

### 6.1 Transports

| Liaison | Protection | Limite |
|---|---|---|
| Interface web locale | HTTP sur **loopback** `127.0.0.1`, vérification stricte de `Host` et `Origin`, jeton CSRF | Pas de TLS ; ne pas exposer sur le réseau |
| Relais Companion | **AEAD** `aead1` (chiffrement puis authentification) pour les Companions récents ; HMAC, nonces expirants, fenêtre ±30 s, anti-rejeu | Le trafic hérité ou antérieur à la négociation reste signé mais en clair |
| Appairage Companion | **CPace** PAKE, requis par défaut depuis le Companion 0.13.0 | L'appairage hérité PBKDF2 reste accessible avec `OPENBRIDGE_PAIRING_ALLOW_LEGACY=1` |
| BridgeWindows v5 | **X25519 + XChaCha20-Poly1305**, canal scellé | Les agents v4 sont refusés par défaut ; les agents Arduino ESP32 v4 restent en attente |
| API d'IA distante | HTTPS exigé hors loopback et réseau local privé | Le réseau local privé peut utiliser HTTP, ce qui expose les clés sur un réseau partagé |
| Site vitrine et dépôt | HTTPS fourni par GitHub Pages et GitHub | Hors SLA |
| Webhook industriel | Jeton Bearer si exposé hors loopback ; HTTP en clair | TLS non documenté ; rappel local non authentifié |

### 6.2 Données au repos

- OpenBridge **ne chiffre pas lui-même** le dossier de données.
- Le partenaire doit activer le chiffrement du disque du système (BitLocker, LUKS, FileVault) et protéger les sauvegardes.
- Les secrets sont protégés par le coffre du système lorsqu'il existe ; hors Windows, la protection dépend de l'environnement.
- Les reçus et journaux peuvent contenir du texte de demande ou des libellés d'appareils : ils doivent être traités comme des données potentiellement personnelles.

### 6.3 Réseau et exposition

- Le serveur principal et l'interface web sont liés au loopback par défaut.
- Les écouteurs LAN (BridgeWindows, agent headless, portail d'installation) ne s'ouvrent que sur action explicite.
- Exception : dès qu'un Companion est appairé et qu'un APK est prêt, le port **18871** s'ouvre sur l'adresse privée du PC pour lui servir sa mise à jour. HTTP en clair, deux chemins (manifeste signé et APK), chaque requête signée avec la clé d'appairage, valable 120 s et une seule fois ; délais de socket et 8 connexions au maximum. Il se ferme quand plus aucun Companion n'est appairé.
- Les routeurs et box sont en **lecture seule** par politique.
- Les actions privilégiées exigent un consentement explicite ; les résultats sont relus et les échecs sont étiquetés comme non vérifiés.
- Les observations d'un appareil appairé sont en lecture seule et ne déclenchent jamais une action à elles seules.

## 7. Gestion des vulnérabilités

### 7.1 Signalement

Les vulnérabilités sont signalées à `info@lepcpro.fr` avec l'objet `[SECURITY] OpenBridge`, sans ticket public. Un accusé de réception est envoyé sous **3 jours ouvrés**. Le signalement doit inclure la description, les étapes de reproduction, la version ou le commit, l'impact attendu et le nom souhaité pour le crédit.

### 7.2 Délais

| Sévérité | Évaluation | Correctif cible |
|---|---|---:|
| Critique | Exploitation facile, impact majeur, données ou appareils compromis | 7 jours |
| Élevée | Exploitation plausible, impact significatif | 30 jours |
| Moyenne | Impact limité ou conditions restrictives | 90 jours |
| Faible | Défaut théorique ou défense en profondeur | Prochaine version |

Les délais sont des cibles de bonne foi. Une vulnérabilité dans un composant tiers dépend du fournisseur ; CoopConnexion fournit un contournement ou une atténuation lorsque c'est possible.

### 7.3 Divulgation coordonnée

CoopConnexion publie un avis dès qu'un correctif est disponible et que les utilisateurs peuvent mettre à jour. Le délai habituel de divulgation coordonnée est de **90 jours** après le signalement, sauf accord contraire ou exploitation active. Le chercheur est crédité avec son accord.

### 7.4 Suivi

- Les rapports sont qualifiés, reproduits et suivis jusqu'à la correction.
- Les correctifs de sécurité sont mentionnés dans le journal des modifications.
- Les incidents majeurs font l'objet d'un retour d'expérience écrit.
- Les risques connus sont tenus à jour dans le [registre des risques](../../RISK_REGISTER.fr.md).

## 8. Réponse à incident

### 8.1 Déclencheurs

Un incident de sécurité peut être déclenché par :

- une vulnérabilité exploitable signalée ou détectée ;
- un accès non autorisé à un système de CoopConnexion ;
- une compromission de compte, de clé ou de secret ;
- une fuite de données personnelles ;
- une indisponibilité majeure d'un service fourni ;
- un signalement crédible d'un partenaire ou d'un chercheur.

### 8.2 Étapes

1. **Qualification** : gravité, périmètre, données et partenaires concernés.
2. **Confinement** : révocation des accès, rotation des secrets, mise hors ligne si nécessaire.
3. **Éradication** : correction de la cause, mise à jour, contrôle des systèmes voisins.
4. **Rétablissement** : retour à un état connu et vérifié, surveillance renforcée.
5. **Notification** : information des partenaires concernés et, le cas échéant, du DPO et de la CNIL.
6. **Retour d'expérience** : cause racine, actions correctives, mise à jour des documents.

### 8.3 Notification

- **Partenaire :** notification sans délai injustifié et au plus tard **48 heures** après confirmation d'un incident affectant ses données ou ses services.
- **RGPD :** assistance au responsable de traitement pour sa notification à la CNIL sous **72 heures**, lorsque celle-ci est requise.
- **Contenu :** nature de l'incident, données concernées, mesures prises, mesures recommandées, point de contact.
- **Limite :** une notification ne vaut pas reconnaissance de responsabilité.

### 8.4 Moyens

- Un canal de crise est ouvert avec les contacts d'escalade du partenaire.
- Les décisions sont consignées avec horodatage.
- Le DPO de CoopConnexion est associé dès qu'un doute existe sur des données personnelles.
- Un prestataire externe peut être mobilisé pour l'analyse forensic, sur devis et avec l'accord du partenaire si ses données sont concernées.

## 9. Journalisation et minimisation

- OpenBridge **ne collecte pas de télémétrie** et n'envoie pas de rapport de plantage à CoopConnexion.
- Les journaux et reçus restent sur la machine du partenaire.
- Les reçus peuvent contenir le texte de la demande, l'appareil ciblé, les paramètres et le résultat : ils doivent être protégés et purgés selon la politique du partenaire.
- Les rapports qualité sont **désactivés par défaut** et ne contiennent que des comptages par modèle et firmware, sans nom ni identifiant.
- Le support ne demande que les journaux nécessaires au diagnostic. Le partenaire doit retirer les secrets et les données personnelles non utiles avant transmission.
- Les échanges de support sont conservés le temps nécessaire au traitement et à la preuve, puis supprimés selon la politique de CoopConnexion.

## 10. Sous-traitants et cloud

| Sous-traitant | Service | Localisation | Encadrement |
|---|---|---|---|
| **OVH SAS** | Hébergement du site institutionnel `lepcpro.fr` | France | Contrat OVH, DPA sur demande |
| **GitHub, Inc.** | Dépôt de code, CI, releases, site OpenBridge (GitHub Pages) | États-Unis et infrastructures régionales | Conditions GitHub, clauses contractuelles types le cas échéant |
| **Google Ireland Limited** | Messagerie (Gmail) et outils collaboratifs | Union européenne / États-Unis | Conditions Google, clauses contractuelles types le cas échéant |

- La liste des sous-traitants peut évoluer. Le partenaire est informé avant l'ajout d'un sous-traitant traitant des données personnelles pour son compte, conformément au [DPA.md](DPA.md).
- Les transferts hors UE sont encadrés par les clauses contractuelles types de la Commission européenne (2021/914), module 2, et par des mesures complémentaires lorsque nécessaire.
- Les services tiers utilisés directement par le partenaire (cloud, IA, Home Assistant, MQTT, Tuya, Freebox, etc.) ne sont pas des sous-traitants de CoopConnexion.
- Aucun service cloud payant n'est intégré par défaut au logiciel.

## 11. Sécurité physique et environnement

- Le site institutionnel `lepcpro.fr` est hébergé par **OVH** ; le site OpenBridge et le dépôt sont hébergés par **GitHub Pages / GitHub** ; la messagerie est fournie par **Google**. CoopConnexion n'exploite pas de datacenter.
- Les postes de travail et les sauvegardes sont conservés dans des locaux maîtrisés. L'atelier LE PC PRO est un lieu d'accueil du public : aucun secret, mot de passe ou support non chiffré ne doit y rester accessible.
- Les sauvegardes existantes (code, site, secrets) sont chiffrées et conservées séparément des postes. La copie hors site des contrats, factures et runbooks de crise reste à formaliser, comme indiqué dans `CONTINUITY.md`.
- Les documents papiers contenant des données personnelles ou des secrets sont limités au strict nécessaire et détruits de façon sécurisée.
- En cas de perte ou de vol d'un appareil, les accès sont révoqués et les secrets tournés sans délai.

## 12. Formation et sensibilisation

- Le mainteneur suit les bonnes pratiques de développement sécurisé, de gestion des secrets et de réponse à incident.
- Les risques spécifiques (hameçonnage, faux support, fuite de jetons, dangers des secrets dans les tickets) sont documentés dans les procédures internes.
- Il n'existe pas de programme de formation annuel formalisé ni de certification individuelle à date.
- Avant un engagement OEM, une session de sensibilisation aux procédures d'incident et de continuité est organisée avec le suppléant désigné.

## 13. Limites et transparence

Les limites suivantes sont **contractuellement reconnues** et ne doivent pas être présentées comme des certifications ou des garanties :

| Limite | Conséquence |
|---|---|
| Pas de certification ISO 27001, SOC 2 ou équivalent | Aucune attestation indépendante de système de management |
| Pas de pentest externe complet | Les contrôles automatisés ne remplacent pas un test d'intrusion |
| Pas d'assurance cyber spécifique connue | La RC professionnelle est une condition de signature ; l'attestation est à obtenir ; pas de garantie de plafond cyber |
| Dépendance à une personne | Risque de continuité majeur, traité dans [CONTINUITY.md](CONTINUITY.md) |
| Logiciel local | La sécurité dépend aussi du système, du réseau et des appareils du partenaire |
| Pas de chiffrement applicatif au repos | Le partenaire doit chiffrer le disque et les sauvegardes |
| Coffre système Windows uniquement | Hors Windows, les secrets reposent sur l'environnement |
| Trafic de relais hérité | Peut rester signé mais en clair sur le réseau local |
| Agents Arduino ESP32 v4 | Authentifiés mais non scellés ; refus par défaut pour les agents v4 |
| Pont LAN CrowPanel | HTTP en clair avec jeton partagé, sur réseau local |
| Flux industriel | Pas de TLS/MQTTS documenté, rappel local non authentifié |
| HUD industriel | **Pas un système de sûreté** ; ne remplace ni arrêt d'urgence ni anti-collision certifié |
| Logiciel malveillant local | Hors périmètre : un malware du même utilisateur peut atteindre le loopback |
| Déni de service local | Pas de limite de débit par appelant sur les appels de planification |
| Diversité matérielle | Les preuves couvrent un nombre limité d'appareils ; les autres modèles peuvent différer |

## 14. Réponses aux questions fréquentes d'un RSSI

**1. Êtes-vous certifiés ISO 27001 ou SOC 2 ?**
Non. Aucune certification de ce type n'est détenue à la date du document. Les contrôles en place sont décrits ci-dessus ; ils ne valent pas certification.

**2. Avez-vous réalisé un test d'intrusion externe ?**
Non, pas de pentest externe complet. Le projet s'appuie sur CodeQL, OpenSSF Scorecard, des tests automatisés, des revues internes et un modèle de menaces public. Un pentest peut être commandé séparément.

**3. Où sont hébergées nos données ?**
Par défaut, elles restent sur vos machines. Les données que vous nous transmettez pour le support peuvent transiter par OVH (France), GitHub et Google (UE/États-Unis), encadrées par le [DPA.md](DPA.md).

**4. Collectez-vous de la télémétrie ?**
Non. OpenBridge n'envoie ni télémétrie, ni statistiques, ni rapport de plantage à CoopConnexion. Les rapports qualité sont locaux, désactivés par défaut et jamais transmis automatiquement.

**5. Le logiciel chiffre-t-il les données au repos ?**
Pas lui-même. Il faut activer le chiffrement du disque (BitLocker, LUKS, FileVault) et protéger les sauvegardes. Les secrets sont dans le coffre système lorsqu'il existe.

**6. Comment protégez-vous les secrets ?**
Coffre DPAPI sous Windows, variables d'environnement ou mémoire ailleurs, jamais de journalisation ni d'envoi au navigateur. Les secrets de CI et de release ne sont pas dans le dépôt.

**7. La MFA est-elle obligatoire ?**
C'est la règle interne sur les comptes critiques. La couverture effective doit être documentée avant tout engagement OEM. Aucune attestation formelle de couverture MFA n'est fournie à date.

**8. Qui peut accéder à notre installation OpenBridge ?**
Personne par défaut. CoopConnexion n'a pas d'accès distant permanent et ne reçoit aucune télémétrie. Un accès ponctuel n'a lieu qu'à votre demande écrite, avec les journaux que vous fournissez.

**9. Comment notifiez-vous un incident de sécurité ?**
Après confirmation, au plus tard sous 48 heures pour un incident affectant vos données ou services, avec une assistance pour la notification RGPD sous 72 heures si nécessaire.

**10. Le code source est-il ouvert ?**
Le cœur est publié sous **AGPL-3.0**. Le kit d'intégration est sous **Apache-2.0**. Les intégrations spécifiques et les éléments sous NDA peuvent rester privés.

**11. Comment gérez-vous les dépendances ?**
Inventaire dans [THIRD_PARTY.md](../../THIRD_PARTY.md), tests en CI, CodeQL et SBOM pour les releases. Il n'y a pas de bot de mise à jour dédié documenté ; les mises à jour sont suivies manuellement.

**12. L'IA peut-elle envoyer nos données à un tiers ?**
Pas par défaut. Les modèles tournent en local. Une IA distante n'est utilisée que si vous la configurez, avec consentement par requête et HTTPS hors réseau local.

**13. Utilisez-vous des clouds tiers ?**
OVH pour le site institutionnel, GitHub pour le code, la CI et le site OpenBridge, Google pour la messagerie. Les transferts hors UE sont encadrés par les clauses contractuelles types.

**14. Que se passe-t-il à la fin de vie d'une version ?**
Un préavis de 6 mois est donné, sauf vulnérabilité critique. Les correctifs de sécurité sont assurés pendant la période de support ; ensuite, une migration est recommandée.

**15. Êtes-vous assurés contre les incidents cyber ?**
La RC professionnelle est une condition de signature : son attestation doit être obtenue et annexée au bon de commande. Aucune assurance cyber spécifique n'est connue à la date du document ; le montant et les garanties restent à confirmer.

**16. Le logiciel est-il certifié pour un usage industriel critique ?**
Non. Le HUD industriel est une couche d'information, pas un système de sûreté. Il ne remplace ni arrêt d'urgence, ni anti-collision certifié, ni détection de personnes.

**17. Pouvons-nous auditer vos pratiques ?**
Oui, dans le cadre du [DPA.md](DPA.md) : questionnaire, revue documentaire et, une fois par an, audit à distance avec préavis de 30 jours. Un audit sur site ou un audit d'échantillons de code peut être convenu séparément.

**18. Que garantissez-vous exactement en sécurité ?**
Que le code livré est conforme à sa documentation, qu'il ne contient pas de code malveillant introduit par CoopConnexion et que les vulnérabilités sont traitées selon les délais du SLA. Aucune garantie d'absence totale de défaut ni d'usage ininterrompu n'est donnée.

## 15. Plan de maturation et conditions avant engagement OEM

Les actions suivantes sont des engagements de maturation, pas des certifications ni des garanties acquises. Elles sont suivies dans le registre de continuité et revues avec le partenaire OEM.

- **MFA :** activer et documenter la MFA sur tous les comptes critiques avant le premier engagement OEM.
- **Revue externe :** planifier un pentest ou une revue de code indépendante avant une distribution OEM à grande échelle.
- **Scan de secrets et dépendances :** ajouter un contrôle automatisé dédié et un bot de mise à jour, puis documenter les résultats.
- **Coffre hors Windows :** intégrer un coffre système pour Linux et macOS afin de ne plus dépendre des variables d'environnement.
- **Relais hérité :** interdire définitivement l'appairage PBKDF2 après migration des Companions, ou documenter une dérogation datée.
- **Flux industriel :** ajouter TLS/MQTTS, l'authentification du rappel et une limitation de débit par client.
- **Assurance :** obtenir l'attestation RC professionnelle et vérifier la couverture cyber avant tout appel d'offres.
- **Preuves :** conserver les résultats CodeQL, Scorecard, SBOM et tests de release pour la revue partenaire.
