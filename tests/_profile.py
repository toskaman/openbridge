"""Give the test process its own OpenBridge profile.

Importing this module points %LOCALAPPDATA% at an empty temporary folder. Without it, a test that builds a server and
forgets one of its paths reads or writes the profile of the person who runs the suite: fake orders were found in a real
`runtime-state.json`. Test packages import it from their `__init__.py`, so it is in place before any test runs.
"""
import atexit
import os
import shutil
import tempfile

REAL = os.environ.get('LOCALAPPDATA')
FOLDER = tempfile.mkdtemp(prefix='openbridge-tests-')
os.environ['LOCALAPPDATA'] = FOLDER
os.environ['OPENBRIDGE_VOICE_DOWNLOAD'] = '0'       # an empty profile has no voice: never fetch 63 MB for a test
if REAL:
    # Playwright keeps its browsers in the real profile.
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', os.path.join(REAL, 'ms-playwright'))
atexit.register(shutil.rmtree, FOLDER, ignore_errors=True)
