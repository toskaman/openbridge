"""SIMULATED. Replay the companion drain offline with a fresh registry per order."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.glasses import watch_controls
from src.runtime import command, command_drain


def partner_credits():
    registry = Path(__file__).resolve().parents[2] / 'docs' / 'partners' / 'partners.json'
    names = [p['name'] for p in json.loads(registry.read_text(encoding='utf-8'))['partners']]
    print('Partners (no hardware tested):', ', '.join('Heltec Automation' if n == 'Heltec' else n for n in names))


def cases(split='corpus'):
    return json.loads(Path(__file__).with_name(f'{split}_companion_orders.json').read_text(encoding='utf-8'))


def fixture(enabled=True):
    devices = {}
    for key, category, room, name, alias in (
        ('salon', 'light', 'salon', 'Lampe du salon', 'Living room lamp'),
        ('bureau', 'light', 'bureau', 'Lampe du bureau', 'Office lamp'),
        ('tv', 'media_player', 'salon', 'Télé du salon', 'Living room TV'),
        ('blinds', 'cover', 'salon', 'Volets du salon', 'Living room blinds'),
        ('door', 'lock', 'entrée', "Porte d'entrée", 'Front door'),
        ('pc', 'computer', 'bureau', 'PC du bureau', 'Office PC'),
    ):
        devices[key] = dict(key=key, label=name, aliases=[alias], category=category,
                            room=room, voice_orders=enabled)
    return SimpleNamespace(fabric_registry=SimpleNamespace(devices=devices),
                           command_cloud_enabled=False, command_local_down_until=float('inf'))


def replay(row, *, enabled=True, aead=True, server=None, relay_id='fixture', readings=None,
           audio=bytes(2), model='base'):
    """Keep the real rules, fallback parser and permission gate. Stop before approval."""
    server = server or fixture(enabled)
    text = row['transcript']
    cmd = dict(kind=row['path'], lang=row['lang'], text=text, clip_id='vabc12', bytes=len(audio), sha256='0'*64)
    calls = []

    def record(server, doc, session_id='default'):
        calls.append((doc['skill_id'], doc['targets'][0]['ref']))
        return {}

    blocked = AssertionError('Network and hardware are forbidden in this benchmark')
    with ExitStack() as stack, patch('socket.socket', side_effect=blocked), patch('socket.getaddrinfo', side_effect=blocked), \
            patch.object(watch_controls, 'apply_engo_watch_order', side_effect=blocked), \
            patch.object(command, '_low', return_value=None), patch.object(command, '_medium', return_value=None), \
            patch.object(command, '_cloud', return_value=None), patch.object(command, 'approve', record), \
            patch.object(command, 'execute', return_value={'state': 'EXECUTED'}):
        def inject(pcm, lang):
            return text

        if readings is not None:
            from src.ai import stt_local
            answers = None if callable(readings) else iter(readings)

            def transcribe(pcm, lang, *, names=()):
                if answers is None:
                    return {'transcript': readings(pcm, lang, names)}
                return {'transcript': next(answers, '')}

            stack.enter_context(patch.dict('os.environ', OB_STT_PROMPT='1'))
            stack.enter_context(patch.object(stt_local, 'resolve_backend', return_value=('faster-whisper', model)))
            stack.enter_context(patch.object(stt_local, 'transcribe_pcm', transcribe))
        status, message = command_drain._handle(
            server, dict(url='simulated', key=b'', aead=aead), relay_id, cmd, None,
            lambda *a, **k: audio, inject if readings is None else None, True)
    if calls:
        actual = 'execute'
    elif status == 'needs_clarification':
        actual = 'clarify'
    elif 'approval on the PC' in message or 'approve on the PC' in message or 'approuve sur le PC' in message:
        actual = 'approval'
    elif status == 'unsupported':
        actual = 'refuse'
    else:
        actual = status
    expected = row['expected']
    wanted = [(row['skill'], row['target'])] if expected == 'execute' else []
    # "ignore" requires explicit non-execution, not an outage or an unresolved guess.
    correct = calls == wanted and actual == ('refuse' if expected == 'ignore' else expected)
    return dict(actual=actual, calls=calls, correct=correct, wrong=bool(calls and calls != wanted),
                message=message, status=status)


def report(rows, details=False):
    for lang in ('fr', 'en'):
        for path in ('text', 'voice'):
            group = [r for r in rows if r['lang'] == lang and r['path'] == path]
            results = [replay(r) for r in group]
            print(lang, path, len(group), 'correct', sum(x['correct'] for x in results),
                  'actions', sum(bool(x['calls']) and x['correct'] for x in results),
                  '/', sum(r['expected'] == 'execute' for r in group),
                  'questions', sum(x['actual'] == 'clarify' for x in results),
                  'wrong actions', sum(x['wrong'] for x in results))
            if details:
                for r, x in zip(group, results):
                    if not x['correct']:
                        print(r['id'], r['transcript'], r['expected'], '->', x['actual'], x['calls'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--split', choices=['corpus', 'holdout'], default='corpus')
    parser.add_argument('--details', action='store_true')
    args = parser.parse_args()
    print('SIMULATED / offline / injected transcripts')
    partner_credits()
    report(cases(args.split), args.details)
