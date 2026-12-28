> **Français** · [English](RELAY_SECURITY.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Modèle de sécurité des relais et des télécommandes (B3)

Périmètre : les relais OpenBridge Companion (téléphone Android, TV, montre Wear OS) appairés à un PC OpenBridge, et les
télécommandes que leur propriétaire autorise. Ce document est destiné à la revue ; il décrit ce que le code applique aujourd’hui.

## Actifs et acteurs
- **Propriétaire** : la personne devant le PC. Elle crée chaque contrôle et chaque appairage de relais.
- **PC** : le seul endroit où résident la compétence, la cible et les paramètres d’un contrôle, et où chaque action est routée (B2),
  consentie et exécutée (reçus de l’Executor, file de reprise).
- **Companion** : détient une clé d’appairage et, pour les télécommandes, uniquement des paires `{control_id, label}`.

## Ce qu’un appareil appairé peut et ne peut pas faire
| Peut | Ne peut pas |
|---|---|
| Rapporter les résultats d’un scan BLE quand le PC le demande (borné, validé) | Choisir la compétence, la cible ou les paramètres d’un contrôle |
| Mettre en file une requête `{request_id, control_id, seq, pressed_at, gesture, touch}` pour un contrôle accordé par le propriétaire | Inventer un contrôle : les identifiants inconnus sont ignorés |
| Afficher le résultat signé par le PC | Faire répéter une action au PC : un identifiant de requête ne s’exécute qu’une fois (registre d’invocations) ; les résultats échoués ou incertains ne sont jamais réémis |
| | Joindre le PC de lui-même : le PC interroge le canal de relais signé. Une exception : un téléphone appairé peut récupérer sa propre mise à jour, par une requête signée à usage unique, sur le port 18871 ([THREAT_MODEL.md](THREAT_MODEL.fr.md)) |

## Contrôles appliqués (côté PC, au moment de l’envoi)
- La génération d’autorisation du contrôle existe toujours. Une nouvelle autorisation crée de nouveaux identifiants, une révocation supprime l’autorisation, et les deux sont vérifiées sous verrou juste avant l’invocation.
- L’empreinte de la clé du relais correspond toujours ; un nouvel appairage invalide les autorisations.
- L’heure de la requête sur l’appareil est comprise dans une fenêtre de ±30 s.
- La route B2 est sélectionnée et à l’état READY, et le bail est lié à l’acteur `relay:<id>`, à l’identité de la cible, à la révision d’autorité et aux paramètres exacts.
- Limite de débit par contrôle (0,5 s), et suspension après plus de 3 requêtes en 10 s jusqu’à une nouvelle autorisation du propriétaire.
- L’arrêt (`server_close`) arrête l’interrogateur et les nouvelles admissions d’envoi. Une opération déjà admise avant l’arrêt ou la révocation peut se terminer ; il ne s’agit pas d’une annulation physique.
- Les réponses différées d’autorisation du propriétaire ne peuvent pas restaurer un contrôle après une révocation plus récente. Le PC vérifie la dernière génération de mise à jour par relais et la clé d’appairage avant d’installer une autorisation. Une fiche d’appareil peut être en retard pendant des mises à jour concurrentes ; les identifiants périmés restent non autorisés sur le PC.

## Côté appareil
- **Maintenir pour envoyer :** un appui simple n’envoie rien ; un appui long est nécessaire.
- **Une seule pression en vol par contrôle :** le bouton affiche « Sending… » et reste désactivé jusqu’à l’arrivée du résultat signé du PC ou pendant 20 s.
- **Livraison au plus une fois :** une requête récupérée par le PC et sans réponse affiche « Not confirmed » et n’est jamais renvoyée. Le propriétaire vérifie l’appareil et appuie de nouveau.

## Risques résiduels (acceptés, documentés)
1. **Pas d’authentification de l’utilisateur sur l’appareil.** Toute personne tenant la montre ou le téléphone appairé et déverrouillé peut appuyer sur les contrôles autorisés. L’impact est borné par ce que le propriétaire a autorisé (compétences, cible, paramètres), par la révocation depuis le PC et par la limite de débit et la suspension en cas de rafale.
   - Atténuation : n’autoriser que les contrôles que vous accepteriez de la part de toute personne tenant l’appareil.
   - Suite facultative : exiger que le verrouillage de l’appareil ait été déverrouillé récemment.
2. **La livraison au plus une fois peut perdre une pression**, par exemple si le PC plante entre la récupération et l’envoi. L’appareil affiche « Not confirmed » ; rien n’est retenté automatiquement.
3. **Touches fantômes sur une montre non portée.** Le 28 octobre, 2 appuis sur la première version ont conduit à 16 exécutions. Avec le maintien pour envoyer, une seule pression en vol, la suspension en cas de rafale et les preuves enregistrées de geste et de toucher, l’essai en présence du propriétaire a montré un maintien → une exécution. La cause initiale n’est toujours pas prouvée.
4. **Transport sur le réseau local.** Le trafic du relais essaie d’abord l’URL directe sur le réseau local, puis se rabat sur `adb forward` (`src/adapters/android.py:261-271` `relay_urls` ; appairage direct sur le réseau local prouvé sur matériel le 31 octobre, `docs/evidence/s6-watch-tv-volume-01nov.md`). Les messages sont signés en HMAC avec une clé dérivée du code d’appairage affiché à l’écran (PBKDF2, 200 000 itérations), avec des nonces qui expirent. Quand `aead1` est négocié (le Companion ≥0.10.0 le déclare ; `src/fabric/aead.py:1-15`, chiffrement puis MAC, négocié à l’appairage `src/server.py:525-529`, texte en clair refusé ensuite `src/fabric/aead.py:90`), les charges utiles sont scellées ; seul le trafic d’avant la négociation ou hérité reste signé mais en clair sur le réseau local de confiance.

Les poussées de contrôle du propriétaire sont sérialisées par accusé de réception et publication locale, avec une vérification de génération avant l’envoi. Une mise à jour plus récente du propriétaire révoque immédiatement l’autorité locale pendant qu’une poussée plus ancienne se termine ; après les accusés de réception réussis, les boutons du Companion et les autorisations locales convergent vers la mise à jour la plus récente. Une panne de transport peut laisser la présentation de l’appareil incertaine ; les identifiants périmés restent refusés localement.
