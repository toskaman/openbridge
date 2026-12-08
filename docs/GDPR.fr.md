> **Français** · [English](GDPR.md)
> Version française d’information. En cas d’écart, la version anglaise fait foi.

# Données personnelles et RGPD

Comment OpenBridge traite les données personnelles, pour les propriétaires, pour les entreprises qui l’évaluent ou le déploient, et pour les partenaires.
[Version française](#version-française). Cette page décrit le logiciel ; elle ne constitue pas un avis juridique et n’a pas encore été relue par un conseil juridique.

## En bref

OpenBridge fonctionne sur **votre** machine. L’auteur d’OpenBridge ne reçoit **aucune** donnée personnelle de sa part : ni télémétrie, ni compte, ni statistiques, ni rapports de plantage ([note de confidentialité](PRIVACY.fr.md)). Celui qui exploite OpenBridge décide de ce qu’il traite et c’est lui que le RGPD concerne.

| Qui l’exploite | Rôle au titre du RGPD |
|---|---|
| Une personne, à son domicile | Généralement hors du champ du RGPD (activité domestique, art. 2(2)(c)) |
| Une entreprise (évaluation, usage interne, produit) | L’entreprise est le **responsable de traitement** pour ce que son installation traite |
| L’auteur d’OpenBridge | Ni responsable de traitement ni sous-traitant des installations ; sous-traitant uniquement pour les fichiers qu’un partenaire choisit de lui envoyer dans le cadre d’un accord écrit |

## Ce qu’une installation traite, et où cela reste

Tout dans le dossier de données OpenBridge du PC (`%LOCALAPPDATA%\OpenBridge` sous Windows, `~/.local/share/OpenBridge` ailleurs) :

| Donnée | Fichier | Personnelle ? | Conservée |
|---|---|---|---|
| Inventaire des appareils (pseudonymes salés, catégories, libellés que vous avez donnés) | dossier de données | les libellés peuvent l’être (par exemple « la lampe d’Anna ») | jusqu’à suppression |
| Demandes saisies et vocales | traitées sur le PC ; l’audio n’est pas enregistré ; le texte peut apparaître dans les reçus et les journaux | oui | jusqu’à suppression |
| Reçus, approbations, journaux de preuves | dossier de données | peuvent révéler des habitudes | jusqu’à suppression |
| Ce qu’OpenBridge a appris par appareil | `device_learning.json` | indirectement (habitudes) | jusqu’à `openbridge learn reset` |
| Liens et compétences des appareils | `device_links.json`, `skill_library.json` | indirectement | jusqu’à suppression |
| Rapports qualité (désactivés par défaut) | `quality.json` | non : uniquement des comptages par modèle et micrologiciel | jusqu’à `quality disable --forget` |
| Adresse et jeton Home Assistant, clés Tuya | `home_assistant.json`, `tuya.json`, le coffre du système (`vault`) | identifiants | jusqu’à déconnexion |
| Clés d’appairage des Companion | dossier de données et appareil appairé | non | jusqu’à révocation |

Les clips vocaux sont transcrits sur le PC et l’audio n’est pas enregistré. Les numéros de série et adresses bruts des appareils n’atteignent jamais le graphe partagé.

## Quand des données quittent le PC

Uniquement lorsque le propriétaire le configure : connexion manuelle d’une IA distante (chaque demande part alors vers cette adresse, avec consentement par demande), un appareil qui parle au cloud de son propre fabricant, ou le propriétaire qui envoie un fichier exporté (compétences, rapport qualité). Pour une entreprise, un fournisseur d’IA distante est un sous-traitant ou un tiers : vérifiez ses conditions et tout transfert hors de l’UE avant de le connecter.

## Droits des personnes concernées

Tout est local et lisible, donc une installation peut répondre elle-même aux demandes d’accès, de rectification et d’effacement : `openbridge learn reset --consent ALLOW`, `openbridge quality disable --forget`, `openbridge skills remove ID`, `openbridge links remove ID`, révocation des appairages, ou suppression du dossier de données. Les personnes qui vivent ou travaillent là où OpenBridge fonctionne doivent être informées de ce qu’il fait, en particulier de l’historique vocal et de l’activité des appareils.

## Entreprises : une liste de contrôle

- Enregistrez le traitement dans votre registre ; nommez la finalité (par exemple, tester vos appareils).
- Conservez les reçus et les apprentissages seulement le temps nécessaire, puis effacez-les.
- Ne connectez pas une IA distante avec des demandes personnelles sans avoir évalué le fournisseur.
- Pour un usage professionnel, informez le personnel et consultez le comité social et économique (CSE) lorsque la réglementation l’exige.
- Une analyse d’impact relative à la protection des données (AIPD) peut être nécessaire pour le traitement vocal à grande échelle.

## Partenaires

Les documents, SDK, micrologiciels et données de test partagés sous NDA restent hors du dépôt public. Les fichiers de rapports qualité ne contiennent aucune donnée personnelle par conception ; lorsqu’un contrat partenaire prévoit le traitement de données personnelles, l’accord inclut des clauses de sous-traitance (art. 28). Contact : [info@lepcpro.fr](mailto:info@lepcpro.fr?subject=OpenBridge%3A%20GDPR).

---

## Version française

Cette page est la version française de la note sur les données personnelles et le RGPD. La version anglaise reste la version de référence ; en cas d’écart, elle fait foi. Pour une question juridique précise, consultez un conseil qualifié : cette traduction est fournie à titre d’information.
