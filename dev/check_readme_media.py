"""Check the README media that no script can recreate.

The six demo clips are phone footage of the real robot vacuum, TV and watch.
The demo poster is a still from the demo video. The film poster is a design
built on a frame of the film, by tools/make_film_poster.html in the film
project. This check locks their bytes: an accidental edit shows as CHANGED.

After a new phone recording, replace the file and update its hash below.

    python dev/check_readme_media.py

The framed images built from these clips are checked by
`python dev/build_readme_frames.py --check`.
"""
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dev.build_readme_frames import SRC

MEDIA = {
    # Phone clips. The README shows three of them, and all six feed the frames.
    'demo-tv-vacuum.webp': 'e8afb2051804a3e11ce85f744d8caff4eceb6df52263ed9c7591e53817bbad3a',
    'demo-watch-creates-tv-controls.webp': '06fff01dca370d8468479f64e60a2c824c8106f3aee75957c50facf280688922',
    'demo-refused.webp': '369691509a67b42d9b5bf48cbdbc573eaec56054ad575be79c5eb7fb6f1f77cd',
    'demo-watch-companion.webp': 'dc7b9769266f1631f20841362ac54bf220f6a7b849055054a7dc534d5ce9c1ae',
    'demo-return-to-dock.webp': '8084803d5481179b2a6ac568e1734f3d86d11d5f1c1b36facdc20ee06aaa7689',
    'demo-watch-remove-buttons.webp': '9bac26d8a6bb6c1bb905988ba044d13f3a588dd5043ad34fa00b6b7807f9abe7',
    # Video posters.
    'film-poster.jpg': '6a9c5d2043beb6bc2d3ecff4234b2bcbde01d0cfeda669ff495b89da13f71686',
    'demo-poster.jpg': '4c76283cbfa13e85e0e8d7c11cfaaf153f5f485e978822aa9773a0860c4ea3cc',
}


def check():
    """Compare each recorded hash with the file. Return the failure count."""
    failed = 0
    for name, want in MEDIA.items():
        path = SRC / name
        if not path.is_file():
            print(f'MISSING  {name}  (phone footage or poster; restore it)')
            failed += 1
            continue
        have = hashlib.sha256(path.read_bytes()).hexdigest()
        if have == want:
            print(f'OK       {name:36} {have[:12]}')
        else:
            print(f'CHANGED  {name:36} {want[:12]} -> {have[:12]}')
            print('  No script can recreate this file. If you re-filmed it on purpose,')
            print(f"  set '{name}': '{have}' in MEDIA.")
            failed += 1
    return failed


def main():
    failed = check()
    if failed:
        print(f'{failed} file(s) missing or changed. The README media need a new recording or poster.')
        return 1
    print('All README media match their recorded hashes.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
