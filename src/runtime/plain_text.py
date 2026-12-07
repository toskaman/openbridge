"""Plain words for what a Companion screen shows after a press or an edit (English and French).

Route refusals carry codes (lease_stale, dependency_unready, ...) that mean nothing to the person holding the phone.
`say()` turns them into one short sentence in the screen's language (reported by the Companion in its signed
status), within the 80 characters a result line allows. Unknown codes fall back to readable words, never to
an internal identifier with underscores.
"""

MAX = 80

TEXT = {
    'en': {
        'done': 'done',
        'done_verified': 'done, verified',
        'restored': 'restored',
        'already_done': 'already done',
        'too_fast': 'Too fast; press again',
        'confirm_first': 'confirm on the device first',
        'interrupted': 'interrupted; press again',
        'revoked': 'This control is no longer authorized',
        'pc_error': 'PC error; nothing was confirmed',
        'suspended': 'paused (unusual repeated presses); re-enable on the PC',
        'unavailable': '{reason}',
        'link_down': 'device not reachable; is it on and connected?',
        'lease_stale': 'device did not answer just now; press again',
        'dependency_unready': 'OpenBridge has not measured this setting yet',
        'grant_insufficient': 'not allowed on this device yet (Devices page)',
        'policy_blocked': 'turned off by your settings on the PC',
        'backend_unknown': 'last try unclear; check the device, then press again',
        'no_route': 'no way to reach this device right now',
        # on-device layout edits
        'edit_move': 'Moved', 'edit_remove': 'Removed', 'edit_look': 'Look updated', 'edit_add': 'Added',
        'edit_generate': 'New layout from your devices', 'edit_columns': 'Columns updated',
        'edit_off': 'Editing from this screen is turned off on the PC',
        'edit_not_offered': 'That control is not offered for this screen',
        'edit_gone': 'That control is no longer on the screen',
        'edit_already': '"{label}" is already on the screen',
        'wol_missing': 'add its MAC address in Rename on the PC to start it',
        'blocked': 'refused: {why}',
    },
    'fr': {
        'done': 'fait',
        'done_verified': 'fait, vérifié',
        'restored': 'rétabli',
        'already_done': 'déjà fait',
        'too_fast': 'Trop rapide ; appuyez de nouveau',
        'confirm_first': "confirmez d'abord sur l'appareil",
        'interrupted': 'interrompu ; appuyez de nouveau',
        'revoked': "Ce contrôle n'est plus autorisé",
        'pc_error': "erreur du PC ; rien n'a été confirmé",
        'suspended': 'en pause (appuis répétés inhabituels) ; réactivez sur le PC',
        'unavailable': '{reason}',
        'link_down': "appareil injoignable ; est-il allumé et connecté ?",
        'lease_stale': "l'appareil n'a pas répondu ; appuyez de nouveau",
        'dependency_unready': "OpenBridge n'a pas encore mesuré ce réglage",
        'grant_insufficient': 'pas encore autorisé sur cet appareil (page Appareils)',
        'policy_blocked': 'désactivé par vos réglages sur le PC',
        'backend_unknown': "dernier essai incertain ; vérifiez l'appareil puis réessayez",
        'no_route': "aucun moyen de joindre cet appareil pour l'instant",
        'edit_move': 'Déplacé', 'edit_remove': 'Retiré', 'edit_look': 'Apparence modifiée', 'edit_add': 'Ajouté',
        'edit_generate': 'Nouvelle mise en page depuis vos appareils', 'edit_columns': 'Colonnes modifiées',
        'edit_off': 'La modification depuis cet écran est désactivée sur le PC',
        'edit_not_offered': "Ce contrôle n'est pas proposé pour cet écran",
        'edit_gone': "Ce contrôle n'est plus sur l'écran",
        'edit_already': '« {label} » est déjà sur l\'écran',
        'wol_missing': 'ajoutez son adresse MAC dans Renommer sur le PC pour le démarrer',
        'blocked': 'refusé : {why}',
    },
}

# The order in which a reason is reported when a press has several (the most actionable first).
REASON_ORDER = ('grant_insufficient', 'policy_blocked', 'link_down', 'dependency_unready', 'backend_unknown', 'lease_stale')


def lang_of(server, relay_id):
    """Language of a Companion screen: what its signed status reported ('fr' or 'en'), English otherwise."""
    relays = getattr(getattr(server, 'relays', None), 'relays', {}) or {}
    lang = str((relays.get(relay_id) or {}).get('language') or 'en').lower()[:2]
    return lang if lang in TEXT else 'en'


def say(lang, key, **kw):
    table = TEXT.get(lang) or TEXT['en']
    text = table.get(key) or TEXT['en'].get(key) or key.replace('_', ' ')
    try:
        return text.format(**kw)[:MAX]
    except (KeyError, IndexError):
        return text[:MAX]


def reason(lang, reasons):
    """One sentence for a set of route refusal codes."""
    codes = [r for r in REASON_ORDER if r in set(reasons)] or sorted(set(reasons))
    if not codes:
        return say(lang, 'no_route')
    code = codes[0]
    table = TEXT.get(lang) or TEXT['en']
    return table.get(code) or TEXT['en'].get(code) or code.replace('_', ' ')


def labelled(label, text):
    """'Label: text' within the result line limit, the label shortened first."""
    room = MAX - len(text) - 2
    if room < 6:
        return text[:MAX]
    return (label if len(label) <= room else label[:room - 1] + '…') + ': ' + text
