# Magedok (MageCube-160B) on W6 — intake 21 Dec 2026

Live intake executed on PC2/W6 (`PC-MO9NGSS`, `DESKTOP-MO9NGSS`) through the
BridgeWindows agent. Contrary to the initial report, the monitor is attached
to **W6**, not PC1 — evidence below is from W6 itself.

## Identity (EDID, `DISPLAY\RTK0081`)

- Manufacturer/model: `RTK0081`, descriptor name `MageCube-160B`
- Serial: blank (no serial descriptor) · Manufacture: 2024, week 54
- Physical size: 42 × 26 cm · Gamma: 2.2
- Preferred timing (descriptor 1): **2560×1600 @ 120.0 Hz**
  (pixel clock 565.32 MHz, htotal 2720, vtotal 1732)
- Second timing: 2560×1440 @ 120.0 Hz (497.76 MHz, 2720×1525)
- Range limits: vertical 60–120 Hz, horizontal 96–192 kHz, max pixel clock 680 MHz

## Current mode (`EnumDisplaySettingsW`, correct DEVMODEW layout, 220 bytes)

- Current: **2560×1600 @ 59 Hz, 32 bpp**, orientation 0, position (0,0)
  (59 Hz report = 59.94 Hz nominal; a 60 Hz mode is also enumerated)
- 64 modes enumerated; top modes: 2560×1600@60/59, 2560×1440@60/59,
  2048×1536@60/59, 1920×1440@60/59 (all 32 bpp)
- Note: the panel is 120 Hz-capable per EDID but currently driven at 59/60 Hz.
  No mode change was requested or applied.

## Windows display state (W6)

- Active display `DISPLAY1`: logical bounds 1707×1067 at 150% scaling (144 DPI)
  → physical 2560×1600 native. Consistent with the current mode above.

## Power-cycle counter-proof (sent, acknowledged)

- `DISPLAYCONFIG` power `SET` → SUCCESS
- `WM_SYSCOMMAND / SC_MONITORPOWER -1` → sent (TRUE)

## Screenshot proof

`E:\VMTests\logs\magedok_pc2.png` (1707×1067 logical, captured via the agent
`gui.screenshot` IPC): the W6 desktop with the Bridge Agent window
`PC-MO9NGSS v4.0.0 · x64 · Windows`, status CONNECTED / EXCHANGING,
linked to the master, session 39m45s — i.e. the Magedok *is* W6's live display.

## Outstanding

> Follow-up on 30 Dec 2026: dashboard projection, resolution, rotation and the Linux virtual machine checks are in the
> [30 December record](magedok-linux-vm-30dec.md). 120 Hz was refused by the W6 graphics driver.

- HUD projection test on this panel (OpenBridge overlay at native resolution)
- Linux display-stack test (mode/DPI behaviour under Wayland/X11) — VM chantier
- Optional: switch current mode to 120 Hz and re-enumerate (user decision)
