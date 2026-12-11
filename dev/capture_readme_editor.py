"""Capture the README Add a button dialog in the light theme and rebuild its frame.

The demo editor has the same devices as the README image: Living room TV and Robot
vacuum. This script starts an ephemeral OpenBridge server, opens the demo editor,
picks the robot vacuum and "Go back to the dock", captures the full dialog, composes
the 600 x 1066 light-theme asset to docs/assets/readme/custom-controls-editor.webp,
then calls the existing frame builder to regenerate docs/assets/readme/frame-editor.webp.

Run from the repository root:

    python dev/capture_readme_editor.py

Needs Pillow (the `hud` extra) and the development dependencies:

    python -m pip install -e ".[hud]" --group dev
    python -m playwright install chromium
"""
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image, ImageFilter
from playwright.sync_api import expect, sync_playwright

from dev.build_readme_frames import SRC, frame
from src.server import create_server
from tests.e2e import _browser
from tests.e2e._server import running

ASSET = 'custom-controls-editor.webp'
FRAMED = 'frame-editor.webp'
EMPTY_SNAPSHOT = {
    'schema_version': 1,
    'status': 'OK',
    'providers': {},
    'devices': [],
    'links': [],
    'possible_duplicates': [],
}
EMPTY_PROFILES = {
    'screens': {},
    'bindable_skills': [],
    'max_buttons': 32,
    'max_buttons_legacy': 12,
    'max_profiles': 16,
    'look': {},
}


def main():
    with running(create_server(0)) as server:
        url = f'http://127.0.0.1:{server.server_port}/'
        with sync_playwright() as playwright:
            browser = _browser.launch(playwright, channel='chromium')
            try:
                context = browser.new_context(
                    viewport={'width': 600, 'height': 1250},
                    locale='en-US',
                    device_scale_factor=1,
                )
                context.add_init_script(
                    "try { localStorage.setItem('ob.theme', 'light'); } catch (e) {}")
                page = context.new_page()
                page.route('**/api/fabric*', lambda route: route.fulfill(json=EMPTY_SNAPSHOT))
                page.route('**/api/v2/routes*', lambda route: route.fulfill(json={'routes': []}))
                page.route('**/api/v2/skills*', lambda route: route.fulfill(json={'skills': []}))
                page.route('**/api/v2/control_profiles*',
                           lambda route: route.fulfill(json=EMPTY_PROFILES))

                page.goto(url + '#/controls', wait_until='networkidle')
                page.get_by_role('button', name='Try the editor with a demo watch').click()
                page.locator('.cx-add').click()

                dialog = page.locator('dialog.cx-editor')
                expect(dialog).to_be_visible()
                expect(dialog.get_by_text('Add a button', exact=True)).to_be_visible()
                dialog.get_by_role('button', name='Robot vacuum', exact=True).click()
                dialog.get_by_role('button', name='Send a cleaning command', exact=True).click()
                dialog.get_by_text('Go back to the dock', exact=True).click()

                expect(dialog.get_by_label('Text on the button', exact=True)).to_have_value('Back to dock')
                expect(dialog.get_by_label('Section', exact=True)).to_have_attribute('placeholder', 'Robot vacuum')
                expect(dialog.get_by_label('Page (tab)', exact=True)).to_have_attribute('placeholder', 'Optional, e.g. TV')
                expect(dialog.get_by_text('Type and look').first).to_be_visible()
                expect(dialog.get_by_role('button', name='Add button', exact=True)).to_be_visible()

                # The editor body scrolls at this height; show the whole dialog for the capture.
                page.evaluate("""() => {
                  const editor = document.querySelector('dialog.cx-editor');
                  if (!editor) return;
                  editor.style.setProperty('max-height', 'none', 'important');
                  const body = editor.querySelector('.cx-editor-body');
                  if (body) {
                    body.style.setProperty('max-height', 'none', 'important');
                    body.style.setProperty('overflow', 'visible', 'important');
                  }
                }""")
                # The click can scroll the demo page; the README image keeps the top of the page behind the modal.
                page.evaluate('window.scrollTo(0, 0)')
                page.wait_for_timeout(150)

                with tempfile.TemporaryDirectory() as tmp:
                    png = Path(tmp) / 'capture.png'
                    page.screenshot(path=str(png))
                    capture = Image.open(png).convert('RGB')
                    if capture.size != (600, 1250):
                        raise SystemExit(f'unexpected capture size: {capture.size}')
                    # The full dialog is taller than 1066 px at 600 px wide. Scale the page
                    # uniformly, then fill the side bands with a blurred copy, so the README
                    # asset keeps its 600 x 1066 format and shows the whole Type and look section.
                    scaled = capture.resize((round(600 * 1066 / 1250), 1066), Image.LANCZOS)
                    canvas = Image.new('RGB', (600, 1066), (243, 240, 233))
                    fill = scaled.resize((600, round(1066 * 600 / scaled.width)), Image.LANCZOS)
                    canvas.paste(fill.filter(ImageFilter.GaussianBlur(24)),
                                 (0, (1066 - fill.height) // 2))
                    canvas.paste(scaled, ((600 - scaled.width) // 2, 0))
                    canvas.save(SRC / ASSET, 'WEBP', quality=88, method=6)
                frame(ASSET, FRAMED)
            finally:
                browser.close()
    print(f'Captured {SRC / ASSET} and rebuilt {SRC / FRAMED}.')


if __name__ == '__main__':
    main()
