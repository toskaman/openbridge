"""Benchmark reel du modele local openbridge-intent sur un corpus FR fixe.

Methodologie (jeu tenu a part): le corpus ci-dessous est fige AVANT tout
appel au modele et ses etiquettes viennent des fixtures du depot, pas de
l'invention de l'evaluateur. Chaque entree cite sa source en commentaire :
la table PARITY de tests/runtime/test_nl_intent_routing.py (lignes 293-420),
ou chaque requete francaise est deja etiquetee avec le skill_id attendu
(etat verifie par test_ten_skills_cover_the_full_catalog contre le
catalogue reel src.runtime.skills).

Protocole: deterministe (temperature 0), un warm-up court charge le modele
(keep_alive 5m), puis 12 appels /api/generate (urllib stdlib, comme
tests/unit/test_ollama_live_probe.py). Le modele doit repondre UNIQUEMENT
par l'etiquette exacte, une ligne (jeu ferme: les 12 etiquettes distinctes
du corpus sont listees dans la consigne). L'etiquette predite est la
premiere ligne non vide, depouillee des espaces et des backticks/guillemets
externes; aucun parseur JSON de secours -- le format natif JSON du modele
est couvert ailleurs (src/ai/own_model.py), ici on mesure la conformite
et la discrimination en etiquette seule.

Metriques imprimees AVANT les assertions: exactitude exacte, taux
d'etiquette valide (reponse dans le jeu d'etiquettes du corpus), latence
mediane et P95 (rang le plus proche) des 12 appels mesures (warm-up
exclu), plus la liste des erreurs (requete, attendu, obtenu).

Seuils assumes et non negocies: accuracy >= 0.70 ET valid-label >= 0.95.
Si le modele livre est sous les seuils, ce test reste ROUGE: c'est un
resultat honnete sur le modele, pas un echec de l'evaluation. Aucun seuil
ne doit etre baisse en douce pour obtenir un vert.

Stdlib uniquement. Aucun telechargement: garde en setUp (skipTest) si le
binaire ollama ou le modele openbridge-intent est absent.
"""

import json
import math
import os
import shutil
import statistics
import subprocess
import time
import unittest
import urllib.error
import urllib.request

_MODEL = "openbridge-intent:latest"
_MODEL_ALIASES = ("openbridge-intent", "openbridge-intent:latest")
_HTTP_TIMEOUT_S = 180.0
_TAGS_TIMEOUT_S = 5.0
_LIST_TIMEOUT_S = 10.0
_NUM_PREDICT = 32
_WARMUP_PROMPT = "Réponds uniquement : OK"

# Corpus FR fixe (12 requêtes, 12 étiquettes distinctes >= 5 exigées).
# Format : (requête FR, étiquette attendue) -- source par entrée ci-dessous.
_CORPUS = (
    # tests/runtime/test_nl_intent_routing.py:294-296 (PARITY, ble_scan_room)
    ("lance un scan bluetooth des appareils proches", "ble_scan_room"),
    # tests/runtime/test_nl_intent_routing.py:300-302 (PARITY, tv_volume_set)
    ("règle le volume de la tv à 7", "tv_volume_set"),
    # tests/runtime/test_nl_intent_routing.py:303-305 (PARITY, tv_volume_step)
    ("baisse le volume de la tv", "tv_volume_step"),
    # tests/runtime/test_nl_intent_routing.py:306-308 (PARITY, vacuum.start)
    ("démarre le ménage avec l'aspirateur", "vacuum.start"),
    # tests/runtime/test_nl_intent_routing.py:321-322 (PARITY, fabric.status)
    ("combien d'appareils sont en ligne", "fabric.status"),
    # tests/runtime/test_nl_intent_routing.py:323-325 (PARITY, app_launch)
    ("ouvre YouTube sur la télé", "app_launch"),
    # tests/runtime/test_nl_intent_routing.py:326-327 (PARITY, tv_wake)
    ("allume la tv", "tv_wake"),
    # tests/runtime/test_nl_intent_routing.py:332-333 (PARITY, ui.generate)
    ("fais-moi une télécommande pour mon téléphone", "ui.generate"),
    # tests/runtime/test_nl_intent_routing.py:334-336 (PARITY, capability_probe)
    ("teste ce que la tv sait faire", "capability_probe"),
    # tests/runtime/test_nl_intent_routing.py:337-338 (PARITY, help.tutorial)
    ("comment activer le débogage adb ?", "help.tutorial"),
    # tests/runtime/test_nl_intent_routing.py:339-341 (PARITY, home.turn_on)
    ("allume la lampe de la cuisine", "home.turn_on"),
    # tests/runtime/test_nl_intent_routing.py:342-344 (PARITY, home.turn_off)
    ("coupe la prise", "home.turn_off"),
)

_LABELS = sorted({expected for _query, expected in _CORPUS})


def _endpoint():
    """Mirror tests/unit/test_ollama_live_probe._endpoint (stdlib copy)."""
    explicit = (os.environ.get("OB_OLLAMA_ENDPOINT") or "").strip()
    if explicit:
        return explicit.rstrip("/")
    host = (os.environ.get("OLLAMA_HOST") or "").strip()
    if host:
        host = host.rstrip("/")
        if host.startswith(("http://", "https://")):
            return host
        if host.startswith(":"):
            return "http://127.0.0.1%s" % host
        if ":" in host:
            return "http://%s" % host
        return "http://%s:11434" % host
    port = (os.environ.get("OB_OLLAMA_PORT") or "").strip()
    if port.isdigit():
        return "http://127.0.0.1:%s" % port
    return "http://127.0.0.1:11434"


def _opener():
    # Bypass any env proxy for the loopback server, like the live probe.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _normalise(name):
    return name[: -len(":latest")] if name.endswith(":latest") else name


def _model_present(binary, base):
    """True if openbridge-intent is installed locally; never pulls."""
    installed = []
    if binary is not None:
        try:
            proc = subprocess.run(
                [binary, "list"], capture_output=True, text=True,
                timeout=_LIST_TIMEOUT_S,
            )
            if proc.returncode == 0:
                for line in proc.stdout.splitlines()[1:]:  # skip NAME header
                    parts = line.split()
                    if parts:
                        installed.append(parts[0])
        except (OSError, subprocess.TimeoutExpired):
            installed = []
    if not installed:
        try:
            with _opener().open(base + "/api/tags", timeout=_TAGS_TIMEOUT_S) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            installed = [m["name"] for m in data.get("models", []) if m.get("name")]
        except Exception:  # server unreachable -> honest skip upstream
            installed = []
    wanted = {_normalise(a) for a in _MODEL_ALIASES}
    return any(_normalise(n) in wanted for n in installed)


_BINARY = shutil.which("ollama")
_BASE = _endpoint()
_MODEL_OK = _BINARY is not None and _model_present(_BINARY, _BASE)
if _BINARY is None:
    _SKIP_REASON = "intent eval skipped: ollama binary not on PATH (typical in CI)"
elif not _MODEL_OK:
    _SKIP_REASON = (
        "intent eval skipped: %s not installed locally; no pull attempted" % _MODEL
    )
else:
    _SKIP_REASON = "intent eval unavailable"


def _generate(prompt, num_predict=_NUM_PREDICT):
    """One timed POST /api/generate. Returns (status, text, elapsed_s, error)."""
    payload = {
        "model": _MODEL,
        "prompt": prompt,
        "stream": False,
        "think": False,
        "keep_alive": "5m",
        "options": {"temperature": 0, "num_predict": num_predict},
    }
    req = urllib.request.Request(
        _BASE + "/api/generate",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.perf_counter()
    try:
        with _opener().open(req, timeout=_HTTP_TIMEOUT_S) as resp:
            status = resp.status
            raw = resp.read()
        error = ""
    except urllib.error.HTTPError as exc:
        status = exc.code
        try:
            raw = exc.read()
        except Exception:
            raw = b""
        error = "HTTP %s" % exc.code
    except Exception as exc:  # timeout, connexion refusee, etc. -> erreur mesuree
        return 0, "", time.perf_counter() - t0, "%s: %s" % (type(exc).__name__, exc)
    elapsed = time.perf_counter() - t0
    text = ""
    if status == 200:
        try:
            data = json.loads(raw.decode("utf-8"))
            text = data.get("response") or (data.get("message") or {}).get("content") or ""
        except Exception as exc:
            error = "reponse illisible: %s" % exc
    return status, text, elapsed, error


def _build_prompt(query):
    return (
        "Tu es un classifieur d'intentions OpenBridge.\n"
        "Étiquettes possibles : %s.\n"
        "Pour la requête ci-dessous, réponds UNIQUEMENT avec l'étiquette "
        "exacte, sur une seule ligne, sans JSON, sans guillemets, sans "
        "explication.\n"
        "Requête : %s\n"
        "Étiquette :"
    ) % (", ".join(_LABELS), query)


def _extract_label(raw_text):
    """Première ligne non vide, espaces/backticks/guillemets externes retirés."""
    for line in (raw_text or "").splitlines():
        cleaned = line.strip().strip("`").strip().strip("\"'").strip()
        if cleaned:
            return cleaned
    return ""


def _p95(latencies):
    if not latencies:
        return 0.0
    ordered = sorted(latencies)
    return ordered[max(0, math.ceil(0.95 * len(ordered)) - 1)]


class TestOllamaIntentEval(unittest.TestCase):
    """Exactitude du modèle local sur corpus FR figé étiqueté depuis le dépôt."""

    def setUp(self):
        if not _MODEL_OK:
            self.skipTest(_SKIP_REASON)

    def test_intent_accuracy_on_fixed_french_corpus(self):
        self.assertGreaterEqual(len(_CORPUS), 12)
        self.assertGreaterEqual(len(_LABELS), 5)

        # Warm-up: charge le modèle à froid sans polluer les latences mesurées.
        w_status, w_text, w_elapsed, w_error = _generate(_WARMUP_PROMPT, num_predict=8)
        print(
            "[intent-eval] warm-up model=%s http=%s latency_s=%.3f error=%r response=%r"
            % (_MODEL, w_status, w_elapsed, w_error, w_text.strip()[:80]),
            flush=True,
        )

        latencies = []
        errors = []
        correct = 0
        valid = 0
        for query, expected in _CORPUS:
            status, text, elapsed, error = _generate(_build_prompt(query))
            latencies.append(elapsed)
            predicted = _extract_label(text)
            if predicted in _LABELS:
                valid += 1
            if predicted == expected:
                correct += 1
            else:
                detail = predicted or ("<vide>" + (" [%s]" % error if error else ""))
                errors.append(
                    "requête=%r attendu=%r obtenu=%r http=%s latent=%.3fs%s"
                    % (
                        query,
                        expected,
                        detail,
                        status,
                        elapsed,
                        (" erreur=%s" % error) if error else "",
                    )
                )
            print(
                "[intent-eval] query=%r expected=%r predicted=%r http=%s latency_s=%.3f"
                % (query, expected, predicted, status, elapsed),
                flush=True,
            )

        total = len(_CORPUS)
        accuracy = correct / total
        valid_rate = valid / total
        median_s = statistics.median(latencies) if latencies else 0.0
        p95_s = _p95(latencies)

        print("[intent-eval] ===== RESULTATS (modèle %s) =====" % _MODEL, flush=True)
        print("[intent-eval] n=%d correct=%d accuracy=%.4f" % (total, correct, accuracy), flush=True)
        print("[intent-eval] valid-label=%d/%d rate=%.4f" % (valid, total, valid_rate), flush=True)
        print("[intent-eval] latence mediane=%.3fs P95=%.3fs" % (median_s, p95_s), flush=True)
        if errors:
            print("[intent-eval] erreurs (%d):" % len(errors), flush=True)
            for entry in errors:
                print("[intent-eval]   %s" % entry, flush=True)
        else:
            print("[intent-eval] erreurs: aucune", flush=True)

        summary = (
            "accuracy=%.4f (%d/%d) valid=%.4f (%d/%d) median=%.3fs p95=%.3fs erreurs=%d"
            % (accuracy, correct, total, valid_rate, valid, total, median_s, p95_s, len(errors))
        )
        self.assertGreaterEqual(
            accuracy, 0.70, "accuracy exacte sous le seuil 0.70 -- %s" % summary
        )
        self.assertGreaterEqual(
            valid_rate, 0.95, "taux d'étiquette valide sous le seuil 0.95 -- %s" % summary
        )


if __name__ == "__main__":
    unittest.main()
