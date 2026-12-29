"""Build OpenBridge-Source.tar.gz and its .sha256: what scripts/install/install.sh downloads on Linux and macOS.

    python scripts/release/build_source.py --version 0.8.0 --out dist

The tracked text of OpenBridge: code, configuration, tests, Companion sources and documentation. Left out, and available
in the repository at the same tag: media (about 100 MB of pictures and videos) and the W6 driver pack (files of other
companies that OpenBridge does not redistribute in its releases). Deterministic: the same commit gives the same bytes.
"""
import argparse
import gzip
import hashlib
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ASSET = 'OpenBridge-Source.tar.gz'
MEDIA = ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.mp4', '.webm', '.mov', '.pdf', '.zip', '.apk', '.wav', '.mp3', '.cab',
         '.obsession')
FOLDERS = ('src', 'config', 'scripts', 'tests', 'dev', 'companion', 'docs', 'LICENSES', '.github', 'fastlane')
REQUIRED = ('src/cli.py', 'src/server.py', 'config/runtime_models.json', 'LICENSE', 'README.md', 'README.fr.md', 'pyproject.toml',
            'setup.py', 'scripts/install/uninstall.sh', 'docs/INSTALL_FACTS.json', 'docs/tutorials/README.md',
            'docs/evidence/demo-replay-s5-s5b.json')


def tracked(root):
    out = subprocess.run(['git', 'ls-files', '-z'], cwd=root, capture_output=True, check=True).stdout.decode('utf-8')
    return sorted(rel for rel in out.split('\0')
                  if rel and (Path(root) / rel).is_file() and ('/' not in rel or rel.split('/', 1)[0] in FOLDERS)
                  and (rel.startswith('src/') or not rel.lower().endswith(MEDIA)))


def build(version, out, root=ROOT):
    """Write the archive and its checksum file into the folder `out`; returns (archive, sha256, number of files)."""
    files = tracked(root)
    missing = [rel for rel in REQUIRED if rel not in files]
    if missing:
        raise SystemExit('not a complete OpenBridge checkout, missing: ' + ', '.join(missing))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    archive = out / ASSET
    with open(archive, 'wb') as raw, gzip.GzipFile(filename='', mode='wb', fileobj=raw, mtime=0) as gz, \
            tarfile.open(mode='w', fileobj=gz, format=tarfile.PAX_FORMAT) as tar:
        for rel in files:
            path = Path(root) / rel
            info = tarfile.TarInfo('openbridge-%s/%s' % (version, rel))
            info.size = path.stat().st_size
            info.mode = 0o755 if rel.endswith('.sh') else 0o644
            with open(path, 'rb') as data:
                tar.addfile(info, data)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (out / (ASSET + '.sha256')).write_text('%s  %s\n' % (digest, ASSET), encoding='ascii', newline='\n')
    return archive, digest, len(files)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--version', required=True, help='release version, with or without the leading v')
    ap.add_argument('--out', default='dist')
    args = ap.parse_args()
    version = args.version.removeprefix('v')
    declared = {}
    exec((ROOT / 'src' / '__init__.py').read_text(encoding='utf-8'), declared)
    if declared['__version__'] != version:
        raise SystemExit('tag %s does not match src/__init__.py (%s)' % (version, declared['__version__']))
    archive, digest, count = build(version, args.out)
    print('%s: %d files, %.1f MB, sha256 %s' % (archive, count, archive.stat().st_size / 1e6, digest))


if __name__ == '__main__':
    main()
