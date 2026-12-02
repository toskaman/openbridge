"""LAN install page: open one address on the new device, OpenBridge recognises it and offers the matching client.

The owner starts it from the local UI (or `openbridge install-page`). It binds to this PC's private LAN address,
never 0.0.0.0, on port 8790 when free (an easy address to type: http://192.168.1.10:8790), and closes by itself
(30 minutes by default, 2 hours at most).

What the visitor's browser tells it:
  * the User-Agent on the first request (works in every browser, even Internet Explorer on Windows XP);
  * a few optional hints sent back by the page's script: GPU renderer (tells an ARM laptop such as a Snapdragon
    PC or an Apple Silicon Mac from an x86 one, which the User-Agent hides), touch points (an iPad presents itself
    as a Mac), navigator.platform, and User-Agent Client Hints where the browser offers them.
From that it picks the build in the hardware matrix (src/fabric/agent_matrix.py): Windows 64-bit, Windows ARM64,
Windows legacy 32-bit (XP / 7), Linux x64 / ARM64, or the Android Companion. When there is no OpenBridge client for
the platform (iPhone, iPad, Mac, ChromeOS) the page says so plainly. Every build stays one tap away in "Other
builds", for the owner who knows better than the browser.

Connecting a computer takes no typing (zero-config enrollment):
  1. the visitor downloads the agent and clicks "Connect this computer";
  2. OpenBridge shows the request on the owner's PC with a 4-digit code that the visitor's page shows too; the owner
     approves it (or refuses it). Nothing happens without that approval;
  3. the page then offers `agent.provision` (this PC's address, port and agent key), once, to that address only,
     within 10 minutes. The agent reads it from the same folder (Downloads), asks Windows for administrator rights
     (the visitor clicks Yes) and connects by itself.
The key travels once, on the local network, after the owner's approval; the agent protocol itself is authenticated
but not encrypted (see src/adapters/windows_bridge.py), so use it on a network you trust. Typing the key by hand
stays available under "Other way".

What it never does:
  * hand out the agent key without the owner's approval on the OpenBridge PC (and never more than once per
    approval). The Companion pairs with a code shown on its own screen.
  * install anything by itself. The visitor downloads a file and runs it, or Android asks before installing.
  * answer outside the LAN: clients must be in private address ranges, the Host header must be this PC's address
    (no DNS rebinding), requests and downloads are rate-limited per address, request bodies are capped at 4 KiB.

Each visit is recorded in memory only (address, detected platform, recommended build, downloads) so OpenBridge can
show "a Windows laptop at 192.168.1.42 opened the install page and downloaded agent_x64.exe" next to the device it
matches in the connect-a-device list, and list a visitor that discovery has not seen yet.
"""
import base64
import hashlib
import html
import ipaddress
import json
import re
import secrets
import threading
import time
from collections import OrderedDict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from src.fabric import agent_matrix

DEFAULT_PORT = 8790
AGENT_PORT = 9876
DEFAULT_MINUTES = 30
MAX_MINUTES = 120
MAX_BODY = 4096
MAX_VISITS = 64
REQ_PER_MIN = 120
DOWNLOADS_PER_ADDR = 20
ENROLL_SECONDS = 600
MAX_PENDING_PER_ADDR = 3

OS_LABEL = {'windows': 'Windows', 'linux': 'Linux', 'android': 'Android', 'macos': 'macOS', 'ios': 'iOS / iPadOS',
            'chromeos': 'ChromeOS'}
ARCH_LABEL = {'x64': '64-bit (x64)', 'x86': '32-bit (x86)', 'arm64': 'ARM64'}
WIN_NT = {'5.1': 'XP', '5.2': 'XP x64', '6.0': 'Vista', '6.1': '7', '6.2': '8', '6.3': '8.1', '10.0': '10 / 11'}
ARM_GPU = ('adreno', 'qualcomm', 'snapdragon', 'mali', 'apple m', 'apple gpu', 'videocore', 'powervr', 'immortalis')
NO_CLIENT = {
    'ios': 'There is no OpenBridge app for iPhone or iPad yet. OpenBridge can still see this device on your network.',
    'macos': 'There is no OpenBridge agent for macOS yet.',
    'chromeos': 'There is no OpenBridge client for ChromeOS yet.',
}


def _clean(value, n=200):
    if not isinstance(value, str):
        return None
    value = re.sub(r'[\x00-\x1f\x7f]', '', value).strip()
    return value[:n] or None


# ------------------------------------------------------------------------------------------------ detection
def detect(user_agent, hints=None):
    """What the browser says about its device. Pure function: no network, no state.

    Returns {'os', 'os_version', 'arch', 'device', 'model', 'browser', 'evidence': [...], 'arch_confidence'}
    with None where the browser does not say. 'arch_confidence' is 'reported' (the browser says it), 'inferred'
    (from the GPU or the platform string) or 'assumed' (the common case for that OS, the page says so)."""
    ua = _clean(user_agent, 512) or ''
    h = hints if isinstance(hints, dict) else {}
    gpu = (_clean(h.get('gpu')) or '').lower()
    plat = (_clean(h.get('platform'), 40) or '').lower()
    ch_arch = (_clean(h.get('arch'), 16) or '').lower()
    ch_bitness = _clean(h.get('bitness'), 4)
    ch_pver = _clean(h.get('platform_version'), 24)
    touch = h.get('touch') if isinstance(h.get('touch'), int) else 0
    out = {'os': None, 'os_version': None, 'arch': None, 'device': 'computer', 'model': None,
           'browser': _browser(ua), 'evidence': [], 'arch_confidence': None}
    arm_gpu = any(k in gpu for k in ARM_GPU)

    def arch(value, how, why):
        out['arch'], out['arch_confidence'] = value, how
        if why:
            out['evidence'].append(why)

    m = re.search(r'Windows NT (\d+\.\d+)', ua)
    if 'Windows Phone' in ua:
        out.update(os=None, device='phone')
        out['evidence'].append('Windows Phone (no client)')
    elif m:
        nt = m.group(1)
        out['os'] = 'windows'
        ver = WIN_NT.get(nt)
        if nt == '10.0' and ch_pver and _clean(h.get('uad_platform'), 16) == 'Windows':
            try:
                ver = '11' if int(ch_pver.split('.')[0]) >= 13 else '10'
            except ValueError:
                pass
        out['os_version'] = ver
        out['evidence'].append(f'browser reports Windows NT {nt}')
        legacy = nt in ('5.1', '5.2', '6.0', '6.1')
        if ch_arch == 'arm' or 'ARM64' in ua:
            arch('arm64', 'reported', 'ARM64 reported by the browser')
        elif arm_gpu and not legacy:
            arch('arm64', 'inferred', 'ARM graphics chip: %s' % gpu[:48])
        elif legacy:
            # XP, Vista and 7 run the 32-bit legacy agent, on 32-bit and 64-bit installs alike
            arch('x86', 'reported', 'Windows XP / Vista / 7: legacy 32-bit agent')
            out['display_arch'] = '64-bit' if ('Win64' in ua or 'WOW64' in ua) else '32-bit'
        elif 'Win64' in ua or 'WOW64' in ua or ch_bitness == '64':
            arch('x64', 'reported', '64-bit Windows')
        else:
            arch('x86', 'reported', '32-bit Windows')
    elif 'iPhone' in ua or 'iPod' in ua:
        out.update(os='ios', device='phone', arch='arm64', arch_confidence='reported')
        out['evidence'].append('browser reports an iPhone')
    elif 'iPad' in ua or ('Macintosh' in ua and touch > 1):
        out.update(os='ios', device='tablet', arch='arm64', arch_confidence='inferred')
        out['evidence'].append('iPad (touch screen behind a desktop browser)' if 'iPad' not in ua else 'browser reports an iPad')
    elif 'Android' in ua:
        out['os'] = 'android'
        mv = re.search(r'Android (\d+(?:\.\d+)?)', ua)
        out['os_version'] = mv.group(1) if mv else None
        mm = re.search(r'Android [\d.]+; (?:[a-z]{2}[-_][A-Za-z]{2}; )?([^;)]+?)(?: Build/[^;)]*)?\)', ua)
        model = _clean(mm.group(1), 60) if mm else None
        out['model'] = None if not model or model in ('K', 'wv') else model
        low = ua.lower()
        if any(k in low for k in (' tv', 'aft', 'bravia', 'smart-tv', 'googletv', 'android tv')):
            out['device'] = 'tv'
        elif 'mobile' in low:
            out['device'] = 'phone'
        else:
            out['device'] = 'tablet'
        out['evidence'].append('browser reports Android' + (f' {out["os_version"]}' if out['os_version'] else ''))
    elif 'CrOS' in ua:
        out['os'] = 'chromeos'
        out['evidence'].append('browser reports ChromeOS')
    elif 'Macintosh' in ua or 'Mac OS X' in ua:
        out['os'] = 'macos'
        out['evidence'].append('browser reports macOS')
        if 'apple m' in gpu or ch_arch == 'arm':
            arch('arm64', 'inferred', 'Apple Silicon graphics')
    elif 'Linux' in ua or 'X11' in ua or 'linux' in plat:
        out['os'] = 'linux'
        out['evidence'].append('browser reports Linux')
        blob = (ua + ' ' + plat).lower()
        if 'aarch64' in blob or 'arm64' in blob or ch_arch == 'arm':
            arch('arm64', 'reported', 'ARM64 reported')
        elif 'armv7' in blob or 'armv6' in blob:
            arch(None, 'reported', '32-bit ARM (no build yet)')
            out['arch_note'] = '32-bit ARM'
        elif 'x86_64' in blob or 'amd64' in blob or 'x64' in blob:
            arch('x64', 'reported', '64-bit x86')
        elif 'i686' in blob or 'i386' in blob:
            arch('x86', 'reported', '32-bit x86 (no build yet)')
        elif arm_gpu:
            arch('arm64', 'inferred', 'ARM graphics chip')
    if out['os'] in ('windows', 'linux') and out['arch'] is None and out.get('arch_note') is None:
        arch('x64', 'assumed', None)
    return out


def _browser(ua):
    for name, pat in (('Edge', r'Edg(?:e|A|iOS)?/'), ('Opera', r'OPR/'), ('Samsung Internet', r'SamsungBrowser/'),
                      ('Firefox', r'Firefox/|FxiOS/'), ('Chrome', r'Chrome/|CriOS/'), ('Safari', r'Version/.*Safari/'),
                      ('Internet Explorer', r'MSIE |Trident/')):
        if re.search(pat, ua):
            return name
    return None


def describe(d):
    """One line for people: 'Windows 10 / 11 · 64-bit (x64) · Edge'."""
    if not d.get('os'):
        return 'Unknown device'
    parts = [OS_LABEL[d['os']] + (f' {d["os_version"]}' if d.get('os_version') and d['os'] != 'android' else '')]
    if d['os'] == 'android':
        parts[0] = 'Android' + (f' {d["os_version"]}' if d.get('os_version') else '')
        if d.get('model'):
            parts.append(d['model'])
        parts.append({'phone': 'phone', 'tablet': 'tablet', 'tv': 'TV'}.get(d['device'], 'device'))
    elif d['os'] == 'ios':
        parts[0] = {'phone': 'iPhone', 'tablet': 'iPad'}.get(d['device'], 'Apple device')
    elif d.get('display_arch'):
        parts.append(d['display_arch'])
    elif d.get('arch'):
        parts.append(ARCH_LABEL.get(d['arch'], d['arch']) + (' (assumed)' if d.get('arch_confidence') == 'assumed' else ''))
    if d.get('browser'):
        parts.append(d['browser'])
    return ' · '.join(parts)


# ------------------------------------------------------------------------------------------------ recommendation
def recommend(d, apk_path, agent_dir):
    """The build to offer for a detection: {'entry': matrix entry or None, 'message': str or None}."""
    os_name, arch = d.get('os'), d.get('arch')
    if os_name in NO_CLIENT:
        return {'entry': None, 'message': NO_CLIENT[os_name]}
    if os_name == 'android':
        return {'entry': agent_matrix.resolve('android', None, apk_path, agent_dir), 'message': None}
    if os_name in ('windows', 'linux'):
        e = agent_matrix.resolve(os_name, arch, apk_path, agent_dir) if arch else None
        if e is None:
            what = d.get('arch_note') or ARCH_LABEL.get(arch, 'this processor')
            return {'entry': None, 'message': f'There is no OpenBridge agent for {OS_LABEL[os_name]} on {what} yet. '
                                              'If the browser got it wrong, pick a build below.'}
        return {'entry': e, 'message': None}
    return {'entry': None, 'message': 'OpenBridge could not recognise this device from its browser. Pick a build below.'}


def public(entry):
    return None if entry is None else {k: v for k, v in entry.items() if k != 'path'}


# ------------------------------------------------------------------------------------------------ page
T = {
    'en': {
        'title': 'Install OpenBridge on this device', 'detected': 'This device',
        'rec': 'Recommended for this device', 'other': 'Other builds', 'download': 'Download',
        'verified': 'Verified on real hardware', 'experimental': 'Experimental: not yet verified on hardware',
        'missing': 'Not available on the OpenBridge PC yet', 'size': 'Size', 'steps': 'Then',
        'copy': 'Copy', 'copied': 'Copied', 'verify': 'Check the file (optional)', 'closes': 'This page closes at',
        'served': 'Served by OpenBridge on', 'never': 'Nothing is installed without you. The agent key is only sent after your approval on the OpenBridge PC, once, to this device.',
        'nojs': 'Detected from what the browser reports.', 'refined': 'Detected from what the browser reports (name, processor hints, graphics chip).',
        'assumed': 'The browser does not say which processor this is: 64-bit is the usual case. ARM laptop (Snapdragon)? Use the ARM64 build below.',
        'agent_off': 'The OpenBridge PC is not accepting agents yet. On that PC, start OpenBridge with --windows-bridge.',
        'key': 'agent key', 'expired': 'This install page has closed. Open a new one from OpenBridge on your PC.',
        'android_steps': ['Tap Download, then open the file and allow the install when Android asks',
                          'Open the OpenBridge Companion app',
                          'In OpenBridge on the PC, open Connect a device and pair: type the code shown on this screen'],
        'win_steps': ['Open a terminal as administrator in the download folder (right-click Start, Terminal (Admin))',
                      'Run the command below, with your agent key in place of <agent key>',
                      'Approve the new computer in OpenBridge on your PC'],
        'lin_steps': ['Run these commands in a terminal on this computer, with your agent key in place of <agent key>',
                      'Approve the new computer in OpenBridge on your PC'],
        'smartscreen': 'If Windows warns that the file is not signed yet, click More info, then Run anyway: it is the file served by your OpenBridge PC (its SHA-256 is above).',
        'connect': 'Connect this computer', 'step_connect': 'Connect it to OpenBridge',
        'step_open_win': 'Open {fn} from your Downloads folder and click Yes. It connects by itself.',
        'step_open_lin': 'Run the command that appears in step 2. It connects by itself.',
        'waiting': 'Approve it on your OpenBridge PC. Check that the PC shows the same code:',
        'approved': 'Approved by the OpenBridge PC.', 'get_file': 'Download the connection file',
        'same_folder': 'Keep it in the same folder as the agent (Downloads). It can be downloaded once.',
        'refused': 'The request was refused on the OpenBridge PC.', 'expired_req': 'The request expired. Click again.',
        'manual': 'Other way: type the agent key yourself', 'lin_cmd': 'Run this in a terminal on this computer:',
        'failed': 'OpenBridge did not answer. Check that this device is on the same network, then try again.',
    },
    'fr': {
        'title': 'Installer OpenBridge sur cet appareil', 'detected': 'Cet appareil',
        'rec': 'Recommandé pour cet appareil', 'other': 'Autres versions', 'download': 'Télécharger',
        'verified': 'Vérifié sur du vrai matériel', 'experimental': 'Expérimental : pas encore vérifié sur du matériel',
        'missing': 'Pas encore disponible sur le PC OpenBridge', 'size': 'Taille', 'steps': 'Ensuite',
        'copy': 'Copier', 'copied': 'Copié', 'verify': 'Vérifier le fichier (facultatif)', 'closes': 'Cette page se ferme à',
        'served': 'Servi par OpenBridge sur', 'never': 'Rien ne s’installe sans vous. La clé de l’agent n’est envoyée qu’après votre accord sur le PC OpenBridge, une seule fois, à cet appareil.',
        'nojs': 'Détecté d’après ce que le navigateur indique.', 'refined': 'Détecté d’après ce que le navigateur indique (nom, processeur, puce graphique).',
        'assumed': 'Le navigateur ne dit pas quel processeur équipe cet appareil : le 64 bits est le cas le plus courant. PC portable ARM (Snapdragon) ? Prenez la version ARM64 ci-dessous.',
        'agent_off': 'Le PC OpenBridge n’accepte pas encore d’agent. Sur ce PC, démarrez OpenBridge avec --windows-bridge.',
        'key': 'clé de l’agent', 'expired': 'Cette page d’installation est fermée. Ouvrez-en une nouvelle depuis OpenBridge sur votre PC.',
        'android_steps': ['Touchez Télécharger, ouvrez le fichier et autorisez l’installation quand Android le demande',
                          'Ouvrez l’app OpenBridge Companion',
                          'Dans OpenBridge sur le PC, ouvrez Connecter un appareil et appairez : tapez le code affiché sur cet écran'],
        'win_steps': ['Ouvrez un terminal administrateur dans le dossier du téléchargement (clic droit sur Démarrer, Terminal (admin))',
                      'Lancez la commande ci-dessous, avec votre clé d’agent à la place de <clé de l’agent>',
                      'Acceptez le nouvel ordinateur dans OpenBridge sur votre PC'],
        'lin_steps': ['Lancez ces commandes dans un terminal de cet ordinateur, avec votre clé d’agent à la place de <clé de l’agent>',
                      'Acceptez le nouvel ordinateur dans OpenBridge sur votre PC'],
        'smartscreen': 'Si Windows prévient que le fichier n’est pas encore signé, cliquez sur Informations complémentaires puis Exécuter quand même : c’est le fichier servi par votre PC OpenBridge (son SHA-256 est indiqué plus haut).',
        'connect': 'Connecter cet ordinateur', 'step_connect': 'Le connecter à OpenBridge',
        'step_open_win': 'Ouvrez {fn} dans votre dossier Téléchargements et cliquez sur Oui. Il se connecte tout seul.',
        'step_open_lin': 'Lancez la commande qui apparaît à l’étape 2. Il se connecte tout seul.',
        'waiting': 'Acceptez-le sur votre PC OpenBridge. Vérifiez que le PC affiche le même code :',
        'approved': 'Accepté par le PC OpenBridge.', 'get_file': 'Télécharger le fichier de connexion',
        'same_folder': 'Gardez-le dans le même dossier que l’agent (Téléchargements). Il ne se télécharge qu’une fois.',
        'refused': 'La demande a été refusée sur le PC OpenBridge.', 'expired_req': 'La demande a expiré. Cliquez à nouveau.',
        'manual': 'Autre méthode : taper la clé de l’agent vous-même', 'lin_cmd': 'Lancez ceci dans un terminal de cet ordinateur :',
        'failed': 'OpenBridge n’a pas répondu. Vérifiez que cet appareil est sur le même réseau, puis réessayez.',
    },
}


def lang_of(accept_language):
    """'fr' when French comes before English in Accept-Language, else 'en'."""
    for tag in (accept_language or '').lower().replace(' ', '').split(','):
        tag = tag.split(';', 1)[0]
        if tag.startswith('fr'):
            return 'fr'
        if tag.startswith('en'):
            return 'en'
    return 'en'


def _e(s):
    return html.escape(str(s), quote=True)


def _size(n):
    return f'{n / 1048576:.1f} MB' if n >= 1048576 else f'{max(1, n // 1024)} KB'


def commands(entry, host, lang):
    """(run command, verify command) for the visitor's platform, with this PC's address filled in."""
    key = '<' + T[lang]['key'] + '>'
    fn = entry['filename']
    if entry['os'] == 'windows':
        run = f'.\\{fn} --host {host} --port {AGENT_PORT} --token {key}'
        return run, f'Get-FileHash .\\{fn} -Algorithm SHA256'
    if entry['os'] == 'linux':
        base = f'http://{host}:{{port}}/download/{entry["id"]}'
        run = (f'curl -fLo {fn} {base} && sha256sum {fn} && chmod +x {fn} && '
               f'./{fn} --host {host} --port {AGENT_PORT} --token {key}')
        return run, f'sha256sum {fn}'
    return None, None


def render_rec(rec, d, ctx):
    """HTML fragment: what was detected and what to install. Every value is escaped."""
    L = T[ctx['lang']]
    e, out = rec['entry'], []
    out.append(f'<p class="kicker">{_e(L["detected"])}</p><h2>{_e(describe(d))}</h2>')
    out.append(f'<p class="sub">{_e(L["refined"] if ctx.get("hinted") else L["nojs"])}</p>')
    if d.get('arch_confidence') == 'assumed':
        out.append(f'<p class="note">{_e(L["assumed"])}</p>')
    if e is None:
        out.append(f'<div class="card"><p>{_e(rec["message"])}</p></div>')
        return ''.join(out)
    status = 'verified' if e['status'] == 'READY' else 'experimental' if e.get('sha256') else 'missing'
    out.append(f'<div class="card rec"><p class="kicker">{_e(L["rec"])}</p><h3>{_e(e["label"])}</h3>'
               f'<span class="pill {status}">{_e(L[status])}</span>')
    if e.get('sha256'):
        agent = e['os'] in ('windows', 'linux')
        out.append(('<div class="step"><span class="n">1</span><div>' if agent else '') +
                   f'<a class="btn" href="/download/{_e(e["id"])}" download="{_e(e["filename"])}" data-os="{_e(e["os"])}">'
                   f'{_e(L["download"])} {_e(e["filename"])}</a>'
                   f'<p class="meta">{_e(L["size"])} {_e(_size(ctx["sizes"].get(e["id"], 0)))}</p>'
                   f'<details class="meta"><summary>SHA-256</summary><code class="hash">{_e(e["sha256"])}</code></details>'
                   + ('</div></div>' if agent else ''))
        host = ctx['host']
        if e['os'] == 'android':
            steps = L['android_steps']
            out.append('<p class="kicker">' + _e(L['steps']) + '</p><ol>' + ''.join(f'<li>{_e(s)}</li>' for s in steps) + '</ol>')
        else:
            run, verify = commands(e, host, ctx['lang'])
            run = run.replace('{port}', str(ctx['port']))
            win = e['os'] == 'windows'
            out.append(f'<div class="step"><span class="n">2</span><div><strong>{_e(L["step_connect"])}</strong>')
            if ctx.get('can_enroll'):
                out.append(f'<button type="button" class="btn2" id="enroll">{_e(L["connect"])}</button>'
                           f'<div id="enroll-state" aria-live="polite"></div>')
            else:
                out.append(f'<p class="warn">{_e(L["agent_off"])}</p>')
            out.append('</div></div>')
            step3 = L['step_open_win'].format(fn=e['filename']) if win else L['step_open_lin']
            out.append(f'<div class="step"><span class="n">3</span><div><p>{_e(step3)}</p></div></div>')
            if win:
                out.append(f'<p class="note">{_e(L["smartscreen"])}</p>')
            steps = L['win_steps'] if win else L['lin_steps']
            out.append(f'<details><summary>{_e(L["manual"])}</summary><ol>' + ''.join(f'<li>{_e(x)}</li>' for x in steps) + '</ol>'
                       f'<div class="cmd"><code>{_e(run)}</code><button type="button" class="copy" data-copy="{_e(run)}">{_e(L["copy"])}</button></div>'
                       f'<p class="sub">{_e(L["verify"])}</p><div class="cmd"><code>{_e(verify)}</code>'
                       f'<button type="button" class="copy" data-copy="{_e(verify)}">{_e(L["copy"])}</button></div></details>')
    else:
        out.append(f'<p class="sub">{_e(e.get("reason") or "")}</p>')
    out.append('</div>')
    return ''.join(out)


def render_others(matrix, ctx, skip_id):
    L = T[ctx['lang']]
    rows = []
    for e in matrix:
        if e['id'] == skip_id or e['os'] == 'esp32':
            continue
        status = 'verified' if e['status'] == 'READY' else 'experimental' if e.get('sha256') else 'missing'
        link = (f'<a href="/download/{_e(e["id"])}" download="{_e(e["filename"])}">{_e(e["filename"])}</a>'
                if e.get('sha256') else f'<span class="dim">{_e(e["filename"])}</span>')
        rows.append(f'<li><strong>{_e(e["label"])}</strong> {link} <span class="pill {status}">{_e(L[status])}</span></li>')
    return f'<details class="others"><summary>{_e(L["other"])}</summary><ul>{"".join(rows)}</ul></details>'


CSS = """
:root{color-scheme:dark;--bg:#070b1a;--card:#0d1330;--line:#24305a;--ink:#f0f3f6;--mist:#9fb3d9;--teal:#2dd4bf;
--amber:#fbbf24;--em:#34d399;--red:#f87171}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(1200px 600px at 70% -10%,#16205a 0,var(--bg) 60%);
color:var(--ink);font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:760px;margin:0 auto;padding:28px 20px 60px}
header{display:flex;align-items:center;gap:12px;margin-bottom:18px}header b{font-size:20px;letter-spacing:.2px}
h1{font-size:30px;line-height:1.15;margin:6px 0 18px}h2{font-size:24px;margin:2px 0 4px}h3{font-size:20px;margin:4px 0 10px}
.kicker{font-size:12px;font-weight:700;letter-spacing:3px;text-transform:uppercase;color:var(--teal);margin:18px 0 4px}
.sub,.meta{color:var(--mist);margin:4px 0}.dim{color:#5b6888}
.card{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:20px 22px;margin:16px 0}
.rec{border-color:#2dd4bf55;box-shadow:0 0 0 1px #2dd4bf22,0 20px 60px #0008}
.pill{display:inline-block;font-size:12px;font-weight:700;border-radius:99px;padding:3px 10px;border:1px solid}
.verified{color:var(--em);border-color:var(--em)}.experimental{color:var(--amber);border-color:var(--amber)}
.missing{color:var(--mist);border-color:var(--line)}
.btn{display:block;text-align:center;margin:16px 0 8px;padding:15px 18px;border-radius:14px;background:var(--teal);
color:#04201c;font-weight:800;font-size:18px;text-decoration:none}.btn:focus,.btn:hover{background:#5eead4}
.hash{word-break:break-all;font-size:12px}
.cmd{display:flex;gap:10px;align-items:flex-start;background:#04060f;border:1px solid var(--line);border-radius:12px;
padding:12px;margin:10px 0}.cmd code{flex:1;word-break:break-all;font:13px/1.45 ui-monospace,Consolas,monospace;color:#c7fff6}
.copy{flex:none;background:#111a3d;color:var(--ink);border:1px solid var(--line);border-radius:9px;padding:6px 12px;
font-weight:700;cursor:pointer}
ol{padding-left:22px}li{margin:4px 0}.note{color:var(--mist);font-size:14px}.warn{color:var(--amber);font-weight:600}
details summary{cursor:pointer;color:var(--mist);margin:8px 0}.others ul{list-style:none;padding:0}
.others li{padding:10px 0;border-top:1px solid var(--line)}.others a{color:var(--teal);margin:0 8px}
footer{color:#5b6888;font-size:13px;margin-top:28px}a{color:var(--teal)}
.step{display:flex;gap:14px;align-items:flex-start;margin:16px 0}.step>div{flex:1;min-width:0}
.step .n{flex:none;width:30px;height:30px;border-radius:50%;background:#111a3d;border:1px solid var(--teal);color:var(--teal);
font-weight:800;display:flex;align-items:center;justify-content:center;margin-top:2px}.step .btn{margin-top:0}
.btn2{display:block;width:100%;margin:8px 0;padding:13px 18px;border-radius:14px;background:#111a3d;color:var(--ink);
border:1.5px solid var(--teal);font-weight:800;font-size:17px;cursor:pointer}.btn2[disabled]{opacity:.6;cursor:default}
.code{font:800 34px/1 ui-monospace,Consolas,monospace;letter-spacing:8px;color:var(--teal);margin:8px 0}
.ok{color:var(--em);font-weight:700}
"""

JS = """
(function(){
  function hints(){var h={touch:navigator.maxTouchPoints||0,platform:navigator.platform||''};
    try{var c=document.createElement('canvas');var g=c.getContext('webgl')||c.getContext('experimental-webgl');
      if(g){var x=g.getExtension('WEBGL_debug_renderer_info');h.gpu=x?g.getParameter(x.UNMASKED_RENDERER_WEBGL):g.getParameter(g.RENDERER);}}catch(e){}
    return h;}
  function bind(){var b=document.querySelectorAll('button.copy');for(var i=0;i<b.length;i++){b[i].onclick=function(){
    var t=this.getAttribute('data-copy'),btn=this,done=function(){btn.textContent=btn.getAttribute('data-ok');};
    if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(done);return;}
    var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();
    try{document.execCommand('copy');done();}catch(e){}document.body.removeChild(a);};}}
  function send(h){var r=new XMLHttpRequest();r.open('POST','/detect');r.setRequestHeader('Content-Type','application/json');
    r.onload=function(){if(r.status!==200)return;try{var j=JSON.parse(r.responseText);
      var st=document.getElementById('enroll-state');if(st&&st.innerHTML)return;
      document.getElementById('rec').innerHTML=j.html;document.getElementById('others').innerHTML=j.others;bind();enroll();}catch(e){}};
    r.send(JSON.stringify(h));}
  var S=window.OB_TEXT||{};
  function esc(t){var d=document.createElement('div');d.appendChild(document.createTextNode(String(t)));return d.innerHTML;}
  function enroll(){var b=document.getElementById('enroll'),box=document.getElementById('enroll-state');if(!b||!box)return;
    b.onclick=function(){b.disabled=true;var r=new XMLHttpRequest();r.open('POST','/enroll');r.setRequestHeader('Content-Type','application/json');
      r.onload=function(){if(r.status!==200){b.disabled=false;box.innerHTML='<p class="warn">'+esc(S.failed)+'</p>';try{var j=JSON.parse(r.responseText);if(j.message)box.innerHTML='<p class="warn">'+esc(j.message)+'</p>';}catch(e){}return;}
        var j=JSON.parse(r.responseText);box.innerHTML='<p class="sub">'+esc(S.waiting)+'</p><p class="code">'+esc(j.code)+'</p>';poll(j.id);};
      r.onerror=function(){b.disabled=false;box.innerHTML='<p class="warn">'+esc(S.failed)+'</p>';};r.send('{}');};
    function poll(id){var r=new XMLHttpRequest();r.open('GET','/enroll/'+encodeURIComponent(id));r.onload=function(){
      if(r.status!==200){b.disabled=false;box.innerHTML='<p class="warn">'+esc(S.expired_req)+'</p>';return;}
      var j=JSON.parse(r.responseText);
      if(j.status==='pending'){setTimeout(function(){poll(id);},2000);return;}
      if(j.status==='approved'){b.style.display='none';
        if(j.os==='linux'){box.innerHTML='<p class="ok">'+esc(S.approved)+'</p><p class="sub">'+esc(S.lin_cmd)+'</p><div class="cmd"><code>'+esc(j.command)+'</code><button type="button" class="copy" data-copy="'+esc(j.command)+'">'+esc(S.copy)+'</button></div>';bind();}
        else{box.innerHTML='<p class="ok">'+esc(S.approved)+'</p><a class="btn" href="'+esc(j.provision_url)+'" download="agent.provision">'+esc(S.get_file)+'</a><p class="sub">'+esc(S.same_folder)+'</p>';}
        return;}
      b.disabled=false;box.innerHTML='<p class="warn">'+esc(j.status==='refused'?S.refused:S.expired_req)+'</p>';};
      r.onerror=function(){setTimeout(function(){poll(id);},4000);};r.send();}
  }
  bind();enroll();var h=hints();
  if(navigator.userAgentData&&navigator.userAgentData.getHighEntropyValues){
    navigator.userAgentData.getHighEntropyValues(['architecture','bitness','platformVersion','model']).then(function(v){
      h.arch=v.architecture;h.bitness=v.bitness;h.platform_version=v.platformVersion;h.uad_platform=navigator.userAgentData.platform;send(h);},function(){send(h);});
  } else send(h);
})();
"""

MARK = ('<svg width="34" height="34" viewBox="0 0 64 64" aria-hidden="true"><path d="M8 50 L32 14 L56 50" fill="none" '
        'stroke="#2dd4bf" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/><circle cx="32" cy="14" r="6" '
        'fill="#2dd4bf"/><path d="M4 52h56" stroke="#2dd4bf" stroke-width="6" stroke-linecap="round"/></svg>')


def render_page(rec_html, others_html, ctx, nonce):
    L = T[ctx['lang']]
    closes = time.strftime('%H:%M', time.localtime(ctx['closes_at']))
    js = JS.replace("btn.getAttribute('data-ok')", json.dumps(L['copied']))
    text = {k: L[k] for k in ('waiting', 'approved', 'get_file', 'same_folder', 'refused', 'expired_req', 'lin_cmd', 'copy', 'failed')}
    js = 'window.OB_TEXT=' + json.dumps(text).replace('<', '\\u003c') + ';' + js
    return (f'<!DOCTYPE html><html lang="{ctx["lang"]}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">'
            f'<title>OpenBridge · {_e(L["title"])}</title><style nonce="{nonce}">{CSS}</style></head><body><main>'
            f'<header>{MARK}<b>OpenBridge</b></header><h1>{_e(L["title"])}</h1>'
            f'<section id="rec">{rec_html}</section><section id="others">{others_html}</section>'
            f'<footer><p>{_e(L["never"])}</p><p>{_e(L["served"])} {_e(ctx["host"])} · {_e(L["closes"])} {_e(closes)}</p></footer>'
            f'</main><script nonce="{nonce}">{js}</script></body></html>')


def expired_page(lang):
    L = T[lang]
    return (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>OpenBridge</title></head><body style="font-family:'
            f'system-ui,sans-serif;background:#070b1a;color:#f0f3f6;padding:40px"><h1>OpenBridge</h1><p>{_e(L["expired"])}</p>'
            f'</body></html>')


# ------------------------------------------------------------------------------------------------ server
class InstallPortal:
    def __init__(self, lan_ip, apk_path, agent_dir, minutes=DEFAULT_MINUTES, port=DEFAULT_PORT, clock=time.monotonic,
                 wall=time.time, agent_listening=True, on_event=None, psk_provider=None):
        ip = ipaddress.ip_address(lan_ip)
        if ip.version != 4 or not ip.is_private or ip.is_loopback:
            raise ValueError('LAN address must be a private IPv4 address')
        self.lan_ip, self.apk_path, self.agent_dir = str(ip), Path(apk_path) if apk_path else Path('-'), Path(agent_dir)
        self.minutes = max(1, min(int(minutes), MAX_MINUTES))
        self.preferred_port, self.clock, self.wall = port, clock, wall
        self.agent_listening, self.on_event = agent_listening, on_event
        self.psk_provider = psk_provider          # callable -> agent key (str) or None; never stored here
        self.enrollments = OrderedDict()          # id -> request (the one-time token stays private)
        self.visits = OrderedDict()          # ip -> visit
        self._lock = threading.Lock()
        self._hits = {}                       # ip -> deque of request times
        self._srv = self._timer = None
        self.expires_at = 0
        self._matrix = None

    # -- builds
    def matrix(self, refresh=False):
        """Resolved hardware matrix (with private paths); cached, refreshed when the page is loaded."""
        if refresh or self._matrix is None:
            self._matrix = agent_matrix.matrix_status(self.apk_path, self.agent_dir)
        return self._matrix

    def _entry(self, entry_id):
        return next((e for e in self.matrix() if e['id'] == entry_id), None)

    def _sizes(self):
        out = {}
        for e in self.matrix():
            if e.get('path'):
                try:
                    out[e['id']] = Path(e['path']).stat().st_size
                except OSError:
                    pass
        return out

    # -- lifecycle
    def start(self):
        portal = self

        class Handler(BaseHTTPRequestHandler):
            server_version = 'OpenBridge-Install'
            sys_version = ''

            def log_message(self, *a):
                pass

            def do_GET(self):
                portal._handle(self, 'GET')

            def do_HEAD(self):
                portal._handle(self, 'HEAD')

            def do_POST(self):
                portal._handle(self, 'POST')

        try:
            self._srv = ThreadingHTTPServer((self.lan_ip, self.preferred_port), Handler)
        except OSError:
            self._srv = ThreadingHTTPServer((self.lan_ip, 0), Handler)
        self._srv.daemon_threads = True
        self.expires_at = self.clock() + self.minutes * 60
        self.closes_at = self.wall() + self.minutes * 60
        threading.Thread(target=self._srv.serve_forever, daemon=True, name='openbridge-install-page').start()
        self._timer = threading.Timer(self.minutes * 60, self.stop)
        self._timer.daemon = True
        self._timer.start()
        self.matrix(refresh=True)
        return self

    def running(self):
        return self._srv is not None and self.clock() < self.expires_at

    def stop(self):
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self._srv:
            srv, self._srv = self._srv, None
            srv.shutdown()
            srv.server_close()

    @property
    def port(self):
        return self._srv.server_address[1] if self._srv else None

    @property
    def url(self):
        if not self._srv:
            return None
        return f'http://{self.lan_ip}:{self.port}/' if self.port != 80 else f'http://{self.lan_ip}/'

    def state(self, qr=False):
        on = self.running()
        out = {'running': on, 'url': self.url if on else None,
               'expires_in_s': max(0, round(self.expires_at - self.clock())) if on else 0,
               'agent_listening': self.agent_listening,
               'builds': [{'id': e['id'], 'label': e['label'], 'status': e['status'], 'staged': bool(e.get('sha256'))}
                          for e in self.matrix() if e['os'] != 'esp32'],
               'visits': self.visit_list(), 'enrollments': self.enrollment_list(),
               'can_enroll': self._psk() is not None}
        if qr and on:
            from src.runtime import qr as Q
            out['qr_svg'] = Q.svg(self.url, scale=5, label='Address of the OpenBridge install page')
        return out

    # -- zero-config enrollment (owner approval on the OpenBridge PC)
    def _psk(self):
        if not self.psk_provider:
            return None
        try:
            k = self.psk_provider()
        except Exception:
            return None
        return k if isinstance(k, str) and len(k) >= 16 and '\n' not in k and '\r' not in k else None

    def _expire(self):
        now = self.clock()
        for r in self.enrollments.values():
            if r['status'] in ('pending', 'approved') and now > r['deadline']:
                r['status'] = 'expired'

    def enrollment_list(self):
        with self._lock:
            self._expire()
            return [{k: r[k] for k in ('id', 'ip', 'summary', 'build', 'code', 'status', 'created')}
                    for r in reversed(self.enrollments.values()) if r['status'] != 'expired'][:20]

    def decide(self, enroll_id, approve):
        """Owner's decision for a pending request. Returns the new status, or None if there is nothing to decide."""
        with self._lock:
            self._expire()
            r = self.enrollments.get(enroll_id)
            if r is None or r['status'] != 'pending':
                return None
            if approve and self._psk() is None:
                return None
            r['status'] = 'approved' if approve else 'refused'
            r['deadline'] = self.clock() + ENROLL_SECONDS
            ip = r['ip']
        self._emit('approved' if approve else 'refused', ip)
        return r['status']

    def visit_list(self):
        with self._lock:
            return [dict(v, downloads=list(v['downloads'])) for v in reversed(self.visits.values())]

    # -- request handling
    def _allowed(self, req):
        try:
            client = ipaddress.ip_address(req.client_address[0])
        except ValueError:
            return False
        return client.version == 4 and (client.is_private or client.is_link_local)

    def _host_ok(self, req):
        host = (req.headers.get('Host') or '').strip().lower()
        bound = self._srv.server_address if self._srv else (self.lan_ip, self.port)
        ok = {f'{self.lan_ip}:{self.port}', f'{bound[0]}:{bound[1]}'}
        if self.port == 80:
            ok |= {self.lan_ip, str(bound[0])}
        return host in ok

    def _rate_ok(self, ip):
        now = self.clock()
        with self._lock:
            q = self._hits.setdefault(ip, deque())
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= REQ_PER_MIN:
                return False
            q.append(now)
            if len(self._hits) > 1024:
                self._hits = {k: v for k, v in self._hits.items() if v and now - v[-1] < 60}
            return True

    def _send(self, req, code, body, ctype='text/html; charset=utf-8', extra=None, head=False):
        data = body.encode('utf-8') if isinstance(body, str) else body
        req.send_response(code)
        req.send_header('Content-Type', ctype)
        req.send_header('Content-Length', str(len(data)))
        req.send_header('Cache-Control', 'no-store')
        req.send_header('X-Content-Type-Options', 'nosniff')
        req.send_header('Referrer-Policy', 'no-referrer')
        req.send_header('X-Frame-Options', 'DENY')
        for k, v in (extra or {}).items():
            req.send_header(k, v)
        req.end_headers()
        if not head:
            req.wfile.write(data)

    def _ctx(self, req, hinted=False):
        return {'lang': lang_of(req.headers.get('Accept-Language')), 'host': self.lan_ip, 'port': self.port,
                'closes_at': self.closes_at, 'sizes': self._sizes(), 'agent_listening': self.agent_listening,
                'hinted': hinted, 'can_enroll': self.agent_listening and self._psk() is not None}

    def _handle(self, req, method):
        ip = req.client_address[0]
        if not self._allowed(req):
            return self._send(req, 403, 'Forbidden', 'text/plain; charset=utf-8')
        if not self._host_ok(req):
            return self._send(req, 421, 'Misdirected request', 'text/plain; charset=utf-8')
        if not self._rate_ok(ip):
            return self._send(req, 429, 'Too many requests', 'text/plain; charset=utf-8', {'Retry-After': '60'})
        path = req.path.split('?', 1)[0]
        lang = lang_of(req.headers.get('Accept-Language'))
        if not self.running():
            return self._send(req, 410, expired_page(lang))
        if method in ('GET', 'HEAD') and path in ('/', '/index.html'):
            return self._page(req, head=method == 'HEAD')
        if method == 'POST' and path == '/detect':
            return self._detect(req)
        if method in ('GET', 'HEAD') and path.startswith('/download/'):
            return self._download(req, path[len('/download/'):], head=method == 'HEAD')
        if method == 'POST' and path == '/enroll':
            return self._enroll(req)
        if method == 'GET' and path.startswith('/enroll/'):
            return self._enroll_status(req, path[len('/enroll/'):])
        if method == 'GET' and path.startswith('/provision/'):
            return self._provision(req, path[len('/provision/'):])
        if method == 'GET' and path == '/robots.txt':
            return self._send(req, 200, 'User-agent: *\nDisallow: /\n', 'text/plain; charset=utf-8')
        if method == 'GET' and path == '/favicon.ico':
            return self._send(req, 204, b'', 'image/x-icon')
        return self._send(req, 404, 'Not found', 'text/plain; charset=utf-8')

    def _page(self, req, head=False):
        self.matrix(refresh=True)
        d = detect(req.headers.get('User-Agent'))
        rec = recommend(d, self.apk_path, self.agent_dir)
        self._record(req.client_address[0], d, rec, req.headers.get('User-Agent'), hinted=False)
        ctx = self._ctx(req)
        nonce = secrets.token_urlsafe(16)
        page = render_page(render_rec(rec, d, ctx), render_others(self.matrix(), ctx, (rec['entry'] or {}).get('id')), ctx, nonce)
        csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; "
               "img-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        self._send(req, 200, page, extra={'Content-Security-Policy': csp}, head=head)

    def _detect(self, req):
        try:
            n = int(req.headers.get('Content-Length') or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            return self._send(req, 413, 'Too large', 'text/plain; charset=utf-8')
        try:
            hints = json.loads(req.rfile.read(n) or b'{}')
        except (ValueError, UnicodeDecodeError):
            return self._send(req, 400, 'Bad request', 'text/plain; charset=utf-8')
        if not isinstance(hints, dict):
            return self._send(req, 400, 'Bad request', 'text/plain; charset=utf-8')
        d = detect(req.headers.get('User-Agent'), hints)
        rec = recommend(d, self.apk_path, self.agent_dir)
        self._record(req.client_address[0], d, rec, req.headers.get('User-Agent'), hinted=True)
        ctx = self._ctx(req, hinted=True)
        body = json.dumps({'detected': {k: v for k, v in d.items() if k != 'evidence'}, 'evidence': d['evidence'],
                           'recommended': public(rec['entry']), 'message': rec['message'],
                           'html': render_rec(rec, d, ctx),
                           'others': render_others(self.matrix(), ctx, (rec['entry'] or {}).get('id'))})
        self._send(req, 200, body, 'application/json')

    def _download(self, req, entry_id, head=False):
        e = self._entry(entry_id) if re.fullmatch(r'[a-z0-9-]{1,40}', entry_id or '') else None
        if e is None or not e.get('path'):
            return self._send(req, 404, 'Not found', 'text/plain; charset=utf-8')
        ip = req.client_address[0]
        with self._lock:
            v = self.visits.get(ip)
            if v and len(v['downloads']) >= DOWNLOADS_PER_ADDR:
                return self._send(req, 429, 'Too many downloads', 'text/plain; charset=utf-8')
        try:
            data = Path(e['path']).read_bytes()
        except OSError:
            return self._send(req, 404, 'Not found', 'text/plain; charset=utf-8')
        digest = hashlib.sha256(data).digest()
        if digest.hex() != e['sha256']:
            # the file changed since the matrix was read: re-read, never serve a hash the page did not show
            self.matrix(refresh=True)
            return self._send(req, 409, 'The file changed on the OpenBridge PC. Reload the page.', 'text/plain; charset=utf-8')
        if not head:
            self._record_download(ip, e['id'], req.headers.get('User-Agent'))
        self._send(req, 200, data, e['content_type'], {
            'Content-Disposition': f'attachment; filename="{e["filename"]}"',
            'Repr-Digest': 'sha-256=:' + base64.b64encode(digest).decode() + ':'}, head=head)

    def _json(self, req, code, obj):
        self._send(req, code, json.dumps(obj), 'application/json')

    def _enroll(self, req):
        try:
            n = int(req.headers.get('Content-Length') or 0)
        except ValueError:
            n = -1
        if n < 0 or n > MAX_BODY:
            return self._send(req, 413, 'Too large', 'text/plain; charset=utf-8')
        req.rfile.read(n)
        L = T[lang_of(req.headers.get('Accept-Language'))]
        if not (self.agent_listening and self._psk()):
            return self._json(req, 409, {'error': 'agent_off', 'message': L['agent_off']})
        ip = req.client_address[0]
        d = detect(req.headers.get('User-Agent'))
        with self._lock:
            v = self.visits.get(ip)
        build = (v or {}).get('recommended') or (recommend(d, self.apk_path, self.agent_dir)['entry'] or {}).get('id')
        e = self._entry(build) if build else None
        if e is None or e['os'] not in ('windows', 'linux') or not e.get('sha256'):
            return self._json(req, 409, {'error': 'no_agent', 'message': 'No agent build for this device on the OpenBridge PC.'})
        with self._lock:
            self._expire()
            if sum(1 for r in self.enrollments.values() if r['ip'] == ip and r['status'] == 'pending') >= MAX_PENDING_PER_ADDR:
                return self._json(req, 429, {'error': 'too_many', 'message': 'Too many requests from this device.'})
            rid = secrets.token_urlsafe(9)
            r = {'id': rid, 'ip': ip, 'summary': (v or {}).get('summary') or describe(d), 'build': e['id'], 'os': e['os'],
                 'filename': e['filename'], 'code': '%04d' % secrets.randbelow(10000), 'status': 'pending',
                 'created': self.wall(), 'deadline': self.clock() + ENROLL_SECONDS, 'token': secrets.token_urlsafe(24)}
            self.enrollments[rid] = r
            while len(self.enrollments) > MAX_VISITS:
                self.enrollments.popitem(last=False)
            if v is not None:
                v['enroll'] = 'pending'
        self._emit('enroll', ip)
        self._json(req, 200, {'id': rid, 'code': r['code'], 'status': 'pending', 'expires_in_s': ENROLL_SECONDS})

    def _enroll_status(self, req, rid):
        with self._lock:
            self._expire()
            r = self.enrollments.get(rid)
            if r is None or r['ip'] != req.client_address[0]:
                return self._send(req, 404, 'Not found', 'text/plain; charset=utf-8')
            out = {'status': r['status'], 'os': r['os']}
            if r['status'] == 'approved':
                out['provision_url'] = '/provision/' + r['token']
                if r['os'] == 'linux':
                    base = f'http://{self.lan_ip}:{self.port}'
                    fn = r['filename']
                    out['command'] = (f'curl -fsSLo {fn} {base}/download/{r["build"]} && curl -fsSLo agent.provision '
                                      f'{base}/provision/{r["token"]} && chmod +x {fn} && ./{fn}')
        self._json(req, 200, out)

    def _provision(self, req, token):
        ip = req.client_address[0]
        with self._lock:
            self._expire()
            r = next((x for x in self.enrollments.values()
                      if secrets.compare_digest(x['token'], token or '')), None) if re.fullmatch(r'[A-Za-z0-9_-]{16,64}', token or '') else None
            if r is None or r['ip'] != ip:
                return self._send(req, 404, 'Not found', 'text/plain; charset=utf-8')
            if r['status'] != 'approved':
                return self._send(req, 410, 'This connection file was already downloaded or has expired.', 'text/plain; charset=utf-8')
            key = self._psk()
            if key is None:
                return self._send(req, 409, 'The OpenBridge PC has no agent key.', 'text/plain; charset=utf-8')
            r['status'] = 'delivered'
            v = self.visits.get(ip)
            if v is not None:
                v['enroll'] = 'delivered'
        body = (f'# OpenBridge agent connection file. Keep it next to the agent; it holds the agent key.\n'
                f'host={self.lan_ip}\nport={AGENT_PORT}\ntoken={key}\n')
        self._emit('delivered', ip)
        # octet-stream, not text/plain: browsers must keep the exact name agent.provision (no ".txt" added)
        self._send(req, 200, body, 'application/octet-stream', {'Content-Disposition': 'attachment; filename="agent.provision"'})

    # -- visit log
    def _record(self, ip, d, rec, ua, hinted):
        now = self.wall()
        with self._lock:
            v = self.visits.pop(ip, None) or {'ip': ip, 'first_seen': now, 'downloads': []}
            if hinted or not v.get('hinted'):
                v.update(os=d['os'], os_version=d['os_version'], arch=d['arch'], arch_confidence=d['arch_confidence'],
                         device=d['device'], model=d['model'], browser=d['browser'], summary=describe(d),
                         recommended=(rec['entry'] or {}).get('id'), hinted=bool(hinted or v.get('hinted')))
            v['last_seen'] = now
            v['user_agent'] = (_clean(ua, 160) or '')
            self.visits[ip] = v
            while len(self.visits) > MAX_VISITS:
                self.visits.popitem(last=False)
        self._emit('visit', ip)

    def _record_download(self, ip, entry_id, ua):
        now = self.wall()
        with self._lock:
            v = self.visits.get(ip)
            if v is None:
                d = detect(ua)
                v = self.visits[ip] = {'ip': ip, 'first_seen': now, 'downloads': [], 'os': d['os'], 'os_version': d['os_version'],
                                       'arch': d['arch'], 'arch_confidence': d['arch_confidence'], 'device': d['device'],
                                       'model': d['model'], 'browser': d['browser'], 'summary': describe(d),
                                       'recommended': None, 'hinted': False, 'user_agent': _clean(ua, 160) or ''}
            v['downloads'].append({'id': entry_id, 'at': now})
            v['last_seen'] = now
        self._emit('download', ip)

    def _emit(self, kind, ip):
        if self.on_event:
            try:
                self.on_event(kind, self.visits.get(ip))
            except Exception:
                pass


# ------------------------------------------------------------------------------------------------ onboarding glue
def visitor_for(ips, state):
    """The latest install-page visit from any of these addresses, or None."""
    if not state or not ips:
        return None
    for v in state.get('visits', []):
        if v.get('ip') in ips:
            return v
    return None
