"""Run the FR/EN WakeGuardCheck on a disposable Android emulator (SIMULATED).

Use JDK 17, Android platform 34 and build-tools 34.0.0, as for the Companion.
After booting the API 33 AVD on port 5554, run
    python dev/stt_wake_emulator.py --serial emulator-5554
Use --build-only for offline compilation without ADB. No APK, service or audio.
"""
import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
MAIN = 'fr.openbridge.companion.WakeGuardCheck'


def build(sdk, work):
    android = sdk / 'platforms/android-34/android.jar'
    d8 = sdk / 'build-tools/34.0.0/lib/d8.jar'
    classes = work / 'classes'
    classes.mkdir()
    sources = sorted((ROOT / 'companion/android/src').rglob('*.java'))
    sources.append(ROOT / 'tests/voice/WakeGuardCheck.java')
    subprocess.run(['javac', '-encoding', 'UTF-8', '--release', '11', '-classpath',
                    android, '-d', classes, *sources], check=True)
    jar = work / 'classes.jar'
    with zipfile.ZipFile(jar, 'w') as archive:
        for path in sorted(classes.rglob('*.class')):
            archive.write(path, path.relative_to(classes).as_posix())
    subprocess.run(['java', '-cp', d8, 'com.android.tools.r8.D8', '--release',
                    '--min-api', '26', '--lib', android, '--output', work, jar], check=True)
    return work / 'classes.dex'


def run_check(sdk, serial, dex):
    if not re.fullmatch(r'emulator-[0-9]+', serial):
        raise SystemExit('Refusing non-emulator serial')
    adb = sdk / 'platform-tools' / ('adb.exe' if os.name == 'nt' else 'adb')

    def run(*args):
        return subprocess.check_output([adb, '-s', serial, *args], timeout=60,
                                       encoding='utf-8').strip()

    if run('shell', 'getprop', 'ro.kernel.qemu') != '1':
        raise SystemExit('Refusing target without ro.kernel.qemu=1')
    folder = run('shell', 'mktemp', '-d', '/data/local/tmp/wake-XXXXXXXX')
    if not re.fullmatch(r'/data/local/tmp/wake-[A-Za-z0-9]+', folder):
        raise SystemExit(f'Unexpected emulator temporary path {folder!r}')
    remote = folder + '/classes.dex'
    try:
        run('push', dex, remote)
        run('shell', 'chmod', '444', remote)
        output = run('shell', 'dalvikvm', '-cp', remote, MAIN)
        match = re.search(r'(?m)^([1-9][0-9]*) wake guard checks passed\b', output)
        if not match:
            raise SystemExit(f'Missing WakeGuardCheck result {output!r}')
        print(f'SIMULATED Android ART ({serial}) — {match[1]} wake guard checks passed')
    finally:
        run('shell', 'rm', '-f', remote)
        run('shell', 'rmdir', folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--serial', help='Explicit serial of the disposable emulator')
    mode.add_argument('--build-only', action='store_true')
    args = parser.parse_args()
    sdk = os.environ.get('ANDROID_SDK_ROOT') or os.environ.get('ANDROID_HOME')
    if not sdk:
        parser.error('Set ANDROID_SDK_ROOT or ANDROID_HOME')
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        dex = build(Path(sdk), Path(folder))
        if args.build_only:
            print(f'Compiled {dex.stat().st_size} bytes of DEX. No Android execution.')
        else:
            run_check(Path(sdk), args.serial, dex)


if __name__ == '__main__':
    main()
