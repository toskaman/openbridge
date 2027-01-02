"""Drain Companion command queues: get_commands -> parse/transcribe -> report_command.

The Companion queues owner-typed and owner-spoken commands on-device and shows
"Got it" until the PC reports back. Without this drain nothing ever reads the
queue, so the screen would stay on "Got it" forever. Every drained command gets
exactly one report (parse outcome, clarification, or an honest error) — the
Companion is never left hanging.

Safety: local tiers only (cloud_consent False, 'high' demoted to 'auto'). A resolved rules
order TYPED on an AEAD-paired Companion runs through the normal approve/execute pipeline
(receipt reported back); spoken orders still require the per-device voice_orders flag.
Anything else is only reported, never auto-approved from this channel.
"""
import hashlib
import sys
import threading
import time
import traceback

from ..fabric import relay as R
from ..runtime import command as CMD
from ..runtime import plain_text as PT

MAX_REPORT = 150   # under the relay's MAX_COMMAND_REPORT (160)
POLL_INTERVAL_S = 5.0
# The Companion holds get_commands for up to wait_ms, then empties its queue as it answers. The PC must
# still be listening at that moment: an order it does not read is never sent again.
LONG_POLL_MARGIN_S = 2.0
MAX_WORKERS = 16
_WORKER_SEM = threading.BoundedSemaphore(MAX_WORKERS)
_START_LOCK = threading.Lock()
_ORDER_LOCK = threading.Lock()
_ORDER_TAILS = {}


POLL_ERROR_RELOG_S = 300.0


def _poll_error_log(relay, rid, error):
    """Log a relay poll failure once per distinct error (relog at most every 5 min).

    A relay that stays unreachable used to write one stderr line per poll
    (every few seconds), burying every other log line. The error is still
    counted in stats on every poll; only the stderr copy is deduplicated.
    Cleared by poll_once on the first successful poll.
    """
    text = '%s: %s' % (type(error).__name__, error)
    now = time.monotonic()
    last = relay.get('_drain_last_poll_err')
    if last and last[0] == text and now - last[1] < POLL_ERROR_RELOG_S:
        return
    relay['_drain_last_poll_err'] = (text, now)
    sys.stderr.write('[drain] %s poll failed: %s: %s\n' % (rid, type(error).__name__, error))


def _short(text, n=MAX_REPORT):
    t = str(text or '').strip().replace('\n', ' ')
    return t if len(t) <= n else t[:n - 1] + '…'


def _outcome_text(doc):
    status = doc.get('status')
    amb = doc.get('ambiguities') or []
    if status == 'resolved':
        return doc.get('outcome') or 'Understood.'
    if status == 'needs_clarification':
        return doc.get('clarifying_question') or (amb[0] if amb else 'Need clarification.')
    if status == 'unsupported':
        return amb[0] if amb else 'No registered skill matches.'
    if status == 'escalation_required':
        return amb[0] if amb else 'Needs explicit authorization on your PC.'
    return 'Parse outcome unclear.'


def _companion_session(rid, cmd):
    # ConversationStore truncates IDs to 64 characters. Keep the entire relay
    # identity in the digest even when two maximum-length IDs share a prefix.
    session = cmd.get('session_id') or 'default'
    return 'cmp:' + hashlib.sha256(f'{rid}:{session}'.encode('utf-8')).hexdigest()[:60]


def _parse_local(server, parse_fn, text, cmd, session):
    # Fast local tier only: the drain reports outcomes, it never spends medium/cloud
    # inference (medium OOMs small hosts and would stall the poll loop for minutes).
    body = {
        'text': text,
        'lang': cmd['lang'],
        'quality': 'low',
        'cloud_consent': False,
        'session_id': session,
    }
    return parse_fn(server, body)['intent']


def _home_names(server):
    """Device names of this home. They stay on this PC and are never logged."""
    from ..runtime import device_names as _DN
    return [n for d in list(_DN._devices_map(server).values()) for n in _DN.names_of(d) if isinstance(n, str)]


class _UnconfirmedSpeech(Exception):
    """The device examples changed a potential order. Require a fresh utterance."""


def _single_device_order(server, text, lang):
    from ..runtime import device_names
    doc = device_names.quick_intent(server, text, lang)
    if (doc and doc['status'] == 'resolved' and doc['confidence'] >= .9
            and len(doc['targets']) == 1 and doc['skill_id'] in (
                'home.turn_on', 'home.turn_off', 'home.cover_open', 'home.cover_close')):
        return doc['skill_id'], doc['targets'], doc['params']
    return None


def _same_device_order(server, lang, heard, plain):
    """Allow equivalent phrasing only if both readings independently identify one action."""
    from ..ai import voice_normalize
    if voice_normalize.fold(heard) == voice_normalize.fold(plain):
        return True
    if server is None:
        return False

    action = _single_device_order(server, plain, lang)
    return action is not None and action == _single_device_order(server, heard, lang)


def _confirmed_variant(server, audio, lang, vocabulary, heard, plain, *, unprompted=False, restart=None):
    """Generic examples may corroborate a close reading, never choose an action."""
    from ..ai import stt_local, voice_confirmation, voice_orders
    from ..runtime import device_names
    if server is None or not vocabulary:
        return False
    action = _single_device_order(server, heard, lang)
    if not action:
        return False
    _, targets, _ = action
    device = device_names._devices_map(server).get(targets[0]['ref'], {})
    if device_names._device_category(device) not in ('light', 'tv', 'cover'):
        return False
    other = device_names.quick_intent(server, plain, lang)
    # Only the matched hesitation or duplicate particle can account for an
    # extra word. A competing alias, target or explicit refusal always vetoes.
    if other:
        extra_word = (unprompted and other['status'] == 'needs_clarification'
                      and other.get('ambiguities') == ['unmatched device qualifiers'])
        same = (other['status'] == 'resolved'
                and (other['skill_id'], other['targets'], other['params']) == action)
        if not (same or extra_word):
            return False
    third = (stt_local.transcribe_pcm(audio, lang, names=vocabulary).get('transcript') or '').strip()
    if not third or voice_orders.screen(third, lang):
        return False
    matches = (voice_confirmation.matches_start(restart, third, lang) if restart else
               voice_confirmation.same_request(heard, third, lang, exact=unprompted))
    return matches and _single_device_order(server, third, lang) == action


def _transcribe(pcm, lang, transcribe_fn, stt_available, *, order=False, names=(), server=None):
    """Return transcript text ('' when silence), or None when STT is unavailable."""
    if transcribe_fn is not None:
        return transcribe_fn(pcm, lang)
    from ..ai import stt_local
    ok = stt_local.available() if stt_available is None else stt_available
    if not ok:
        return None
    if order:
        from ..ai.voice_signal import order_audio
        backend, model = stt_local.resolve_backend()
        pcm = order_audio(pcm, backend, model, lang=lang)
    # Only an order is biased towards the device names, never an Oracle question.
    audio = bytes(pcm)
    d = stt_local.transcribe_pcm(audio, lang, **({'names': names} if order and names else {}))
    heard = (d.get('transcript') or '').strip()
    if not (order and names and heard and backend == 'faster-whisper' and stt_local.home_prompt(names, lang)):
        return heard

    from ..ai import voice_confirmation, voice_orders
    decision = voice_orders.screen(heard, lang)
    restart = None
    if decision:
        if decision[0] != 'needs_clarification':
            return heard
        restart = voice_confirmation.unclear_start(heard, lang, names)
        if not restart:
            return heard
    # Compare the same audio without names. An example can lose a negation,
    # change the device, or complete an earlier selection with the wrong room.
    from ..ai.voice_signal import confirmation_audio
    check = confirmation_audio(audio, model, lang, heard)
    plain = (stt_local.transcribe_pcm(check, lang).get('transcript') or '').strip()
    veto = voice_orders.screen(plain, lang) if plain else None
    if restart:
        if veto:
            return plain
        candidate, nouns = restart
        if (voice_confirmation.matches_start(candidate, plain, lang)
                and _confirmed_variant(server, audio, lang, nouns, plain, heard, restart=candidate)):
            return plain
        return heard
    retry = voice_confirmation.unprompted_check(heard, lang, audio)
    if retry:
        # Repeating the same garbled phrase is not independent confirmation.
        if veto:
            return plain
        candidate, check, nouns = retry
        if (voice_confirmation.matches_unprompted(heard, plain, candidate, names)
                and _confirmed_variant(server, check, lang, nouns, plain, heard, unprompted=True)):
            return plain
        raise _UnconfirmedSpeech
    if plain and not veto and _same_device_order(server, lang, heard, plain):
        return heard
    nouns = voice_confirmation.vocabulary(heard, plain, lang, names)
    if _confirmed_variant(server, audio, lang, nouns, heard, plain):
        return heard
    if veto:
        return plain
    raise _UnconfirmedSpeech


def _handle(server, relay, rid, cmd, parse_fn, fetch_voice_fn, transcribe_fn, stt_available):
    """Return (report_status, report_text) for one validated command."""
    parse_fn = parse_fn or CMD.parse_request
    session = _companion_session(rid, cmd)

    def retire_choice():
        if getattr(server, 'conversation_ctx', None) and CMD.get_context(server, session).get('pending_clarification'):
            CMD.reset_context(server, session)

    def fetch_clip():
        fetch = fetch_voice_fn or R.fetch_voice_urls
        # Injected doubles keep the single-URL call shape.
        source = relay['url']
        if fetch is R.fetch_voice_urls:
            source = list(dict.fromkeys(u for u in ([source] + list(relay.get('urls') or ())) if u))
        return fetch(source, relay['key'], cmd['clip_id'], cmd['bytes'], cmd['sha256'],
                     relay_id=rid, aead_version=relay.get('aead'))

    if cmd['kind'] == 'vision':
        # A photo caption is always a question, including on download failure.
        retire_choice()
        from ..ai import oracle as Oracle
        if not relay.get('aead'):
            return 'escalation_required', 'Visual Oracle requires an encrypted relay.'
        if not Oracle._is_loopback_url(Oracle._OLLAMA_URL):
            return 'escalation_required', 'Visual Oracle requires a local model.'
        try:
            jpeg = fetch_clip()
        except (R.RelayError, OSError, KeyError):
            jpeg = None
        if not jpeg or not jpeg.startswith(b'\xff\xd8'):
            return 'escalation_required', 'Photo download failed. Try again.'
        ans = Oracle.vision_answer(jpeg, cmd['text'], cmd['lang'])
        Oracle.push_oracle_to_hud(server, ans, mic_source='phone_camera')
        return 'resolved', _short(f"{ans['answer']} ({ans['latency_ms']}ms)")
    if cmd['kind'] == 'voice':
        try:
            pcm = fetch_clip()
            secs = len(pcm) / 2 / 16000
            heard = _transcribe(pcm, cmd['lang'], transcribe_fn, stt_available,
                                order=cmd.get('mode') != 'oracle', names=_home_names(server), server=server)
        except _UnconfirmedSpeech:
            from ..ai import voice_orders
            retire_choice()
            return 'needs_clarification', voice_orders.one_order(cmd['lang'])
        except Exception:
            # A missing turn could have cancelled an earlier command.
            retire_choice()
            raise
        if heard is None:
            retire_choice()
            return ('escalation_required',
                    'Voice received (%.0f s) but transcription is unavailable on this PC right now.' % secs)
        if not heard:
            retire_choice()
            return ('escalation_required', 'Heard only silence — try again closer to the mic.')
        prefix = 'Heard: "%s". ' % heard[:60]
        text = heard
    else:
        prefix, text = '', cmd['text']
    if cmd['kind'] == 'oracle' or cmd.get('mode') == 'oracle':
        retire_choice()
        from ..ai import oracle as Oracle
        source = 'phone_mic_pc_stt' if cmd['kind'] == 'voice' else cmd.get('mic_source') or rid
        ans = Oracle.oracle_answer(text)
        Oracle.push_oracle_to_hud(server, ans, mic_source=source)
        return ('resolved', _short(f"{ans['answer']} ({ans['latency_ms']}ms)"))
    if cmd['kind'] == 'text':                        # on-device layout editor (custom_ui.device_edit)
        from ..runtime import custom_ui as _UI
        edited = _UI.handle_command(server, rid, cmd['text'])
        if edited is not None:
            retire_choice()
            return edited
    from ..ai import quick_answers, voice_orders
    known = quick_answers.answer(text)               # time, date, sums: no model and no device involved
    if known is not None:
        retire_choice()
        return 'resolved', prefix + known
    decision = voice_orders.screen(text, cmd.get('lang'))
    if decision:
        retire_choice()
        return decision[0], prefix + decision[1]
    layout = getattr(server, 'voice_layout', None)   # opt-in (voice_layout.enable); None in production
    if layout is not None:
        hit = layout(rid, relay, text, cmd.get('lang'))
        if hit is not None:
            retire_choice()
            return hit[0], prefix + hit[1]
    from ..glasses import watch_controls as _WC
    _from_watch = bool((relay.get('declared') or {}).get('watch') or (relay.get('declared') or {}).get('form_factor') == 'watch')
    _engo = _WC.match_engo_watch_command(text, lang_hint=cmd.get('lang'), from_watch=_from_watch)
    if _engo is not None:
        retire_choice()
        _res = _WC.apply_engo_watch_order(server, _engo, source_relay_id=rid)
        return (_res['status'], _short(prefix + _res['text']))
    order, repairs = text, []        # typed text is taken as written
    if cmd['kind'] in ('voice', 'wake'):
        # Campaign Two §4.6: deterministic fail-closed screens for STT
        # transcripts (refusals, conflicts, presses, moves, locate).
        from ..ai import voice_intent as _VI
        from ..ai import voice_normalize as _VN
        order, repairs = _VN.repair_order(text, cmd.get('lang'), _home_names(server))
        # The repaired order faces the same checks as what was heard.
        decision = voice_orders.screen(order, cmd.get('lang')) if repairs else None
        if decision:
            retire_choice()
            return decision[0], prefix + decision[1]
        for said in dict.fromkeys((text, order)):
            _screen = _VN.screen_voice_transcript(said, lang_hint=cmd.get('lang'))
            if _screen is not None and not _VI.is_safe_device_control(said, lang_hint=cmd.get('lang')):
                retire_choice()
                return (_screen['status'], prefix + _screen['text'])
    # Parse a fresh action on its own so a near-match cannot inherit the
    # confidence of an answer to a previous question.
    from ..runtime import device_names as _DN
    if _DN.verb_of(voice_orders.direct_words(order)):
        retire_choice()
    elif getattr(server, 'conversation_ctx', None):
        pending = CMD.get_context(server, session).get('pending_clarification')
        if pending and _DN.ambiguous_selection(server, order, pending.get('candidates') or []):
            question = ("Plusieurs appareils correspondent. Quel est le nom exact ?"
                        if cmd.get('lang') == 'fr' else "Several devices match. What is the exact name?")
            return 'needs_clarification', prefix + question
    try:
        doc = _parse_local(server, parse_fn, order, cmd, session)
    except CMD.CommandError as e:
        return 'escalation_required', prefix + 'Could not parse that (%s).' % e
    status = doc.get('status')
    if status == 'needs_clarification':
        return 'needs_clarification', prefix + _outcome_text(doc)
    if status == 'resolved' and repairs and _VN.guessed_verb(repairs):
        # What to do is a guess here, so it takes a fresh order to run it.
        return 'needs_clarification', prefix + (
            'Rien de lancé. Répète si c’est bien : « %s »' if cmd.get('lang') == 'fr'
            else 'Nothing ran. Say it again if you meant: "%s"') % order[:60]
    if status == 'resolved':
        _kind = cmd.get('kind')
        ran = _DN.run_if_allowed(
            server, doc, cmd.get('lang') or 'en',
            session_id=session, allow_without_voice_flag=(_kind == 'text' and bool(relay.get('aead'))),
            origin='companion-text' if _kind == 'text' else 'companion-voice')
        if ran is not None:
            return ran[0], prefix + ran[1]
        _targets = doc.get('targets') or []
        if (doc.get('provenance') or {}).get('parser') == 'rules' and len(_targets) == 1 \
                and doc.get('risk_level') != 'high':
            # Runnable rules order blocked only by the execution gate (voice_orders
            # flag, or a non-AEAD relay for typed text): say so honestly instead of
            # the bare outcome phrase, which reads as if the order had run.
            _ref = (_targets[0] or {}).get('ref')
            _reg = getattr(getattr(server, 'fabric_registry', None), 'devices', None) or {}
            _label = (_reg.get(_ref) or {}).get('label') or _ref or ''
            _honest = ('non exécuté depuis ici — approuve sur le PC' if (cmd.get('lang') or 'en') == 'fr'
                       else 'not run from here — approve on the PC')
            return 'escalation_required', prefix + PT.labelled(_label, _honest)
    if status not in ('resolved', 'needs_clarification', 'unsupported', 'escalation_required'):
        status = 'escalation_required'
    return status, prefix + quick_answers.plain_failure(_outcome_text(doc), cmd.get('lang'))


def _report_one(server, relay, rid, cmd, parse_fn, fetch_voice_fn, transcribe_fn,
                stt_available, stats, lock):
    try:
        status, text = _handle(server, relay, rid, cmd, parse_fn,
                               fetch_voice_fn, transcribe_fn, stt_available)
        rep = relay['send'](relay, R.command(
            relay['key'], rid, 'report_command',
            {'request_id': cmd['request_id'], 'status': status, 'text': _short(text)}))
        R.verify(relay['key'], rep, relay['seen'])
        with lock:
            stats['reported'] += 1
        sys.stderr.write('[drain] %s %s -> %s: %s\n' % (rid, cmd['request_id'][:8], status, text[:80]))
    except Exception as e:
        with lock:
            stats['errors'].append('%s/%s: %s: %s' % (rid, cmd['request_id'], type(e).__name__, e))
        sys.stderr.write('[drain] %s %s failed: %s: %s\n'
                         % (rid, cmd['request_id'][:8], type(e).__name__, e))


def _dispatch(key, args, sync):
    """Preserve submission order per relay even across consecutive polls.

    Only queue bookkeeping holds the lock. Other companions may transcribe
    and report while this one waits for an earlier turn.
    """
    done = threading.Event()

    def run():
        try:
            if previous is not None:
                previous.wait()
            _report_one(*args)
        finally:
            with _ORDER_LOCK:
                if _ORDER_TAILS.get(key) is done:
                    del _ORDER_TAILS[key]
                done.set()
            if not sync:
                _WORKER_SEM.release()

    if not sync:
        _WORKER_SEM.acquire()
    with _ORDER_LOCK:
        previous = _ORDER_TAILS.get(key)
        if not sync:
            try:
                threading.Thread(target=run, name='drain-worker', daemon=True).start()
            except BaseException:
                _WORKER_SEM.release()
                raise
        _ORDER_TAILS[key] = done
    if sync:
        run()


def _validated_orders(params):
    """Validate phone STT with exactly the text bounds, retaining its less privileged kind."""
    items = params.get('commands')
    if not isinstance(items, list) or len(items) > R.MAX_COMMANDS:
        raise R.RelayError('Malformed command list')
    orders = []
    for item in items:
        if not isinstance(item, dict) or item.get('mode') not in (None, 'oracle'):
            continue
        wake = item.get('kind') == 'wake'
        wire = dict(item, kind='text') if wake else item
        for checked in R.validate_commands({'commands': [wire]}):
            if wake:
                checked['kind'] = 'wake'
            # The shared validator preserves mode only on audio clips. Never
            # reinterpret an explicitly marked Oracle transcript as typed input.
            if item.get('mode') == 'oracle':
                checked['mode'] = 'oracle'
            orders.append(checked)
    return orders


def poll_once(server, parse_fn=None, fetch_voice_fn=None, transcribe_fn=None,
              stt_available=None, sync=False, long_poll=False, wait_ms=3000):
    """Poll every command_submit-capable relay once. Never raises for relay errors.

    Commands run in submission order on each relay. The global worker limit
    bounds concurrent and waiting commands. sync=True runs inline for tests.
    A command dequeued by get_commands is never retried.
    """
    stats = {'relays_polled': 0, 'commands': 0, 'reported': 0, 'errors': []}
    lock = threading.Lock()
    mgr = server.relays
    eligible = [
        (rid, relay) for rid, relay in list(mgr.relays.items())
        if 'command_submit' in relay.get('capabilities', ()) and relay.get('online', True)
    ]
    eff_wait_ms = min(int(wait_ms), 1000) if len(eligible) > 1 else int(wait_ms)
    params = {'wake_transcripts': True}
    if long_poll and not sync and eff_wait_ms > 0:
        params['wait_ms'] = eff_wait_ms
    for rid, relay in eligible:
        stats['relays_polled'] += 1
        try:
            message = R.command(relay['key'], rid, 'get_commands', params)
            if 'wait_ms' in params:
                reply = R.send_with_timeout(lambda r, m: r['send'](r, m), relay, message,
                                            eff_wait_ms / 1000 + LONG_POLL_MARGIN_S)
            else:
                reply = relay['send'](relay, message)
            msg = R.verify(relay['key'], reply, relay.setdefault('seen', {}))
            cmds = _validated_orders(msg.get('params', {}))
        except Exception as e:
            stats['errors'].append('%s: %s: %s' % (rid, type(e).__name__, e))
            _poll_error_log(relay, rid, e)
            continue
        relay.pop('_drain_last_poll_err', None)
        for cmd in cmds:
            stats['commands'] += 1
            args = (server, relay, rid, cmd, parse_fn, fetch_voice_fn, transcribe_fn,
                    stt_available, stats, lock)
            _dispatch((id(server), rid), args, sync)
    return stats


def start(server, interval_s=POLL_INTERVAL_S, **kw):
    """Start the background drain thread (idempotent). Daemon: dies with the process."""
    with _START_LOCK:
        if getattr(server, '_command_drain_started', False):
            return None
        server._command_drain_started = True
    use_long_poll = kw.pop('long_poll', True)

    def loop():
        while True:
            polled = 0
            try:
                st = poll_once(server, long_poll=use_long_poll, **kw)
                polled = st.get('relays_polled', 0)
            except Exception:
                traceback.print_exc()
            # When an online relay is active with long-polling, re-arm immediately (<50ms)
            # instead of waiting 5s, giving near-instant (<15ms) phone->PC wakeup.
            time.sleep(0.05 if (use_long_poll and polled > 0) else interval_s)

    t = threading.Thread(target=loop, name='command-drain', daemon=True)
    t.start()
    return t
