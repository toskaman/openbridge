"""QR-code pairing: the PC chooses the pairing code and shows it as a QR code; the Companion scans it.

Same CPace exchange as the typed code (src/fabric/cpace.py), only the direction of the code changes:

1. PC -> Companion  pair_request {pc_nonce, pake: [cpace1], code_from: "pc"}
   A Companion 0.17+ answers {relay_nonce, pake: cpace1, awaiting: "scan"} and asks the owner to scan. It sends no
   CPace share yet, since it does not know the code. An older Companion ignores code_from and shows its own code.
2. The PC shows openbridge://pair?r=<relay id>&n=<first 16 hex of pc_nonce>&c=<10 digits> as a QR code, with the
   digits printed under it for TVs and watches (typed on the device, never on the PC).
3. The owner scans it (camera app or QR scanner, which opens the link in the Companion) or types the digits.
   The Companion checks the relay id and the nonce prefix (an old QR code is refused), keeps the code once, and
   computes its share.
4. PC -> Companion  pair_poll {pc_nonce} until the share arrives, then the usual first signed command proves the
   code. A wrong typed code is counted (5 tries on each side) and the Companion asks again.

The QR code is valid for the 2-minute pairing window and for one pairing attempt: replaying it later is refused
by the nonce check, and a code that was used cannot be scanned again. It is shown only on the PC screen of the
owner (the API needs the session's CSRF token); nothing in it is sent over the network.
"""
import secrets
from urllib.parse import urlencode

from src.fabric import relay as R
from src.runtime import qr

DIGITS = 10                 # not typed on the PC, so longer than the 6-digit on-screen code


def new_code():
    return ''.join(secrets.choice('0123456789') for _ in range(DIGITS))


def link(relay_id, pc_nonce, code):
    return 'openbridge://pair?' + urlencode({'r': relay_id, 'n': pc_nonce[:16], 'c': code})


def grouped(code):
    return code[:5] + ' ' + code[5:]


def start_reply(relay_id, pc_nonce, code, declared, ttl, direct_sync=False):
    url = link(relay_id, pc_nonce, code)
    return {'state': 'SCAN_QR_ON_DEVICE', 'relay_id': relay_id, 'declared': declared, 'pairing': 'cpace',
            'qr_svg': qr.svg(url, scale=5, label='OpenBridge pairing QR code'), 'link': url, 'code': grouped(code),
            'expires_in': ttl, 'direct_sync': bool(direct_sync)}


def scanned_hello(hello, reply):
    """The pairing hello with the Companion's share once the owner scanned; None while it still waits.

    Raises RelayError if the reply does not belong to this pairing (another relay, another relay nonce)."""
    if not isinstance(reply, dict) or reply.get('protocol') != R.PROTOCOL:
        raise R.RelayError('Not an OpenBridge Companion')
    if reply.get('relay_id') != hello.get('relay_id') or reply.get('relay_nonce') != hello.get('relay_nonce'):
        raise R.RelayError('The Companion started another pairing; start pairing again')
    if reply.get('awaiting') == 'scan':
        return None
    share = R.pake_offered(reply)
    if share is None:
        raise R.RelayError('The Companion did not send its pairing share')
    out = dict(hello, pake=R.PAKE, pake_share=share)
    out.pop('awaiting', None)
    if isinstance(reply.get('declared'), dict):
        out['declared'] = reply['declared']
    return out
