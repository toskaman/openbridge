"""Build the uniform README screenshot frames from the committed sources in docs/assets/readme.

The frames are deterministic: with no argument, rebuild every frame in place.
With --check, rebuild each frame in memory and compare its SHA-256 with the
committed file. Nothing is written, and a difference exits with status 1.
"""
import argparse
import hashlib
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'docs' / 'assets' / 'readme'

CANVAS = (600, 1066)
CARD_BOX = (552, 981)
RADIUS = 22
BORDER = 1
BORDER_RGBA = (127, 139, 170, 115)
BG = (11, 16, 32)
SHADOW_ALPHA = 110
SHADOW_BLUR = 26
SHADOW_OFFSET = 12
SS = 2  # supersample factor for clean rounded corners and the 1 px border


def compose(src):
    """Return the framed 600 x 1066 image for one source image."""
    w, h = src.size
    box_w, box_h = CARD_BOX[0] * SS, CARD_BOX[1] * SS
    scale = min(box_w / w, box_h / h, 3 * SS)
    size = (max(2, round(w * scale)), max(2, round(h * scale)))

    card = src.resize(size, Image.LANCZOS)
    cw, ch = card.size
    canvas_w, canvas_h = CANVAS[0] * SS, CANVAS[1] * SS
    x0, y0 = (canvas_w - cw) // 2, (canvas_h - ch) // 2
    x1, y1 = x0 + cw, y0 + ch

    # Fill the frame with a blurred, darkened copy of the source, so a square or 4:3 clip
    # keeps a full 9:16 card instead of two empty bands.
    cover = max(canvas_w / w, canvas_h / h)
    bw, bh = max(1, round(w * cover)), max(1, round(h * cover))
    fill = src.resize((bw, bh), Image.LANCZOS).filter(ImageFilter.GaussianBlur(24 * SS))
    canvas = Image.new('RGB', (canvas_w, canvas_h), BG)
    canvas.paste(fill, ((canvas_w - bw) // 2, (canvas_h - bh) // 2))
    veil = Image.new('RGBA', canvas.size, (*BG, 170))
    canvas = Image.alpha_composite(canvas.convert('RGBA'), veil).convert('RGB')

    shadow = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [x0, y0 + SHADOW_OFFSET * SS, x1, y1 + SHADOW_OFFSET * SS],
        radius=RADIUS * SS, fill=(0, 0, 0, SHADOW_ALPHA))
    shadow = shadow.filter(ImageFilter.GaussianBlur(SHADOW_BLUR / 2 * SS))
    canvas.paste(shadow, (0, 0), shadow)

    mask = Image.new('L', (cw, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, cw - 1, ch - 1], radius=RADIUS * SS, fill=255)
    canvas.paste(card, (x0, y0), mask)

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle([x0, y0, x1 - 1, y1 - 1], radius=RADIUS * SS,
                           outline=BORDER_RGBA, width=BORDER * SS)

    return canvas.resize(CANVAS, Image.LANCZOS).convert('RGB')


def render(src_name):
    """Return the framed image for one clip in docs/assets/readme."""
    return compose(Image.open(SRC / src_name).convert('RGB'))


def encode(image):
    """Encode one frame exactly as frame() writes it."""
    buf = io.BytesIO()
    image.save(buf, 'WEBP', quality=88, method=6)
    return buf.getvalue()


def frame(src_name, out_name):
    out = render(src_name)
    path = SRC / out_name
    path.write_bytes(encode(out))
    check = Image.open(path)
    assert check.size == CANVAS, (out_name, check.size)
    print(f'{path.relative_to(ROOT)}  {check.size[0]}x{check.size[1]}  {path.stat().st_size} bytes  mode={check.mode}')
    return path


FRAMES = [
    ('demo-tv-vacuum.webp', 'frame-tv.webp'),
    ('demo-watch-creates-tv-controls.webp', 'frame-watch.webp'),
    ('demo-refused.webp', 'frame-refused.webp'),
    ('demo-watch-companion.webp', 'frame-companion.webp'),
    ('demo-return-to-dock.webp', 'frame-dock.webp'),
    ('demo-watch-remove-buttons.webp', 'frame-remove.webp'),
    ('custom-controls-editor.webp', 'frame-editor.webp'),
]


def check():
    """Compare every committed frame with a fresh rebuild. Return the failure count."""
    failed = 0
    for src_name, out_name in FRAMES:
        source = SRC / src_name
        if not source.is_file():
            print(f'MISSING  {src_name}  (needed by {out_name})')
            failed += 1
            continue
        path = SRC / out_name
        if not path.is_file():
            print(f'MISSING  {out_name}  (run python dev/build_readme_frames.py)')
            failed += 1
            continue
        want = hashlib.sha256(encode(render(src_name))).hexdigest()
        have = hashlib.sha256(path.read_bytes()).hexdigest()
        if want == have:
            print(f'OK    {out_name:22} {have[:12]}  from {src_name}')
        else:
            print(f'DIFF  {out_name:22} committed {have[:12]}  rebuilt {want[:12]}')
            failed += 1
    return failed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true',
                    help='rebuild in memory and compare each frame with the committed WebP')
    args = ap.parse_args(argv)
    if args.check:
        failed = check()
        if failed:
            print(f'{failed} frame(s) do not match. Run python dev/build_readme_frames.py to rebuild.')
            return 1
        print('All frames match their committed files.')
        return 0
    for src_name, out_name in FRAMES:
        frame(src_name, out_name)
    return 0


if __name__ == '__main__':
    sys.exit(main())
