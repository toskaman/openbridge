"""Injected simulated providers must not inherit the default fixture's invented device names."""
from playwright.sync_api import sync_playwright,expect
from tests.e2e import _browser
from tests.e2e._server import running
from src.forge.fixtures import manifest
from src.forge.service import MemoryProvider
from src.forge.demo_host import create_forge_server

def main():
 m=manifest();m.update(relay_id='phone-fixture',source='RELAY:phone-fixture',capability_id='phone.observations',service_id='phone-signals')
 with running(create_forge_server(0,provider=MemoryProvider(m),capability_id=m['capability_id'])) as server:
  with sync_playwright() as p:
   b=_browser.launch(p);page=b.new_page();page.goto(f'http://127.0.0.1:{server.server_port}',wait_until='networkidle')
   expect(page.locator('#relay-title')).to_have_text('Fixture relay')
   expect(page.locator('#source-pill')).to_have_text('SIMULATED FIXTURE')
   expect(page.locator('#twin-identity')).to_contain_text('phone-fixture')
   assert page.locator('#refresh-fixture').is_hidden()
   page.select_option('#planner','rules');page.locator('#plan').click();expect(page.locator('#path-state')).to_contain_text('fixture relay');assert 'simulated TV' not in page.locator('#path-state').inner_text();b.close()
 print('Injected simulated source labels passed; default TV identity not inherited.')
if __name__=='__main__':main()
