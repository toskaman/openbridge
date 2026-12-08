# Name your devices, then say it

> 🇫🇷 [Lire en français](DEVICE_NAMES.fr.md)

Give any discovered device your own name and a few other names, then order it by voice or text, in French or
English, from the PC or from a Companion: **"démarre le PC1"**, **"allume le port USB lampe"**, **"turn off the
living room TV"**.

## Naming

Devices page > a device > **Rename…**

| Field | What it does |
|---|---|
| Name | Shown everywhere instead of the discovered label (which is kept and still understood). Empty = back to the discovered label. |
| Other names | Comma separated, up to 8: "PC 1, bureau", "lampe, port USB 1". |
| Run on/off orders from my Companion | Off (default): the Companion only says what it understood. On: on/off orders spoken or typed on a paired Companion run at once, through the normal pipeline (receipt, read-back, Undo). |
| Wake-on-LAN MAC (computers) | Lets "démarre le PC1" start that computer with a magic packet. Enable Wake-on-LAN in its BIOS/UEFI and network adapter. |

Two devices cannot share a name. API: `GET /api/v2/device_names`, `POST /api/v2/device_names {device_key, name?,
aliases?, voice?, wol_mac?}`. Names are stored in the runtime state file (`device_names`).

## What is understood

- Case, accents, articles and politeness are ignored: "Démarre **le** PC1 **s'il te plaît**".
- Letters and digits can be split or joined: "PC 1" = "PC1"; numbers can be words: "PC **un**", "port USB **deux**".
- Speech-to-text slips: one wrong letter in a name of 5+ characters ("lamp" for "lampe"); spelled letters
  ("pé cé un" = "PC 1", "u esse bé" = "USB"). A different **number** never matches: "port USB 2" is not "port USB 1".
- Verbs: allume, active, démarre, lance, réveille, turn on, switch on, start, wake · éteins, coupe, arrête, désactive,
  turn off, switch off, stop, shut down · ouvre/ferme (blinds) · open/close.
- A short order ("<verb> <name>") is understood at once by rules, with no AI model. A longer sentence goes to the AI
  parser, which also knows your names and aliases.
- Two names equally close: OpenBridge asks "Lequel : …?" instead of guessing.

| Device | On | Off |
|---|---|---|
| Home Assistant light, switch (USB port of a power strip, plug), fan, speaker | `home.turn_on` | `home.turn_off` |
| Home Assistant blinds | ouvre/open `home.cover_open` | ferme/close `home.cover_close` |
| Android TV | `tv_wake` | `tv_sleep` |
| Computer | `pc.wake` (Wake-on-LAN) | never by voice: approval on the PC |

Code: [`src/runtime/device_names.py`](../src/runtime/device_names.py). Tests:
[`tests/runtime/test_device_names.py`](../tests/runtime/test_device_names.py).
