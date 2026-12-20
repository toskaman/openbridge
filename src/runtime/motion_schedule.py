"""Natural-language (voice & text) scheduling for the local motion-light automation.

Stores schedules atomically in `data_dir() / 'motion_schedule.json'` so both
OpenBridge (`src.runtime.command` / `src.runtime.primitives`) and the local
`motion_light.py` daemon share one source of truth with zero extra dependencies.
"""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import re
import threading
import unicodedata
from typing import Any

from .paths import data_dir

SCHEDULE_FILENAME = "motion_schedule.json"
DEFAULT_OFF_DELAY_S = 10.0
_LOCK = threading.Lock()

_DAY_NAMES_FR = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_DAY_NAMES_EN = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")

_DAY_TOKENS: dict[str, int] = {
    "lundi": 0, "lundis": 0, "mon": 0, "monday": 0, "mondays": 0,
    "mardi": 1, "mardis": 1, "tue": 1, "tues": 1, "tuesday": 1, "tuesdays": 1,
    "mercredi": 2, "mercredis": 2, "wed": 2, "wednesday": 2, "wednesdays": 2,
    "jeudi": 3, "jeudis": 3, "thu": 3, "thur": 3, "thurs": 3, "thursday": 3, "thursdays": 3,
    "vendredi": 4, "vendredis": 4, "fri": 4, "friday": 4, "fridays": 4,
    "samedi": 5, "samedis": 5, "sam": 5, "sat": 5, "saturday": 5, "saturdays": 5,
    "dimanche": 6, "dimanches": 6, "dim": 6, "sun": 6, "sunday": 6, "sundays": 6,
}

_FR_WORDS_NUM: dict[str, int] = {
    "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4,
    "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
    "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15,
    "seize": 16, "dix sept": 17, "dix huit": 18, "dix neuf": 19,
    "vingt": 20, "vingt et un": 21, "vingt et une": 21, "vingt deux": 22,
    "vingt trois": 23, "vingt quatre": 24, "trente": 30, "quarante cinq": 45,
}

_SENSOR_WORDS = (
    "detecteur", "capteur", "mouvement", "presence", "planning", "horaire", "horaires",
    "motion", "sensor", "detector", "schedule", "quiet hours", "snzb03p",
)

_NEG_WORDS = (
    "ne doit pas", "ne fonctionne pas", "fonctionne pas", "ne marche pas", "marche pas",
    "ne s allume pas", "n allume pas", "pas de detecteur", "pas de capteur", "sans detecteur",
    "desactive", "desactiver", "arrete", "arreter", "coupe", "couper", "bloque", "bloquer",
    "ignore", "ignorer", "silence", "muet", "interdit", "pause", "off", "stop",
    "don t run", "do not run", "should not run", "must not run", "disable", "mute", "quiet",
)

_ONLY_WORDS = (
    "uniquement", "seulement", "only", "excepte", "sauf", "except",
)

_ENABLE_WORDS = ("reactive", "reactiver", "remettre", "remets", "active", "activer", "enable", "resume", "unpause")
_CLEAR_WORDS = ("supprime", "supprimer", "efface", "effacer", "reinitialise", "reinitialiser", "reset", "clear", "delete", "remove")
_SHOW_WORDS = ("quel est", "affiche", "afficher", "montre", "montrer", "liste", "lister", "voir", "status", "statut", "show", "what is", "list")


def _fold(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[-'’]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _replace_spoken_numbers(folded: str) -> str:
    out = folded
    out = re.sub(r"\bminuit\b|\bmidnight\b", "0h00", out)
    out = re.sub(r"\bmidi\b|\bnoon\b", "12h00", out)
    # Longest French spoken phrases first so "vingt deux" wins over "vingt" / "deux".
    for phrase in sorted(_FR_WORDS_NUM, key=len, reverse=True):
        val = _FR_WORDS_NUM[phrase]
        out = re.sub(rf"\b{re.escape(phrase)}\s+(?:heures?|h)\b", f"{val}h", out)
        out = re.sub(rf"\b(\d{{1,2}}h)\s+{re.escape(phrase)}\b", rf"\g<1>{val:02d}", out)
    out = re.sub(r"\b(\d{1,2})\s+et\s+demi[e]?\b", r"\1h30", out)
    out = re.sub(r"\b(\d{1,2}h)\s*et\s+demi[e]?\b", r"\g<1>30", out)
    out = re.sub(r"\b(\d{1,2}h)\s*demi[e]?\b", r"\g<1>30", out)
    out = re.sub(r"\b(\d{1,2}h)\s*et\s+quart\b", r"\g<1>15", out)
    out = re.sub(r"\b(\d{1,2})\s+(?:heures?)\s*(\d{1,2})?\b", lambda m: f"{m.group(1)}h{m.group(2) or ''}", out)
    return out


def schedule_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path)
    return data_dir() / SCHEDULE_FILENAME


def default_schedule() -> dict[str, Any]:
    return {
        "schema": 1,
        "enabled": True,
        "off_delay_s": DEFAULT_OFF_DELAY_S,
        "quiet_windows": [],
        "quiet_days": [],
        "updated_at": None,
    }


def _valid_hhmm(raw: str) -> str:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", str(raw or "").strip())
    if not m:
        raise ValueError(f"Invalid HH:MM time: {raw!r}")
    hh, mm = int(m.group(1)), int(m.group(2))
    if hh == 24 and mm == 0:
        return "00:00"
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        raise ValueError(f"Out-of-range time: {raw!r}")
    return f"{hh:02d}:{mm:02d}"


def _clean_days(days: Any) -> list[int]:
    if not isinstance(days, (list, tuple, set)):
        return []
    out = sorted({int(d) for d in days if isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6})
    return [] if len(out) == 7 else out


def normalize_schedule(raw: Any) -> dict[str, Any]:
    base = default_schedule()
    if not isinstance(raw, dict):
        return base
    base["enabled"] = bool(raw.get("enabled", True))
    try:
        delay = float(raw.get("off_delay_s", DEFAULT_OFF_DELAY_S))
        if 1.0 <= delay <= 3600.0:
            base["off_delay_s"] = delay
    except (TypeError, ValueError):
        pass
    wins: list[dict[str, Any]] = []
    for w in raw.get("quiet_windows") or []:
        if not isinstance(w, dict):
            continue
        try:
            start = _valid_hhmm(w.get("start", ""))
            end = _valid_hhmm(w.get("end", ""))
        except ValueError:
            continue
        if start == end:
            continue
        wins.append({"start": start, "end": end, "days": _clean_days(w.get("days"))})
    base["quiet_windows"] = wins
    base["quiet_days"] = _clean_days(raw.get("quiet_days"))
    ua = raw.get("updated_at")
    base["updated_at"] = str(ua) if ua else None
    return base


def load_schedule(path: str | Path | None = None) -> dict[str, Any]:
    p = schedule_path(path)
    if not p.exists():
        return default_schedule()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default_schedule()
    return normalize_schedule(data)


def save_schedule(sched: dict[str, Any], path: str | Path | None = None) -> dict[str, Any]:
    p = schedule_path(path)
    clean = normalize_schedule(sched)
    clean["updated_at"] = datetime.now().isoformat(timespec="seconds")
    with _LOCK:
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            prev_p = p.with_suffix(".prev.json")
            try:
                prev_p.write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
            except OSError:
                pass
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(clean, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, p)
    return clean


def _hhmm_to_min(hhmm: str) -> int:
    hh, mm = hhmm.split(":")
    return int(hh) * 60 + int(mm)


def is_allowed(sched: dict[str, Any], now_dt: datetime | None = None) -> tuple[bool, str]:
    """Return (allowed, reason) for a motion event at local datetime `now_dt`."""
    s = normalize_schedule(sched)
    if not s["enabled"]:
        return False, "sensor_disabled"
    dt = now_dt if now_dt is not None else datetime.now()
    wd = dt.weekday()
    prev_wd = (wd - 1) % 7
    cur_m = dt.hour * 60 + dt.minute

    if wd in s["quiet_days"]:
        return False, f"quiet_day:{_DAY_NAMES_EN[wd].lower()}"

    for w in s["quiet_windows"]:
        days = set(w["days"]) if w["days"] else set(range(7))
        sm = _hhmm_to_min(w["start"])
        em = _hhmm_to_min(w["end"])
        if sm < em:
            if wd in days and sm <= cur_m < em:
                return False, f"quiet_window:{w['start']}-{w['end']}"
        elif sm > em:
            if (wd in days and cur_m >= sm) or (em > 0 and prev_wd in days and cur_m < em):
                return False, f"quiet_window:{w['start']}-{w['end']}"
    return True, "allowed"


def _parse_time_token(hh_s: str, mm_s: str | None, ampm: str | None) -> str | None:
    hh = int(hh_s)
    mm = int(mm_s) if mm_s else 0
    if ampm:
        ap = ampm.lower()
        if not (1 <= hh <= 12):
            return None
        if ap == "am":
            hh = 0 if hh == 12 else hh
        elif ap == "pm":
            hh = 12 if hh == 12 else hh + 12
    if hh == 24 and mm == 0:
        return "00:00"
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return None
    return f"{hh:02d}:{mm:02d}"


def _extract_time_range(norm_text: str) -> tuple[str, str] | None:
    t_pat = r"(\d{1,2})\s*(?:h|:)\s*(\d{2})?\s*(am|pm)?|\b(\d{1,2})\s*(am|pm)\b"
    rx = re.compile(
        rf"(?:de|entre|from|between)\s+(?:{t_pat})\s+(?:a|et|jusqu a|to|and|until)\s+(?:{t_pat})",
        re.IGNORECASE,
    )
    m = rx.search(norm_text)
    if not m:
        return None
    g = m.groups()
    if g[0] is not None:
        t1 = _parse_time_token(g[0], g[1], g[2])
    else:
        t1 = _parse_time_token(g[3], None, g[4])
    if g[5] is not None:
        t2 = _parse_time_token(g[5], g[6], g[7])
    else:
        t2 = _parse_time_token(g[8], None, g[9])
    if not t1 or not t2 or t1 == t2:
        return None
    return t1, t2


def _extract_days(norm_text: str) -> tuple[list[int], bool]:
    """Return (days_list, negated_except_mode)."""
    negated = bool(re.search(r"\b(?:sauf|except|excepte)\b", norm_text))
    days: set[int] = set()

    if re.search(r"\b(?:week\s*end|weekend|fin de semaine)\b", norm_text):
        days.update((5, 6))
    if re.search(r"\b(?:en semaine|jours de semaine|weekdays?)\b", norm_text):
        days.update((0, 1, 2, 3, 4))
    if re.search(r"\b(?:tous les jours|chaque jour|every\s*day|daily)\b", norm_text):
        return [], False

    # Ranges: "du lundi au vendredi", "from monday to friday", "lundi a jeudi"
    for m in re.finditer(r"\b(?:du|from)?\s*([a-z]+)\s+(?:au|a|jusqu au|to|through|-)\s+([a-z]+)\b", norm_text):
        a, b = _DAY_TOKENS.get(m.group(1)), _DAY_TOKENS.get(m.group(2))
        if a is not None and b is not None:
            idx = a
            while True:
                days.add(idx)
                if idx == b:
                    break
                idx = (idx + 1) % 7

    for tok in norm_text.split():
        if tok in _DAY_TOKENS:
            days.add(_DAY_TOKENS[tok])

    if not days:
        return [], False
    if negated:
        # "sauf dimanche" means quiet on dimanche; return exact days mentioned.
        return sorted(days), True
    return sorted(days), False


def _extract_off_delay(norm_text: str) -> float | None:
    m = re.search(r"(?:apres|au bout de|pendant|delay|after|for)\s+(\d+(?:[.,]\d+)?)\s*(s|sec|secondes?|seconds?|m|min|minutes?)\b", norm_text)
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2)
    secs = val * 60.0 if unit.startswith("m") else val
    return max(1.0, min(3600.0, secs))


def _has_any(norm_text: str, phrases: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(p)}\b", norm_text) for p in phrases)


def _format_days(days: list[int], lang: str = "fr") -> str:
    if not days:
        return "tous les jours" if lang == "fr" else "every day"
    if days == [0, 1, 2, 3, 4]:
        return "en semaine (lun-ven)" if lang == "fr" else "weekdays (Mon-Fri)"
    if days == [5, 6]:
        return "le week-end (sam-dim)" if lang == "fr" else "weekends (Sat-Sun)"
    names = _DAY_NAMES_FR if lang == "fr" else _DAY_NAMES_EN
    return ", ".join(names[d] for d in days)


def format_schedule(sched: dict[str, Any], lang: str = "fr") -> str:
    s = normalize_schedule(sched)
    if not s["enabled"]:
        return "Détecteur désactivé." if lang == "fr" else "Motion sensor disabled."
    parts = []
    if s["quiet_days"]:
        dtxt = _format_days(s["quiet_days"], lang)
        parts.append((f"Inactif : {dtxt}" if lang == "fr" else f"Quiet days: {dtxt}"))
    for w in s["quiet_windows"]:
        dtxt = _format_days(w["days"], lang)
        parts.append(
            f"Inactif de {w['start']} à {w['end']} ({dtxt})"
            if lang == "fr"
            else f"Quiet from {w['start']} to {w['end']} ({dtxt})"
        )
    delay_s = int(s["off_delay_s"]) if float(s["off_delay_s"]).is_integer() else s["off_delay_s"]
    if not parts:
        return (
            f"Détecteur actif 24h/24 (extinction après {delay_s} s)."
            if lang == "fr"
            else f"Motion sensor active 24/7 (turns off after {delay_s} s)."
        )
    joiner = " ; ".join(parts)
    tail = f" Extinction après {delay_s} s." if lang == "fr" else f" Turns off after {delay_s} s."
    return joiner + "." + tail


def parse_schedule_command(text: str, lang: str | None = None) -> dict[str, Any] | None:
    """Parse a FR/EN typed or voice command targeting motion-sensor scheduling.

    Returns a structured op dict or None when the text is unrelated.
    """
    raw = str(text or "").strip()
    if not raw:
        return None
    norm = _replace_spoken_numbers(_fold(raw))
    if not _has_any(norm, _SENSOR_WORDS):
        return None

    eff_lang = lang or ("fr" if re.search(r"\b(detecteur|capteur|mouvement|planning|horaires?|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche|de|ne|pas|semaine|reactive|desactive|supprime)\b", norm) else "en")
    has_clear = _has_any(norm, _CLEAR_WORDS)
    has_show = _has_any(norm, _SHOW_WORDS)
    has_neg = _has_any(norm, _NEG_WORDS)
    has_only = _has_any(norm, _ONLY_WORDS)
    has_enable = _has_any(norm, _ENABLE_WORDS) and not has_neg
    time_range = _extract_time_range(norm)
    days, is_except = _extract_days(norm)
    delay_s = _extract_off_delay(norm)

    if has_clear:
        return {"op": "clear", "lang": eff_lang}
    if has_show and not time_range and not days and not has_neg and not has_enable and delay_s is None:
        return {"op": "show", "lang": eff_lang}

    # "ne doit pas fonctionner de 22h à 7h (le week-end / lundi au vendredi / tous les jours)"
    if time_range is not None:
        start, end = time_range
        if has_only and not has_neg:
            # Active ONLY inside [start, end] -> quiet outside [end, start]
            return {"op": "set_active_window", "start": start, "end": end, "days": days, "lang": eff_lang}
        return {"op": "add_quiet_window", "start": start, "end": end, "days": days, "lang": eff_lang}

    # Day-only rules: "désactive le détecteur le samedi et le dimanche", "en semaine uniquement"
    if days:
        if has_only and not is_except and not has_neg:
            quiet_days = [d for d in range(7) if d not in days]
            return {"op": "set_quiet_days", "days": quiet_days, "lang": eff_lang}
        if is_except or has_neg:
            return {"op": "add_quiet_days", "days": days, "lang": eff_lang}

    if delay_s is not None and not has_neg and not has_enable:
        return {"op": "set_off_delay", "off_delay_s": delay_s, "lang": eff_lang}

    if has_enable:
        return {"op": "set_enabled", "enabled": True, "lang": eff_lang}
    if has_neg:
        return {"op": "set_enabled", "enabled": False, "lang": eff_lang}
    if has_show:
        return {"op": "show", "lang": eff_lang}
    return None


def apply_schedule_op(op_dict: dict[str, Any], *, path: str | Path | None = None) -> tuple[dict[str, Any], str]:
    """Apply a parsed scheduling op to `motion_schedule.json` and return (schedule, summary)."""
    lang = str(op_dict.get("lang") or "fr")
    op = str(op_dict.get("op") or "").strip()
    sched = load_schedule(path)

    if op == "show":
        return sched, format_schedule(sched, lang)

    if op == "clear":
        new_sched = default_schedule()
        saved = save_schedule(new_sched, path)
        msg = "Planning supprimé. " if lang == "fr" else "Schedule cleared. "
        return saved, msg + format_schedule(saved, lang)

    if op == "set_enabled":
        sched["enabled"] = bool(op_dict.get("enabled", True))
        saved = save_schedule(sched, path)
        return saved, format_schedule(saved, lang)

    if op == "set_off_delay":
        sched["off_delay_s"] = float(op_dict["off_delay_s"])
        saved = save_schedule(sched, path)
        return saved, format_schedule(saved, lang)

    if op == "add_quiet_window":
        win = {
            "start": _valid_hhmm(op_dict["start"]),
            "end": _valid_hhmm(op_dict["end"]),
            "days": _clean_days(op_dict.get("days")),
        }
        if win not in sched["quiet_windows"]:
            sched["quiet_windows"].append(win)
        saved = save_schedule(sched, path)
        return saved, format_schedule(saved, lang)

    if op == "set_active_window":
        # Active ONLY during [start, end] on `days`.
        start = _valid_hhmm(op_dict["start"])
        end = _valid_hhmm(op_dict["end"])
        active_days = _clean_days(op_dict.get("days"))
        sm, em = _hhmm_to_min(start), _hhmm_to_min(end)
        wins: list[dict[str, Any]] = []
        if sm < em:
            if sm > 0:
                wins.append({"start": "00:00", "end": start, "days": active_days})
            if em < 24 * 60:
                wins.append({"start": end, "end": "00:00", "days": active_days})
        elif sm > em:
            wins.append({"start": end, "end": start, "days": active_days})
        sched["quiet_windows"] = wins
        sched["quiet_days"] = [d for d in range(7) if d not in active_days] if active_days else []
        saved = save_schedule(sched, path)
        return saved, format_schedule(saved, lang)

    if op == "add_quiet_days":
        existing = set(sched["quiet_days"])
        existing.update(_clean_days(op_dict.get("days")))
        sched["quiet_days"] = sorted(existing)
        saved = save_schedule(sched, path)
        return saved, format_schedule(saved, lang)

    if op == "set_quiet_days":
        sched["quiet_days"] = _clean_days(op_dict.get("days"))
        saved = save_schedule(sched, path)
        return saved, format_schedule(saved, lang)

    raise ValueError(f"Unknown motion schedule op: {op!r}")
