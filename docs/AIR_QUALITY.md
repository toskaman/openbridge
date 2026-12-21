# Air quality alerts, said out loud (AirGradient ONE)

> 🇫🇷 [Lire en français](AIR_QUALITY.fr.md)

OpenBridge reads the AirGradient ONE on your own network and says a sentence when the air is not safe. The voice
is played on the PC by the OpenBridge process itself, through a small local player: the alerts continue when the
page is closed. The monitor is only read, never changed: no LED, no setting, no firmware.

## Thresholds

| Reading | Level | What the voice says |
| :--- | :--- | :--- |
| PM2.5 **above 500 µg/m³** | warning | That someone is vaping or smoking, and that the room must be aired. |
| CO2 **above 1500 ppm** | warning | That there is a lot of CO2 and not enough fresh air, and that the room must be aired. |
| CO2 **1800 ppm or more** | danger | That it is dangerous, to open everything at once, and that headaches and confusion can follow. |

The exact sentences have one owner: `src/airquality.py`. `GET /api/airquality` returns the three sample
sentences in `examples`, and the page builds its table from that answer. This guide describes them in words
instead of copying them, so the page, the voice, the phone and the tests cannot drift apart.

The numbers in a sentence are the measured values. A persisting alert is said again at most once every five
minutes, so it does not repeat on every read; the alert ends 5 % below its threshold, so a value sitting on the
limit does not repeat itself.

## Ask in your own words

The same page has an **Ask about the air** box. Type a question, or press one of the four examples. The answer says
if the air is **bon**, **moyen** or **mauvais** and what to do. It does not give a measurement: only a question that
explicitly asks for the thresholds states numbers.

| You ask (French or English) | What you get |
| :--- | :--- |
| Quelle est la qualité de l'air ? · How is the air? | The level, the cause and the action. |
| Y a-t-il des particules ? · Are there particles? | Yes or no, then what to do. |
| Quelqu'un fume ? · Is there smoke? | The particle answer, with the smoke or vaping cause. |
| Y a-t-il trop de CO2 ? · Is there too much CO2? | Yes or no, with the danger sentence when it applies. |
| Ça sent le renfermé ? · Is the room stuffy? | The measured level and the advice to air; the sensor does not measure smells or how the room feels. |
| Ça sent le gaz ? · I smell gas? | A safety instruction: leave the room, do not touch switches or flames, call the emergency services from outside; the sensor does not measure gas. |
| Faut-il aérer ? · Should I open the windows? | The action for the current level. |
| Pourquoi l'air est mauvais ? · Why is the air bad? | The cause, without a number. |
| Mon bébé peut rester ? · Is it safe for my baby? | A prudent answer for a fragile person. |
| Quel capteur ? · Which sensor? | The AirGradient ONE, read on your own network. |
| Quels sont les seuils ? · What are the limits? | The three thresholds (the only measurement numbers). |

Accents, punctuation, missing apostrophes and word order do not matter. Synonyms are accepted (*particules*,
*poussière*, *fumée*, *vapote*; *CO2*, *dioxyde de carbone*; *aérer*, *ouvrir*, *fenêtre*, *confiné*, *manque d'air*, *damp*, *needs air*). The language is detected
from the question itself, so an English question gets an English answer even on a French page. The understanding is
local and deterministic: no model download and no cloud call. **100 phrasings**, listed once in
`src/airquality_phrases.py`, are checked in `tests/unit/test_airquality_qa.py` and asked by the live bench.

If the voice and automatic announcements are on, the answer is said with the same Piper voice; **Listen** says it
again. When the monitor cannot be read, the answer says it cannot see the sensor instead of claiming the air is
good.

## Test it on the PC

1. Start OpenBridge: `python -m src.cli serve`, then open <http://127.0.0.1:18765>.
2. Open **Air quality** in the sidebar. The page shows the last PM2.5, CO2, the read time and the address of the
   monitor. Leave the address empty to find it through mDNS (`_airgradient._tcp`), or type its IP and press Save.
3. The PC voice is on by default at 80 %. Use **Speak the air quality alerts** to turn it off or on, and the
   slider for the volume. The OpenBridge process speaks on this PC, not the browser tab: you can close the page
   and the alerts still play. The PC voice follows the
   interface language (FR / EN in the top bar), and the PC remembers the last language for alerts with the page
   closed; there is no second voice-language setting. The **Mute voice** button at the top of the page cuts the
   voice at any time and stops the sentence that is playing; press it again to turn the voice back on. While the
   voice is on, the same mute is in the app top bar, so an alert can be stopped from any page. Only one OpenBridge
   process speaks on a PC: a second server reports that another process has the voice instead of talking over it,
   every server reads the saved settings before the next sentence, and a server muted in the page releases the
   speaker so another one can take it. The settings file has its own lock: a mute and a volume change sent to two
   servers at the same time cannot erase each other. The status line names the engine: **Piper**, a local neural
   voice, or **Windows voice** only as a fallback when Piper is unavailable.
4. Press **Test PM2.5**, **Test CO2 1500** or **Test CO2 1800**. Each button plays the exact sentence with fixed
   sample values through the PC player. The test is labelled TEST: it never replaces the live reading and never
   touches the device. The voice starts with the word "Test", and the values are the same fixed samples shown in
   the page table, so a test number is never mistaken for a measurement.
5. In **Ask about the air**, type a question such as `Quelle est la qualité de l'air ?` or press an example.
   The answer appears in words, without numbers, and is said if the voice and automatic announcements are on;
   **Listen** says it again.
6. Close the page whenever you want. Alerts are still spoken by the OpenBridge process while it runs, with no
   browser open; the phone also speaks while the Companion runs.

For an end-to-end check, run `python scripts/verify/airquality_ask_bench.py --port 18765` while OpenBridge runs.
The [bench script](../scripts/verify/airquality_ask_bench.py) asks the same 100 questions as the unit test,
through the local API, in French and English, and prints the intent, language, level and answer of each one.
Both read one list, `src/airquality_phrases.py`, so the two corpora cannot drift apart. The bench fails when an
answer gives the wrong intent or language, shows a number the question did not ask for, or has no reading behind
it (monitor offline or reading too old); it exits 2 when OpenBridge cannot be reached. It only reads: nothing is
written to the monitor.

## Voices

The PC uses **Piper**, a small neural model that runs on the CPU, with one voice per language:
`fr_FR-siwis-medium` (61 MB) and `en_US-amy-medium` (63 MB). They live in
`%LOCALAPPDATA%/OpenBridge/tts/voices` (Linux: `~/.local/share/OpenBridge/tts/voices`). The English voice is
installed from the page with one button; nothing is downloaded without that press.

The PC player uses the PC speaker, not the browser: Windows plays through `winsound`, macOS through `afplay`,
Linux through `paplay`, `aplay` or `ffplay`. If no output is found, the page says so and the phone alerts still
work. The volume is a software volume on the generated WAV, not the system mixer.

The PC speaks in the interface language: switch FR / EN in the top bar. The last choice is saved on the PC
(`voice.json`), so an alert with the page closed uses the same language. The paired phone keeps its own language
setting, independent of the PC. If Piper is not installed, Windows speech (SAPI: Hortense in French, Zira in
English) speaks the sentence. Generated audio is cached in `%LOCALAPPDATA%/OpenBridge/tts/cache`, so a repeated
sentence starts at once. No voice service is called: synthesis happens on this PC.

## On Android

The paired Companion speaks the sentence the PC sends, over the signed relay channel (`say` op). Its own
**Settings → Air quality voice** card holds the on/off switch, the volume and the language (Auto, Français,
English) plus a test button. The phone uses the Android speech engine already installed, so nothing is downloaded.
Requires Companion **0.38.0** or newer; older Companions answer `unknown op` and the PC simply keeps its own voice.

## API

| Route | What it does |
| :--- | :--- |
| `GET /api/airquality` | Last reading, alerts, threshold examples, settings and voice status. |
| `POST /api/airquality/read` | Read the monitor now (blocking, bounded to 5 s). |
| `POST /api/airquality/settings` | `host`, `enabled`, `poll_s`, `repeat_s` (300 to 3600 s), `phone_alerts`. |
| `POST /api/airquality/test` | `scenario: pm25 \| co2 \| co2_danger`: fixed sample sentence, `simulated: true`. |
| `POST /api/airquality/ask` | `text` (1 to 300 characters), optional language hint: intent, plain answer and spoken form. |
| `GET /api/voice` | PC player: on/off, automatic alerts, volume, language, audio output, last sentence. |
| `POST /api/voice/settings` | `enabled`, `auto`, `volume` (0 to 100), `lang: fr \| en`: saved on the PC. |
| `POST /api/voice/say` | `text` and `lang`: the PC player says the sentence now (test, answer, confirmation). |
| `POST /api/voice/stop` | Stops the sentence that is playing and drops the queued ones (the mute button). |
| `POST /api/tts` | `text` and `lang`: returns a WAV file (`audio/wav`) from the local voice. |
| `GET /api/tts/status` | Installed voices, engine per language, cache size. |
| `POST /api/tts/install` | `lang: fr \| en`: download that Piper voice (explicit owner press). The configured language's voice also installs itself automatically at startup (detected from the PC language, with retries), so a fresh PC speaks its own language with nothing to press. |

Every POST needs the page's CSRF token and the exact origin. Settings and readings stay on this PC.

## Limits

- One monitor per OpenBridge instance.
- OpenBridge must run on the PC, with an audio output; the browser page may be closed. The phone speaks while
  the Companion runs.
- Piper is clear and light, not a studio voice. The slider changes the alert voice only, not the Windows mixer.
- There is no long-term air quality log yet: the page shows the last reading.
