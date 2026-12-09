"""Render the social preview HTML to the 1280x640 PNGs used by the site."""
import argparse
import shutil
from pathlib import Path

from asset_stamp import stamp_png

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'site' / 'social.html'
OUT = ROOT / 'site' / 'social-preview.png'
REPO_OUT = ROOT / 'docs' / 'assets' / 'readme' / 'social-preview.png'


def render(source=SOURCE, out=OUT, repo_out=REPO_OUT):
    from playwright.sync_api import sync_playwright

    source = Path(source).resolve()
    out = Path(out).resolve()
    if not source.exists():
        raise SystemExit('missing %s' % source)
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={'width': 1280, 'height': 640},
                                device_scale_factor=1)
        page.goto(source.as_uri(), wait_until='load')
        page.evaluate('document.fonts.ready')
        page.screenshot(path=str(out), clip={'x': 0, 'y': 0,
                                             'width': 1280, 'height': 640})
        browser.close()
    stamp_png(out, source)
    if repo_out:
        repo_out = Path(repo_out)
        repo_out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(out, repo_out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', default=str(SOURCE))
    ap.add_argument('--out', default=str(OUT))
    ap.add_argument('--repo-out', default=str(REPO_OUT))
    args = ap.parse_args(argv)
    out = render(args.source, args.out, args.repo_out)
    print('social preview written to %s' % out)
    if args.repo_out:
        print('repository social preview written to %s' % args.repo_out)


if __name__ == '__main__':
    main()
