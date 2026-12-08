> **Français** · [English](SKILL_PACKS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Packs de skills

Un pack de skills est un ensemble de [skills](SKILLS.fr.md) prêts à l’emploi qui font fonctionner ensemble des appareils
de marques différentes, installé en une commande. Un pack ne nomme jamais les appareils de quelqu’un : il nomme des
**rôles** (« un aspirateur robot », « une TV ou une enceinte ») et chaque rôle accepte des catégories d’appareils.
Quand vous installez un pack, chaque rôle est associé à un de vos appareils, chaque étape est résolue pour la marque
de cet appareil (un Roborock via Home Assistant et un robot Tuya reçoivent des commandes différentes), et les skills
sont enregistrés **non approuvés**. Vous les lisez, approuvez ceux que vous voulez, et à partir de ce moment ils
s’exécutent sans modèle d’IA.

```text
openbridge skills packs --lang fr
openbridge skills install-pack quiet-cleaning --map robot=vacuum.kitchen
openbridge skills list
openbridge skills approve skill-1a2b3c4d --consent ALLOW
```

Un rôle qui ne peut correspondre qu’à un seul appareil est associé automatiquement ; sinon, la commande liste les
candidats et demande `--map ROLE=ENTITY`. Un pack est installé en entier ou pas du tout.

## Packs fournis avec OpenBridge

| Pack | Rôles | Ce qu’il fait |
|---|---|---|
| `cinema` | TV ou enceinte, lumière variable | La lumière baisse quand un film démarre et remonte à la pause ; un bouton « Soirée cinéma » |
| `leaving-home` | lumière ou prise, TV ou enceinte, aspirateur robot | « Je sors » : lumières et TV éteintes, le robot démarre. « Je rentre » : lumière allumée, le robot retourne à sa base |
| `quiet-cleaning` | lecteur multimédia, aspirateur robot | Le robot se met en pause dès que la TV ou l’enceinte joue |
| `good-morning` | thermostat, lumière variable, stores | Réveil en semaine et le week-end : chauffage, lumière douce, puis ouverture des stores |
| `good-night` | TV ou enceinte, lumière ou prise, serrure | Un seul bouton : TV éteinte, lumière éteinte, porte verrouillée (OpenBridge ne déverrouille jamais) |
| `energy-saver` | lumière variable, prise veille | « Soirée éco » : lumière à 30 %, prise éteinte ; les prises sont coupées de nouveau chaque nuit à 1:00 ; « Retour à la lumière normale » restaure 80 % |

Chaque pack existe en français et en anglais.

## Sécurité

Un pack n’ajoute aucun pouvoir. Ses étapes ne peuvent utiliser que les primitives autorisées dans un skill ; chaque
exécution passe par l’exécuteur (schéma, refus de politique, consentement, relecture, reçu), et rien ne s’exécute
avant votre approbation. Les étapes qui ne peuvent pas être annulées (démarrer un robot, ouvrir des stores, verrouiller
une porte) viennent en dernier dans chaque pack fourni, car une exécution s’arrête à la première étape non vérifiée.

Les packs fournis avec OpenBridge sont épinglés : `src/runtime/packs/INDEX.json` contient le SHA-256 de chaque fichier,
et un fichier modifié après revue n’est pas listé. La suite de tests échoue si un pack et son empreinte divergent.

## Packs partenaires

Un pack partenaire montre l’appareil du partenaire fonctionnant avec d’autres marques, comme une routine partageable,
mais en local et avec relecture. Il utilise le même format avec
`"publisher": {"name": "...", "kind": "partner", "url": "..."}`.

1. Écrivez le pack (format ci-dessous). Préférez des rôles qui acceptent plusieurs catégories, pour que le pack
   fonctionne dans davantage de foyers.
2. Lancez `openbridge skills pack-check acme-cinema.json`. La commande signale les erreurs de structure ou affiche
   l’identifiant et le SHA-256.
3. Envoyez le fichier. Après revue, il est placé dans `src/runtime/packs/`, `INDEX.json` est régénéré avec
   `skill_packs.build_index()`, et le pack est livré dans la version suivante. Les offres partenaires incluent ce
   service (voir [Offres](partners/PLANS.fr.md)).

```json
{"format": "openbridge-skillpack/1", "id": "acme-cinema", "version": "1.0.0",
 "title": {"en": "Acme cinema", "fr": "Cinéma Acme"},
 "description": {"en": "...", "fr": "..."},
 "publisher": {"name": "Acme Lighting", "kind": "partner", "url": "https://example.com"},
 "roles": {"tv": {"categories": ["media_player"], "label": {"en": "A TV or speaker", "fr": "Une TV ou enceinte"}},
           "light": {"categories": ["light"], "label": {"en": "An Acme light", "fr": "Une lumière Acme"}}},
 "skills": [{"name": {"en": "Dim on play", "fr": "Tamiser à la lecture"},
             "trigger": {"kind": "state", "device": "@tv", "state": "playing"},
             "steps": [{"device": "@light",
                        "by_category": {"light": {"primitive": "ha_set",
                                                  "params": {"action": "set_brightness", "value": 15}}}}]}]}
```

Règles vérifiées par `pack-check` : 1 à 8 rôles, 1 à 12 skills, chaque étape indique quoi faire pour chaque catégorie
acceptée par son rôle et prise en charge, uniquement des primitives de skill, et une fois résolu chaque skill doit
être un skill valide (1 à 8 étapes, un skill déclenché par un état n’agit jamais sur son propre appareil
déclencheur).
