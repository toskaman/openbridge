# SPDX-License-Identifier: AGPL-3.0-only
"""Ask a running OpenBridge every air question of the shared corpus, and print each answer.

Usage: python scripts/verify/airquality_ask_bench.py --port 18765

It reads the corpus from `src/airquality_phrases.py`, the same list the unit test checks, and uses the real
reading of the configured AirGradient ONE. A run fails when an answer does not give the expected intent, does not
use the language of its question, when it shows a measurement number and the question did not ask for the
thresholds, or when it has no reading behind it (monitor offline or reading too old). A gas-safety answer is
exempt from the reading rule: it has emergency numbers and never depends on the sensor. It only reads: nothing is
written to the device.

Exit codes: 0 all answers are valid, 1 an invalid answer, 2 OpenBridge cannot be reached, 3 no usable reading.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.airquality_phrases import PHRASES


def problems(answer, lang, expected):
    """Invalid points of one answer: NUMBER, LANGUAGE, INTENT, NO READING. Empty when the answer is valid.

    Kept free of I/O so tests/unit/test_airquality_qa.py can check every rule without a live server.
    """
    found = []
    if expected not in ('threshold', 'gas') and re.search(r'\d', answer.get('text', '').replace('CO2', '')):
        found.append('NUMBER')
    if answer.get('lang') != lang:
        found.append('LANGUAGE')
    if answer.get('intent') != expected:
        found.append('INTENT')
    if expected != 'gas' and answer.get('quality') == 'unknown':
        found.append('NO READING')
    return found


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
    for question, expected, lang in PHRASES:
        answer = post(base, '/api/airquality/ask', token, {'device_id': 'air', 'text': question})
        found = problems(answer, lang, expected)
        failures += 1 if found else 0
        print(f"[{answer['intent']:9}] {answer['lang']} {answer['quality']:7} "
              f"{' '.join(found) or 'ok':13} {question}")
        print(f"           {answer['text']}")
    print(f'\n{len(PHRASES)} questions, {failures} invalid answer(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
