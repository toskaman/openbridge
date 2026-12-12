"""Regenerate the site's home-screen icons from the brand mark.

`docs/assets/brand/mark.png` (1024 px) becomes `mark-180.png` (iOS), `mark-192.png`
and `mark-512.png` (web manifest), on the site colour with room around the monogram.
The icons are committed; this script is how they are made again.

    python -m dev.build_brand_icons --check      # what dev.check_all runs
    python -m dev.build_brand_icons              # rewrite the three files

Needs Pillow. Without it, --check prints SKIP and passes: CI installs Pillow only
for the HUD job, and an optional tool must not fail a gate.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / 'docs' / 'assets' / 'brand'
SOURCE = BRAND / 'mark.png'
SIZES = (180, 192, 512)
BACKGROUND = (7, 11, 26)                 # site theme-color #070b1a
INSET = 0.72                             # share of the square covered by the mark


def paths():
    return [(size, BRAND / ('mark-%d.png' % size)) for size in SIZES]


def write():
    from PIL import Image
    mark = Image.open(SOURCE).convert('RGBA')
    for size, out in paths():
        canvas = Image.new('RGBA', (size, size), BACKGROUND + (255,))
        inner = int(size * INSET)
        canvas.alpha_composite(mark.resize((inner, inner), Image.LANCZOS),
                               ((size - inner) // 2, (size - inner) // 2))
        canvas.convert('RGB').save(out, 'PNG', optimize=True)
        print('%s  %d bytes' % (out.relative_to(ROOT), out.stat().st_size))


def check():
    """Square RGB PNG of the right size for each icon. Returns the failure count."""
    try:
        from PIL import Image
    except ImportError:
        print('SKIP  Pillow is not installed, site icons not checked')
        return 0
    failed = 0
    for size, path in paths():
        if not path.is_file():
            print('MISSING  %s  (run python -m dev.build_brand_icons)' % path.relative_to(ROOT))
            failed += 1
            continue
        with Image.open(path) as image:
            if image.size != (size, size) or image.mode != 'RGB':
                print('WRONG    %s  %s %s, expected %dx%d RGB'
                      % (path.relative_to(ROOT), image.size, image.mode, size, size))
                failed += 1
            else:
                print('OK       %s  %dx%d' % (path.relative_to(ROOT), size, size))
    return failed


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in ([], ['--check']):
        print('usage: python -m dev.build_brand_icons [--check]')
        return 2
    if args:
        return 1 if check() else 0
    write()
    print('site icons written')
    return 0


if __name__ == '__main__':
    sys.exit(main())
