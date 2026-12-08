> **Français** · [English](AI_PROVIDERS.md)
> Version française. En cas d’écart, la version anglaise fait foi.

# Connecter votre propre IA ou API

OpenBridge ne fournit **aucun modèle payant**. Dès l’installation, toutes les fonctions d’IA tournent sur votre
propre machine, gratuitement :

| Niveau dans Ask | Modèle | Où il tourne | Coût |
|---|---|---|---|
| **Fast** | Meta Llama 3.2 3B (`llama3.2:3b-instruct-q4_K_M`) | ce PC (Ollama) | gratuit |
| **Smart** | Muse Glimmer 30B (`muse-glimmer:30b-q4_K_M`, poids ouverts) | ce PC (Ollama) | gratuit |
| **Pro** | **l’IA que vous connectez vous-même** (cette page) | là où vous la pointez | facturé par votre fournisseur, le cas échéant |
| **Auto** | Fast/Smart d’abord, puis votre IA connectée si elle est autorisée | s. o. | s. o. |

Les appareils restent pleinement utilisables sans aucun modèle. Un modèle sert uniquement à transformer des
demandes en langage naturel en intentions, que vous approuvez encore avant toute exécution.

> **Supprimé dans cette version.** L’ancien niveau hébergé Meta « Muse Spark », son registre de crédits
> promotionnels, son budget cloud, son escalade cloud, sa transcription vocale hébergée et l’option `--spend`
> ont disparu. Les preuves historiques qui les mentionnent (sous `docs/evidence/`, `docs/archive/`,
> `docs/audits/`) enregistrent des exécutions passées et restent inchangées.

## Ce que vous pouvez connecter

Tout serveur qui parle l’une de ces deux API :

| `kind` | API | Exemples |
|---|---|---|
| `openai` | `POST {base_url}/chat/completions` (compatible OpenAI) | LM Studio, llama.cpp `llama-server`, vLLM, LocalAI, Jan, OpenRouter, Together, Groq, Mistral, OpenAI |
| `ollama` | `POST {base_url}/api/chat` | Ollama sur un autre PC de votre réseau local, ou sur un autre port Ollama |

## Depuis l’application

**Settings → Connected AI → Connect an AI / API.** Choisissez un préréglage (LM Studio, Ollama, llama.cpp,
OpenRouter) ou remplissez les champs à la main, puis **Connect** et **Test**. Le fournisseur devient l’option
**Pro** dans Ask. Vous pouvez changer de fournisseur actif, arrêter de l’utiliser ou le supprimer à tout moment.

## En ligne de commande

```bash
# LM Studio on this PC (no key)
python -m src.cli ai add --name lmstudio --kind openai \
  --base-url http://127.0.0.1:1234/v1 --model qwen2.5-7b-instruct

# Ollama on another PC of your home network
python -m src.cli ai add --name nas --kind ollama \
  --base-url http://192.168.1.20:11434 --model llama3.1:8b

# llama.cpp server
python -m src.cli ai add --name llamacpp --kind openai \
  --base-url http://127.0.0.1:8080/v1 --model local

# A hosted API: the key is typed at a hidden prompt and stored in the OS secret store
python -m src.cli ai add --name openrouter --kind openai \
  --base-url https://openrouter.ai/api/v1 --model meta-llama/llama-3.3-70b-instruct --store-key
#   ...or keep it in an environment variable instead:
python -m src.cli ai add --name openrouter --kind openai \
  --base-url https://openrouter.ai/api/v1 --model meta-llama/llama-3.3-70b-instruct \
  --api-key-env OPENROUTER_API_KEY

python -m src.cli ai list                    # providers, active one, local/remote, key stored?
python -m src.cli ai use openrouter          # choose the active provider
python -m src.cli ai test lmstudio           # sends "Reply with exactly: OK"
python -m src.cli ai test openrouter --consent ALLOW-REMOTE   # remote providers need consent
python -m src.cli ai remove openrouter       # also deletes its stored key
```

Ensuite, `python -m src.cli capabilities generate ... --model CUSTOM` (ou `AUTO`) et l’option **Pro** du panneau
Ask l’utilisent. `python -m src.cli doctor` et `models status` l’affichent comme
`connected AI (manual)`.

Options : `--timeout-s 5..300` (60 par défaut), `--max-tokens 64..8192` (1024 par défaut),
`--json-mode` (demande `response_format: json_object` ; uniquement si votre serveur le prend en charge),
`--no-activate` (ajoute sans rendre le fournisseur actif).

## API HTTP (serveur local)

| Méthode | Chemin | Corps |
|---|---|---|
| GET | `/api/v2/ai/providers` | → `{active, providers[], kinds, paid_models_built_in: false}` |
| POST | `/api/v2/ai/providers` | `{name, kind, base_url, model, api_key?, api_key_env?, timeout_s?, max_tokens?, json_mode?, activate?}` |
| POST | `/api/v2/ai/providers/test` | `{name, consent?}` (`consent: true` requis pour un fournisseur distant) |
| POST | `/api/v2/ai/providers/activate` | `{name}` (ou `null` pour n’en utiliser aucun) |
| POST | `/api/v2/ai/providers/remove` | `{name}` |

Les routes POST ont besoin du jeton CSRF de session (`X-CSRF-Token`, obtenu via `GET /api/session`), comme
toutes les autres routes d’écriture. `api_key` est écrit dans le coffre de secrets du système et n’est jamais
renvoyé.

## Règles de sécurité (appliquées dans le code)

- **Aucune clé dans un fichier ni sur la ligne de commande.** Le fichier des fournisseurs refuse un champ
  `api_key`. Les clés vivent dans le coffre de secrets du système (Windows DPAPI, nom `ai-key-<provider>`) ou
  dans une variable d’environnement désignée par `--api-key-env`. Les messages d’erreur ne répètent jamais une
  clé ni le corps d’une requête.
- **https hors de votre réseau.** Le `http://` en clair n’est accepté que pour la boucle locale et les adresses
  LAN privées (127.0.0.0/8, ::1, 10/8, 172.16/12, 192.168/16, link-local, `*.local`, `*.lan`).
- **Hors de ce PC signifie consentement.** Seul un fournisseur en boucle locale compte comme *local*. Tout le
  reste, y compris un autre PC de votre LAN, est étiqueté *hors de ce PC* : Ask demande un consentement
  explicite pour chaque requête, le coupe-circuit s’applique toujours et `ai test` exige
  `--consent ALLOW-REMOTE`.
- **Registre fermé en cas d’échec.** Un appel de modèle n’est autorisé que vers un modèle local intégré ou vers
  la paire exacte (modèle, point de terminaison) que le propriétaire a connectée. Tout le reste est refusé avant
  qu’un seul octet ne soit envoyé.
- **Aucune surprise sur le réseau.** Les proxys système sont ignorés, les redirections refusées (la clé n’est
  jamais transmise à un autre hôte), les réponses sont bornées (512 Ko), et la réponse doit être un seul objet
  JSON pour l’analyse d’intention ; tout le reste devient *escalade requise*, jamais une action devinée.
- **Toujours l’approbation d’abord.** Une IA connectée ne fait que proposer une intention. L’aperçu, le
  consentement et la vérification par relecture restent identiques à ceux des modèles locaux.

## Où la liste est stockée

`%LOCALAPPDATA%\OpenBridge\ai_providers.json` sous Windows, `~/.local/share/OpenBridge/ai_providers.json`
ailleurs (remplaçable avec `OPENBRIDGE_AI_PROVIDERS`). Le fichier ne contient que des noms, des URL et des
identifiants de modèles. Hors Windows, il n’existe pas encore d’intégration au coffre de secrets du système :
utilisez `--api-key-env`.
