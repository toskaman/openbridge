# Design

One identity, four surfaces: the public site, the PC application, the Capability Forge workspace and the README.
This page says which colours, fonts, badges and images to use, so a new page looks like the rest without guesswork.

## Palette

Dark is the product identity. The application and the site share the same values.

| Role | Token | Value | Use |
|---|---|---|---|
| Page background | `--bg` | `#070b1a` | every page |
| Panel | `--surface` | `#0d1330` | cards, panels |
| Raised panel | `--surface-2` | `#111a3d` | rows, hover |
| Line | `--line` | `#24305e` | borders, separators |
| Text | `--text` | `#e8eefc` | body and titles |
| Secondary text | `--text-2` | `#c3d0e8` | labels, help |
| Muted text | `--muted` | `#9fb3d9` | captions, metadata |
| Teal (brand) | `--teal` | `#2dd4bf` | brand, primary action |
| Mint (accent) | `--cyan` | `#7cf3e1` | links, focus, highlights |
| Green | `--ok` | `#34d399` | verified, done |
| Violet | `--violet` | `#8b5cf6` | simulated data, Meta |
| Amber | `--warn` | `#fbbf24` | waiting, permission needed |
| Red | `--bad` | `#f87171` | refused, failed |

Colour never carries a state alone. Every green, amber or red mark also has a word next to it.

## Typography

- Page titles (`h1`, hero, brand): **Bricolage Grotesque** (`--display`). Weight 700, letter-spacing between -0.02em and -0.035em.
- Section titles (`h2`, `h3`) and all text: **Instrument Sans** (`--font`). Body 14–15 px, line height 1.55–1.6.
- Code and technical labels: the system monospace stack (`--mono`).

Both web fonts are local `.woff2` files, with their OFL licence next to them:

- site: `site/fonts/`, declared in `site/css/site.css`;
- application: `src/ui/fonts/`, declared in `src/ui/theme/app.css`, served at `/fonts/…` (routes in `src/server.py`);
- Forge: `src/ui/theme/tokens.css` uses the same two files.

Do not add a font that only exists on one system. The page must look the same on Windows, Linux and macOS.

## Title scale

| Level | Size | Where |
|---|---|---|
| Page title | `clamp(25px, 2.3vw, 32px)` | one `h1` per view |
| Home hero | `clamp(30px, 3.2vw, 42px)` | `.hero h1`, `.ask-hero h1` only |
| Section | 17 px | `h2` |
| Sub-section | 14 px | `h3` |

The values live in `src/ui/theme/appearance.css` (`--ob-h1`, `--ob-h2`, `--ob-h3`). Do not set a title size in a view.

## Themes

- The application opens in the dark theme.
- **Settings → Appearance** offers **Dark** and **Light**. The choice is kept in this browser only (`localStorage` key `ob.theme`), never on the server.
- The light theme reuses the old cream paper (`#f3f0e9`) with the same accent roles. Both themes are defined in `src/ui/theme/appearance.css`; components use the tokens, so a new surface works in both. The few literal colours left in the older shell (`workspace_v2.css`) were moved to tokens in December 2026.

## Badges

- **SIMULATED**: violet pill, uppercase, 11 px, letter-spacing 0.08em.
  Markup: `.tag.sim` in the application, `.tag-sim` on the site. Same words, same shape.
- **TEST**: amber pill (`.tag.warn`).
- **Verified**: teal text on the teal-soft background (`.tag.ok`).

## Logo

`docs/assets/brand/mark.svg` is the canonical mark: the blue **OB** monogram (`#1F4DDA`) on a transparent
background, drawn in a 64 × 64 box where the mark takes 87.5 % of the width. It ships in the Windows bundle
(`docs` is copied) and the site build copies it to `assets/brand/`.

On a dark surface the mark uses a lighter blue, `#5579E7` (`docs/assets/brand/mark-on-dark.svg`: same drawing,
one colour). `#1F4DDA` on a dark background gives 2.9:1, just under the 3:1 floor for a graphic; `#5579E7` gives
4.9:1 on the site night `#070b1a` and 4.8:1 on the Companion navy `#0B1020`. Light surfaces (README, documents,
light theme) keep `#1F4DDA`, which gives 6.7:1 on white. Use the light variant on any colour darker than the mark.

Four files make the brand set:

- `mark.svg` — the master, a vector, sharp at every size. Light surfaces use this one.
- `mark-on-dark.svg` — the same path in `#5579E7`, for dark surfaces: site header, social preview, partner brief,
  app shell, Forge shell.
- `mark.png` — the same drawing at 1024 × 1024, transparent, saved without loss (PNG, no quality setting to lose).
- `docs/archive/mark-source.webp` — the supplied artwork the vector was traced from, kept for provenance and never
  served (the site build copies `docs/assets/` only).

It is the site favicon, the site header mark, the social preview, the partner brief and the README image. The
application draws the same path inline (`src/ui/index.html`, in the dark-surface blue) so the mark ships inside
the packaged app without an extra request, and `scripts/site/build_readme_art.py` reads the same SVG for the
generated logo files, so there is one drawing, not five.

The Companion launcher icon, round icon, adaptive foreground and TV banner come from `mark.png` too:
`dev/make_companion_icon.py` crops the ink, tints it `#5579E7` and centres it on the navy `#0B1020` gradient.
That script draws the launcher assets only; the in-app VoiceOrb keeps its sphere. The old teal bridge tile is gone; the teal accent stays
on badges, buttons and partner cards.

## Screenshots

README clips use one frame: 600 × 1066, background `#0b1020`, image inside 552 × 981, radius 22, 1 px border,
soft shadow. The frames are deterministic. Regenerate and check them with:

```sh
python dev/build_readme_frames.py          # rebuild every frame
python dev/build_readme_frames.py --check  # rebuild in memory and compare each SHA-256
python dev/capture_readme_editor.py        # recapture the Add a button dialog, then rebuild its frame
python dev/check_readme_media.py           # check the phone clips and posters (no generator)
```

The six demo clips are phone footage of the real devices, and the two posters are stills from the
YouTube videos. No script can film or draw them again. `check_readme_media.py` locks their SHA-256,
so an accidental edit fails the check. A new recording needs a new hash in that file.

## Changing the styles

`src/ui/style.css` and `src/forge/ui/forge.css` are generated. Edit the sources in `src/ui/theme/`, then run:

```sh
python -m dev.build_web_theme
```

CI checks that the generated files match the sources.
