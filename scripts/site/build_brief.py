"""Render the generated partner brief HTML to PDF with Playwright.

Use the full build for the deployable site:

    python scripts/site/build_assets.py --out _site

Playwright and Chromium are development tools, not runtime dependencies.
"""
import argparse
from pathlib import Path

from asset_stamp import stamp_pdf

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'site' / 'brief.html'


def render(site_dir, out, source=SOURCE):
    from playwright.sync_api import sync_playwright

    brief = (Path(site_dir) / 'brief.html').resolve()
    out = Path(out).resolve()
    if not brief.exists():
        raise SystemExit('missing %s; build the site first' % brief)
    if '{{evidence.' in brief.read_text(encoding='utf-8'):
        raise SystemExit('%s still contains evidence tokens' % brief)
    out.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.goto(brief.as_uri(), wait_until='load')
        page.pdf(path=str(out), format='A4', print_background=True,
                 prefer_css_page_size=True,
                 margin={'top': '0', 'bottom': '0', 'left': '0', 'right': '0'})
        browser.close()
    stamp_pdf(out, source)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--site', default='_site')
    ap.add_argument('--out', default='site/OpenBridge-Partner-Brief.pdf')
    ap.add_argument('--source', default=str(SOURCE))
    args = ap.parse_args(argv)
    out = render(args.site, args.out)
    print('brief written to %s' % out)


if __name__ == '__main__':
    main()
