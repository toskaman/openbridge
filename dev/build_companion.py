"""Reproducible build of the OpenBridge Companion APK with the official Android SDK tools only (no Gradle, no libraries).
Signing key: generated once under %LOCALAPPDATA%/OpenBridge/companion-signing (never in Git).

    python -m dev.build_companion                       # the normal APK
    python -m dev.build_companion --software-rendering  # test build for the PICO OS 6 emulator only (docs/PICO_EMULATOR.md):
                                                        # its x86_64 image crashes hardware-accelerated third-party apps
"""
import os, shutil, subprocess, sys, zipfile, hashlib
from pathlib import Path

SDK = Path(os.environ.get('ANDROID_SDK_ROOT', os.environ.get('ANDROID_HOME', r'D:\Android\sdk')))
BT = SDK / 'build-tools' / '34.0.0'
BAT = '.bat' if os.name == 'nt' else ''      # SDK wrappers: d8/apksigner are .bat on Windows, bare ELF scripts elsewhere
EXE = '.exe' if os.name == 'nt' else ''      # aapt2/zipalign are .exe on Windows, bare ELF elsewhere
JAR = SDK / 'platforms' / 'android-34' / 'android.jar'
SRC = Path('companion/android')
# OB_BUILD_DIR: build somewhere local when the checkout sits on a network share (javac can fail writing classes there).
OUT = Path(os.environ.get('OB_BUILD_DIR', 'artifacts/companion'))


def run(*args):
    r = subprocess.run([str(a) for a in args], capture_output=True, text=True, shell=str(args[0]).endswith('.bat'))
    if r.returncode:
        sys.exit(f'FAILED {Path(str(args[0])).name}:\n{r.stdout}\n{r.stderr}')
    return r.stdout


def main(argv=None):
    software = '--software-rendering' in (sys.argv[1:] if argv is None else argv)
    shutil.rmtree(OUT, ignore_errors=True); (OUT / 'classes').mkdir(parents=True)
    manifest = SRC / 'AndroidManifest.xml'
    if software:
        text = manifest.read_text(encoding='utf-8')
        if '<application ' not in text:
            sys.exit('FAILED: no <application> tag in the manifest')
        manifest = OUT / 'AndroidManifest.xml'
        manifest.write_text(text.replace('<application ', '<application android:hardwareAccelerated="false" ', 1), encoding='utf-8')
    sources = sorted(str(p) for p in (SRC / 'src').rglob('*.java'))
    run('javac', '-encoding', 'UTF-8', '--release', '11', '-Xlint:-options', '-classpath', JAR, '-d', OUT / 'classes', *sources)
    classes = sorted((OUT / 'classes').rglob('*.class'))
    classes_jar = OUT / 'classes.jar'
    with zipfile.ZipFile(classes_jar, 'w', compression=zipfile.ZIP_STORED) as z:
        for cls_file in classes:
            z.write(cls_file, cls_file.relative_to(OUT / 'classes').as_posix())
    run(BT / ('d8' + BAT), '--release', '--min-api', '26', '--lib', JAR, '--output', OUT, classes_jar)
    res = SRC / 'res'
    link_args = ['link', '--manifest', manifest, '-I', JAR, '-o', OUT / 'base.apk']
    if res.is_dir():
        run(BT / ('aapt2' + EXE), 'compile', '--dir', res, '-o', OUT / 'res.zip')
        # -R archives get overlay treatment in build-tools 34: auto-add our base resources.
        link_args += ['-R', OUT / 'res.zip', '--auto-add-overlay']
    run(BT / ('aapt2' + EXE), *link_args)
    with zipfile.ZipFile(OUT / 'base.apk', 'a') as z:
        z.write(OUT / 'classes.dex', 'classes.dex')
        # AI on the phone (optional): libobai.so from `python -m dev.build_companion_ai`; without it the AI page says
        # the engine is not in this build and everything else works the same.
        try:
            from dev.build_companion_ai import lib_path
            ai_lib = lib_path()
        except ImportError:
            ai_lib = None
        if ai_lib is not None and ai_lib.exists():
            z.write(ai_lib, 'lib/arm64-v8a/libobai.so')
            print('AI engine included:', ai_lib, ai_lib.stat().st_size, 'bytes')
    run(BT / ('zipalign' + EXE), '-f', '-p', '4', OUT / 'base.apk', OUT / 'aligned.apk')
    keydir = Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'OpenBridge' / 'companion-signing'
    keystore = keydir / 'companion.jks'
    ks_pass_arg = None
    if os.environ.get('OPENBRIDGE_KEYSTORE'):        # release builds (CI): the owner's key, so releases update installs
        keystore = Path(os.environ['OPENBRIDGE_KEYSTORE'])
        keydir = keystore.parent
        if not keystore.exists() or not os.environ.get('OPENBRIDGE_KEYSTORE_PASS'):
            sys.exit('FAILED: OPENBRIDGE_KEYSTORE must exist and OPENBRIDGE_KEYSTORE_PASS must be set')
        ks_pass_arg = 'env:OPENBRIDGE_KEYSTORE_PASS'
    else:
        if not keystore.exists():
            keydir.mkdir(parents=True, exist_ok=True)
            pw = os.urandom(18).hex(); (keydir / 'pass.txt').write_text(pw, encoding='utf-8')
            run('keytool', '-genkeypair', '-keystore', keystore, '-storepass', pw, '-keypass', pw, '-alias', 'openbridge',
                '-keyalg', 'RSA', '-keysize', '3072', '-validity', '3650', '-dname', 'CN=OpenBridge Companion (participant build)')
        pw = (keydir / 'pass.txt').read_text(encoding='utf-8').strip()
        ks_pass_arg = 'pass:' + pw
    apk = OUT / ('openbridge-companion-software-rendering.apk' if software else 'openbridge-companion.apk')
    run(BT / ('apksigner' + BAT), 'sign', '--ks', keystore, '--ks-pass', ks_pass_arg, '--out', apk, OUT / 'aligned.apk')
    cert_out = run(BT / ('apksigner' + BAT), 'verify', '--print-certs', apk)
    print(cert_out.splitlines()[0])
    cert_sha = ''
    for _line in cert_out.splitlines():
        if 'SHA-256 digest' in _line:
            cert_sha = _line.split(':', 1)[-1].replace(':', '').strip().lower()
    digest = hashlib.sha256(apk.read_bytes()).hexdigest()
    print('APK', apk, apk.stat().st_size, 'bytes sha256', digest)
    if not software:
        write_info(apk, digest, cert_sha)


def manifest_version(text):
    """(version_name, version_code) declared in the Companion manifest."""
    import re
    code = re.search(r'android:versionCode="(\d+)"', text)
    name = re.search(r'android:versionName="([^"]+)"', text)
    return (name.group(1) if name else ''), (int(code.group(1)) if code else 0)


def write_info(apk, digest, cert_sha256=''):
    """openbridge-companion.json next to the APK: what the PC offers to Companions that report an older version."""
    import json
    name, code = manifest_version((SRC / 'AndroidManifest.xml').read_text(encoding='utf-8'))
    info = {'package': 'fr.openbridge.companion', 'version_name': name, 'version_code': code,
            'bytes': apk.stat().st_size, 'sha256': digest, 'cert_sha256': cert_sha256}
    apk.with_suffix('.json').write_text(json.dumps(info, indent=1) + '\n', encoding='utf-8')
    print('Info', apk.with_suffix('.json'), name, code)


if __name__ == '__main__':
    main()
