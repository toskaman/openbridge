# Device names in typed orders: real phone run (28-Nov-2026)

Phone: Blackview BV9300 Pro (Android 13), Companion 0.16.0, paired. PC: Windows, `python -m src.server` from branch
`feat/device-names`. Two computers found by discovery were renamed on the PC: `DESKTOP-38SCKI9` -> **PC1** (alias
"Bureau", "voice orders allowed", no MAC address entered) and `DESKTOP-8VNCLHU` -> **PC2** (orders not allowed).

| Typed on the phone | PC drain log | Phone shows | |
|---|---|---|---|
| `demarre le PC2` | `resolved: Démarrer PC2` | "Démarrer PC2" | understood, **not run** (orders not allowed for PC2) |
| `demarre le PC2demarre le pc un` (field not cleared) | `needs_clarification: Lequel : PC1, PC2 ?` | "Lequel : PC1, PC2 ?" | two names in one line: it asks instead of guessing |
| `demarre le pc un` | `escalation_required` | PC1 + the missing MAC address | number word read as 1; order **run** through approve/execute; the Wake-on-LAN primitive refused because no MAC was entered |

The third line was first shown with the raw error code (`not_configured: enter its mac address…`); it is now a
plain sentence in the screen's language ("PC1: ajoutez son adresse MAC dans Renommer sur le PC pour le démarrer"),
covered by `test_a_pc_without_its_mac_says_what_to_do`. The same discovery listed the paired phone once (the mDNS
announcement folded into the adb entry).

<p align="center"><img src="frames-28nov-names/01-typed-demarre-le-pc2.jpg" width="360" alt="Phone: Démarrer PC2">
<img src="frames-28nov-names/02-two-names-ask-which-one.jpg" width="360" alt="Phone: Lequel : PC1, PC2 ?"></p>

Not covered: a real Wake-on-LAN start (needs the owner's MAC and a powered-off PC), a Home Assistant power strip
("port USB lampe": unit-tested with a fake Home Assistant runner), voice instead of typing.
