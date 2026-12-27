"""Extracted /api/v2 integration handlers: Tuya/Home Assistant POST routes and Voice routes."""


def _post_tuya_or_ha(
    server,
    path,
    body,
    *,
    redact_secrets=None,
    scrub_secret_keys=None,
    tuya_public_device=None,
    build_tuya_device=None,
    cleanup_empty_tuya_file=None,
):
    if (
        redact_secrets is None
        or scrub_secret_keys is None
        or tuya_public_device is None
        or build_tuya_device is None
        or cleanup_empty_tuya_file is None
    ):
        from . import api_v2 as _api_v2
        if redact_secrets is None:
            redact_secrets = _api_v2._redact_secrets
        if scrub_secret_keys is None:
            scrub_secret_keys = _api_v2._scrub_secret_keys
        if tuya_public_device is None:
            tuya_public_device = _api_v2._tuya_public_device
        if build_tuya_device is None:
            build_tuya_device = _api_v2._build_tuya_device
        if cleanup_empty_tuya_file is None:
            cleanup_empty_tuya_file = _api_v2._cleanup_empty_tuya_file

    _redact_secrets = redact_secrets
    _scrub_secret_keys = scrub_secret_keys
    _tuya_public_device = tuya_public_device
    _build_tuya_device = build_tuya_device
    _cleanup_empty_tuya_file = cleanup_empty_tuya_file

    if path == '/api/v2/tuya/scan':
        from src.adapters import tuya_local as TL
        payload = body if isinstance(body, dict) else {}
        raw_timeout = payload.get('timeout', 4.0)
        try:
            timeout = float(raw_timeout)
        except (TypeError, ValueError):
            return 400, {'error': 'timeout must be a number'}
        if timeout <= 0 or timeout > 30.0:
            return 400, {'error': 'timeout must be between 0 and 30 seconds'}
        try:
            scanned = TL.scan_lan(timeout=timeout) or []
        except Exception as e:
            return 502, {'error': f'Tuya LAN scan failed: {e}'}
        linked_ids = {
            str(d.get('device_id') or '').strip()
            for d in (TL.owner_links() or [])
            if isinstance(d, dict) and d.get('device_id')
        }
        devices = []
        for item in scanned:
            if not isinstance(item, dict):
                continue
            row = _scrub_secret_keys(item)
            dev_id = str(row.get('device_id') or row.get('id') or row.get('gwId') or '').strip()
            if dev_id and 'device_id' not in row:
                row['device_id'] = dev_id
            row['linked'] = bool(dev_id and dev_id in linked_ids)
            devices.append(row)
        return 200, {'ok': True, 'devices': devices, 'count': len(devices)}

    if path == '/api/v2/tuya/link':
        from src.adapters import tuya_local as TL
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        device_id = str(body.get('device_id') or '').strip()
        local_key = str(body.get('local_key') or '').strip()
        if not device_id:
            return 400, {'error': 'device_id is required'}
        if len(local_key) != 16:
            return 400, {'error': 'local_key must be exactly 16 characters'}
        profile = str(body.get('profile') or 'tuya-switch-v1').strip() or 'tuya-switch-v1'
        label = str(body.get('label') or '').strip()
        ip = str(body.get('ip') or '').strip()
        version = str(body.get('version') or '').strip()
        verify = body.get('verify', True)
        if not isinstance(verify, bool):
            return 400, {'error': 'verify must be a boolean'}

        if not ip or ip.lower() == 'auto':
            try:
                scanned = TL.scan_lan() or []
            except Exception as e:
                return 502, {'error': f'Tuya LAN scan failed: {_redact_secrets(e, local_key)}'}
            match = None
            for item in scanned:
                if not isinstance(item, dict):
                    continue
                cand_id = str(item.get('device_id') or item.get('id') or item.get('gwId') or '').strip()
                if cand_id == device_id:
                    match = item
                    break
            if match is None or not str(match.get('ip') or '').strip():
                return 404, {'error': f'device {device_id} not found on LAN; provide ip explicitly'}
            ip = str(match['ip']).strip()
            if not version and match.get('version'):
                version = str(match['version']).strip()

        if not version:
            version = '3.3'

        entry = {
            'profile': profile,
            'device_id': device_id,
            'ip': ip,
            'local_key': local_key,
            'version': version,
        }
        if label:
            entry['label'] = label

        facts = None
        if verify:
            try:
                dev = _build_tuya_device(TL, entry)
                facts = dev.facts()
            except getattr(TL, 'TuyaBlocked', ValueError) as e:
                return 400, {'error': _redact_secrets(e, local_key)}
            except Exception as e:
                return 502, {'error': f'device verification failed: {_redact_secrets(e, local_key)}'}
            if isinstance(facts, dict) and facts.get('error'):
                return 502, {'error': f'device verification failed: {_redact_secrets(facts["error"], local_key)}'}

        try:
            TL.upsert_link(entry)
        except getattr(TL, 'TuyaBlocked', ValueError) as e:
            return 400, {'error': _redact_secrets(e, local_key)}
        except ValueError as e:
            return 400, {'error': _redact_secrets(e, local_key)}

        server.tuya = None
        saved = None
        try:
            for link in (TL.owner_links() or []):
                if isinstance(link, dict) and link.get('device_id') == device_id:
                    saved = link
                    break
        except Exception:
            saved = None
        resp = {
            'ok': True,
            'device': _tuya_public_device(saved if saved is not None else entry),
            'verified': verify,
        }
        if verify and facts is not None:
            resp['facts'] = _scrub_secret_keys(facts, local_key)
        return 200, resp

    if path == '/api/v2/tuya/cloud-import':
        import inspect
        from dev import tuya_link as TLink
        from src.adapters import tuya_local as TL
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        api_key = str(body.get('api_key') or '').strip()
        api_secret = str(body.get('api_secret') or '').strip()
        if not api_key or not api_secret:
            return 400, {'error': 'api_key and api_secret are required'}
        region = str(body.get('region') or 'eu').strip() or 'eu'
        known_device_id = str(body.get('known_device_id') or '').strip() or None
        verify = body.get('verify', True)
        if not isinstance(verify, bool):
            return 400, {'error': 'verify must be a boolean'}

        try:
            lan = TL.scan_lan() or []
        except Exception:
            lan = []
        lan_by_id = {}
        for item in lan:
            if not isinstance(item, dict):
                continue
            cid = str(item.get('device_id') or item.get('id') or item.get('gwId') or '').strip()
            if cid:
                lan_by_id[cid] = item

        fetch_kw = {
            'api_key': api_key,
            'api_secret': api_secret,
            'region': region,
            'lan_devices': lan,
        }
        if known_device_id:
            fetch_kw['known_device_id'] = known_device_id
        try:
            sig = inspect.signature(TLink.cloud_fetch_devices)
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
            if not has_var_kw:
                fetch_kw = {k: v for k, v in fetch_kw.items() if k in sig.parameters}
        except (TypeError, ValueError):
            pass

        try:
            fetched = TLink.cloud_fetch_devices(**fetch_kw) or []
        except ValueError as e:
            return 400, {'error': _redact_secrets(e, api_secret)}
        except Exception as e:
            return 502, {'error': f'Tuya cloud import failed: {_redact_secrets(e, api_secret)}'}

        imported = []
        skipped = []
        for item in fetched:
            if not isinstance(item, dict):
                continue
            dev_id = str(item.get('device_id') or item.get('id') or '').strip()
            local_key = str(item.get('local_key') or '').strip()
            profile = item.get('profile')
            label = str(item.get('label') or item.get('name') or '').strip()
            lan_hit = lan_by_id.get(dev_id) or {}
            ip = str(lan_hit.get('ip') or item.get('ip') or '').strip()
            version = str(lan_hit.get('version') or item.get('version') or '3.3').strip() or '3.3'

            if not dev_id:
                continue
            if not profile:
                skipped.append({'device_id': dev_id, 'label': label, 'reason': 'unsupported_profile'})
                continue
            if len(local_key) != 16:
                skipped.append({'device_id': dev_id, 'label': label, 'profile': profile, 'reason': 'invalid_local_key'})
                continue
            if not ip:
                skipped.append({'device_id': dev_id, 'label': label, 'profile': profile, 'reason': 'missing_ip'})
                continue

            entry = {
                'profile': profile,
                'device_id': dev_id,
                'ip': ip,
                'local_key': local_key,
                'version': version,
            }
            if label:
                entry['label'] = label

            try:
                TL.upsert_link(entry)
            except Exception as e:
                skipped.append({
                    'device_id': dev_id,
                    'label': label,
                    'profile': profile,
                    'reason': _redact_secrets(e, local_key, api_secret),
                })
                continue

            pub = _tuya_public_device(entry)
            if verify:
                try:
                    dev = _build_tuya_device(TL, entry)
                    facts = dev.facts()
                    if isinstance(facts, dict) and facts.get('error'):
                        pub['online'] = False
                        pub['verify_error'] = _redact_secrets(facts['error'], local_key, api_secret)
                    else:
                        pub['online'] = True
                except Exception as e:
                    pub['online'] = False
                    pub['verify_error'] = _redact_secrets(e, local_key, api_secret)
            imported.append(pub)

        server.tuya = None
        return 200, {
            'ok': True,
            'region': region,
            'imported': imported,
            'skipped': skipped,
            'count': len(imported),
        }

    if path == '/api/v2/tuya/unlink':
        from src.adapters import tuya_local as TL
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        device_id = str(body.get('device_id') or '').strip()
        if not device_id:
            return 400, {'error': 'device_id is required'}
        removed = bool(TL.remove_link(device_id))
        if removed:
            _cleanup_empty_tuya_file(TL)
        server.tuya = None
        if not removed:
            return 404, {'ok': False, 'removed': False, 'device_id': device_id, 'error': f'device not linked: {device_id}'}
        return 200, {'ok': True, 'removed': True, 'device_id': device_id}

    if path == '/api/v2/tuya/qr-start':
        from src.adapters import tuya_qr as TQR
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        user_code = str(body.get('user_code') or '').strip()
        if not user_code:
            return 400, {'error': 'user_code is required'}
        try:
            res = TQR.start_qr_session(user_code)
        except TQR.MissingDependencyError as e:
            return 409, {'error': str(e), 'code': e.code}
        except ValueError as e:
            return 400, {'error': _redact_secrets(e, user_code)}
        except Exception as e:
            return 502, {'error': f'Tuya QR start failed: {_redact_secrets(e, user_code)}'}
        return 200, {'ok': True, **res}

    if path == '/api/v2/tuya/qr-poll':
        from src.adapters import tuya_qr as TQR
        if not isinstance(body, dict):
            return 400, {'error': 'JSON object body required'}
        session_id = str(body.get('session_id') or '').strip()
        if not session_id:
            return 400, {'error': 'session_id is required'}
        res = TQR.poll_qr_session(session_id)
        if isinstance(res, dict) and res.get('status') == 'linked':
            if hasattr(server, 'tuya'):
                server.tuya = None
            if hasattr(server, 'tuya_devices'):
                server.tuya_devices = None
        return 200, res

    if path == '/api/v2/ha/publish-mqtt':
        from src.adapters import tuya_local as TL
        from src.fabric.ha_mqtt_bridge import HaMqttBridge, build_discovery_configs
        payload = body if isinstance(body, dict) else {}
        host = str(payload.get('host') or '127.0.0.1').strip() or '127.0.0.1'
        raw_port = payload.get('port', 1883)
        try:
            port = int(raw_port)
        except (TypeError, ValueError):
            return 400, {'error': 'port must be an integer'}
        if port < 1 or port > 65535:
            return 400, {'error': 'port must be between 1 and 65535'}
        username = payload.get('username')
        if username == '':
            username = None
        elif username is not None:
            username = str(username)
        password = payload.get('password')
        if password == '':
            password = None
        elif password is not None:
            password = str(password)
        dry_run = payload.get('dry_run', False)
        if not isinstance(dry_run, bool):
            return 400, {'error': 'dry_run must be a boolean'}

        links = TL.owner_links() or []
        switches = []
        for link in links:
            if not isinstance(link, dict):
                continue
            if link.get('profile') != 'tuya-switch-v1':
                continue
            dev = _build_tuya_device(TL, link)
            if link.get('label') and not getattr(dev, 'label', None):
                try:
                    dev.label = link['label']
                except Exception:
                    pass
            switches.append(dev)

        bridge = HaMqttBridge(
            switches,
            host=host,
            port=port,
            username=username,
            password=password,
        )
        if dry_run:
            configs = build_discovery_configs(switches)
            return 200, {
                'ok': True,
                'dry_run': True,
                'host': host,
                'port': port,
                'count': len(configs),
                'configs': configs,
            }
        try:
            configs = bridge.publish_discovery()
        except Exception as e:
            return 502, {'error': f'MQTT discovery publish failed: {_redact_secrets(e, password)}'}
        server.ha_mqtt_bridge = bridge
        return 200, {
            'ok': True,
            'dry_run': False,
            'host': host,
            'port': port,
            'count': len(configs),
            'configs': configs,
        }

    return 404, {'error': f'unknown route: {path}'}


def voice(server, path, body):
    from ..ai import voice_intent, voice_stt

    # ------------------------------------------------------------------
    # VoiceAI Oracle: STT + LLM answer → glasses HUD in one round-trip
    # Accepts: {"audio_b64": "<pcm16 base64>", "language": "fr"|"en"}
    #       OR {"transcript": "<already-transcribed text>"}
    # Returns: {"query_class", "answer", "latency_ms", "source", "transcript"}
    # ------------------------------------------------------------------
    if path == '/api/v2/voice/oracle':
        from ..ai import oracle as Oracle
        import base64, binascii
        transcript = None

        if 'transcript' in body and isinstance(body['transcript'], str):
            # Fast path: phone already did STT, skip local STT
            transcript = body['transcript'][:400]
        elif 'audio_b64' in body and isinstance(body.get('audio_b64'), str):
            # Full path: decode PCM and run local STT first
            try:
                pcm = base64.b64decode(body['audio_b64'], validate=True)
            except (binascii.Error, ValueError):
                return 400, {'error': 'invalid audio_b64'}
            from ..ai import stt_local
            try:
                if not stt_local.available():
                    raise voice_stt.STTBlocked('local STT not installed')
                result = stt_local.transcribe_pcm(bytes(pcm), body.get('language', 'fr'))
                transcript = result.get('transcript', '')
            except voice_stt.STTBlocked as e:
                return 409, {'error': str(e), 'hint': 'pass transcript directly'}
            except Exception as e:
                return 503, {'error': f'STT failed: {type(e).__name__}'}
        else:
            return 400, {'error': 'audio_b64 or transcript required'}

        if not transcript or not transcript.strip():
            return 200, {'query_class': 'GENERAL', 'answer': '', 'latency_ms': 0,
                         'source': 'empty', 'transcript': ''}

        mic_source = body.get('mic_source') if isinstance(body.get('mic_source'), str) else 'phone_mic'
        if body.get('partial') is True:
            # Speculative web pre-fetch + fast live transcript preview without running LLM
            Oracle.prefetch_web(transcript)
            pushed = Oracle.push_oracle_to_hud(
                server, {'transcript': transcript}, mic_source=mic_source, partial=True
            )
            return 200, {'status': 'listening', 'transcript': transcript,
                         'mic_source': mic_source, 'hud_pushed': pushed}

        answer_data = Oracle.oracle_answer(transcript)
        answer_data['mic_source'] = mic_source
        answer_data['hud_pushed'] = Oracle.push_oracle_to_hud(
            server, answer_data, mic_source=mic_source, partial=False
        )
        bridge = getattr(server, 'crowpanel_bridge', None)
        if bridge is not None and answer_data.get('answer'):
            try:
                bridge.push_reply(answer_data['answer'], sync_hub=False)
            except Exception:
                pass
        return 200, answer_data

    if path == '/api/v2/voice/intent':
        if set(body) - {'text', 'lang', 'session_id', 'reset_context'} or 'text' not in body:
            return 400, {'error': 'text plus optional lang, session_id, reset_context'}
        from ..runtime import conversation_context as CC
        hint = body.get('lang')
        hint = hint if hint in ('fr', 'en') else None
        snap = server.fabric_snapshot or {'devices': []}
        raw_devs = snap.get('devices')
        snap_devs = list(raw_devs.values()) if isinstance(raw_devs, dict) else list(raw_devs or ())
        store = CC.for_server(server)
        sid = body.get('session_id') or CC.DEFAULT_SESSION_ID
        if body.get('reset_context'):
            store.clear(sid)
        active = (store.summary(sid) or {}).get('active')
        prior_device = (
            {'key': active['device_key'], 'category': active.get('category'), 'label': active.get('label')}
            if isinstance(active, dict) and active.get('device_key')
            else None
        )
        res = voice_intent.compile_intent(
            body['text'],
            [{'key': d['key'], 'category': d['category'], 'label': d.get('label'), 'room': d.get('room')}
             for d in snap_devs if isinstance(d, dict) and d.get('key')],
            lang_hint=hint,
            prior_device=prior_device,
        )
        if isinstance(res, dict):
            if res.get('outcome') == 'resolved' and res.get('device_key'):
                dev = next((d for d in snap_devs if isinstance(d, dict) and d.get('key') == res['device_key']), None)
                if dev is not None:
                    try:
                        store.record_resolved(
                            sid,
                            None,
                            [CC.extract_device_record(dev, skill_id=res.get('primitive_id') or '')],
                        )
                    except Exception:
                        pass
            res.setdefault('session_id', sid)
        return 200, res
    if path == '/api/v2/voice/stt/install':
        from ..ai import stt_local
        try:
            installed = bool(stt_local.install_tiny_model())
        except voice_stt.STTBlocked as e:
            return 409, {'error': str(e), 'status': stt_local.status()}
        try:
            stt_local.prewarm()
        except Exception:
            pass
        return 200, {'installed': installed, 'status': stt_local.status()}
    if set(body) - {'audio_b64', 'language'} or not isinstance(body.get('audio_b64'), str):
        return 400, {'error': 'audio_b64 required'}
    import base64, binascii
    try:
        pcm = base64.b64decode(body['audio_b64'], validate=True)
    except (binascii.Error, ValueError):
        return 400, {'error': 'invalid audio'}
    # Local-only: on-device STT costs nothing and keeps audio home. There is no cloud STT.
    from ..ai import stt_local
    try:
        if not stt_local.available():
            raise voice_stt.STTBlocked('local STT model not installed on this PC')
        try:
            return 200, stt_local.transcribe_pcm(bytes(pcm), body.get('language', 'fr'))
        except voice_stt.STTBlocked:
            raise
        except Exception as e:
            raise OSError(f'local STT failed ({type(e).__name__})') from e
    except voice_stt.STTBlocked as e:
        return 409, {'error': str(e), 'fallback': 'type the command instead'}
    except OSError as e:
        return 503, {'error': f'local STT unavailable ({type(e).__name__})', 'fallback': 'type the command instead'}
