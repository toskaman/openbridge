"""Check that the social preview PNG matches its HTML source."""
import sys
from pathlib import Path

from asset_stamp import PNG_KEY, digest, png_text

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PNG = ROOT / 'site' / 'social-preview.png'
DEFAULT_SOURCE = ROOT / 'site' / 'social.html'


def check(png=DEFAULT_PNG, source=DEFAULT_SOURCE):
    png = Path(png)
    source = Path(source)
    data = png.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('social preview is not a PNG')
    if int.from_bytes(data[16:20], 'big') != 1280 or int.from_bytes(data[20:24], 'big') != 640:
        raise ValueError('social preview must be 1280x640')
    stamped = png_text(png, PNG_KEY)
    if stamped != digest(source):
        raise ValueError('social preview is stale: regenerate it from %s' % source)
    print('social preview matches %s' % source)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    check(Path(args[0]) if args else DEFAULT_PNG)
    return 0


if __name__ == '__main__':
    sys.exit(main())
