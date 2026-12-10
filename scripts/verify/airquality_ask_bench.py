# SPDX-License-Identifier: AGPL-3.0-only
"""Ask a running OpenBridge the same air question in many shapes, and print each answer.

Usage: python scripts/verify/airquality_ask_bench.py --port 18765

It uses the real reading of the configured AirGradient ONE. A run fails when an answer does not use the language
of its question, when an answer shows a number and the question did not ask for the thresholds, or when an answer
has no reading behind it (monitor offline or reading too old). It only reads: nothing is written to the device.

Exit codes: 0 all answers are valid, 1 an invalid answer, 2 OpenBridge cannot be reached, 3 no usable reading.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request

QUESTIONS = [
    ("Quelle est la qualité de l'air ?", 'fr'),
    ("Quel est la qualité de l'air ?", 'fr'),
    ("Est-ce que l'air est bon ?", 'fr'),
    ("Je peux respirer ?", 'fr'),
    ("Y a-t-il des particules ?", 'fr'),
    ("Quelqu'un fume ?", 'fr'),
    ("Y a-t-il trop de CO2 ?", 'fr'),
    ("Le dioxyde de carbone monte ?", 'fr'),
    ("Faut-il aérer ?", 'fr'),
    ("Ouvre la porte", 'fr'),
    ("Qu'est-ce que je dois faire ?", 'fr'),
    ("Puis-je dormir ici ?", 'fr'),
    ("Pourquoi l'air est mauvais ?", 'fr'),
    ("Mon bébé peut rester ?", 'fr'),
    ("Quel capteur utilisez-vous ?", 'fr'),
    ("Quels sont les seuils ?", 'fr'),
    ("How is the air?", 'en'),
    ("Are there particles?", 'en'),
    ("Is there too much CO2?", 'en'),
    ("Should I open the windows?", 'en'),
    ("Why is the air bad?", 'en'),
    ("What are the limits?", 'en'),
    ("Can my dog stay?", 'en'),
    ("Quelle heure est-il ?", 'fr'),
]


def get(base, path, timeout=10):
    with urllib.request.urlopen(base + path, timeout=timeout) as response:
        return json.load(response)


def post(base, path, token, body):
    request = urllib.request.Request(
        base + path,
        data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Origin': base, 'X-CSRF-Token': token},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--port', type=int, default=18765, help='port of the running OpenBridge (default 18765)')
    args = parser.parse_args(argv)
    base = f'http://127.0.0.1:{args.port}'
    try:
        token = get(base, '/api/session', timeout=5)['csrf_token']
        reading = get(base, '/api/airquality')
    except (urllib.error.URLError, OSError, KeyError, ValueError) as error:
        print(f'cannot reach OpenBridge on {base}: {error}')
        print('start it first: python -m src.cli serve')
        return 2
    metrics = reading.get('metrics') or {}
    print(f"reading: PM2.5 {metrics.get('pm02')} / CO2 {metrics.get('rco2')} "
          f"(online={reading.get('online')}, age={reading.get('age_s')} s)\n")
    if not reading.get('online'):
        print('the monitor is offline: the answers cannot be checked against a live reading.')
        return 3
    failures = 0
    for question, lang in QUESTIONS:
        answer = post(base, '/api/airquality/ask', token, {'device_id': 'air', 'text': question})
        number = re.search(r'\d', answer['text'].replace('CO2', ''))
        problems = []
        if number and answer['intent'] != 'threshold':
            problems.append('NUMBER')
        if answer.get('lang') != lang:
            problems.append('LANGUAGE')
        if answer.get('quality') == 'unknown':
            problems.append('NO READING')
        failures += 1 if problems else 0
        print(f"[{answer['intent']:9}] {answer['lang']} {answer['quality']:7} "
              f"{' '.join(problems) or 'ok':13} {question}")
        print(f"           {answer['text']}")
    print(f'\n{len(QUESTIONS)} questions, {failures} invalid answer(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
