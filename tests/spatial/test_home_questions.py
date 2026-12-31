"""Questions about the home, on EMULATED snapshots: no real device or monitor is read here."""
import re
from pathlib import Path

import pytest

from src.spatial.home_questions import answer, topic_of

NOW = "2026-12-30T18:00:00+00:00"
STRINGS = Path(__file__).parents[2] / "xr/unity-openbridge-mr/Packages/com.openbridge.core/Runtime/Localization/UiStrings.cs"


def snapshot():
    def fact(value, at):
        return {"value": value, "observed_at": at, "verified": True}

    return {
        "generated_at": NOW,
        "graph": {"devices": [
            {"key": "air", "label": "AirGradient ONE", "last_seen": "2026-12-30T17:59:55+00:00",
             "facts": {"co2_ppm": fact(1922, "2026-12-30T17:59:55+00:00"), "pm25": fact(388.3, "2026-12-30T17:59:55+00:00"),
                       "temperature_c": fact(21.4, "2026-12-30T17:40:00+00:00")}},
            {"key": "lamp", "label": "Lamp"},
            {"key": "tv", "label": "TV", "last_seen": "2026-12-30T17:50:00+00:00"},
            {"key": "phone", "label": "Phone", "last_seen": "2026-12-30T17:00:00+00:00"},
            {"key": "emulator", "label": "Android emulator", "virtual": True},
        ]},
        "capabilities": [{"device_key": "lamp", "freshness_s": 30}, {"device_key": "phone", "freshness_s": -1}],
    }


@pytest.mark.parametrize("english,topic", [
    ("What is the state of the devices?", "state"), ("Which devices are offline?", "offline"), ("What is the temperature?", "temperature_c")])
def test_every_example_phrase_of_the_headset_is_understood_in_every_language(english, topic):
    if not STRINGS.exists():
        pytest.skip("the Unity project is not in this checkout")
    row = next(line for line in STRINGS.read_text(encoding="utf-8").splitlines() if f'Add("{english}"' in line)
    phrases = re.findall(r'"([^"]+)"', row)
    assert len(phrases) == 4
    assert [topic_of(p) for p in phrases] == [topic] * 4


@pytest.mark.parametrize("text,lang,reply", [
    ("Which devices are offline?", "en", "Offline (1): Phone"),
    ("Quels appareils sont hors ligne ?", "fr", "Hors ligne (1) : Phone"),
    ("What is the state of the devices?", "en", "2 online, 1 not seen recently, 1 offline"),
    ("What is the CO2 level?", "en", "CO2 1922 ppm (AirGradient ONE)"),
    ("Quel est le taux de CO₂ ?", "fr", "CO2 1922 ppm (AirGradient ONE)"),
    ("What is the PM2.5 level?", "en", "PM2.5 388 µg/m³ (AirGradient ONE)"),
    ("How is the air quality?", "en", "CO2 1922 ppm (AirGradient ONE); PM2.5 388 µg/m³ (AirGradient ONE)"),
    ("What is the temperature?", "en", "Temperature: no recent reading"),
    ("What is the temperature?", "xx", "Temperature: no recent reading"),
])
def test_answers_say_only_what_was_observed(text, lang, reply):
    assert answer(text, lang, snapshot())["reply"] == reply


@pytest.mark.parametrize("text", [
    "", None, 12, "Turn off the lamp", "What is the temperature in Paris?", "Which devices are offline? Turn them on", "Éteins la lampe",
    "What is the temperature of the sun?", "x" * 5000])
def test_orders_and_other_questions_keep_their_usual_path(text):
    assert answer(text, "en", snapshot()) is None


def test_a_missing_list_is_not_reported_as_all_is_well():
    assert answer("What is the CO2 level?", "de", {})["reply"] == "Die Geräteliste ist nicht verfügbar"
    assert answer("Which devices are offline?", "en", {"graph": None})["reply"] == "The device list is not available"
