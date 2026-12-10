# SPDX-License-Identifier: AGPL-3.0-only
"""Ask a running OpenBridge the same air question in many shapes, and print each answer.

Usage: python scripts/verify/airquality_ask_bench.py --port 18765

It uses the real reading of the configured AirGradient ONE. The script fails when an answer shows a number and
the question did not ask for the thresholds. The printed intent, language and level let you check the rest by eye:
the answer must use the language of the question and state a level in words. Nothing is written to the device.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request

QUESTIONS = [
    "Quelle est la qualité de l'air ?",
    "Quel est la qualité de l'air ?",
    "Est-ce que l'air est bon ?",
    "Je peux respirer ?",
    "Y a-t-il des particules ?",
    "Quelqu'un fume ?",
    "Y a-t-il trop de CO2 ?",
    "Le dioxyde de carbone monte ?",
    "Faut-il aérer ?",
    "Ouvre la porte",
    "Qu'est-ce que je dois faire ?",
    "Puis-je dormir ici ?",
    "Pourquoi l'air est mauvais ?",
    "Mon bébé peut rester ?",
    "Quel capteur utilisez-vous ?",
    "Quels sont les seuils ?",
    "How is the air?",
    "Are there particles?",
    "Is there too much CO2?",
    "Should I open the windows?",
    "Why is the air bad?",
    "What are the limits?",
    "Can my dog stay?",
    "Quelle heure est-il ?",
]


def post(base, path, token, body):
    request = urllib.request.Request(
        base + path,
        data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json', 'Origin': base, 'X-CSRF-Token': token},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=18765)
    args = parser.parse_args()
    base = f'http://127.0.0.1:{args.port}'
    token = json.load(urllib.request.urlopen(base + '/api/session', timeout=5))['csrf_token']
    reading = json.load(urllib.request.urlopen(base + '/api/airquality', timeout=10))
    metrics = reading.get('metrics') or {}
    print(f"reading: PM2.5 {metrics.get('pm02')} / CO2 {metrics.get('rco2')} "
          f"(online={reading.get('online')}, age={reading.get('age_s')} s)\n")
    failures = 0
    for question in QUESTIONS:
        answer = post(base, '/api/airquality/ask', token, {'device_id': 'air', 'text': question})
        number = re.search(r'\d', answer['text'].replace('CO2', ''))
        if answer['intent'] == 'threshold':
            number = None
        bad = bool(number)
        failures += bad
        print(f"[{answer['intent']:9}] {answer['lang']} {answer['quality']:7} "
              f"{'NUMBER!' if bad else 'ok     '} {question}")
        print(f"           {answer['text']}")
    print(f"\n{len(QUESTIONS)} questions, {failures} answer(s) with an unexpected number")
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
