"""Launcher icon and TV banner for the OpenBridge Companion: the OB monogram.

Generates (deterministic, no network):
  companion/android/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher.png
  companion/android/res/mipmap-{...}/ic_launcher_round.png
  companion/android/res/drawable/ic_launcher_foreground.png   (432px, adaptive)
  companion/android/res/drawable/tv_banner.png               (320x180, leanback)
plus mipmap-anydpi-v26/ic_launcher.xml + ic_launcher_round.xml (adaptive).

Design: the OB monogram from docs/assets/brand/mark.png, recoloured to #5579E7
(4.8:1 on the #0B1020 background, 4.1:1 on the bottom of the navy gradient), on
the same navy gradient as before. This file draws the launcher assets only: the
in-app VoiceOrb keeps its sphere.
"""
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit('PIL required: pip install pillow')

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / 'companion' / 'android' / 'res'
MARK = ROOT / 'docs' / 'assets' / 'brand' / 'mark.png'
NAVY_TOP = (11, 16, 32)          # #0B1020, the adaptive background colour
NAVY_BOT = (24, 30, 58)
BRAND = (0x55, 0x79, 0xE7)       # #5579E7, the mark on dark surfaces
CYAN = (34, 211, 238)
DENS = {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}
ICON_MARK = 0.70                 # share of the icon width taken by the monogram
ADAPTIVE_SAFE = 0.55             # the artwork stays inside the 66/108 safe zone


def lerp(a, b, t):
    return tuple(int(x + (y - x) * t) for x, y in zip(a, b))


def navy_bg(size):
    img = Image.new('RGB', (size, size))
    px = img.load()
    for y in range(size):
        c = lerp(NAVY_TOP, NAVY_BOT, y / max(1, size - 1))
        for x in range(size):
            px[x, y] = c
    return img.convert('RGBA')


def mark_image(width):
    """The monogram, cropped to its ink and tinted for dark backgrounds."""
    source = Image.open(MARK).convert('RGBA')
    alpha = source.getchannel('A')
    art = Image.new('RGBA', source.size, BRAND + (0,))
    art.putalpha(alpha)
    art = art.crop(alpha.getbbox())
    height = max(1, round(width * art.height / art.width))
    return art.resize((width, height), Image.LANCZOS)


def centred(img, art):
    img.alpha_composite(art, ((img.width - art.width) // 2, (img.height - art.height) // 2))
    return img


def legacy_icon(size):
    return centred(navy_bg(size), mark_image(round(size * ICON_MARK))).convert('RGB')


def round_icon(size):
    sq = centred(navy_bg(size), mark_image(round(size * ICON_MARK)))
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size, size], fill=255)
    sq.putalpha(mask)
    return sq


def adaptive_foreground(size=432):
    return centred(Image.new('RGBA', (size, size), (0, 0, 0, 0)),
                   mark_image(round(size * ADAPTIVE_SAFE)))


def banner():
    w, h = 320, 180
    img = Image.new('RGB', (w, h))
    px = img.load()
    for y in range(h):
        c = lerp(NAVY_TOP, NAVY_BOT, y / (h - 1))
        for x in range(w):
            px[x, y] = c
    img = img.convert('RGBA')
    art = mark_image(96)
    img.alpha_composite(art, (22, (h - art.height) // 2))
    dr = ImageDraw.Draw(img)
    try:
        size = 40
        while size > 10:
            fb = ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf', size)
            if dr.textlength('OpenBridge', font=fb) <= 178:
                break
            size -= 2
        fr = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 22)
    except OSError:
        fb = fr = ImageFont.load_default()
    dr.text((132, 56), 'OpenBridge', font=fb, fill=(255, 255, 255))
    dr.text((134, 112), 'COMPANION', font=fr, fill=CYAN)
    return img.convert('RGB')


ADAPTIVE = ('<?xml version="1.0" encoding="utf-8"?>\n'
            '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
            '    <background android:drawable="@color/ic_launcher_background" />\n'
            '    <foreground android:drawable="@drawable/ic_launcher_foreground" />\n'
            '</adaptive-icon>\n')
COLORS = ('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
          '    <color name="ic_launcher_background">#0B1020</color>\n</resources>\n')


def main():
    for d, px in DENS.items():
        m = RES / ('mipmap-%s' % d)
        m.mkdir(parents=True, exist_ok=True)
        legacy_icon(px).save(m / 'ic_launcher.png')
        round_icon(px).save(m / 'ic_launcher_round.png')
    dw = RES / 'drawable'
    dw.mkdir(parents=True, exist_ok=True)
    adaptive_foreground().save(dw / 'ic_launcher_foreground.png')
    banner().save(dw / 'tv_banner.png')
    (RES / 'values').mkdir(exist_ok=True)
    (RES / 'values' / 'colors.xml').write_text(COLORS, encoding='utf-8', newline='\n')
    anydpi = RES / 'mipmap-anydpi-v26'
    anydpi.mkdir(exist_ok=True)
    (anydpi / 'ic_launcher.xml').write_text(ADAPTIVE, encoding='utf-8', newline='\n')
    (anydpi / 'ic_launcher_round.xml').write_text(ADAPTIVE, encoding='utf-8', newline='\n')
    print('icon res written under', RES)


if __name__ == '__main__':
    main()
