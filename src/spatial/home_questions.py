"""Answers a headset's questions about the home from the snapshot it already receives.

Without this, "Which devices are offline?" went to the general assistant, which may search the web for it and never
looks at the device list. Only whole questions listed here are answered; everything else keeps its usual path.
Nothing is executed, and a value that was not observed recently is said to be missing.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

ONLINE_MAX_AGE_S = 120.0     # same limits as DevicePresence.cs, so that the voice and the cards agree
STALE_MAX_AGE_S = 900.0
MAX_CLOCK_SKEW_S = 60.0
MAX_NAMES = 5

_HERE = r"(?: (?:here|in here|at home|in the (?:room|house)|ici|dans la (?:piece|maison)|a la maison|aqui|en casa|hier|zu hause|im (?:raum|haus)))?"
_IS = r"(?:what is|whats|what s|quel(?:le)? est|cual es|que|wie hoch ist|wie ist)"
_THE = r"(?: (?:the|le|la|l|el|der|die|das))?"
_LEVEL = r"(?: (?:taux|niveau|nivel) (?:de|d))?"


def _question(core: str) -> re.Pattern[str]:
    return re.compile(core + _HERE)


_QUESTIONS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("offline", _question(r"(?:which|what) devices are offline|quels appareils sont hors ligne|que dispositivos estan desconectados|welche gerate sind offline")),
    ("state", _question(r"what is the state of the devices|quel est l etat des appareils|cual es el estado de los dispositivos|wie ist der zustand der gerate")),
    ("temperature_c", _question(rf"{_IS}{_THE} (?:temperature|temperatura|temperatur)(?: hace)?")),
    ("humidity_pct", _question(rf"{_IS}{_THE}{_LEVEL} (?:humidity|humidite|humedad|luftfeuchtigkeit)(?: level)?")),
    ("co2_ppm", _question(rf"{_IS}{_THE}{_LEVEL} (?:co2|co2 wert)(?: level)?")),
    ("pm25", _question(rf"{_IS}{_THE}{_LEVEL} (?:pm2 5|pm25)(?: level| wert)?")),
    ("air", _question(r"(?:how|what) is the air(?: quality)?|quelle est la qualite de l air|(?:como|cual) es la calidad del aire|wie ist die luftqualitat")),
)

_NAMES = {
    "co2_ppm": ("CO2", "ppm"),
    "pm25": ("PM2.5", "µg/m³"),
    "temperature_c": ({"en": "Temperature", "fr": "Température", "es": "Temperatura", "de": "Temperatur"}, "°C"),
    "humidity_pct": ({"en": "Humidity", "fr": "Humidité", "es": "Humedad", "de": "Luftfeuchtigkeit"}, "%"),
}
_TEXT = {
    "none": {"en": "{0}: no recent reading", "fr": "{0} : aucune mesure récente", "es": "{0}: sin medida reciente", "de": "{0}: kein aktueller Messwert"},
    "state": {
        "en": "{0} online, {1} not seen recently, {2} offline", "fr": "{0} en ligne, {1} non vus récemment, {2} hors ligne",
        "es": "{0} en línea, {1} sin ver recientemente, {2} desconectados", "de": "{0} online, {1} länger nicht gesehen, {2} offline",
    },
    "offline": {"en": "Offline ({0}): {1}", "fr": "Hors ligne ({0}) : {1}", "es": "Desconectados ({0}): {1}", "de": "Offline ({0}): {1}"},
    "all_seen": {"en": "No device is offline", "fr": "Aucun appareil hors ligne", "es": "Ningún dispositivo desconectado", "de": "Kein Gerät ist offline"},
    "no_list": {"en": "The device list is not available", "fr": "La liste des appareils n’est pas disponible", "es": "La lista de dispositivos no está disponible", "de": "Die Geräteliste ist nicht verfügbar"},
    "air": {"en": "Air", "fr": "Air", "es": "Aire", "de": "Luft"},
}


def topic_of(text: Any) -> Optional[str]:
    """What a whole question about the home asks for, or None for anything else."""
    if not isinstance(text, str) or len(text) > 200:
        return None
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c))
    plain = " ".join(re.sub(r"[^a-z0-9]+", " ", plain).split())
    return next((topic for topic, rx in _QUESTIONS if rx.fullmatch(plain)), None)


def _time(value: Any) -> Optional[datetime]:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _presence(snapshot: Mapping[str, Any], device: Mapping[str, Any]) -> str:
    now, seen, ages = _time(snapshot.get("generated_at")), _time(device.get("last_seen")), []
    if now and seen and (now - seen).total_seconds() >= -MAX_CLOCK_SKEW_S:
        ages.append(max(0.0, (now - seen).total_seconds()))
    for cap in snapshot.get("capabilities") or ():
        age = cap.get("freshness_s") if isinstance(cap, Mapping) and cap.get("device_key") == device.get("key") else None
        if isinstance(age, (int, float)) and not isinstance(age, bool) and age >= 0:
            ages.append(age)
    age = min(ages, default=None)
    if age is None or age > STALE_MAX_AGE_S:
        return "offline"
    return "online" if age <= ONLINE_MAX_AGE_S else "stale"


def answer(text: Any, lang: Any, snapshot: Mapping[str, Any]) -> Optional[dict[str, Any]]:
    topic = topic_of(text)
    if topic is None:
        return None
    lang = str(lang or "en").lower()[:2]
    lang = lang if lang in _TEXT["none"] else "en"
    graph = snapshot.get("graph")
    rows = graph.get("devices") if isinstance(graph, Mapping) else None
    devices = [d for d in rows or () if isinstance(d, Mapping) and not d.get("virtual")]
    if not devices:
        reply = _TEXT["no_list"][lang]
    elif topic in ("state", "offline"):
        states = [(_presence(snapshot, d), str(d.get("label") or d.get("key"))) for d in devices]
        if topic == "state":
            reply = _TEXT["state"][lang].format(*(sum(s == name for s, _ in states) for name in ("online", "stale", "offline")))
        else:
            names = [label for state, label in states if state == "offline"]
            shown = ", ".join(names[:MAX_NAMES]) + (", …" if len(names) > MAX_NAMES else "")
            reply = _TEXT["offline"][lang].format(len(names), shown) if names else _TEXT["all_seen"][lang]
    else:
        parts = [p for d in devices for p in (_measure(name, d, snapshot, lang) for name in (("co2_ppm", "pm25", "temperature_c", "humidity_pct") if topic == "air" else (topic,))) if p]
        reply = "; ".join(parts) or _TEXT["none"][lang].format(_TEXT["air"][lang] if topic == "air" else _name(topic, lang))
    return {"ok": True, "mode": "home", "transcript": text, "reply": reply}


def _name(fact: str, lang: str) -> str:
    name = _NAMES[fact][0]
    return name if isinstance(name, str) else name[lang]


def _measure(fact: str, device: Mapping[str, Any], snapshot: Mapping[str, Any], lang: str) -> Optional[str]:
    facts = device.get("facts")
    entry = facts.get(fact) if isinstance(facts, Mapping) else None
    value = entry.get("value") if isinstance(entry, Mapping) else None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    now, seen = _time(snapshot.get("generated_at")), _time(entry.get("observed_at"))
    if not now or not seen or not -MAX_CLOCK_SKEW_S <= (now - seen).total_seconds() <= ONLINE_MAX_AGE_S:
        return None
    number = f"{value:.1f}" if fact == "temperature_c" else f"{value:.0f}"
    if lang != "en":
        number = number.replace(".", ",")
    return f"{_name(fact, lang)} {number} {_NAMES[fact][1]} ({device.get('label') or device.get('key')})"
