# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 the OpenBridge author. This file and the files it generates are licensed under the Apache License,
# Version 2.0 (LICENSES/Apache-2.0.txt), unlike the rest of OpenBridge (GNU AGPL-3.0, see docs/LICENSING.md).
"""Bring your device, leave with an integration: an OpenAPI 3 description -> a device spec -> adapter, emulator, tests.

`api_spec(openapi)` reads the description and decides, with fixed rules a partner can predict:
- READ: the scalar fields of the JSON object returned by a GET (a path with "state" or "status" first);
- WRITABLE (reversible, read back, exact Undo): bounded scalar fields of a PUT/PATCH/POST body that READ also reports;
- COMMANDS (momentary, consent per command): POSTs with no body, and bounded body fields READ does not report;
- POLICY (always refused): anything whose name or path mentions firmware, update, reset, unlock, password, etc.;
  a field that looks like a secret (password, token, key) is not even read;
- skipped: everything else, with the reason, so nothing is silently dropped.
A field with no enum and no minimum/maximum is skipped: an allowlist needs bounds.

The same rules run in the browser (site/js/integrate-core.js); tests/unit/test_partner_kit_api.py checks that both
give the same files. Standard library only.
"""
import json
import re

DANGEROUS = re.compile(r'firmware|ota|update|upgrade|flash|reset|factory|reboot|unlock|disarm|password|passcode|'
                       r'credential|token|secret|wifi|ssid|delete|erase|wipe|debug|shell|exec|pair', re.I)
SECRET = re.compile(r'password|passcode|credential|token|secret|api_?key|private', re.I)     # never even read
SCALARS = ('string', 'integer', 'number', 'boolean')
MAX_SPAN = 10000
MAX_NEST_DEPTH = 4
METHODS = ('put', 'patch', 'post')
PATH_PARAM_RE = re.compile(r'\{([A-Za-z0-9_.-]+)\}')
SAFE_PARAM_VAL = re.compile(r'^[A-Za-z0-9_.:@+-]{1,128}$')


class SpecError(ValueError):
    pass


# ---------- Minimal YAML subset parser (stdlib-only fallback for OpenAPI 3 YAML specs) ----------

def _strip_yaml_comment(line):
    in_s, in_d, esc = False, False, False
    for i, ch in enumerate(line):
        if esc:
            esc = False
            continue
        if in_d and ch == '\\':
            esc = True
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif ch == '#' and not in_s and not in_d and (i == 0 or line[i - 1] in ' \t'):
            return line[:i].rstrip()
    return line.rstrip()


def _find_mapping_colon(text):
    in_s, in_d, esc, depth = False, False, False, 0
    for i, ch in enumerate(text):
        if esc:
            esc = False
            continue
        if in_d and ch == '\\':
            esc = True
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        elif not in_s and not in_d:
            if ch in '[{':
                depth += 1
            elif ch in ']}':
                depth = max(0, depth - 1)
            elif ch == ':' and depth == 0 and (i + 1 == len(text) or text[i + 1] in ' \t'):
                return i
    return -1


def _split_flow(text):
    items, buf = [], []
    in_s, in_d, esc, depth = False, False, False, 0
    for ch in text:
        if esc:
            buf.append(ch)
            esc = False
            continue
        if in_d and ch == '\\':
            buf.append(ch)
            esc = True
            continue
        if ch == "'" and not in_d:
            in_s = not in_s
            buf.append(ch)
        elif ch == '"' and not in_s:
            in_d = not in_d
            buf.append(ch)
        elif not in_s and not in_d:
            if ch in '[{':
                depth += 1
                buf.append(ch)
            elif ch in ']}':
                depth -= 1
                buf.append(ch)
            elif ch == ',' and depth == 0:
                items.append(''.join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
    tail = ''.join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _parse_yaml_key(raw):
    s = raw.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return json.loads(s)
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    return s


def _parse_yaml_scalar(raw):
    s = raw.strip()
    if not s:
        return None
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        return json.loads(s)
    if len(s) >= 2 and s[0] == "'" and s[-1] == "'":
        return s[1:-1].replace("''", "'")
    if s.startswith('[') and s.endswith(']'):
        inner = s[1:-1].strip()
        return [] if not inner else [_parse_yaml_scalar(x) for x in _split_flow(inner)]
    if s.startswith('{') and s.endswith('}'):
        inner = s[1:-1].strip()
        if not inner:
            return {}
        out = {}
        for part in _split_flow(inner):
            idx = _find_mapping_colon(part)
            if idx < 0:
                raise SpecError('invalid YAML flow mapping entry: %r' % part)
            out[_parse_yaml_key(part[:idx])] = _parse_yaml_scalar(part[idx + 1:])
        return out
    low = s.lower()
    if low in ('null', '~'):
        return None
    if low == 'true':
        return True
    if low == 'false':
        return False
    if re.fullmatch(r'-?(?:0|[1-9][0-9]*)', s):
        return int(s)
    if re.fullmatch(r'-?(?:0|[1-9][0-9]*)\.[0-9]+(?:[eE][+-]?[0-9]+)?', s):
        return float(s)
    return s


def _parse_yaml_block(lines, idx):
    indent, content = lines[idx]
    if content == '-' or content.startswith('- '):
        seq = []
        seq_indent = indent
        while idx < len(lines) and lines[idx][0] == seq_indent and (lines[idx][1] == '-' or lines[idx][1].startswith('- ')):
            line_text = lines[idx][1]
            rest = line_text[1:].lstrip(' ')
            item_col = seq_indent + (len(line_text) - len(rest)) if rest else seq_indent + 2
            idx += 1
            if not rest:
                if idx < len(lines) and lines[idx][0] > seq_indent:
                    val, idx = _parse_yaml_block(lines, idx)
                else:
                    val = None
            else:
                colon = _find_mapping_colon(rest)
                if colon >= 0:
                    k = _parse_yaml_key(rest[:colon])
                    v_str = rest[colon + 1:].strip()
                    if v_str:
                        v = _parse_yaml_scalar(v_str)
                    elif idx < len(lines) and lines[idx][0] > item_col:
                        v, idx = _parse_yaml_block(lines, idx)
                    elif idx < len(lines) and lines[idx][0] == item_col and (lines[idx][1] == '-' or lines[idx][1].startswith('- ')):
                        v, idx = _parse_yaml_block(lines, idx)
                    else:
                        v = None
                    mapping = {k: v}
                    while idx < len(lines) and lines[idx][0] == item_col and not (lines[idx][1] == '-' or lines[idx][1].startswith('- ')):
                        sub_line = lines[idx][1]
                        sub_colon = _find_mapping_colon(sub_line)
                        if sub_colon < 0:
                            raise SpecError('invalid YAML mapping line: %r' % sub_line)
                        sk = _parse_yaml_key(sub_line[:sub_colon])
                        sv_str = sub_line[sub_colon + 1:].strip()
                        idx += 1
                        if sv_str:
                            sv = _parse_yaml_scalar(sv_str)
                        elif idx < len(lines) and lines[idx][0] > item_col:
                            sv, idx = _parse_yaml_block(lines, idx)
                        elif idx < len(lines) and lines[idx][0] == item_col and (lines[idx][1] == '-' or lines[idx][1].startswith('- ')):
                            sv, idx = _parse_yaml_block(lines, idx)
                        else:
                            sv = None
                        mapping[sk] = sv
                    val = mapping
                else:
                    val = _parse_yaml_scalar(rest)
            seq.append(val)
        return seq, idx

    if _find_mapping_colon(content) >= 0:
        mapping = {}
        map_indent = indent
        while idx < len(lines) and lines[idx][0] == map_indent:
            line_text = lines[idx][1]
            if line_text == '-' or line_text.startswith('- '):
                break
            colon = _find_mapping_colon(line_text)
            if colon < 0:
                raise SpecError('invalid YAML mapping line: %r' % line_text)
            k = _parse_yaml_key(line_text[:colon])
            v_str = line_text[colon + 1:].strip()
            idx += 1
            if v_str:
                val = _parse_yaml_scalar(v_str)
            elif idx < len(lines) and lines[idx][0] > map_indent:
                val, idx = _parse_yaml_block(lines, idx)
            elif idx < len(lines) and lines[idx][0] == map_indent and (lines[idx][1] == '-' or lines[idx][1].startswith('- ')):
                val, idx = _parse_yaml_block(lines, idx)
            else:
                val = None
            mapping[k] = val
        return mapping, idx

    return _parse_yaml_scalar(content), idx + 1


def parse_yaml_subset(text):
    """Parse an OpenAPI 3 YAML document using only the Python standard library."""
    if not isinstance(text, str):
        raise SpecError('YAML source must be a string')
    lines = []
    for raw_line in text.splitlines():
        if '\t' in raw_line[:len(raw_line) - len(raw_line.lstrip(' \t'))]:
            raise SpecError('tabs are not supported for YAML indentation')
        cleaned = _strip_yaml_comment(raw_line)
        stripped = cleaned.lstrip(' ')
        if not stripped or stripped in ('---', '...'):
            continue
        lines.append((len(cleaned) - len(stripped), stripped))
    if not lines:
        return {}
    value, next_idx = _parse_yaml_block(lines, 0)
    if next_idx != len(lines):
        raise SpecError('unexpected trailing YAML content at %r' % lines[next_idx][1])
    return value


def load_openapi(source):
    """Load an OpenAPI 3 document from a dict, JSON string/bytes, or YAML string/bytes."""
    if isinstance(source, dict):
        return source
    if isinstance(source, (bytes, bytearray)):
        source = source.decode('utf-8')
    if not isinstance(source, str):
        raise SpecError('an OpenAPI 3 description (JSON or YAML) is needed')
    stripped = source.strip()
    if not stripped:
        raise SpecError('empty OpenAPI description')
    if stripped[0] in '{[':
        try:
            return json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise SpecError('invalid JSON OpenAPI description: %s' % exc.msg) from exc
    try:
        import yaml  # optional dependency
    except ImportError:
        yaml = None
    if yaml is not None:
        try:
            return yaml.safe_load(stripped)
        except Exception as exc:
            raise SpecError('invalid YAML OpenAPI description: %s' % exc) from exc
    return parse_yaml_subset(stripped)


def snake(text):
    s = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', str(text or ''))
    s = re.sub(r'[^A-Za-z0-9]+', '_', s).strip('_').lower()
    return s[:40] or 'value'


def _ref(doc, node, depth=0):
    while isinstance(node, dict) and '$ref' in node:
        ref = node['$ref']
        if depth > 10 or not isinstance(ref, str) or not ref.startswith('#/'):
            raise SpecError('only local $ref are supported: %r' % ref)
        cur = doc
        for part in ref[2:].split('/'):
            cur = cur.get(part.replace('~1', '/').replace('~0', '~')) if isinstance(cur, dict) else None
        if cur is None:
            raise SpecError('unresolved $ref %r' % ref)
        node, depth = cur, depth + 1
    return node


def _json_schema(doc, content):
    content = _ref(doc, content) or {}
    for mime in ('application/json', 'application/json; charset=utf-8'):
        if isinstance(content.get(mime), dict):
            return _ref(doc, content[mime].get('schema') or {})
    return None


def _num(v):
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _values(prop):
    """Allowed values of a scalar property: a list, {'min', 'max'} for an integer range, or None (unbounded)."""
    if isinstance(prop.get('enum'), list) and prop['enum'] and all(isinstance(v, (str, int, float, bool)) for v in prop['enum']):
        return [_num(v) for v in prop['enum']]
    t = prop.get('type')
    if t == 'boolean':
        return [True, False]
    if t in ('integer', 'number') and isinstance(prop.get('minimum'), (int, float)) and isinstance(prop.get('maximum'), (int, float)):
        lo, hi = int(prop['minimum']), int(prop['maximum'])
        if lo <= hi and hi - lo <= MAX_SPAN:
            return {'min': lo, 'max': hi}
    return None


def _default(prop, values):
    for k in ('default', 'example'):
        if k in prop and isinstance(prop[k], (str, int, float, bool)):
            return _num(prop[k])
    if isinstance(values, list):
        return values[-1] if prop.get('type') == 'boolean' else values[0]
    if isinstance(values, dict):
        return values['min']
    return {'string': '', 'integer': 0, 'number': 0, 'boolean': False}.get(prop.get('type'), '')


def _unit(name, prop):
    unit = prop.get('x-unit')
    if isinstance(unit, str):
        return unit[:8]
    return '%' if 'percent' in name or name.endswith('_pct') else ''


def _props(doc, schema, _prefix=(), _depth=0):
    schema = _ref(doc, schema or {})
    if not isinstance(schema, dict) or schema.get('type', 'object') != 'object' or not isinstance(schema.get('properties'), dict):
        return None
    out = []
    for k, v in sorted(schema['properties'].items()):
        prop = _ref(doc, v) if isinstance(v, dict) else {}
        parts = _prefix + (k,)
        raw = '.'.join(parts)
        name = snake('_'.join(parts))
        if (isinstance(prop, dict)
                and prop.get('type', 'object') == 'object'
                and isinstance(prop.get('properties'), dict)
                and prop['properties']
                and _depth < MAX_NEST_DEPTH):
            if SECRET.search(snake(k)) or DANGEROUS.search(snake(k)):
                out.append((name, raw, parts, prop))
                continue
            nested = _props(doc, prop, parts, _depth + 1)
            if nested:
                out.extend(nested)
                continue
        out.append((name, raw, parts, prop))
    return out


def _extract_auth(doc):
    components = doc.get('components') if isinstance(doc.get('components'), dict) else {}
    raw_schemes = components.get('securitySchemes') if isinstance(components.get('securitySchemes'), dict) else {}
    schemes = {}
    for name, raw in sorted(raw_schemes.items()):
        s = _ref(doc, raw) if isinstance(raw, dict) else {}
        if not isinstance(s, dict):
            continue
        stype = str(s.get('type') or '')
        low = stype.lower()
        if low == 'http':
            http_scheme = str(s.get('scheme') or '').lower()
            if http_scheme == 'bearer':
                entry = {'type': 'bearer', 'header': 'Authorization', 'prefix': 'Bearer '}
                if s.get('bearerFormat'):
                    entry['bearer_format'] = str(s['bearerFormat'])
                schemes[name] = entry
            elif http_scheme == 'basic':
                schemes[name] = {'type': 'basic', 'header': 'Authorization'}
            elif http_scheme in ('mutualtls', 'mtls'):
                schemes[name] = {'type': 'mtls', 'requires_client_cert': True}
        elif low == 'apikey':
            schemes[name] = {
                'type': 'api_key',
                'in': str(s.get('in') or 'header'),
                'name': str(s.get('name') or 'X-API-Key'),
            }
        elif low == 'oauth2':
            flows = {}
            raw_flows = s.get('flows') if isinstance(s.get('flows'), dict) else {}
            for flow_name, flow_obj in sorted(raw_flows.items()):
                if not isinstance(flow_obj, dict):
                    continue
                flow_entry = {}
                for k in ('authorizationUrl', 'tokenUrl', 'refreshUrl'):
                    if isinstance(flow_obj.get(k), str):
                        flow_entry[k] = flow_obj[k]
                if isinstance(flow_obj.get('scopes'), dict):
                    flow_entry['scopes'] = {str(sk): str(sv) for sk, sv in sorted(flow_obj['scopes'].items())}
                flows[flow_name] = flow_entry
            schemes[name] = {'type': 'oauth2', 'flows': flows}
        elif low in ('mutualtls', 'mtls'):
            entry = {'type': 'mtls', 'requires_client_cert': True}
            if isinstance(s.get('description'), str):
                entry['description'] = s['description']
            schemes[name] = entry
    if doc.get('x-mtls') is True and not any(v.get('type') == 'mtls' for v in schemes.values()):
        schemes['mtls'] = {'type': 'mtls', 'requires_client_cert': True}
    if not schemes:
        return None
    required = []
    if isinstance(doc.get('security'), list):
        for req in doc['security']:
            if isinstance(req, dict):
                required.append({str(k): list(v) if isinstance(v, list) else [] for k, v in sorted(req.items())})
    return {'schemes': schemes, 'required': required}


def _path_param_meta(doc, path, item, op):
    names = []
    for n in PATH_PARAM_RE.findall(path):
        if n not in names:
            names.append(n)
    if not names:
        return {}
    declared = {}
    for container in (item, op):
        params = container.get('parameters') if isinstance(container, dict) else None
        if not isinstance(params, list):
            continue
        for raw_p in params:
            p = _ref(doc, raw_p) if isinstance(raw_p, dict) else {}
            if isinstance(p, dict) and p.get('in') == 'path' and isinstance(p.get('name'), str):
                declared[p['name']] = p
    meta = {}
    for n in names:
        p = declared.get(n, {})
        schema = _ref(doc, p.get('schema') or {}) if isinstance(p.get('schema'), dict) else {}
        entry = {'name': n, 'required': bool(p.get('required', True)), 'type': str(schema.get('type') or 'string')}
        values = _values(schema)
        if values is not None:
            entry['values'] = values
        for k in ('default', 'example'):
            if k in p and isinstance(p[k], (str, int, float, bool)):
                entry['default'] = _num(p[k])
                break
            if k in schema and isinstance(schema[k], (str, int, float, bool)):
                entry['default'] = _num(schema[k])
                break
        meta[n] = entry
    return meta


def _bind_path(path, meta, path_params):
    if not meta or not path_params:
        return path, meta
    resolved = path
    updated = {}
    for name, info in meta.items():
        entry = dict(info)
        if name in path_params:
            val = str(path_params[name])
            if not SAFE_PARAM_VAL.fullmatch(val) or '..' in val:
                raise SpecError('unsafe path parameter value for %s: %r' % (name, val))
            resolved = resolved.replace('{' + name + '}', val)
            entry['value'] = val
        updated[name] = entry
    return resolved, updated


def _command_name_from_path(path):
    parts = [seg for seg in path.strip('/').split('/') if seg and '{' not in seg]
    return snake(parts[-1] if parts else path.rstrip('/').rsplit('/', 1)[-1])


def api_spec(doc, path_params=None, allow_path_params=False):
    if isinstance(doc, (str, bytes, bytearray)):
        doc = load_openapi(doc)
    if not isinstance(doc, dict) or not str(doc.get('openapi', '')).startswith('3'):
        raise SpecError('an OpenAPI 3 description (JSON or YAML) is needed; convert Swagger 2 first')
    paths = doc.get('paths')
    if not isinstance(paths, dict) or not paths:
        raise SpecError('the description has no paths')
    if path_params is not None and not isinstance(path_params, dict):
        raise SpecError('path_params must be a mapping')
    servers = doc.get('servers') if isinstance(doc.get('servers'), list) else []
    base = servers[0].get('url', '') if servers and isinstance(servers[0], dict) else ''
    title = str((doc.get('info') or {}).get('title') or 'Device')[:60]
    skipped = []
    mapped_path_params = {}

    # READ: a GET returning a JSON object; "state"/"status" paths first, then alphabetical.
    concrete_gets, param_gets = [], []
    for path in sorted(paths):
        item = _ref(doc, paths[path]) if isinstance(paths[path], dict) else {}
        op = item.get('get') if isinstance(item, dict) else None
        if not isinstance(op, dict):
            continue
        responses = op.get('responses') or {}
        resp = _ref(doc, responses.get('200') or responses.get(200) or {})
        props = _props(doc, _json_schema(doc, resp.get('content') or {}) or {}) if isinstance(resp, dict) else None
        prio = 0 if re.search(r'state|status', path, re.I) else 1
        if '{' in path:
            meta = _path_param_meta(doc, path, item, op)
            if path_params and meta and all(k in path_params for k in meta):
                resolved, bound_meta = _bind_path(path, meta, path_params)
                if props:
                    concrete_gets.append((prio, resolved, props, bound_meta))
            elif props:
                resolved, bound_meta = _bind_path(path, meta, path_params)
                param_gets.append((prio, resolved, props, bound_meta, path))
            else:
                skipped.append('GET %s: path parameters are not filled automatically' % path)
        elif props:
            concrete_gets.append((prio, path, props, {}))

    use_param_paths = bool(allow_path_params)
    if concrete_gets and not allow_path_params:
        gets = concrete_gets
        for _, _, _, _, orig_path in param_gets:
            skipped.append('GET %s: path parameters are not filled automatically' % orig_path)
    elif concrete_gets or param_gets:
        use_param_paths = True
        gets = concrete_gets + [(p, rp, pr, bm) for p, rp, pr, bm, _ in param_gets]
    else:
        raise SpecError('no GET returns a JSON object to read the device state from')

    gets.sort(key=lambda g: (g[0], g[1]))
    _, read_path, read_props, read_param_meta = gets[0]
    mapped_path_params.update(read_param_meta)
    for _, p, _, _ in gets[1:]:
        skipped.append('GET %s: only one state endpoint is read (%s)' % (p, read_path))
    fields, policy, field_props = {}, {}, {}
    for name, raw, parts, prop in read_props:
        if SECRET.search(name):
            skipped.append('field %s: looks like a secret, never read' % raw)
            policy[name] = '%s is never read or changed by OpenBridge (found in the API description).' % raw
            continue
        if prop.get('type') not in SCALARS:
            skipped.append('field %s: not a plain value (object or list)' % raw)
            continue
        field_entry = {'key': raw, 'unit': _unit(name, prop), 'default': _default(prop, _values(prop))}
        if len(parts) > 1:
            field_entry['path'] = list(parts)
        fields[name] = field_entry
        field_props[name] = raw

    writable, commands = {}, {}
    for path in sorted(paths):
        item = _ref(doc, paths[path]) if isinstance(paths[path], dict) else {}
        for method in METHODS:
            op = item.get(method)
            if not isinstance(op, dict):
                continue
            where = '%s %s' % (method.upper(), path)
            effective_path = path
            if '{' in path:
                meta = _path_param_meta(doc, path, item, op)
                all_bound = bool(path_params and meta and all(k in path_params for k in meta))
                if not (all_bound or use_param_paths):
                    skipped.append('%s: path parameters are not filled automatically' % where)
                    continue
                effective_path, bound_meta = _bind_path(path, meta, path_params)
                mapped_path_params.update(bound_meta)
            if DANGEROUS.search(effective_path):
                policy[_command_name_from_path(effective_path)] = '%s is never used by OpenBridge (found in the API description).' % where
                continue
            body = _ref(doc, op.get('requestBody') or {})
            props = _props(doc, _json_schema(doc, body.get('content') or {}) or {}) if isinstance(body, dict) and body else None
            if not props:
                if body:
                    skipped.append('%s: body is not a JSON object with properties' % where)
                    continue
                if method != 'post':
                    skipped.append('%s: no body' % where)
                    continue
                name = _command_name_from_path(effective_path)
                if name in commands or name in writable:
                    skipped.append('%s: name %s already used' % (where, name))
                    continue
                commands[name] = {'values': None, 'method': 'POST', 'path': effective_path, 'body': None}
                continue
            for name, raw, parts, prop in props:
                if DANGEROUS.search(name):
                    policy[name] = '%s is never changed by OpenBridge (found in the API description).' % raw
                    continue
                if prop.get('type') not in SCALARS:
                    skipped.append('%s field %s: not a plain value' % (where, raw))
                    continue
                values = _values(prop)
                if values is None:
                    skipped.append('%s field %s: no enum or minimum/maximum, so no allowlist' % (where, raw))
                    continue
                if name in writable or name in commands:
                    skipped.append('%s field %s: already mapped' % (where, raw))
                    continue
                entry = {'values': values, 'method': method.upper(), 'path': effective_path, 'body': raw}
                if len(parts) > 1:
                    entry['body_path'] = list(parts)
                if name in fields:
                    writable[name] = entry
                else:
                    commands[name] = entry
    for name in list(fields):
        if DANGEROUS.search(name) and name not in policy:
            policy[name] = '%s is never changed by OpenBridge (found in the API description).' % field_props[name]
    if not writable and not commands:
        skipped.append('no bounded setting or command found: the adapter will only read')
    srt = lambda d: {k: d[k] for k in sorted(d)}
    result = {'title': title, 'base_url': base, 'read': {'method': 'GET', 'path': read_path, 'fields': srt(fields)},
              'writable': srt(writable), 'commands': srt(commands), 'policy': srt(policy), 'skipped': skipped}
    if mapped_path_params:
        result['path_params'] = srt(mapped_path_params)
    auth = _extract_auth(doc)
    if auth:
        result['auth'] = auth
    return result


# ---------- Python literals (the browser has the same function, so both write the same files) ----------

def pylit(v):
    if isinstance(v, bool):
        return 'True' if v else 'False'
    if v is None:
        return 'None'
    if isinstance(v, (int, float)):
        v = _num(v)
        return str(v) if isinstance(v, int) else repr(v)
    if isinstance(v, str):
        return "'" + v.replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n').replace('\r', '\\r') + "'"
    if isinstance(v, dict) and set(v) == {'min', 'max'}:
        return 'range(%d, %d)' % (v['min'], v['max'] + 1)
    if isinstance(v, (list, tuple)):
        items = [pylit(x) for x in v]
        return '(' + items[0] + ',)' if len(items) == 1 else '(' + ', '.join(items) + ')'
    if isinstance(v, dict):
        return '{' + ', '.join('%s: %s' % (pylit(k), pylit(x)) for k, x in v.items()) + '}'
    raise SpecError('cannot write %r' % (v,))


def block(name, mapping, indent=4):
    """A module-level dict, one entry per line (readable diffs)."""
    if not mapping:
        return '%s = {}' % name
    pad = ' ' * indent
    return '%s = {\n%s\n}' % (name, '\n'.join('%s%s: %s,' % (pad, pylit(k), pylit(v)) for k, v in mapping.items()))


def template_values(spec):
    fields = spec['read']['fields']
    return {
        'read_block': block('READ', {k: f['unit'] for k, f in fields.items()}),
        'writable_block': block('WRITABLE', {k: w['values'] for k, w in spec['writable'].items()}),
        'commands_block': block('COMMANDS', {k: c['values'] for k, c in spec['commands'].items()}),
        'policy_block': 'POLICY = {}' if not spec['policy'] else 'POLICY = {\n%s\n}' % '\n'.join(
            "    (%s, '*'): %s," % (pylit(k), pylit(r)) for k, r in spec['policy'].items()),
        'base_url': pylit(spec['base_url']),
        'read_path': pylit(spec['read']['path']),
        'read_keys': block('READ_KEYS', {k: f['key'] for k, f in fields.items()}),
        'write_routes': block('WRITE_ROUTES', {k: [w['method'], w['path'], w['body']] for k, w in spec['writable'].items()}),
        'command_routes': block('COMMAND_ROUTES', {k: [c['method'], c['path'], c['body']] for k, c in spec['commands'].items()}),
        'state_block': block('STATE', {k: f['default'] for k, f in fields.items()}, indent=4),
        'endpoints_md': '\n'.join(
            ['| Read | `GET %s` | %s |' % (spec['read']['path'], ', '.join('`%s`' % k for k in fields) or '-')] +
            ['| Setting `%s` | `%s %s` | read back, exact Undo |' % (k, w['method'], w['path']) for k, w in spec['writable'].items()] +
            ['| Command `%s` | `%s %s` | momentary, consent per command |' % (k, c['method'], c['path']) for k, c in spec['commands'].items()] +
            ['| Refused `%s` | | %s |' % (k, r) for k, r in spec['policy'].items()]),
        'skipped_md': '\n'.join('- %s' % s for s in spec['skipped']) or '- nothing',
    }
