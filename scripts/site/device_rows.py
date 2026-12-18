"""Render the README hardware rows from docs/DEVICE_ROWS.json, checked against docs/DEVICE_EVIDENCE.json."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ROWS_PATH = ROOT / 'docs' / 'DEVICE_ROWS.json'
EVIDENCE_PATH = ROOT / 'docs' / 'DEVICE_EVIDENCE.json'
START = '<!-- device-rows:start -->'
END = '<!-- device-rows:end -->'

READMES: tuple[tuple[str, Path], ...] = (
    ('en', ROOT / 'README.md'),
    ('fr', ROOT / 'README.fr.md'),
)

HEADERS: dict[str, str] = {
    'en': '| Device | What works | Tested on |',
    'fr': "| Appareil | Ce qu'OpenBridge en fait | Testé sur |",
}
SEPARATOR = '|---|---|---|'

TESTED_TO_ENV_EN: dict[str, str] = {
    'real device': 'REAL_HARDWARE',
    'real devices': 'REAL_HARDWARE',
    'virtual machines': 'FULL_GUEST_OS',
    'official emulators': 'OFFICIAL_PLATFORM_EMULATOR',
}

TESTED_TO_ENV_FR: dict[str, str] = {
    'le vrai appareil': 'REAL_HARDWARE',
    'les vrais appareils': 'REAL_HARDWARE',
    'machines virtuelles': 'FULL_GUEST_OS',
    'émulateurs officiels': 'OFFICIAL_PLATFORM_EMULATOR',
}

VALID_STATES: frozenset[str] = frozenset({'in_progress', 'on_its_way', 'received_setup_pending'})

STATE_TESTED_EN: dict[str, str] = {
    'in_progress': 'in progress',
    'on_its_way': 'hardware on its way',
    'received_setup_pending': 'devices on hand; physical tests pending',
}

STATE_TESTED_FR: dict[str, str] = {
    'in_progress': 'intégration en cours',
    'on_its_way': 'matériel en route',
    'received_setup_pending': 'appareils en main ; tests physiques en attente',
}

PUBLIC_ENVIRONMENTS: frozenset[str] = frozenset({
    'REAL_HARDWARE',
    'FULL_GUEST_OS',
    'OFFICIAL_PLATFORM_EMULATOR',
})


def _eol(text: str) -> str:
    return '\r\n' if '\r\n' in text else '\n'


def _blank_line(text: str) -> str:
    eol = _eol(text)
    return eol + eol


def load_rows(path: Path = ROWS_PATH) -> dict[str, Any]:
    data = json.loads(path.read_bytes().decode('utf-8'))
    if not isinstance(data, dict):
        raise ValueError(f'{path}: top-level JSON value must be an object')
    return data


def read_registry(path: Path = EVIDENCE_PATH) -> list[dict[str, Any]]:
    data = json.loads(path.read_bytes().decode('utf-8'))
    if not isinstance(data, list) or not all(isinstance(entry, dict) for entry in data):
        raise ValueError(f'{path}: top-level JSON value must be a list of objects')
    return data


def index_evidence(entries: list[dict[str, Any]]) -> tuple[set[str], dict[str, set[str]]]:
    if not isinstance(entries, list):
        raise ValueError('docs/DEVICE_EVIDENCE.json must be a list of objects')
    known_ids: set[str] = set()
    verified_envs_by_id: dict[str, set[str]] = {}
    for idx, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError(f'registry entry {idx}: expected an object')
        dev_id = entry.get('public_device_id')
        if not isinstance(dev_id, str) or not dev_id.strip():
            raise ValueError(f'registry entry {idx}: missing or invalid "public_device_id"')
        status = entry.get('status')
        if not isinstance(status, str) or not status.strip():
            raise ValueError(f'registry entry {idx} ({dev_id!r}): missing or invalid "status"')
        known_ids.add(dev_id)
        if status == 'VERIFIED':
            env = entry.get('environment')
            if not isinstance(env, str) or env not in PUBLIC_ENVIRONMENTS:
                raise ValueError(
                    f'registry entry {idx} ({dev_id!r}): VERIFIED entry has '
                    f'non-public or unknown environment {env!r}'
                )
            verified_envs_by_id.setdefault(dev_id, set()).add(env)
    return known_ids, verified_envs_by_id


def validate_rows(rows_doc: dict[str, Any], entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not isinstance(rows_doc, dict):
        raise ValueError('DEVICE_ROWS.json must be a JSON object')
    if rows_doc.get('version') != 1:
        raise ValueError(f"unsupported DEVICE_ROWS.json version: {rows_doc.get('version')!r}")
    rows = rows_doc.get('rows')
    if not isinstance(rows, list) or not rows:
        raise ValueError('DEVICE_ROWS.json must contain a non-empty "rows" list')

    known_ids, verified_envs_by_id = index_evidence(entries)
    seen_ids: set[str] = set()

    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f'row {idx}: expected an object')
        row_id = row.get('id')
        if not isinstance(row_id, str) or not row_id.strip():
            raise ValueError(f'row {idx}: missing or empty "id"')
        if row_id in seen_ids:
            raise ValueError(f'duplicate row id: {row_id!r}')
        seen_ids.add(row_id)

        for field in ('device_en', 'device_fr', 'what_en', 'what_fr', 'tested_en', 'tested_fr'):
            val = row.get(field)
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f'row {row_id!r}: missing or empty {field!r}')

        evidence = row.get('evidence')
        if not isinstance(evidence, list) or not all(isinstance(x, str) and x.strip() for x in evidence):
            raise ValueError(f'row {row_id!r}: "evidence" must be a list of non-empty strings')

        state = row.get('state')
        if state is not None and (not isinstance(state, str) or state not in VALID_STATES):
            raise ValueError(f'row {row_id!r}: unknown state {state!r}')

        if not evidence and state is None:
            raise ValueError(f'row {row_id!r}: row has neither evidence ids nor a state')

        for dev_id in evidence:
            if dev_id not in known_ids:
                raise ValueError(
                    f'row {row_id!r}: unknown public_device_id {dev_id!r} not found in docs/DEVICE_EVIDENCE.json'
                )

        tested_en = row['tested_en']
        tested_fr = row['tested_fr']

        if state is not None:
            if state in ('on_its_way', 'received_setup_pending'):
                verified_ids = [dev_id for dev_id in evidence if verified_envs_by_id.get(dev_id)]
                if verified_ids:
                    raise ValueError(
                        f'row {row_id!r}: state {state!r} must have no VERIFIED entries in registry, '
                        f'but found VERIFIED entries for {verified_ids!r}'
                    )
            if tested_en != STATE_TESTED_EN[state] or tested_fr != STATE_TESTED_FR[state]:
                raise ValueError(
                    f'row {row_id!r}: tested wording ({tested_en!r} / {tested_fr!r}) '
                    f'does not match state {state!r}'
                )
            continue

        env_en = TESTED_TO_ENV_EN.get(tested_en)
        if env_en is None:
            raise ValueError(f'row {row_id!r}: unknown tested_en wording {tested_en!r}')
        env_fr = TESTED_TO_ENV_FR.get(tested_fr)
        if env_fr is None:
            raise ValueError(f'row {row_id!r}: unknown tested_fr wording {tested_fr!r}')
        if env_en != env_fr:
            raise ValueError(
                f'row {row_id!r}: tested_en ({tested_en!r} -> {env_en}) '
                f'and tested_fr ({tested_fr!r} -> {env_fr}) disagree'
            )

        actual_envs: set[str] = set()
        for dev_id in evidence:
            actual_envs.update(verified_envs_by_id.get(dev_id, ()))

        if not actual_envs:
            raise ValueError(
                f'row {row_id!r}: no VERIFIED entries in docs/DEVICE_EVIDENCE.json for {evidence!r}'
            )
        if actual_envs != {env_en}:
            raise ValueError(
                f'row {row_id!r}: tested wording expects {env_en}, '
                f'but VERIFIED entries have {sorted(actual_envs)}'
            )

    return rows


def render_table(rows: list[dict[str, Any]], lang: str, eol: str = '\n') -> str:
    if lang not in HEADERS:
        raise ValueError(f'unsupported language: {lang!r}')
    lines = [HEADERS[lang], SEPARATOR]
    for row in rows:
        lines.append(f"| {row[f'device_{lang}']} | {row[f'what_{lang}']} | {row[f'tested_{lang}']} |")
    return eol.join(lines)


def replace_block(text: str, rendered: str) -> str:
    start_idx = text.find(START)
    end_idx = text.find(END)
    if start_idx == -1 or end_idx == -1 or end_idx < start_idx:
        raise ValueError(f'missing {START} ... {END} markers')
    eol = _eol(text)
    gap = _blank_line(text)
    body = rendered.replace('\r\n', '\n').replace('\n', eol)
    block = f'{START}{gap}{body}{gap}{END}'
    return text[:start_idx] + block + text[end_idx + len(END):]


def write_readmes(
    rows_path: Path = ROWS_PATH,
    evidence_path: Path = EVIDENCE_PATH,
    readmes: tuple[tuple[str, Path], ...] = READMES,
) -> list[Path]:
    rows = validate_rows(load_rows(rows_path), read_registry(evidence_path))
    changed: list[Path] = []
    for lang, path in readmes:
        original = path.read_bytes().decode('utf-8')
        updated = replace_block(original, render_table(rows, lang))
        if updated != original:
            path.write_bytes(updated.encode('utf-8'))
            changed.append(path)
    return changed


def check_readmes(
    rows_path: Path = ROWS_PATH,
    evidence_path: Path = EVIDENCE_PATH,
    readmes: tuple[tuple[str, Path], ...] = READMES,
) -> list[str]:
    rows = validate_rows(load_rows(rows_path), read_registry(evidence_path))
    drifts: list[str] = []
    for lang, path in readmes:
        original = path.read_bytes().decode('utf-8')
        expected = replace_block(original, render_table(rows, lang))
        if original != expected:
            drifts.append(f'{path.name}: hardware rows differ from docs/DEVICE_ROWS.json')
    return drifts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='verify README hardware tables match docs/DEVICE_ROWS.json')
    mode.add_argument('--write', action='store_true', help='regenerate README hardware tables from docs/DEVICE_ROWS.json')
    args = parser.parse_args(argv)

    try:
        if args.write:
            changed = write_readmes()
            if changed:
                names = ', '.join(p.name for p in changed)
                print(f'Updated README hardware rows: {names}')
            else:
                print('README hardware rows already up to date.')
            return 0

        drifts = check_readmes()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1

    if drifts:
        for msg in drifts:
            print(f'DRIFT: {msg}', file=sys.stderr)
        print('Run: python scripts/site/device_rows.py --write', file=sys.stderr)
        return 1

    rows = load_rows().get('rows', [])
    print(f'OK: {len(rows)} hardware rows match docs/DEVICE_ROWS.json and docs/DEVICE_EVIDENCE.json')
    return 0


if __name__ == '__main__':
    sys.exit(main())
