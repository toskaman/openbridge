"""Short prompt and compact answer of OpenBridge's own command model (openbridge-intent v6).

The general model needs the whole skill catalogue in its prompt (3 100 tokens) and answers with a 7-key JSON object
(about 62 tokens). Writing those tokens was 95 % of the measured time of a request. The v6 command model was trained on
the skills, so it reads only the home's devices and the request, and answers with one short line per action:

    home.set_brightness|kitchen light|value=30      skill | target;target | param=value;param=value
    home.turn_off|*light                            *category, @room, #group; no mark = one device
    motion_schedule|*fabric|days=[5,6];op=set_quiet_days
    ?device|Lampe salon;Lampe chambre               a question: what is missing | the candidates
    -                                               no registered skill does this

`decode` turns the line back into the reply object the router already validates (`nl_router._interpret`): nothing
downstream changes, and a malformed line is refused (CodecError), never guessed.
"""
import re
import unicodedata

SYSTEM = 'OpenBridge command'
MAX_ACTIONS = 8
MAX_DEVICES = 48
MAX_PROMPT_CHARS = 4700                          # 2 048 tokens less the answer, at 2.5 characters per token
UNSUPPORTED = '-'
_LAST_CATEGORIES = frozenset({'', 'unknown', 'ble', 'bluetooth', 'beacon', 'network', 'other'})
CONFIDENCE = 0.9
# Target kinds other than one device: every light, a room, a named group.
_KIND_MARK = {'device': '', 'category': '*', 'room': '@', 'group': '#', 'originator': '^'}
_MARK_KIND = {mark: kind for kind, mark in _KIND_MARK.items() if mark}
_NUMBER = re.compile(r'-?\d+(\.\d+)?\Z')
_SKILL = re.compile(r'[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*\Z')
_PARAM = re.compile(r'[a-z][a-z0-9_]*\Z')

# What is missing -> the question, written by the PC (the model only names the reason).
QUESTIONS = {
    'device': ('Quel appareil ?', 'Which device do you mean?'),
    'value': ('À quel pourcentage ?', 'To what level, in percent?'),
    'volume': ("Régler un volume précis, ou monter d'un cran ?", 'Set an exact volume, or step up once?'),
    'app': ('Quelle appli dois-je ouvrir sur la télé ?', 'Which app should I open on the TV?'),
    'vacuum': ("L'aspirateur doit-il démarrer, ou se mettre en pause ?", 'Should the vacuum start, or pause?'),
    'action': ('Que dois-je faire exactement ?', 'What should I do exactly?'),
}


class CodecError(ValueError):
    pass


def clean(text, limit=80):
    """One line of plain text without the separators of the format."""
    return re.sub(r'\s+', ' ', re.sub(r'[|;=\r\n\t]', ' ', str(text))).strip()[:limit].strip()


def safe_label(text, limit=60):
    """A device name in the spelling the intent contract accepts (intent._INTENT_RE): the model copies it as is."""
    text = str(text).replace('œ', 'oe').replace('Œ', 'Oe').replace('æ', 'ae').replace('Æ', 'Ae')
    text = ''.join(c for c in unicodedata.normalize('NFKD', text) if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z0-9 _.\-]', ' ', text)).strip(' _.-')[:limit].strip()


def device_label(dev):
    if isinstance(dev, str):
        return dev.strip()
    if not isinstance(dev, dict):
        return ''
    for key in ('label', 'name', 'display_name', 'friendly_name', 'id', 'device_id'):
        if dev.get(key):
            return str(dev[key])
    return ''


def _items(devices):
    if isinstance(devices, dict):
        return list(devices.values()) if all(isinstance(v, dict) for v in devices.values()) else [devices]
    return list(devices) if isinstance(devices, (list, tuple)) else []


def _category(dev):
    value = dev.get('category') or dev.get('device_category') or dev.get('type') or dev.get('kind')
    return safe_label(value, 30) if isinstance(value, str) else ''


def _shown_labels(devices):
    """(device, name in the prompt). A name that loses letters here (another alphabet) gives way to an alias."""
    out = []
    for dev in _items(devices):
        raw = device_label(dev)
        label = safe_label(raw)
        if isinstance(dev, dict) and any(c.isalpha() and not safe_label(c) for c in raw):
            aliases = dev.get('aliases') or []
            for alias in [aliases] if isinstance(aliases, str) else aliases:
                if safe_label(alias) and all(safe_label(c) for c in str(alias) if c.isalpha()):
                    label = safe_label(alias)
                    break
        out.append((dev, label))
    return out


def _device_lines(devices, max_aliases=3):
    """One line per device: "- Lampe chevet | light | chambre | aka lampe de nuit". Unknown radios come last."""
    rows = []
    for dev, label in _shown_labels(devices):
        if not label:
            continue
        if not isinstance(dev, dict):
            rows.append((0, '- ' + label))
            continue
        attrs = dev.get('attributes') if isinstance(dev.get('attributes'), dict) else {}
        category = _category(dev)
        room = dev.get('room') or dev.get('area') or dev.get('area_name') or attrs.get('area')
        aliases = dev.get('aliases') or []
        aliases = [aliases] if isinstance(aliases, str) else list(aliases)
        line = '- %s | %s' % (label, category or 'unknown')
        if isinstance(room, str) and safe_label(room):
            line += ' | ' + safe_label(room, 30)
        names = [n for n in (safe_label(x, 40) for x in aliases[:max_aliases]) if n and n.casefold() != label.casefold()]
        if names:
            line += ' | aka ' + ', '.join(names)
        rows.append((1 if category in _LAST_CATEGORIES else 0, line))
    rows.sort(key=lambda r: r[0])                # stable: the registry order is kept, so the prompt prefix stays cached
    return [line for _, line in rows[:MAX_DEVICES]]


def _context_line(context):
    """The last turns, newest last, in the answer format the model already writes."""
    if not isinstance(context, dict):
        return ''
    turns = context.get('local_turns') or context.get('recent_turns') or context.get('turns')
    out = []
    for turn in (turns if isinstance(turns, list) else [])[-3:]:
        if not isinstance(turn, dict) or not turn.get('skill_id'):
            continue
        refs = [safe_label(d.get('label') or d.get('device_key')) for d in (turn.get('devices') or ())
                if isinstance(d, dict) and (d.get('label') or d.get('device_key'))]
        params = turn.get('params') if isinstance(turn.get('params'), dict) else {}
        written = {}
        for name, value in params.items():       # an old value this format cannot write never blocks a new order
            try:
                _value_out(value)
            except CodecError:
                continue
            written[name] = value
        out.append('%s -> %s' % (clean(turn.get('text') or '', 80), _action_line(turn['skill_id'], refs, written)))
    active = context.get('active') or context.get('active_device') or context
    if not out and isinstance(active, dict) and active.get('label') and active.get('skill_id'):
        out.append('-> ' + _action_line(active['skill_id'], [safe_label(active['label'])], {}))
    return ' / '.join(out)


def build_prompt(text, lang, devices=None, context=None, extra_skills=None):
    """The user turn. `extra_skills`: registered skills the model was not trained on, described in one line each."""
    head = ['skill %s: %s' % (skill['skill_id'], clean(skill.get('description') or '', 160))
            for skill in extra_skills or ()]
    turns = _context_line(context) if context else ''
    tail = ['before: ' + turns] if turns else []
    tail.append('%s: %s' % ('fr' if str(lang).startswith('fr') else 'en', re.sub(r'\s+', ' ', str(text)).strip()))
    for max_aliases in (3, 1, 0):                # a large home loses its aliases before the prompt is cut
        known = _device_lines(devices, max_aliases) if devices else []
        prompt = '\n'.join(head + (['devices:'] + known if known else []) + tail)
        if len(prompt) <= MAX_PROMPT_CHARS:
            return prompt
    raise CodecError('the request and its devices do not fit the context')


def _value_out(value):
    if isinstance(value, (list, tuple)):         # days=[5,6]
        items = [_value_out(v) for v in value]
        if any(isinstance(v, (list, tuple)) or not i or re.search(r'[,\[\]]', i) for v, i in zip(value, items)):
            raise CodecError('list value cannot be written: %r' % (value,))
        return '[' + ','.join(items) + ']'
    if value is True:
        return 'true'
    if value is False:
        return 'false'
    if isinstance(value, (int, float)):
        return repr(value)
    if not isinstance(value, str) or not value or clean(value, 200) != value:
        raise CodecError('parameter value cannot be written: %r' % (value,))
    return "'" + value if _NUMBER.match(value) or value in ('true', 'false') or value[0] in "'[" else value


def _value_in(raw):
    if raw.startswith('['):
        if not raw.endswith(']') or len(raw) > 200:
            raise CodecError('unfinished list')
        return [_value_in(v) for v in raw[1:-1].split(',') if v]
    if raw.startswith("'"):
        return raw[1:]
    if raw in ('true', 'false'):
        return raw == 'true'
    if _NUMBER.match(raw):
        return float(raw) if '.' in raw else int(raw)
    return raw


def _mark(target):
    ref = safe_label(target['ref'])
    if not ref or ref[0] in _MARK_KIND:
        raise CodecError('target cannot be written: %r' % (target['ref'],))
    return _KIND_MARK[target.get('kind') or 'device'] + ref


def _target(raw, labels):
    kind = _MARK_KIND.get(raw[0], 'device')
    ref = raw if kind == 'device' else raw[1:].strip()
    if not ref:
        raise CodecError('empty target')
    return {'kind': kind, 'ref': labels.get(ref.casefold(), ref) if kind == 'device' else ref}


def _action_line(skill_id, refs, params):
    line = skill_id
    if refs or params:
        line += '|' + ';'.join(refs)
    if params:
        line += '|' + ';'.join('%s=%s' % (k, _value_out(params[k])) for k in sorted(params))
    return line


def encode(reply, reason=None, candidates=()):
    """The line the model must learn for a gold reply. `reason` names a clarifying question (QUESTIONS)."""
    actions = reply.get('actions') or ([reply] if reply.get('skill_id') else [])
    if actions:
        return '\n'.join(_action_line(a['skill_id'], [_mark(t) for t in a.get('targets') or ()], a.get('params') or {})
                         for a in actions)
    if reply.get('clarifying_question'):
        reason = reason or question_reason(reply['clarifying_question'])
        return '?' + reason + ('|' + ';'.join(safe_label(c) for c in candidates) if candidates else '')
    return UNSUPPORTED


def question_reason(question):
    for reason, texts in QUESTIONS.items():
        if question in texts:
            return reason
    low = question.lower()
    for reason, words in (('app', ('app',)), ('vacuum', ('vacuum', 'aspirateur')), ('volume', ('volume',)),
                          ('value', ('percent', 'pourcent', 'bright', 'level', 'temp')),
                          ('device', ('device', 'appareil', 'which', 'quel'))):
        if any(w in low for w in words):
            return reason
    return 'action'


def _question(reason, candidates, lang):
    fr = str(lang).startswith('fr')
    text = QUESTIONS[reason][0 if fr else 1]
    if candidates:
        text = text.rstrip(' ?') + (' : %s ?' if fr else ': %s?') % (' ou ' if fr else ' or ').join(candidates)
    return text


def _reply(**kw):
    base = {'outcome': '', 'skill_id': None, 'targets': [], 'params': {}, 'confidence': 0.0, 'ambiguities': [],
            'clarifying_question': None}
    return dict(base, **kw)


def _decode_action(line, labels):
    parts = line.split('|')
    if len(parts) > 3 or not _SKILL.match(parts[0]):
        raise CodecError('not an action line')
    refs = [r.strip() for r in parts[1].split(';') if r.strip()] if len(parts) > 1 else []
    if len(refs) > 8:
        raise CodecError('too many targets')
    params = {}
    if len(parts) == 3:
        for item in parts[2].split(';'):
            key, sep, raw = item.partition('=')
            if not sep or not raw or not _PARAM.match(key) or key in params:
                raise CodecError('invalid parameter')
            params[key] = _value_in(raw)
    return {'skill_id': parts[0], 'targets': [_target(r, labels) for r in refs], 'params': params}


def decode(line, lang='en', devices=None, confidence=CONFIDENCE):
    """The router reply for one model answer; CodecError when the answer is not in the format.

    Targets keep the safe spelling (no accent, no punctuation): the intent contract refuses anything else, and the
    resolver matches it to the real label."""
    if not isinstance(line, str) or not line.strip() or len(line) > 2000:
        raise CodecError('empty or oversized answer')
    line = line.strip()
    if line == UNSUPPORTED:
        return _reply()
    labels, owners = {}, {}
    for dev, label in _shown_labels(devices):
        if label:
            labels.setdefault(label.casefold(), label)
            owners.setdefault(label.casefold(), set()).add(device_label(dev))
    if line.startswith('?'):
        reason, _, rest = line[1:].partition('|')
        if '\n' in line or reason not in QUESTIONS:
            raise CodecError('unknown question')
        names = [labels.get(c.strip().casefold(), c.strip()) for c in rest.split(';') if c.strip()][:6]
        return _reply(outcome='missing ' + reason, ambiguities=['missing ' + reason],
                      clarifying_question=_question(reason, names, lang))
    actions = [_decode_action(row.strip(), labels) for row in line.split('\n') if row.strip()]
    if len(actions) > MAX_ACTIONS:
        raise CodecError('too many actions')
    for target in (t for a in actions for t in a['targets'] if t['kind'] == 'device'):
        names = sorted(owners.get(target['ref'].casefold(), ()))
        if len(names) > 1:                       # two different names read the same here: ask, never pick one
            return _reply(outcome='missing device', ambiguities=['missing device'],
                          clarifying_question=_question('device', names[:6], lang))
    first = actions[0]
    outcome = ' '.join([first['skill_id']] + [t['ref'] for t in first['targets']])[:300]
    out = _reply(outcome=outcome, skill_id=first['skill_id'], targets=first['targets'], params=first['params'],
                 confidence=confidence)
    if len(actions) > 1:
        out['actions'] = actions
    return out
