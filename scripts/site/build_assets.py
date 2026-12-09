"""Build the site, then render its PDF and social preview from HTML."""
import argparse
import shutil
from pathlib import Path

import build_brief
import build_site
import build_social

ROOT = Path(__file__).resolve().parents[2]
REPO_SOCIAL = ROOT / 'docs' / 'assets' / 'readme' / 'social-preview.png'


def build(out):
    out = build_site.build(out)
    build_brief.render(out, out / 'OpenBridge-Partner-Brief.pdf')
    social = out / 'social-preview.png'
    build_social.render(ROOT / 'site' / 'social.html', social, REPO_SOCIAL)
    # build_site copied the repository preview before it was refreshed.
    shutil.copy2(social, out / 'assets' / 'readme' / 'social-preview.png')
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', default='_site')
    args = ap.parse_args(argv)
    out = build(args.out)
    print('site and generated assets written to %s' % out)


if __name__ == '__main__':
    main()
